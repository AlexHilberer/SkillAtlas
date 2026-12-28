"""Draws the jobs and companies to label, and exports them without any prediction of the system."""
import hashlib
import random
from collections import defaultdict

from sqlalchemy import func, select

from ..models import Company, Posting, TitleDecision

PER_CLASS = 50
SKILL_JOBS = 40
SKILL_JOBS_V2 = 120
TEXT_CHARS = 3000
NO_LEVEL = 'none'
NO_INDUSTRY = '(none)'


def split_of(subject: str, key: str) -> str:
    """Two fifths of the labels are the test part, fixed by the key so that it never changes."""
    return 'test' if int(hashlib.sha1(f'{subject}:{key}'.encode()).hexdigest(), 16) % 5 < 2 else 'dev'


def predicted_classes(db) -> dict[int, dict[str, str]]:
    """What the system says about every job with a text: the classes to stratify by."""
    hidden = select(TitleDecision.title_key).where(TitleDecision.on_topic.is_(False))
    rows = db.execute(select(Posting.id, Posting.job_type, Posting.seniority, Posting.title_key.in_(hidden))
                      .where(Posting.text.is_not(None))).all()
    return {i: {'on_topic': 'no' if off else 'yes', 'job_type': job_type, 'level': level or NO_LEVEL}
            for i, job_type, level, off in rows}


def draw_postings(db, per_class: int = PER_CLASS, seed: int = 7) -> list[int]:
    """Up to per_class jobs for every class of IT relevance, job type and level; one job counts for all three."""
    classes = predicted_classes(db)
    pool: dict[tuple[str, str], list[int]] = defaultdict(list)
    for posting_id, found in classes.items():
        for task, cls in found.items():
            pool[(task, cls)].append(posting_id)
    rng = random.Random(seed)
    chosen: set[int] = set()
    need = {key: min(per_class, len(ids)) for key, ids in pool.items()}
    for key in sorted(pool, key=lambda k: len(pool[k])):
        ids = [i for i in pool[key] if i not in chosen]
        rng.shuffle(ids)
        while need[key] > sum(i in chosen for i in pool[key]) and ids:
            def gain(i):
                return sum(sum(j in chosen for j in pool[(t, c)]) < need[(t, c)] for t, c in classes[i].items())
            best = max(ids, key=lambda i: (gain(i), rng.random()))
            ids.remove(best)
            chosen.add(best)
    return sorted(chosen)


def draw_random_postings(db, count: int, seed: int = 21) -> list[int]:
    """A uniform draw over all jobs with a text, one per title and none whose title is labelled yet: the sealed holdout."""
    from ..models import EvaluationLabel
    keys = [k for (k,) in db.execute(select(EvaluationLabel.subject_key).where(EvaluationLabel.subject == 'posting'))]
    labelled = select(Posting.title_key).where(Posting.id.in_([int(k) for k in keys]))
    rows = db.execute(select(Posting.title_key, func.min(Posting.id)).where(Posting.text.is_not(None), Posting.title_key.not_in(labelled))
                      .group_by(Posting.title_key)).all()
    ids = sorted(i for _, i in rows)
    return sorted(random.Random(seed).sample(ids, min(count, len(ids))))


def draw_companies(db, per_class: int = PER_CLASS, seed: int = 7) -> list[int]:
    """Up to per_class companies for every industry the system assigned (or none), among those with a job."""
    rows = db.execute(select(Company.id, Company.industry).join(Posting, Posting.company_id == Company.id)
                      .where(Posting.text.is_not(None)).group_by(Company.id)).all()
    by_class: dict[str, list[int]] = defaultdict(list)
    for company_id, industry in rows:
        by_class[industry or NO_INDUSTRY].append(company_id)
    rng = random.Random(seed)
    chosen = []
    for ids in by_class.values():
        rng.shuffle(ids)
        chosen += ids[:per_class]
    return sorted(chosen)


def draw_skill_jobs(posting_ids: list[int], count: int = SKILL_JOBS, seed: int = 7) -> list[int]:
    return sorted(random.Random(seed).sample(posting_ids, min(count, len(posting_ids))))


def draw_skill_jobs_by_type(db, count: int = SKILL_JOBS_V2, keep: list[int] = (), seed: int = 11) -> list[int]:
    """IT jobs spread evenly over the job types, the already labelled ones kept, so that the skills are measured on every kind of ad."""
    hidden = select(TitleDecision.title_key).where(TitleDecision.on_topic.is_(False))
    rows = db.execute(select(Posting.id, Posting.job_type).where(Posting.text.is_not(None), Posting.title_key.not_in(hidden))).all()
    by_type = defaultdict(list)
    for i, job_type in rows:
        if i not in keep:
            by_type[job_type].append(i)
    rng = random.Random(seed)
    for ids in by_type.values():
        rng.shuffle(ids)
    chosen = list(keep)
    while len(chosen) < count and any(by_type.values()):
        for ids in by_type.values():
            if ids and len(chosen) < count:
                chosen.append(ids.pop())
    return sorted(chosen)


def export_postings(db, ids: list[int], chars: int | None = TEXT_CHARS) -> list[dict]:
    """Title, company and the start of the text (all of it for chars=None), nothing the system decided."""
    rows = db.execute(select(Posting.id, Posting.title, Company.name, func.left(Posting.text, chars) if chars else Posting.text)
                      .outerjoin(Company, Company.id == Posting.company_id).where(Posting.id.in_(ids)).order_by(Posting.id)).all()
    return [{'id': i, 'title': title, 'company': company, 'text': text} for i, title, company, text in rows]


def export_companies(db, ids: list[int]) -> list[dict]:
    rows = db.execute(select(Company.id, Company.name, func.left(Company.description, 600)).where(Company.id.in_(ids)).order_by(Company.id)).all()
    return [{'id': i, 'name': name, 'description': description} for i, name, description in rows]
