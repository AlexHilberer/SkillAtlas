"""Scores the sealed holdout once: labels kept in a file, never in the database, against a snapshot taken before the changes."""
import csv
import json
from pathlib import Path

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
