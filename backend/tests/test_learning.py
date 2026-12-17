from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text

from app import foundry
from app.config import get_settings
from app.dictionary import reject_decision
from app.models import (BronzePosting, Company, CompanyOverride, Posting, PostingSkill, Profile, ProfileSkill, Run, Skill,
                        SkillDecision)
from app.pipeline import run as daily
from app.pipeline import scrape
from app.pipeline.purge import purge
from app.taxonomy import find_skill
from tests.fixtures.postings import GERMAN, payload

NEW_SKILL = GERMAN.replace('Python und SQL', 'Python und Zorblax')


@pytest.fixture
def fake(monkeypatch):
    """Foundry answers: every term is a tool except "Noise", every company is in Insurance, only a secretary is outside IT,
    every job without a level is a lead."""
    state = SimpleNamespace(llm_calls=[], rows=[
        payload(n, company=f'Firma {n}', title=title, description=NEW_SKILL)
        for n, title in enumerate(('Data Engineer', 'Data Analyst', 'DevOps Engineer'))],
                            confidence=0.95)

    def structured(settings, *, instructions, content, schema):
        import json
        data = json.loads(content)
        state.llm_calls.append(data)
        return {'terms': [{'id': t['id'], 'verdict': 'skill' if t['term'] == 'Zorblax' else 'noise', 'canonical': t['term'],
                           'kind': 'tool', 'category': 'bi', 'confidence': state.confidence} for t in data['terms']],
                'companies': [{'id': c['id'], 'industry': 'Insurance', 'confidence': 0.9} for c in data['companies']],
                'titles': [{'id': j['id'], 'on_topic': 'Sekretär' not in j['title'], 'confidence': 0.9} for j in data['titles']],
                'levels': [{'id': j['id'], 'level': 'lead', 'confidence': 0.9} for j in data['levels']]}, 500
    monkeypatch.setattr(foundry, 'structured', structured)
    monkeypatch.setattr('app.pipeline.embed.embed', lambda settings, texts: ([[1.0] + [0.0] * 511 for _ in texts], len(texts)))
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: (state.rows if site == 'indeed' else [], None))
    return state


def skills_of(db, name):
    return db.scalar(select(func.count()).select_from(PostingSkill).join(Skill).where(Skill.name == name))


def test_new_skill_is_learned_and_applied_to_stored_jobs(db, fake):
    assert daily.run_daily(get_settings()) == 'ok'
    db.expire_all()
    assert find_skill(db, 'zorblax').category == 'bi' and skills_of(db, 'Zorblax') == 3
    assert {c.industry for c in db.scalars(select(Company))} == {'Insurance'}
    run = db.scalar(select(Run))
    assert run.llm_tokens == 500 and run.counts['new_skills'] == 1


def test_second_run_adds_no_jobs_and_asks_nothing_again(db, fake):
    daily.run_daily(get_settings())
    jobs = db.scalar(select(func.count()).select_from(Posting))
    daily.run_daily(get_settings())
    assert len(fake.llm_calls) == 1
    assert db.scalar(select(func.count()).select_from(Posting)) == jobs == 3


def test_unsure_verdict_waits_for_review(db, fake):
    fake.confidence = 0.5
    daily.run_daily(get_settings())
    assert db.get(SkillDecision, 'zorblax').status == 'pending' and find_skill(db, 'zorblax') is None


def test_learned_skill_can_be_undone(db, fake):
    daily.run_daily(get_settings())
    db.expire_all()
    reject_decision(db, db.get(SkillDecision, 'zorblax'))
    db.commit()
    daily.run_daily(get_settings())
    assert find_skill(db, 'zorblax') is None and len(fake.llm_calls) == 1


def test_manual_industry_survives_the_next_scrape(db, fake):
    daily.run_daily(get_settings())
    company = db.scalar(select(Company))
    db.add(CompanyOverride(company_id=company.id, industry='Automotive'))
    db.commit()
    fake.rows = [payload(50, company=company.name, title='Data Analyst', company_industry='Banks')]
    daily.run_daily(get_settings())
    assert db.scalar(text('SELECT industry FROM dim_company WHERE id = :id'), {'id': company.id}) == 'Automotive'


def test_token_cap_skips_the_llm_but_not_the_run(db, fake, monkeypatch):
    monkeypatch.setattr(get_settings(), 'llm_daily_token_cap', 10)
    assert daily.run_daily(get_settings()) == 'ok' and fake.llm_calls == []


def test_failing_foundry_does_not_block_the_purge(db, fake, monkeypatch):
    def broken(*a, **kw):
        raise RuntimeError('down')
    monkeypatch.setattr('app.pipeline.embed.embed', broken)
    assert daily.run_daily(get_settings()) == 'failed'
    run = db.scalar(select(Run))
    assert 'embed' in run.error and 'raw_deleted' in run.counts


