"""Embeddings of new jobs, and what follows from them: responsibilities and the role of unclear titles."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..foundry import embed
from ..models import Posting, PostingResponsibility, Profile, ProfileSkill, Responsibility, Role, Skill
from .clean import parse_lines
from .dedup import cosine

MAX_CHARS = 6000
MAX_TASKS = 15
SAME_TASK = 0.42
SAME_ROLE = 0.7


def embed_new(db, settings) -> tuple[dict, int]:
    """Returns (counts, tokens). All texts of a run share a few batched requests."""
    postings = db.scalars(select(Posting).where(Posting.text.is_not(None), Posting.embedding.is_(None))).all()
    jobs = []  # (text, function that receives the vector)
    for model, text_of in ((Role, lambda r: r.name), (Responsibility, lambda r: f'{r.name}. {r.description}')):
        jobs += [(text_of(row), lambda v, row=row: setattr(row, 'embedding', v))
                 for row in db.scalars(select(model).where(model.embedding.is_(None)))]
    profile = db.get(Profile, 1)
    if profile and profile.embedding_stale and (text := profile_text(db, profile)):
        jobs.append((text, lambda v: setattr(profile, 'embedding', v)))
        profile.embedding_stale = False
    tasks: list[tuple[int, list[float]]] = []
    titles: list[tuple[Posting, list[float]]] = []
    for p in postings:
        lines = parse_lines(p.text)
        core = [line.text for line in lines if line.section in ('tasks', 'requirements', 'preferred')]
        jobs.append((f'{p.title}\n' + ('\n'.join(core) if len(core) > 3 else p.text)[:MAX_CHARS],
                     lambda v, p=p: setattr(p, 'embedding', v)))
        for line in [line for line in lines if line.section == 'tasks' and len(line.text) > 20][:MAX_TASKS]:
            jobs.append((line.text[:300], lambda v, p=p: tasks.append((p.id, v))))
        if p.role_id is None:
            jobs.append((p.title, lambda v, p=p: titles.append((p, v))))
    if not jobs:
        return {'embedded': 0}, 0
    vectors, tokens = embed(settings, [text for text, _ in jobs])
    for (_, receive), vector in zip(jobs, vectors):
        receive(vector)
    db.flush()
    _assign_responsibilities(db, tasks)
    _assign_roles(db, titles)
    return {'embedded': len(postings)}, tokens


def _assign_responsibilities(db, tasks) -> None:
    categories = [(r.id, r.embedding) for r in db.scalars(select(Responsibility))]
    best: dict[tuple[int, int], float] = {}
    for posting_id, vector in tasks:
        score, category = max((cosine(vector, e), category) for category, e in categories)
        if score >= SAME_TASK:
            best[posting_id, category] = max(score, best.get((posting_id, category), 0))
    for (posting_id, category), score in best.items():
        db.execute(insert(PostingResponsibility).values(posting_id=posting_id, responsibility_id=category, score=score)
                   .on_conflict_do_nothing())


def _assign_roles(db, titles) -> None:
    roles = [(r.id, r.embedding) for r in db.scalars(select(Role).where(Role.embedding.is_not(None)))]
    for posting, vector in titles:
        score, role_id = max((cosine(vector, e), role_id) for role_id, e in roles)
        if score >= SAME_ROLE:
            posting.role_id, posting.role_source = role_id, 'embedding'


def profile_text(db, profile: Profile) -> str:
    skills = db.scalars(select(Skill.name).join(ProfileSkill).order_by(Skill.name)).all()
    return f'{profile.summary}\n{", ".join(skills)}'.strip()
