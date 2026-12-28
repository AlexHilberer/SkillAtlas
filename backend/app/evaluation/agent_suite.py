"""The skill agent on hand-labelled terms: does it find the right skill, the right kind, or rightly nothing?"""
import json
import random
import statistics
from collections import defaultdict

from sqlalchemy import delete, func, or_, select

from ..models import Posting, ProfileSkill, Skill, SkillAlias, SkillDecision
from ..pipeline import discover
from ..pipeline.skill_agent import Turn, _terms, agree, converse
from . import metrics
from .labels import load_labels

CONTEXT = 45


def draw_cases(db, n: int = 100, seed: int = 7, verdicts: tuple = ('alias', 'skill', 'noise'), skip: set = frozenset(), context: int = CONTEXT) -> list[dict]:
    """Earlier verdicts, an equal share of each, as term and a stretch of text around it. No verdict is shown."""
    rng = random.Random(seed)
    cases = []
    for verdict in verdicts:
        terms = list(db.scalars(select(SkillDecision).where(SkillDecision.verdict == verdict, SkillDecision.status == 'applied')))
        rng.shuffle(terms)
        found = 0
        for decision in terms:
            if decision.term in skip:
                continue
            text = db.scalar(select(Posting.text).where(Posting.text.is_not(None), func.lower(Posting.text).contains(decision.term, autoescape=True)).limit(1))
            if text and (at := text.lower().find(decision.term)) >= 0:
                cases.append({'term': decision.term, 'display': decision.display, 'context': text[max(0, at - context):at + len(decision.term) + context]})
                found += 1
            if found >= n // len(verdicts):
                break
    return cases


def predicted(proposals: list[dict], term: str) -> dict:
    """What the agent proposed for one term, in the form of a label."""
    for p in proposals:
        if p['type'] == 'alias' and p['term'].lower() == term:
            return {'verdict': 'alias', 'target': p['skill']}
        if p['type'] == 'skill' and term in [a.lower() for a in p.get('aliases', [])] + [p['name'].lower()]:
            return {'verdict': 'skill', 'kind': p['kind']}
    return {'verdict': 'noise'}


def run_agent(db, settings, runs: int = 1) -> dict:
    """The agent on every labelled term in chunks of 20, like the pipeline does, nothing applied. Needs the model."""
    labelled = load_labels(db, 'agent')
    terms = sorted(labelled)
    contexts = _contexts(db, terms)
    runs_out, usage = [], defaultdict(list)
    savepoint = db.begin_nested()
    try:
        _forget(db, terms, [t for t in terms if labelled[t][0]['verdict'] == 'skill'])
        _ask(db, settings, terms, contexts, runs, runs_out, usage)
    finally:
        savepoint.rollback()
    return score(labelled, runs_out) | {'cases': len(terms), 'runs': runs} | {k: statistics.mean(v) for k, v in usage.items()}


def _forget(db, terms: list[str], new_skills: list[str] = ()) -> None:
    """Inside the savepoint, the dictionary knows neither the labelled terms nor the learned skills made from those labelled as a new skill."""
    learned = select(Skill.id).where(Skill.origin == 'llm', Skill.id.not_in(select(ProfileSkill.skill_id)))
    made_from_terms = list(db.scalars(select(SkillAlias.skill_id).where(SkillAlias.key.in_(new_skills), SkillAlias.skill_id.in_(learned))))
    db.execute(delete(SkillAlias).where(SkillAlias.key.in_(terms)))
    db.execute(delete(Skill).where(Skill.id.in_(made_from_terms)))
    db.execute(delete(Skill).where(Skill.id.in_(learned), or_(Skill.id.not_in(select(SkillAlias.skill_id)), func.lower(Skill.name).in_(terms))))
    db.flush()
    db.expire_all()


