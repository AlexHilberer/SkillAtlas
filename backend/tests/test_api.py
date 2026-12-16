import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.models import Company, DuplicateCandidate, Posting, SkillDecision
from app.pipeline import run as daily
from app.pipeline import scrape
from app.taxonomy import find_skill
from tests.fixtures.postings import ENGLISH, payload
from tests.test_learning import fake  # noqa: F401


@pytest.fixture
def client(db, fake):  # noqa: F811
    fake.rows = [payload(), payload(2, title='Senior DevOps Engineer', company='Beispiel AG', description=ENGLISH,
                                    location='Luxembourg, L0L, Luxembourg')]
    daily.run_daily(get_settings())
    db.expire_all()
    from app.main import app
    with TestClient(app, headers={'X-Requested-With': 'SkillAtlas'}) as c:
        yield c


def role(client, name):
    return next(r['id'] for r in client.get('/api/filters').json()['roles'] if r['name'] == name)


def test_writes_need_the_header(client):
    assert client.post('/api/profile/skills', json={'name': 'x'}, headers={'X-Requested-With': ''}).status_code == 403


def test_overview_shows_failed_sites(client, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([], 'blocked') if site == 'linkedin' else ([], None))
    daily.run_daily(get_settings())
    data = client.get('/api/overview').json()
    assert data['kpis']['jobs'] == 2 and data['runs'][0]['status'] == 'partial'
    assert data['runs'][0]['sites']['linkedin']['problem'] == 14 and data['storage']['bytes_per_text'] > 100


def test_demand_separates_technical_and_general_skills_per_role(client):
    data = client.get('/api/demand', params={'role_id': role(client, 'Data Engineer')}).json()
    names = {s['name']: s for s in data['skills']}
    assert data['total'] == 1 and names['Python']['required'] == 1 and 'Ansible' not in names
    assert {lang['language']: lang['required'] for lang in data['languages']}['de'] == 1
    assert client.get('/api/demand', params={'country': 'Luxembourg'}).json()['total'] == 1
    assert client.get('/api/demand', params={'language': 'fr'}).json()['total'] == 1


def test_adding_my_skills_changes_the_qualification(client):
    role_id = role(client, 'Data Engineer')
    before = client.get('/api/jobs', params={'role_id': role_id}).json()['jobs'][0]
    assert before['qualification'] == 'not_yet' and 'Python' in before['missing']
    for name in ('python', 'SQL'):
        client.post('/api/profile/skills', json={'name': name})
    client.put('/api/profile', json={'years_experience': 5, 'education': 'master', 'languages': {'de': 'C2', 'en': 'C1'}})
    after = client.get('/api/jobs', params={'role_id': role_id, 'qualification': 'qualified'}).json()
    assert after['total'] == 1 and set(after['jobs'][0]['matched']) == {'Python', 'SQL'}
    assert 'Python' not in [s['name'] for s in client.get('/api/learn-next').json()]


def test_unknown_skill_of_mine_is_found_in_stored_jobs_after_the_next_run(client, db):
    profile = client.post('/api/profile/skills', json={'name': 'Fachinformatiker', 'kind': 'soft'}).json()
    assert profile['skills'][0]['jobs'] == 0
    daily.run_daily(get_settings())
    assert client.get('/api/profile').json()['skills'][0]['jobs'] == 1


def test_profile_rejects_invalid_levels(client):
    assert client.put('/api/profile', json={'languages': {'de': 'fluent'}}).status_code == 422


def test_job_detail_and_company_override(client, db):
    job = client.get('/api/jobs', params={'q': 'muster'}).json()['jobs'][0]
    detail = client.get(f'/api/jobs/{job["id"]}').json()
    assert detail['text'] and detail['sources'][0]['url'].startswith('https://') and detail['cities'] == ['Saarbrücken']
    url = f'/api/companies/{job["company_id"]}'
    assert client.put(url, json={'industry': 'Nonsense'}).status_code == 422
    assert client.put(url, json={'website': 'javascript:alert(1)'}).status_code == 422
    saved = client.put(url, json={'industry': 'Automotive', 'address': 'Teststr. 1'}).json()
    assert (saved['industry'], saved['industry_source'], saved['address']) == ('Automotive', 'manual', 'Teststr. 1')
    assert client.put(url, json={'industry': ''}).json()['industry'] == 'Insurance'


def test_companies_and_jobs_can_be_merged(client, db):
    a, b = db.scalars(select(Company.id).order_by(Company.id)).all()
    assert client.post(f'/api/companies/{a}/merge/{a}').status_code == 422
    client.post(f'/api/companies/{a}/merge/{b}')
    assert [c['jobs'] for c in client.get('/api/companies').json()['companies']] == [2]
    x, y = db.scalars(select(Posting.id).order_by(Posting.id)).all()
    client.post(f'/api/jobs/{x}/merge/{y}')
    assert client.get('/api/jobs').json()['total'] == 1 and client.get(f'/api/jobs/{y}').status_code == 404


def test_review_accepts_and_rejects(client, db):
    db.add(SkillDecision(term='c/d', display='C/D', verdict='skill', target='C/D', kind='tool', confidence=.5, postings=3,
                         status='pending', decided_by='llm'))
    ids = db.scalars(select(Posting.id).order_by(Posting.id)).all()
    db.add(DuplicateCandidate(posting_a=ids[0], posting_b=ids[1], text_similarity=.6))
    db.commit()
    assert len(client.get('/api/review').json()['duplicates']) == 1
    client.post(f'/api/duplicates/{ids[0]}/{ids[1]}/different')
    result = client.post('/api/decisions/c/d/accept', json={'target': 'CeeDee', 'kind': 'tool'}).json()
    assert result['pending'] == result['duplicates'] == [] and find_skill(db, 'c/d').name == 'CeeDee'
    client.post('/api/decisions/c/d/reject')
    db.expire_all()
    assert find_skill(db, 'c/d') is None


def test_searches_are_editable(client):
    assert client.post('/api/searches/roles', json={'term': 'Data Engineer'}).status_code == 409
    roles = client.post('/api/searches/roles', json={'term': 'Cloud Architect'}).json()['roles']
    assert roles[-1]['term'] == 'Cloud Architect'
    assert len(client.delete(f'/api/searches/roles/{roles[-1]["id"]}').json()['roles']) == len(roles) - 1


def test_trend_uses_term_statistics_before_a_skill_was_learned(client, db):
    from datetime import datetime, timedelta, timezone

    from app.models import TermWeek
    from app.taxonomy import add_skill
    old = datetime.now(timezone.utc) - timedelta(weeks=10)
    monday = (old - timedelta(days=old.weekday())).date()
    posting = db.scalar(select(Posting).order_by(Posting.id))
    posting.first_seen = old
    skill = add_skill(db, 'Quuxer', 'tool', origin='llm')
    db.add(TermWeek(term='quuxer', role_id=posting.role_id, week=monday, postings=1))
    db.commit()
    week = client.get(f'/api/trend/{skill.id}').json()['weeks'][0]
    assert (week['jobs'], week['total'], week['approximate']) == (1, 1, True)
