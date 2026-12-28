"""Scores the sealed holdout once: labels kept in a file, never in the database, against a snapshot taken before the changes."""
import csv
import json
from pathlib import Path

from sqlalchemy import select

from ..models import PostingSkill, Skill
from ..taxonomy import find_skill
from . import metrics, run
from .sample import NO_LEVEL

TASKS = ('on_topic', 'job_type', 'level')


def snapshot_answers(path: str) -> dict[str, dict[str, str]]:
    with open(path, newline='') as handle:
        rows = list(csv.DictReader(handle))
    return {r['id']: {'on_topic': 'yes' if r['on_topic'] == 'True' else 'no', 'job_type': r['job_type'], 'level': r['seniority'] or NO_LEVEL} for r in rows}


def score_holdout(db, labels_path: str, snapshot_path: str) -> dict:
    """Per task: accuracy before and after with intervals, and the paired difference."""
    before = snapshot_answers(snapshot_path)
    wanted: dict[str, dict[str, str]] = {task: {} for task in TASKS}
    for line in Path(labels_path).read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            if row['task'] in wanted:
                wanted[row['task']][str(row['key'])] = row['label']
    out = {}
    for task, truth in wanted.items():
        keys = sorted(k for k in truth if k in before)
        after = run.predictions(db, task, keys)
        hit_before = [before[k][task] == truth[k] for k in keys]
        hit_after = [after[k][0] == truth[k] for k in keys if k in after]
        keys = [k for k in keys if k in after]
        diff, low, high = metrics.paired_bootstrap(hit_before, hit_after)
        out[task] = {'n': len(keys), 'before': sum(hit_before) / len(keys), 'after': sum(hit_after) / len(keys),
                     'before_ci': metrics.wilson(sum(hit_before), len(keys)), 'after_ci': metrics.wilson(sum(hit_after), len(keys)),
                     'difference': diff, 'difference_ci': (low, high), 'mcnemar_p': metrics.mcnemar(hit_before, hit_after)}
    return out


def score_holdout_skills(db, labels_path: str, snapshot_path: str) -> dict:
    """Required skills of the holdout jobs before and after: the snapshot's rows against the live ones."""
    truth = {}
    for line in Path(labels_path).read_text().splitlines():
        if line.strip() and (row := json.loads(line))['task'] == 'skills':
            truth[str(row['key'])] = {find_skill(db, n).name if find_skill(db, n) else n for n in row['label']['required']}
    names = dict(db.execute(select(Skill.id, Skill.name)).all())
    before: dict[str, set] = {k: set() for k in truth}
    with open(snapshot_path, newline='') as handle:
        for r in csv.DictReader(handle):
            if r['posting_id'] in before and r['importance'] == 'required':
                before[r['posting_id']].add(names.get(int(r['skill_id'])))
    after: dict[str, set] = {k: set() for k in truth}
    for pid, skill_id in db.execute(select(PostingSkill.posting_id, PostingSkill.skill_id).where(PostingSkill.importance == 'required', PostingSkill.posting_id.in_([int(k) for k in truth]))):
        after[str(pid)].add(names[skill_id])
    keys = sorted(truth)
    return {'n': len(keys), 'before': metrics.set_scores([truth[k] for k in keys], [before[k] for k in keys]),
            'after': metrics.set_scores([truth[k] for k in keys], [after[k] for k in keys])}
