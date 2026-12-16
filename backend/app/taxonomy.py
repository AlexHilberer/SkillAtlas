"""Loads the seed files in taxonomy/ into the database. Seeds add entries, they never overwrite learned or edited ones."""
import hashlib
from functools import lru_cache

import yaml
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .config import get_settings
from .models import DictionaryState, Profile, Responsibility, Role, SearchLocation, SearchRole, Skill, SkillAlias

SEARCH_TERMS = ['Data Engineer', 'ML Engineer', 'AI Engineer', 'Platform Engineer', 'DevOps Engineer', 'BI Engineer',
                'Business Intelligence Engineer']
SEARCH_LOCATIONS = [
    {'name': 'Saarland', 'linkedin_location': 'Saarland, Germany', 'indeed_country': 'germany',
     'indeed_location': 'Saarbrücken', 'radius_km': 40},
    {'name': 'Luxembourg', 'linkedin_location': 'Luxembourg', 'indeed_country': 'luxembourg',
     'indeed_location': None, 'radius_km': 40},
]


@lru_cache
def load(name: str):
    return yaml.safe_load((get_settings().taxonomy_dir / f'{name}.yaml').read_text(encoding='utf-8'))


def sync(db) -> None:
    """Idempotent. Does nothing when the seed files have not changed."""
    files = sorted(get_settings().taxonomy_dir.glob('*.yaml'))
    seed_hash = hashlib.sha256(b''.join(f.read_bytes() for f in files)).hexdigest()
    state = db.get(DictionaryState, 1)
    if state and state.seed_hash == seed_hash:
        return
    for kind, entries in load('skills').items():
        for entry in entries:
            names = [n.strip() for n in entry.split('|')]
            add_skill(db, names[0].lstrip('~'), kind, names, origin='seed')
    for role in load('roles'):
        db.execute(insert(Role).values(name=role['name'], title_patterns=role['patterns'])
                   .on_conflict_do_nothing(index_elements=['name']))
    for name, description in load('responsibilities').items():
        db.execute(insert(Responsibility).values(name=name, description=description)
                   .on_conflict_do_nothing(index_elements=['name']))
    if state is None:
        db.add_all([SearchRole(term=t) for t in SEARCH_TERMS] + [SearchLocation(**loc) for loc in SEARCH_LOCATIONS])
        db.add(Profile(id=1))
        db.add(DictionaryState(id=1, version=1, seed_hash=seed_hash))
    else:
        state.seed_hash = seed_hash
        state.version += 1
    db.flush()


def add_skill(db, name: str, kind: str, aliases=(), *, origin: str) -> Skill:
    """Creates the skill or adds aliases to the existing one. An alias already in use keeps its owner.
    A leading ~ marks an ambiguous alias."""
    skill = find_skill(db, name)
    if skill is None:
        skill = Skill(name=name, kind=kind, origin=origin)
        db.add(skill)
        db.flush()
    for alias in aliases or [name]:
        ambiguous, alias = alias.startswith('~'), alias.lstrip('~')
        db.execute(insert(SkillAlias).values(key=alias.lower(), alias=alias, skill_id=skill.id, ambiguous=ambiguous)
                   .on_conflict_do_nothing(index_elements=['key']))
    return skill


def find_skill(db, name: str) -> Skill | None:
    return db.scalar(select(Skill).join(SkillAlias).where(SkillAlias.key == name.lower())) \
        or db.scalar(select(Skill).where(Skill.name == name))


def bump_version(db) -> int:
    """Makes the next run extract all jobs again that still have text."""
    state = db.get(DictionaryState, 1, with_for_update=True)
    state.version += 1
    db.flush()
    return state.version
