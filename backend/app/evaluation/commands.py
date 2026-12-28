"""The commands behind `eval-sample`, `eval-import` and `evaluate` (see cli.py)."""
import json
from pathlib import Path

from sqlalchemy import select

from ..config import get_settings
from ..db import session_scope
from ..models import DictionaryState, SkillDecision
from . import agent_suite, run, sample, tracking
from .labels import import_labels

BATCH = 25
SKILL_CONTEXT = 300


def eval_sample(directory: str, per_class: int = sample.PER_CLASS) -> int:
    """Writes blind batches of jobs and companies to label as JSON files; the files hold ad text, keep them out of the repo."""
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    with session_scope() as db:
        postings = sample.draw_postings(db, per_class)
        companies = sample.draw_companies(db, per_class)
        skill_jobs = sample.draw_skill_jobs(postings)
        cases = agent_suite.draw_cases(db)
        parts = {'postings': sample.export_postings(db, postings), 'companies': sample.export_companies(db, companies)}
    (out / 'skill_jobs.json').write_text(json.dumps(skill_jobs))
    (out / 'agent-01.json').write_text(json.dumps(cases, ensure_ascii=False, indent=1))
    for name, rows in parts.items():
        for n, start in enumerate(range(0, len(rows), BATCH), 1):
            (out / f'{name}-{n:02d}.json').write_text(json.dumps(rows[start:start + BATCH], ensure_ascii=False, indent=1))
    print(f'{len(parts["postings"])} jobs, {len(parts["companies"])} companies, {len(skill_jobs)} of the jobs also for skills, {len(cases)} skill agent terms, in {out}')
    return 0


def eval_sample_skills(directory: str, jobs: int = sample.SKILL_JOBS_V2, terms: int = 60) -> int:
    """Blind batches for the second skills reference: whole texts, spread over the job types, and the agent terms with more context."""
    from .labels import load_labels
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    with session_scope() as db:
        old_jobs = [int(k) for k in load_labels(db, 'skills')]
        old_terms = set(load_labels(db, 'agent'))
        ids = sample.draw_skill_jobs_by_type(db, jobs, old_jobs)
        postings = sample.export_postings(db, ids, chars=None)
        shown = agent_suite._contexts(db, sorted(old_terms), SKILL_CONTEXT)
        cases = [{'term': t, 'display': db.scalar(select(SkillDecision.display).where(SkillDecision.term == t)) or t, 'context': shown[t]} for t in sorted(old_terms)]
        cases += agent_suite.draw_cases(db, terms, seed=13, verdicts=('skill',), skip=old_terms, context=SKILL_CONTEXT)
    for n, start in enumerate(range(0, len(postings), 10), 1):
        (out / f'skills-{n:02d}.json').write_text(json.dumps(postings[start:start + 10], ensure_ascii=False, indent=1))
    (out / 'agent-02.json').write_text(json.dumps(cases, ensure_ascii=False, indent=1))
    print(f'{len(postings)} jobs with the whole text ({len(old_jobs)} labelled before), {len(cases)} skill agent terms, in {out}')
    return 0


def eval_sample_random(directory: str, count: int = 400, size: int = 20) -> int:
    """Blind batches of a uniform random draw with the whole texts; the labels of these jobs stay out of the database (holdout)."""
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    with session_scope() as db:
        ids = sample.draw_random_postings(db, count)
        rows = sample.export_postings(db, ids, chars=None)
    (out / 'ids.json').write_text(json.dumps(ids))
    for n, start in enumerate(range(0, len(rows), size), 1):
        (out / f'holdout-{n:02d}.json').write_text(json.dumps(rows[start:start + size], ensure_ascii=False, indent=1))
    print(f'{len(rows)} jobs with the whole text in {out}')
    return 0


