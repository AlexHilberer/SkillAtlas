"""Compares what the system decided with the hand-made labels. Reads only; nothing in the pipeline changes."""
import hashlib
import math
import statistics
import time
from collections import Counter
from pathlib import Path

import yaml
from sqlalchemy import select

from ..models import Company, Posting, PostingSkill, Skill, TitleDecision
from ..pipeline import discover, judge, signals
from ..pipeline.skills import build_matcher
from ..taxonomy import find_skill
from . import metrics
from .labels import load_labels
from .sample import NO_INDUSTRY, NO_LEVEL

TASKS = ['on_topic', 'job_type', 'level', 'industry']
LLM_TASKS = ['on_topic', 'job_type', 'level', 'industry']  # the tasks the model decides, alone or after the rules
THRESHOLDS = Path(__file__).with_name('thresholds.yaml')


def predictions(db, task: str, keys: list[str]) -> dict[str, tuple[str, str, float]]:
    """Key -> (answer, who decided, confidence) as the pipeline stored it."""
    ids = [int(k) for k in keys]
    if task == 'industry':
        rows = db.execute(select(Company.id, Company.industry, Company.industry_source).where(Company.id.in_(ids))).all()
        return {str(i): (industry or NO_INDUSTRY, source or 'none', 1.0) for i, industry, source in rows}
    if task == 'level':
        rows = db.execute(select(Posting.id, Posting.seniority, Posting.seniority_source).where(Posting.id.in_(ids))).all()
        return {str(i): (level or NO_LEVEL, source or 'none', 1.0) for i, level, source in rows}
    if task == 'job_type':
        rows = db.execute(select(Posting.id, Posting.job_type, Posting.job_type_asked, TitleDecision.job_type)
                          .outerjoin(TitleDecision, TitleDecision.title_key == Posting.title_key).where(Posting.id.in_(ids))).all()
        return {str(i): (job_type, 'llm' if asked or decided else 'rule', 1.0) for i, job_type, asked, decided in rows}
    rows = db.execute(select(Posting.id, TitleDecision.on_topic, TitleDecision.decided_by, TitleDecision.confidence)
                      .outerjoin(TitleDecision, TitleDecision.title_key == Posting.title_key).where(Posting.id.in_(ids))).all()
    return {str(i): ('no' if on_topic is False else 'yes', decided_by or 'rule', 1.0 if confidence is None else confidence)
            for i, on_topic, decided_by, confidence in rows}


def score(items: list[dict]) -> dict:
    """items: key, label, pred, source, confidence. Everything the report says about one task on one split."""
    labels, preds = [i['label'] for i in items], [i['pred'] for i in items]
    classes = metrics.per_class(labels, preds)
    hits = sum(a == b for a, b in zip(labels, preds))
    low, high = metrics.wilson(hits, len(items))
    ece, table = metrics.calibration([i['confidence'] for i in items], [i['label'] == i['pred'] for i in items])
    by_source = {}
    for source in sorted({i['source'] for i in items}):
        part = [i for i in items if i['source'] == source]
        by_source[source] = {'n': len(part), 'accuracy': metrics.accuracy([i['label'] for i in part], [i['pred'] for i in part])}
    return {'n': len(items), 'accuracy': metrics.accuracy(labels, preds), 'accuracy_low': low, 'accuracy_high': high,
            'macro_f1': metrics.macro_f1(classes), 'kappa': metrics.kappa(labels, preds), 'classes': classes,
            'confusion': metrics.confusion(labels, preds), 'ece': ece, 'calibration': table, 'by_source': by_source}


def stored_items(db, task: str) -> dict[str, list[dict]]:
    labelled = load_labels(db, task)
    preds = predictions(db, task, list(labelled))
    items = {'dev': [], 'test': []}
    for key, (label, split) in labelled.items():
        if key in preds:
            pred, source, confidence = preds[key]
            items[split].append({'key': key, 'label': label, 'pred': pred, 'source': source, 'confidence': confidence})
    return items