def _ask(db, settings, terms, contexts, runs, runs_out, usage) -> None:
    """Every chunk twice like the pipeline does; a term only counts when both runs agree, else it waits in Review."""
    for _ in range(runs):
        said = {}
        tokens = rounds = errors = calls = 0
        for start in range(0, len(terms), discover.CHUNK):
            chunk = terms[start:start + discover.CHUNK]
            message = json.dumps([{'term': t, 'context': contexts[t]} for t in chunk], ensure_ascii=False)
            turns = []
            for _ in range(2):
                turns.append(Turn(db, ' '.join(contexts[t] for t in chunk)))
                tokens += converse(db, settings, discover.TERMS, message, turns[-1])[1]
                rounds, errors, calls = rounds + turns[-1].rounds, errors + turns[-1].errors, calls + len(turns[-1].steps)
            agreed, _ = agree(turns[0].proposals, turns[1].proposals)
            proposed = {t for turn in turns for p in turn.proposals for t in _terms(p)}
            said.update({t: predicted(agreed, t) if t in {x for p in agreed for x in _terms(p)} else
                         {'verdict': 'review'} if t in proposed else {'verdict': 'noise'} for t in chunk})
        runs_out.append(said)
        for name, value in (('tokens', tokens), ('rounds', rounds), ('tool_errors', errors), ('tool_calls', calls)):
            usage[name].append(value)


def _contexts(db, terms: list[str], context: int = CONTEXT) -> dict[str, str]:
    out = {}
    for term in terms:
        text = db.scalar(select(Posting.text).where(Posting.text.is_not(None), func.lower(Posting.text).contains(term, autoescape=True)).limit(1)) or term
        at = max(text.lower().find(term), 0)
        out[term] = text[max(0, at - context):at + len(term) + context]
    return out


def score(labelled: dict, runs: list[dict]) -> dict:
    """Verdict accuracy, the right target of aliases, the right kind of new skills, and how often an answer differs between runs."""
    terms = sorted(labelled)
    truth = {t: labelled[t][0] for t in terms}
    verdict = [[said[t]['verdict'] for t in terms] for said in runs]
    wanted = [truth[t]['verdict'] for t in terms]
    out = {'verdict_accuracy': statistics.mean(metrics.accuracy(wanted, v) for v in verdict),
           'verdicts': metrics.confusion(wanted, verdict[0])}
    aliases = [t for t in terms if truth[t]['verdict'] == 'alias']
    skills = [t for t in terms if truth[t]['verdict'] == 'skill']
    out['alias_target_accuracy'] = statistics.mean(
        sum(said[t].get('target', '').lower() == truth[t]['target'].lower() for t in aliases) / len(aliases) for said in runs) if aliases else None
    out['skill_kind_accuracy'] = statistics.mean(
        sum(said[t].get('kind') == truth[t]['kind'] for t in skills) / len(skills) for said in runs) if skills else None
    out['dev_errors'] = [{'term': t, 'label': truth[t], 'said': runs[0][t]} for t in terms if labelled[t][1] == 'dev' and runs[0][t]['verdict'] != truth[t]['verdict']]
    for split in ('dev', 'test'):
        part = [i for i, t in enumerate(terms) if labelled[t][1] == split]
        if part:
            kept = [[i for i in part if v[i] != 'review'] for v in verdict]
            out[split] = {'n': len(part), 'verdict_accuracy': statistics.mean(metrics.accuracy([wanted[i] for i in part], [v[i] for i in part]) for v in verdict),
                          'applied_accuracy': statistics.mean(sum(wanted[i] == v[i] for i in k) / max(len(k), 1) for k, v in zip(kept, verdict))}
    out['review_share'] = statistics.mean(sum(said[t]['verdict'] == 'review' for t in terms) / len(terms) for said in runs)
    out['applied_accuracy'] = statistics.mean(
        sum(said[t]['verdict'] == truth[t]['verdict'] for t in terms if said[t]['verdict'] != 'review') / max(sum(said[t]['verdict'] != 'review' for t in terms), 1)
        for said in runs)
    out['flip_rate'] = metrics.flip_rate([{t: said[t]['verdict'] for t in terms} for said in runs]) if len(runs) > 1 else None
    return out
