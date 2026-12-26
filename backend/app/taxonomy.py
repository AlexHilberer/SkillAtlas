"""Loads the seed files in taxonomy/ into the database. Seeds add entries, they never overwrite learned or edited ones."""
import csv
import hashlib
import re
import unicodedata
from functools import lru_cache

import yaml
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from .config import get_settings
from .models import City, Company, DictionaryState, Profile, Responsibility, SearchLocation, SearchRole, Skill, SkillAlias

CATEGORIES = ['platform', 'database', 'bi', 'pipeline', 'ai', 'devops', 'language', 'other']
SEARCH_TERMS = ['Data Engineer', 'ML Engineer', 'AI Engineer', 'Platform Engineer', 'DevOps Engineer', 'BI Engineer',
                'Business Intelligence Engineer', 'Data Scientist', 'Machine Learning Engineer', 'MLOps Engineer',
                'Analytics Engineer', 'Data Analyst', 'Data Architect', 'Cloud Engineer', 'BI Consultant', 'Data Consultant',
                'Generative AI', 'Power BI']
GERMAN_BOARDS = ['linkedin', 'indeed', 'glassdoor', 'stepstone']
SEARCH_LOCATIONS = [
    {'name': 'Saarland', 'linkedin_location': 'Saarland, Germany', 'indeed_country': 'germany',
     'indeed_location': 'Saarbrücken', 'radius_km': 40, 'sites': GERMAN_BOARDS},
    {'name': 'Luxembourg', 'linkedin_location': 'Luxembourg', 'indeed_country': 'luxembourg',
     'indeed_location': None, 'radius_km': 40, 'sites': ['linkedin', 'indeed', 'glassdoor', 'jobslu', 'moovijob']},
    {'name': 'Trier', 'linkedin_location': 'Trier, Rhineland-Palatinate, Germany', 'indeed_country': 'germany',
     'indeed_location': 'Trier', 'radius_km': 40, 'sites': GERMAN_BOARDS},
]


@lru_cache
def load(name: str):
    return yaml.safe_load((get_settings().taxonomy_dir / f'{name}.yaml').read_text(encoding='utf-8'))


@lru_cache
def _industry_names() -> list[tuple[re.Pattern, str]]:
    return [(re.compile(pattern, re.I), industry) for industry, patterns in load('industry_names').items() for pattern in patterns]


def industry_from_name(name: str) -> str | None:
    return next((industry for pattern, industry in _industry_names() if pattern.search(name)), None)


def sync_company_industries(db) -> None:
    """Stored companies follow a change of the name rules. A manual industry lives in company_override and still wins."""
    for company in db.scalars(select(Company)):
        if (industry := industry_from_name(company.name)) and (company.industry, company.industry_source) != (industry, 'name'):
            company.industry, company.industry_source = industry, 'name'


LEARNED = 'skills_learned'


def _load_learned(db) -> None:
    """Skills the dictionary learned, as written by `cli export-skills`: they fill a new database, an existing one keeps its own."""
    path = get_settings().taxonomy_dir / f'{LEARNED}.yaml'
    if not path.exists() or not get_settings().load_learned_skills:
        return
    data = load(LEARNED) or {}
    category_of = {name: category for category, names in (data.get('categories') or {}).items() for name in names}
    for kind in ('technical', 'tool', 'methodology', 'soft'):
        for entry in data.get(kind) or []:
            names = [n.strip() for n in entry.split('|')]
            name = names[0].lstrip('~')
            if find_skill(db, name) is None:
                add_skill(db, name, kind, names, origin='llm', category=category_of.get(name))


def export_skills(db) -> str:
    """The learned skills with their spellings, kinds and categories, for taxonomy/skills_learned.yaml."""
    skills = db.scalars(select(Skill).where(Skill.origin == 'llm', Skill.active).order_by(func.lower(Skill.name))).all()
    spellings: dict[int, list[str]] = {}
    for alias in db.scalars(select(SkillAlias).where(SkillAlias.skill_id.in_([s.id for s in skills])).order_by(SkillAlias.key)):
        spellings.setdefault(alias.skill_id, []).append(('~' if alias.ambiguous else '') + alias.alias)
    data: dict = {kind: [] for kind in ('technical', 'tool', 'methodology', 'soft')}
    categories: dict[str, list[str]] = {}
    for skill in skills:
        others = [a for a in spellings.get(skill.id, []) if a.lstrip('~').lower() != skill.name.lower()]
        data[skill.kind].append(' | '.join([skill.name, *others]))
        if skill.category and skill.category != 'other':
            categories.setdefault(skill.category, []).append(skill.name)
    head = '# Written by `cli export-skills` from the database: skills the dictionary learned. A new database starts with them.\n'
    return head + yaml.safe_dump(data | {'categories': categories}, allow_unicode=True, sort_keys=False, width=1000)


def sync(db) -> None:
    """Idempotent. Skips the dictionary when the seed files have not changed."""
    locate_cities(db)
    files = sorted(get_settings().taxonomy_dir.glob('*.yaml'))
    seed_hash = hashlib.sha256(b''.join(f.read_bytes() for f in files)).hexdigest()
    state = db.get(DictionaryState, 1)
    if state and state.seed_hash == seed_hash:
        return
    category_of = {name: category for category, names in load('categories').items() for name in names}
    for kind, entries in load('skills').items():
        for entry in entries:
            names = [n.strip() for n in entry.split('|')]
            name = names[0].lstrip('~')
            skill = add_skill(db, name, kind, names, origin='seed')
            if skill.origin == 'seed':
                skill.kind, skill.category = kind, None if kind == 'soft' else category_of.get(name, 'other')
    _load_learned(db)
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


def add_skill(db, name: str, kind: str, aliases=(), *, origin: str, category: str | None = None) -> Skill:
    """Creates the skill or adds aliases to the existing one. An alias already in use keeps its owner.
    A leading ~ marks an ambiguous alias."""
    skill = find_skill(db, name)
    if skill is None:
        skill = Skill(name=name, kind=kind, origin=origin,
                      category=None if kind == 'soft' else category or 'other')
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


def place_key(name: str) -> str:
    """Accents, case and punctuation do not matter, and "St." is "Sankt"."""
    plain = unicodedata.normalize('NFKD', re.sub(r'\bst\.\s*', 'sankt ', name.casefold()))
    return ''.join(c for c in plain if c.isalnum())


@lru_cache
def places() -> dict[tuple[str, str], tuple[float, float]]:
    with (get_settings().taxonomy_dir / 'places.csv').open(encoding='utf-8') as f:
        return {(row['key'], row['country']): (float(row['lat']), float(row['lon'])) for row in csv.DictReader(f)}


def find_place(name: str, country: str) -> tuple[float | None, float | None]:
    return places().get((place_key(name), country), (None, None))


def locate_cities(db) -> None:
    for city in db.scalars(select(City).where(City.lat.is_(None), City.name != 'Unspecified')):
        city.lat, city.lon = find_place(city.name, city.country)
    db.flush()