def llm_answers(db, settings, task: str, keys: list[str]) -> tuple[dict[str, str], dict[str, float], int]:
    """Asks the model about the labelled items without storing anything: key -> answer, key -> confidence, tokens."""
    usage = judge.Tokens()
    ids = [int(k) for k in keys]
    if task == 'industry':
        rows = db.scalars(select(Company).where(Company.id.in_(ids))).all()
        items = [{'id': c.id, 'name': c.name, 'text': (c.industry_raw or c.description or '')[:120]} for c in rows]
        verdicts = judge.ask(settings, usage, 'companies', judge.COMPANIES, items, judge.company_fields())
        return {str(v['id']): v['industry'] for v in verdicts}, {str(v['id']): v['confidence'] for v in verdicts}, usage.spent
    rows = db.scalars(select(Posting).where(Posting.id.in_(ids))).all()
    if task == 'level':
        items = [{'id': p.id, 'title': p.title, 'requirements': judge._requirements(p.text)} for p in rows]
        verdicts = judge.ask(settings, usage, 'levels', judge.LEVELS, items, judge.LEVEL_FIELDS)
        return {str(v['id']): v['level'] for v in verdicts}, {str(v['id']): v['confidence'] for v in verdicts}, usage.spent
    if task == 'job_type':
        names = dict(db.execute(select(Company.id, Company.name).where(Company.id.in_([p.company_id for p in rows if p.company_id]))).all())
        items = [{**judge.job_type_item(p.id, p, names.get(p.company_id))} for p in rows]
        verdicts = judge.ask(settings, usage, 'job_types', judge.JOB_TYPES, items, judge.JOB_TYPE_FIELDS)
        return {str(v['id']): v['job_type'] for v in verdicts}, {str(v['id']): v['confidence'] for v in verdicts}, usage.spent
    items = [{'id': p.id, 'title': p.title} for p in rows]
    verdicts = judge.ask(settings, usage, 'titles', judge.TITLES, items, judge.TITLE_FIELDS)
    return {str(v['id']): 'yes' if v['on_topic'] else 'no' for v in verdicts}, {str(v['id']): v['confidence'] for v in verdicts}, usage.spent


def rerun_llm(db, settings, task: str, items: dict[str, list[dict]], runs: int) -> dict:
    """The model alone on all labelled items, several times: accuracy per run, how often an answer flips, cost."""
    keys = [i['key'] for part in items.values() for i in part]
    truth = {i['key']: (i['label'], split) for split, part in items.items() for i in part}
    answers, confidences, tokens, started = [], [], 0, time.monotonic()
    for _ in range(runs):
        said, sure, spent = llm_answers(db, settings, task, keys)
        answers.append(said)
        confidences.append(sure)
        tokens += spent
    out = {'runs': runs, 'tokens': tokens, 'seconds': time.monotonic() - started, 'flip_rate': metrics.flip_rate(answers)}
    for split in ('dev', 'test'):
        mine = [k for k, (_, s) in truth.items() if s == split and all(k in a for a in answers)]
        if not mine:
            continue
        per_run = [metrics.accuracy([truth[k][0] for k in mine], [a[k] for k in mine]) for a in answers]
        majority = {k: Counter(a[k] for a in answers).most_common(1)[0][0] for k in mine}
        out[split] = {'n': len(mine), 'accuracy_mean': statistics.mean(per_run), 'accuracy_sd': statistics.pstdev(per_run),
                      'majority': score([{'key': k, 'label': truth[k][0], 'pred': majority[k], 'source': 'llm',
                                          'confidence': statistics.mean(c[k] for c in confidences)} for k in mine])}
    return out


def skills_score(db) -> dict:
    """Required skills found against the skills the ad really asks for; a name missing from the dictionary counts as missed."""
    labelled = load_labels(db, 'skills')
    found = {}
    for pid, importance, name in db.execute(select(PostingSkill.posting_id, PostingSkill.importance, Skill.name)
                                            .join(Skill, Skill.id == PostingSkill.skill_id)
                                            .where(PostingSkill.posting_id.in_([int(k) for k in labelled]))):
        found.setdefault(str(pid), {}).setdefault(importance, set()).add(name)
    out, current = {}, {}

    def canon(names):
        """A label written before the dictionary changed (merged skill, new alias) counts under today's name."""
        return {current.setdefault(n, find_skill(db, n).name if find_skill(db, n) else n) for n in names}
    for split in ('dev', 'test'):
        keys = [k for k, (_, s) in labelled.items() if s == split]
        if not keys:
            continue
        truth = [canon(labelled[k][0]['required']) for k in keys]
        named = [canon(labelled[k][0]['required']) | canon(labelled[k][0]['preferred']) for k in keys]
        required = [found.get(k, {}).get('required', set()) for k in keys]
        anything = [set().union(*found.get(k, {}).values()) for k in keys]
        out[split] = {'n': len(keys), 'required': metrics.set_scores(truth, required), 'named': metrics.set_scores(named, anything)}
    return out