def eval_holdout(labels_path: str, snapshot_path: str, skills_snapshot: str | None = None) -> int:
    """Scores the sealed holdout against the snapshot taken before the changes; meant to be run once, at the end."""
    from . import holdout
    with session_scope() as db:
        result = holdout.score_holdout(db, labels_path, snapshot_path)
        skills = holdout.score_holdout_skills(db, labels_path, skills_snapshot) if skills_snapshot else None
    for task, part in result.items():
        print(f"{task:9} n {part['n']}  before {part['before']:.3f} ({part['before_ci'][0]:.2f} to {part['before_ci'][1]:.2f})  "
              f"after {part['after']:.3f} ({part['after_ci'][0]:.2f} to {part['after_ci'][1]:.2f})  "
              f"difference {part['difference']:+.3f} ({part['difference_ci'][0]:+.3f} to {part['difference_ci'][1]:+.3f}), McNemar p {part['mcnemar_p']:.3f}")
    if skills and skills['n']:
        print(f"skills    n {skills['n']}  required F1 before {skills['before']['f1']:.3f} (P {skills['before']['precision']:.2f} R {skills['before']['recall']:.2f})  after {skills['after']['f1']:.3f} (P {skills['after']['precision']:.2f} R {skills['after']['recall']:.2f})")
    return 0


def eval_import(path: str, labelled_by: str = 'claude', version: int = 1) -> int:
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    with session_scope() as db:
        print(f'{import_labels(db, rows, labelled_by, version)} labels written')
    return 0


def evaluate(rerun: bool = False, runs: int = 3, tag_baseline: bool = False, baseline: str | None = None, agent: bool = False) -> int:
    settings = get_settings()
    with session_scope() as db:
        report = run.evaluate(db, settings, rerun, runs)
        if agent:
            report['agent'] = agent_suite.run_agent(db, settings, runs)
        params = {'dictionary_version': db.scalar(select(DictionaryState.version)), 'rules_hash': run.rules_hash(),
                  'prompt_hash': run.prompt_hash(settings.model_name), 'model': settings.model_name, 'rerun_llm': rerun,
                  'llm_runs': runs if rerun else 0, 'n_labels': sum(p['n'] for t in report['tasks'].values() for p in t.values())}
    for task, splits in report['tasks'].items():
        for split, part in splits.items():
            line = f"{part['n']} jobs, required F1 {part['required']['f1']:.2f}" if task == 'skills' else \
                f"{part['n']} items, accuracy {part['accuracy']:.2f} ({part['accuracy_low']:.2f} to {part['accuracy_high']:.2f}), macro F1 {part['macro_f1']:.2f}"
            print(f'{task:9} {split:5} {line}')
    if 'skills_llm' in report:
        s = report['skills_llm']
        print(f"skills    model alone: required F1 dev {s.get('dev', {}).get('required', {}).get('f1', float('nan')):.2f}, test {s.get('test', {}).get('required', {}).get('f1', float('nan')):.2f}, {s['tokens']} tokens")
    for task, part in report['llm'].items():
        print(f"{task:9} model alone: flip rate {part['flip_rate']:.2f}, {part['tokens']} tokens, {part['seconds']:.0f} s")
    if 'agent' in report:
        a = report['agent']
        print(f"skill agent {a['cases']} terms: verdict {a['verdict_accuracy']:.2f} (dev {a.get('dev', {}).get('verdict_accuracy', float('nan')):.2f}, test {a.get('test', {}).get('verdict_accuracy', float('nan')):.2f}), applied {a['applied_accuracy']:.2f}, in Review {a['review_share']:.2f}, {a['tokens']:.0f} tokens, {a['tool_errors']:.1f} tool errors")
    run_id = tracking.log_report(settings, report, params, tag_baseline, baseline)
    print(f'MLflow run {run_id}' if run_id else 'MLFLOW_TRACKING_URI is empty: nothing logged')
    for problem in report['problems']:
        print('BELOW THRESHOLD:', problem)
    return 1 if report['problems'] else 0
