"""Reference labels: which answers are allowed and how they are stored."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..models import EvaluationLabel
from ..pipeline import signals
from ..pipeline.skill_agent import KINDS
from ..scales import SENIORITY
from ..taxonomy import find_skill, load
from .sample import NO_LEVEL, split_of

SUBJECT = {'on_topic': 'posting', 'job_type': 'posting', 'level': 'posting', 'industry': 'company', 'skills': 'posting', 'agent': 'term'}


def allowed(task: str) -> set[str] | None:
    return {'on_topic': {'yes', 'no'}, 'job_type': {name for name, _ in signals.JOB_TYPES} | {'other'},
            'level': {*SENIORITY, NO_LEVEL}, 'industry': set(load('industries'))}.get(task)


def clean_label(db, task: str, label):
    """Checks a label and gives skills their dictionary names; an unknown skill name stays as written."""
    if task == 'skills':
        if not isinstance(label, dict) or not {'required', 'preferred'} <= set(label):
            raise ValueError(f'skills label needs "required" and "preferred": {label!r}')
        names = lambda skills: sorted({(find_skill(db, s).name if find_skill(db, s) else s) for s in skills})  # noqa: E731
        return {'required': names(label['required']), 'preferred': names(label['preferred'])}
    if task == 'agent':
        if not isinstance(label, dict) or label.get('verdict') not in ('alias', 'skill', 'noise'):
            raise ValueError(f'agent label needs a verdict alias, skill or noise: {label!r}')
        if label['verdict'] == 'alias' and not label.get('target'):
            raise ValueError(f'an alias label needs its target skill: {label!r}')
        if label['verdict'] == 'skill' and label.get('kind') not in KINDS:
            raise ValueError(f'a skill label needs a kind from {KINDS}: {label!r}')
        target = find_skill(db, label['target']) if label['verdict'] == 'alias' else None
        return {**label, 'target': target.name if target else label.get('target')}
    if label not in (allowed(task) or ()):
        raise ValueError(f'{label!r} is no {task} class')
    return label


def import_labels(db, rows: list[dict], labelled_by: str = 'claude', version: int = 1) -> int:
    """Stores or replaces labels; running it twice with the same rows changes nothing. Returns the number written."""
    for row in rows:
        task, key = row['task'], str(row['key'])
        if SUBJECT.get(task) != row.get('subject', SUBJECT.get(task)):
            raise ValueError(f'{task} labels belong to a {SUBJECT.get(task)}, not a {row["subject"]}')
        label = clean_label(db, task, row['label'])
        values = {'subject': SUBJECT[task], 'subject_key': key, 'task': task, 'label': label, 'split': split_of(SUBJECT[task], key),
                  'labelset_version': version, 'labelled_by': row.get('labelled_by', labelled_by)}
        db.execute(insert(EvaluationLabel).values(**values).on_conflict_do_update(
            index_elements=['subject', 'subject_key', 'task'], set_={k: values[k] for k in ('label', 'labelset_version', 'labelled_by')}))
    db.flush()
    return len(rows)


def load_labels(db, task: str) -> dict[str, tuple[object, str]]:
    """Key -> (label, split)."""
    rows = db.execute(select(EvaluationLabel.subject_key, EvaluationLabel.label, EvaluationLabel.split)
                      .where(EvaluationLabel.task == task)).all()
    return {key: (label, split) for key, label, split in rows}
