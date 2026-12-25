import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import ProgrammingError

from app import taxonomy
from app.models import DictionaryState, SearchLocation, Skill, SkillAlias
from app.taxonomy import find_place


def test_role_is_restricted_like_production(db):
    with pytest.raises(ProgrammingError, match='permission denied'):
        db.execute(text('CREATE SCHEMA forbidden'))


def test_seed_is_loaded_once(db):
    count = db.scalar(select(func.count()).select_from(Skill))
    assert count > 280
    taxonomy.sync(db)
    assert db.scalar(select(func.count()).select_from(Skill)) == count
    assert db.get(DictionaryState, 1).version == 1
    assert {loc.name for loc in db.scalars(select(SearchLocation))} == {'Saarland', 'Luxembourg', 'Trier'}


def test_business_knowledge_is_a_general_skill_and_a_changed_kind_follows_the_seed(db):
    assert taxonomy.find_skill(db, 'Compliance').kind == 'soft'
    skill = taxonomy.find_skill(db, 'Compliance')
    skill.kind, skill.category = 'methodology', 'other'
    db.execute(text("update dictionary_state set seed_hash = 'old'"))
    taxonomy.sync(db)
    db.refresh(skill)
    assert (skill.kind, skill.category) == ('soft', None)


def test_every_seed_alias_belongs_to_the_skill_that_lists_it(db):
    """Two seed entries sharing an alias would silently lose one."""
    owner = {a.key: a.skill_id for a in db.scalars(select(SkillAlias))}
    ids = {s.name: s.id for s in db.scalars(select(Skill))}
    for entries in taxonomy.load('skills').values():
        for entry in entries:
            names = [n.strip() for n in entry.replace('~', '').split('|')]
            for n in names:
                assert owner[n.lower()] == ids[names[0]], f'{n} of {names[0]}'


def test_towns_are_found_in_every_spelling():
    assert find_place('St. Ingbert', 'Germany') == find_place('Sankt Ingbert', 'Germany') != (None, None)
    assert all(find_place(name, 'Germany')[0] for name in ('St. Wendel', 'Trier', 'Bitburg', 'Kaiserslautern', 'Pirmasens', 'Landau in der Pfalz'))
