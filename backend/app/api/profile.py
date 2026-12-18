"""My skills, languages and experience."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Profile, ProfileSkill
from ..taxonomy import add_skill, bump_version, find_skill
from .common import rows

router = APIRouter(prefix='/api')
Level = Literal['A1', 'A2', 'B1', 'B2', 'C1', 'C2']
Seniority = Literal['intern', 'junior', 'mid', 'senior', 'lead']


class ProfileBody(BaseModel):
    summary: str = Field('', max_length=8000)
    years_experience: float | None = Field(None, ge=0, le=60)
    education: Literal['vocational', 'bachelor', 'master', 'phd'] | None = None
    languages: dict[Literal['de', 'en', 'fr', 'lb', 'nl', 'it', 'es', 'pl', 'pt'], Level] = {}
    levels: list[Seniority] = []


class FocusBody(BaseModel):
    focus: bool


class SkillBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal['technical', 'tool', 'methodology', 'soft'] = 'technical'


@router.get('/profile')
def profile(db: Session = Depends(get_db)):
    p = db.get(Profile, 1)
    return {'summary': p.summary, 'years_experience': p.years_experience, 'education': p.education, 'languages': p.languages, 'levels': p.levels,
            'stale': p.embedding_stale,
            'skills': rows(db, """SELECT s.id, s.name, s.kind, u.focus, count(ps.posting_id) AS jobs FROM profile_skill u
                                  JOIN skill s ON s.id = u.skill_id LEFT JOIN posting_skill ps ON ps.skill_id = s.id
                                  GROUP BY s.id, u.focus ORDER BY s.name""")}


@router.put('/profile')
def save(body: ProfileBody, db: Session = Depends(get_db)):
    p = db.get(Profile, 1)
    if body.summary != p.summary:
        p.embedding_stale = True
    for key, value in body.model_dump().items():
        setattr(p, key, value)
    db.commit()
    return profile(db)


@router.post('/profile/skills')
def add(body: SkillBody, db: Session = Depends(get_db)):
    """An unknown name becomes a new dictionary skill, found in stored jobs from the next run on."""
    name = ' '.join(body.name.split())
    skill = find_skill(db, name)
    if skill is None:
        skill = add_skill(db, name, body.kind, origin='manual')
        bump_version(db)
    db.execute(insert(ProfileSkill).values(skill_id=skill.id).on_conflict_do_nothing())
    db.get(Profile, 1).embedding_stale = True
    db.commit()
    return profile(db)


@router.patch('/profile/skills/{skill_id}')
def focus(skill_id: int, body: FocusBody, db: Session = Depends(get_db)):
    db.execute(update(ProfileSkill).where(ProfileSkill.skill_id == skill_id).values(focus=body.focus))
    db.commit()
    return profile(db)


@router.delete('/profile/skills/{skill_id}')
def remove(skill_id: int, db: Session = Depends(get_db)):
    db.execute(delete(ProfileSkill).where(ProfileSkill.skill_id == skill_id))
    db.get(Profile, 1).embedding_stale = True
    db.commit()
    return profile(db)


@router.get('/dictionary')
def dictionary(q: str = '', db: Session = Depends(get_db)):
    return rows(db, """SELECT s.id, s.name, s.kind, count(DISTINCT ps.posting_id) AS jobs FROM skill s
                       JOIN skill_alias a ON a.skill_id = s.id LEFT JOIN posting_skill ps ON ps.skill_id = s.id
                       WHERE s.active AND a.key LIKE :q GROUP BY s.id
                       ORDER BY lower(s.name) LIKE :start DESC, jobs DESC, s.name LIMIT 12""",
                q=f'%{q.lower()}%', start=f'{q.lower()}%')