def rerun_skills(db, settings) -> dict:
    """The model alone reads the labelled ads (once, it is the dearest task): required skills of the dictionary against the labels."""
    labelled = load_labels(db, 'skills')
    usage = judge.Tokens()
    rows = db.scalars(select(Posting).where(Posting.id.in_([int(k) for k in labelled]))).all()
    verdicts = judge.ask(settings, usage, 'skills', judge.SKILLS, [judge.skills_item(p.id, p) for p in rows], judge.SKILL_FIELDS)
    matcher = build_matcher(db)
    named = {str(v['id']): {matcher.skill_ids[n.strip().lower()] for n in v['required'] if n.strip().lower() in matcher.skill_ids} for v in verdicts}
    names = dict(db.execute(select(Skill.id, Skill.name)).all())
    out = {'tokens': usage.spent}
    for split in ('dev', 'test'):
        keys = [k for k, (_, s) in labelled.items() if s == split and k in named]
        if keys:
            truth = [{find_skill(db, n).name if find_skill(db, n) else n for n in labelled[k][0]['required']} for k in keys]
            out[split] = {'n': len(keys), 'required': metrics.set_scores(truth, [{names[i] for i in named[k]} for k in keys])}
    return out


def rules_hash() -> str:
    parts = [p.pattern for _, p in signals.JOB_TYPES] + [signals.OFF_TOPIC_TITLES.pattern, signals.IT_WORDS.pattern]
    parts += [p.pattern for _, p in signals.LEVEL_CUES + signals.TITLE_SENIORITY]
    return hashlib.sha1('\n'.join(parts).encode()).hexdigest()[:10]


def prompt_hash(model: str) -> str:
    return hashlib.sha1('\n'.join([judge.TITLES, judge.JOB_TYPES, judge.LEVELS, judge.COMPANIES, judge.SKILLS, discover.TERMS, model]).encode()).hexdigest()[:10]


def check_thresholds(report: dict) -> list[str]:
    """Metrics below the minimum in thresholds.yaml, measured on the test part (the dev part if the task has no test labels)."""
    problems = []
    for task, minimums in (yaml.safe_load(THRESHOLDS.read_text()) or {}).items():
        part = report['tasks'].get(task, {})
        scored = part.get('test') or part.get('dev')
        for metric, minimum in minimums.items():
            value = (scored or {}).get(metric, math.nan)
            if scored and value < minimum:
                problems.append(f'{task} {metric} {value:.3f} is below {minimum}')
    return problems


def evaluate(db, settings, rerun: bool = False, runs: int = 3) -> dict:
    """The whole report. With rerun the model is asked again about every labelled item, which costs tokens."""
    from ..models import EvaluationLabel
    report = {'labelset_version': db.scalar(select(EvaluationLabel.labelset_version).order_by(EvaluationLabel.labelset_version.desc()).limit(1)) or 0,
              'tasks': {}, 'llm': {}, 'predictions': {}}
    for task in TASKS:
        items = stored_items(db, task)
        report['tasks'][task] = {split: score(part) for split, part in items.items() if part}
        report['predictions'][task] = {i['key']: [i['label'], i['pred']] for part in items.values() for i in part}
        if rerun and task in LLM_TASKS and any(items.values()):
            report['llm'][task] = rerun_llm(db, settings, task, items, runs)
    report['tasks']['skills'] = skills_score(db)
    if rerun:
        report['skills_llm'] = rerun_skills(db, settings)
    report['problems'] = check_thresholds(report)
    return report

