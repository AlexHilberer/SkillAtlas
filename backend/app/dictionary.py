"""Applies and undoes decisions about new skills, used by the daily run and the review page."""
import re

from sqlalchemy import delete, func, select

from .models import ProfileSkill, Skill, SkillAlias, SkillDecision
from .taxonomy import add_skill, bump_version, find_skill


def _careful(alias: str) -> str:
    """Marks ordinary words such as "Spring" as ambiguous, so that they only match next to another skill."""
    return f'~{alias}' if re.fullmatch(r'[A-Z]?[a-zà-ÿ]+', alias) else alias


def apply_decision(db, decision: SkillDecision, careful: bool = True) -> None:
    """Adds the term as a new skill, or as an alias if the target already exists. A term quoted from a posting is matched on its own."""
    if decision.verdict != 'noise':
        name = decision.target or decision.display
        mark = _careful if careful else str
        add_skill(db, name, decision.kind or 'technical', [mark(name), mark(decision.display)],
                  origin=decision.decided_by, category=decision.category)
        bump_version(db)
    decision.status = 'applied'


def reject_decision(db, decision: SkillDecision) -> None:
    """Also undoes an applied decision. A skill disappears when its last alias is gone."""
    if decision.status == 'applied' and decision.verdict != 'noise':
        skill = find_skill(db, decision.display)
        db.execute(delete(SkillAlias).where(SkillAlias.key == decision.term))
        if skill and skill.origin == decision.decided_by:
            others = db.scalar(select(func.count()).select_from(SkillAlias).where(
                SkillAlias.skill_id == skill.id, SkillAlias.key != skill.name.lower()))
            if not others and not db.get(ProfileSkill, skill.id):
                db.execute(delete(Skill).where(Skill.id == skill.id))
        bump_version(db)
    decision.status, decision.decided_by = 'rejected', 'user'