def test_all_searches_failing_fails_the_run(db, fake, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], 'blocked'))
    assert daily.run_daily(get_settings()) == 'failed'


@pytest.mark.parametrize(('days', 'kept'), [(30, 0), (0, 1)])
def test_purge(db, fake, monkeypatch, days, kept):
    fake.rows = fake.rows[:1]
    daily.run_daily(get_settings())
    old = datetime.now(timezone.utc) - timedelta(days=31)
    db.scalar(select(BronzePosting)).last_seen = db.scalar(select(Posting)).last_seen = old
    db.commit()
    monkeypatch.setattr(get_settings(), 'text_retention_days', days)
    before = db.scalar(select(func.count()).select_from(PostingSkill))
    purge(db, get_settings())
    db.commit()
    db.expire_all()
    assert db.scalar(select(func.count(BronzePosting.payload))) == 0
    assert db.scalar(select(func.count(Posting.text))) == kept
    assert db.scalar(select(func.count()).select_from(PostingSkill)) == before > 0


def test_fit_compares_skills_languages_and_experience(db, fake):
    fake.rows = [payload()]
    daily.run_daily(get_settings())
    profile = db.get(Profile, 1)
    profile.years_experience, profile.education, profile.languages = 1, 'master', {'de': 'C2', 'en': 'B1'}
    db.add_all(ProfileSkill(skill_id=find_skill(db, n).id) for n in ('Python', 'SQL'))
    db.commit()
    fit = db.execute(text('SELECT * FROM fact_fit')).mappings().one()
    assert set(fit['matched']) == {'Python', 'SQL'} and 'Databricks' in fit['missing']
    assert fit['gaps'] == ['language:en B2', 'experience:3'] and fit['required_coverage'] == 1
    assert fit['qualification'] == 'not_yet'
    profile.years_experience, profile.languages = 4, {'de': 'C2', 'en': 'C1'}
    db.commit()
    assert db.scalar(text('SELECT qualification FROM fact_fit')) == 'qualified'


def test_profile_import_reads_no_personal_details(db, tmp_path):
    from app.profile_import import import_profile
    f = tmp_path / 'resume.yaml'
    f.write_text("""
person: {full_name: Erika Muster, email: erika@example.org}
experience: [{role: Data Engineer, company: Geheim AG, start: '2020-01', end: '2022-12', bullets: [Built dbt models]}]
education: [{degree: Master of Science}]
skills: [{category: x, items: [Python, 'Docker, Kubernetes', Frobnicate]}]
languages: [{language: German, proficiency: Native}, {language: English, proficiency: C1}]
""")
    result = import_profile(db, f)
    db.commit()
    profile = db.get(Profile, 1)
    assert result['skills'] == 4 and result['unknown'] == ['Frobnicate']
    assert (profile.years_experience, profile.education, profile.languages) == (3.0, 'master', {'de': 'C2', 'en': 'C1'})
    assert not any(secret in profile.summary for secret in ('Erika', 'Geheim'))


def test_jobs_outside_the_field_are_hidden_until_shown_again(db, fake):
    from fastapi.testclient import TestClient

    from app.main import app
    client = TestClient(app, headers={'X-Requested-With': 'SkillAtlas'})
    fake.rows.append(payload(9, company='Kanzlei', title='Sekretär (m/w/d)', description=NEW_SKILL))
    daily.run_daily(get_settings())
    daily.run_daily(get_settings())
    titles = [j['title'] for j in client.get('/api/jobs').json()['jobs']]
    assert 'Sekretär (m/w/d)' not in titles and len(titles) == 3
    assert [d['title'] for d in fake.llm_calls[0]['titles']] == ['Sekretär (m/w/d)'] and len(fake.llm_calls) == 1, 'IT titles and known titles are not asked'
    [hidden] = client.get('/api/review').json()['off_topic']
    client.post(f"/api/titles/{hidden['title_key']}/on-topic")
    assert len(client.get('/api/jobs').json()['jobs']) == 4


def test_level_comes_from_the_title_then_the_years_then_the_llm(db, fake):
    no_years = NEW_SKILL.replace('Mindestens 3 Jahre Erfahrung', 'Erfahrung')
    fake.rows += [payload(7, company='Firma 7', title='Cloud Engineer', description=no_years),
                  payload(8, company='Firma 8', title='Senior Cloud Engineer', description=NEW_SKILL)]
    daily.run_daily(get_settings())
    daily.run_daily(get_settings())
    db.expire_all()
    level = {p.title: (p.seniority, p.seniority_source) for p in db.scalars(select(Posting))}
    assert level['Data Engineer'] == ('mid', 'years') and level['Senior Cloud Engineer'] == ('senior', 'title')
    assert level['Cloud Engineer'] == ('lead', 'llm')
    assert [j['title'] for j in fake.llm_calls[0]['levels']] == ['Cloud Engineer'] and len(fake.llm_calls) == 1
