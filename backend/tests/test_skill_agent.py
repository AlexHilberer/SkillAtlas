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
