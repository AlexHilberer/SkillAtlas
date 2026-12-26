import json

import pytest
from sqlalchemy import select

from app import foundry
from app.config import get_settings
from app.models import AgentLog, Skill, SkillDecision
from app.pipeline import skill_agent
from app.pipeline.skill_agent import ToolError, Turn, settle
from app.taxonomy import add_skill, find_skill

TEXT = 'Du kennst dich mit Zorblax Analyse und Quantenkochen aus.'


def test_search_finds_a_skill_by_its_name_and_by_a_translation(db):
    found = {r['skill'] for r in Turn(db).search_skills('Teamfähigkeit')}
    assert 'Teamwork' in found
    assert Turn(db).search_skills('kubernetes')[0]['skill'] == 'Kubernetes'


def test_alias_must_stand_in_the_posting_and_may_not_exist(db):
    turn = Turn(db, TEXT)
    with pytest.raises(ToolError, match='letter by letter'):
        turn.propose_alias('Quantenphysik', 'Python', 0.9)
    with pytest.raises(ToolError, match='already is a spelling'):
        Turn(db, 'Wir nutzen Postgres.').propose_alias('Postgres', 'MySQL', 0.9)
    with pytest.raises(ToolError, match='no skill'):
        turn.propose_alias('Zorblax Analyse', 'Gibtesnicht', 0.9)


def test_confident_proposals_apply_and_unsure_ones_wait_for_review(db):
    turn = Turn(db, TEXT)
    turn.propose_skill('Zorblax Analytics', 'tool', 'bi', ['Zorblax Analyse'], 0.9)
    turn.propose_skill('Quantum Cooking', 'technical', 'other', ['Quantenkochen'], 0.5)
    applied, waiting = settle(db, turn.proposals)
    assert [p['name'] for p in applied] == ['Zorblax Analytics'] and waiting == 1
    assert find_skill(db, 'Zorblax Analyse').name == 'Zorblax Analytics' and find_skill(db, 'Quantenkochen') is None
    pending = db.get(SkillDecision, 'quantenkochen')
    assert (pending.status, pending.target) == ('pending', 'Quantum Cooking')


def test_a_term_in_very_many_postings_is_too_generic(db, monkeypatch):
    from tests.test_extract import process
    from tests.fixtures.postings import GERMAN
    process(db, GERMAN)
    monkeypatch.setattr(skill_agent, 'MAX_JOBS', 0)
    with pytest.raises(ToolError, match='too generic'):
        Turn(db).propose_skill('Fachinformatiker', 'technical', 'other', [], 0.9)


def test_kind_of_a_seed_skill_is_not_changed_but_a_learned_one_is(db):
    with pytest.raises(ToolError, match='seed'):
        Turn(db).propose_kind('Python', 'methodology', 0.9)
    add_skill(db, 'Security Monitoring', 'technical', ['Security Monitoring'], origin='llm', category='devops')
    turn = Turn(db)
    turn.propose_kind('Security Monitoring', 'methodology', 0.95)
    settle(db, turn.proposals)
    assert find_skill(db, 'Security Monitoring').kind == 'methodology'


def test_category_of_a_learned_skill_can_leave_the_platform_list(db):
    add_skill(db, 'Operating Systems', 'technical', ['Operating Systems'], origin='llm', category='platform')
    with pytest.raises(ToolError, match='seed'):
        Turn(db).propose_category('Azure Data Factory', 'other', 0.9)
    turn = Turn(db)
    turn.propose_category('Operating Systems', 'other', 0.9)
    settle(db, turn.proposals)
    assert find_skill(db, 'Operating Systems').category == 'other'


def test_merge_moves_the_spellings_and_remove_forgets_the_term(db):
    from app.models import SkillAlias
    add_skill(db, 'Azure DevOps Server', 'tool', ['Azure DevOps Server', 'TFS'], origin='llm', category='devops')
    add_skill(db, 'Made Up Compound', 'technical', ['Made Up Compound'], origin='llm', category='other')
    with pytest.raises(ToolError, match='seed'):
        Turn(db).propose_remove('Python', 0.9)
    turn = Turn(db)
    turn.propose_merge('Azure DevOps Server', 'Jira', 0.9)
    turn.propose_remove('Made Up Compound', 0.95)
    applied, _ = settle(db, turn.proposals)
    assert len(applied) == 2
    jira = find_skill(db, 'Jira')
    assert find_skill(db, 'tfs').id == find_skill(db, 'Azure DevOps Server').id == jira.id and find_skill(db, 'Made Up Compound') is None
    assert db.get(SkillDecision, 'made up compound').verdict == 'noise'
    assert db.scalar(select(SkillAlias.skill_id).where(SkillAlias.key == 'tfs')) == jira.id


def test_the_agent_looks_things_up_before_it_proposes(db, monkeypatch):
    seen = []

    def respond(settings, *, instructions, input, tools):
        step = sum(o.get('type') == 'function_call_output' for o in input)
        seen.append(input[-1])
        if step == 0:
            return {'output': [{'type': 'function_call', 'call_id': 'a', 'name': 'search_skills', 'arguments': '{"query": "Python"}'}],
                    'usage': {'total_tokens': 10}}
        return {'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': 'nothing to add'}]}], 'usage': {'total_tokens': 10}}
    monkeypatch.setattr(foundry, 'respond', respond)
    result = skill_agent.chat(db, get_settings(), [{'role': 'user', 'content': 'is Python known?'}])
    assert result['reply'] == 'nothing to add' and result['steps'] == ['search_skills(Python)']
    assert json.loads(seen[1]['output'])[0]['skill'] == 'Python'
    assert db.scalar(select(AgentLog.tokens)) == 20


def test_kind_review_checks_each_skill_once(db, monkeypatch):
    add_skill(db, 'Software Testing', 'technical', ['Software Testing'], origin='llm', category='other')
    calls = []

    def respond(settings, *, instructions, input, tools):
        calls.append(1)
        step = sum(o.get('type') == 'function_call_output' for o in input)
        if step == 0:
            args = {'skill': 'Software Testing', 'kind': 'methodology', 'confidence': 0.9}
            return {'output': [{'type': 'function_call', 'call_id': 'a', 'name': 'propose_kind', 'arguments': json.dumps(args)}], 'usage': {}}
        return {'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': 'ok'}]}], 'usage': {}}
    monkeypatch.setattr(foundry, 'respond', respond)
    assert skill_agent.review_kinds(db, get_settings())['changed'] == 1
    assert find_skill(db, 'Software Testing').kind == 'methodology'
    assert skill_agent.review_kinds(db, get_settings()) == {} and len(calls) == 2


def test_chat_endpoints_propose_and_apply(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    client = TestClient(app, headers={'X-Requested-With': 'SkillAtlas'})
    proposal = {'type': 'skill', 'name': 'Zorblax', 'kind': 'tool', 'category': 'bi', 'aliases': ['Zorblax'], 'label': 'new tool'}
    assert client.post('/api/skill-agent/apply', json={'proposals': [{'type': 'dance'}]}).status_code == 400
    assert client.post('/api/skill-agent/apply', json={'proposals': [proposal]}).json() == {'applied': ['new tool']}
    assert db.scalar(select(Skill.kind).where(Skill.name == 'Zorblax')) == 'tool'


def test_learned_skills_are_exported_and_start_a_new_database(db, tmp_path, monkeypatch):
    import yaml

    from app import taxonomy
    add_skill(db, 'Zorblax', 'tool', ['Zorblax', '~Zorb'], origin='llm', category='bi')
    add_skill(db, 'Quantum Cooking', 'soft', ['Quantum Cooking'], origin='llm')
    text = taxonomy.export_skills(db)
    data = yaml.safe_load(text)
    assert data['tool'] == ['Zorblax | ~Zorb'] and data['soft'] == ['Quantum Cooking'] and data['categories'] == {'bi': ['Zorblax']}
    (tmp_path / 'skills_learned.yaml').write_text(text.replace('Zorblax', 'Florbax').replace('Zorb', 'Florb'), encoding='utf-8')
    monkeypatch.setattr(get_settings(), 'taxonomy_dir', tmp_path)
    taxonomy.load.cache_clear()
    try:
        taxonomy._load_learned(db)
        taxonomy._load_learned(db)
    finally:
        taxonomy.load.cache_clear()
    skill = find_skill(db, 'florb')
    assert (skill.name, skill.kind, skill.category, skill.origin) == ('Florbax', 'tool', 'bi', 'llm')
