from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import get_settings
from app.models import Certification, Company, CompanyOverride, Posting, PostingCertification, PostingSkill, Skill
from app.regrade import regrade
from tests.test_learning import fake  # noqa: F401

WITH_MODEL = get_settings().model_copy(update={'model_endpoint': 'https://model.test', 'model_api_key': 'key'})
WITHOUT_MODEL = get_settings().model_copy(update={'model_endpoint': '', 'model_api_key': ''})


def _job(db, text, title='Data Engineer', **values):
    now = datetime.now(timezone.utc)
    posting = Posting(title=title, title_key=title.lower(), text=text, first_seen=now, last_seen=now, extracted_version=1, **values)
    db.add(posting)
    db.commit()
    return posting


def _skills(db, posting):
    return sorted(db.scalars(select(Skill.name).join(PostingSkill).where(PostingSkill.posting_id == posting.id)))


def test_regrade_reads_one_job_again_with_the_model(db, fake):  # noqa: F811
    job = _job(db, '**Your profile**\n* Python\n* PRINCE2 certification is a plus', seniority='senior', seniority_source='llm')
    other = _job(db, '**Your profile**\n* SQL', title='Data Analyst', years_min=8)
    assert regrade(db, WITH_MODEL, job.id)['model'] is True
    db.commit()
    job, other = db.get(Posting, job.id), db.get(Posting, other.id)
    assert _skills(db, job) == ['PRINCE2', 'Python'] and job.embedding is not None
    assert (job.seniority, job.seniority_source) == ('lead', 'llm'), 'the model was asked for the level again'
    assert db.scalars(select(Certification.name).join(PostingCertification).where(PostingCertification.posting_id == job.id)).all() == ['PRINCE2']
    assert [i['title'] for t, items in fake.llm_calls if t == 'levels' for i in items] == ['Data Engineer']
    assert (other.extracted_version, other.embedding, other.seniority) == (1, None, None), 'other jobs stay untouched'


def test_regrade_keeps_what_was_set_by_hand(db, fake):  # noqa: F811
    company = Company(name='Acme', industry='Retail')
    job = _job(db, '**Your profile**\n* Python\n* 2 years of experience', seniority='senior', seniority_source='manual', company=company)
    db.add(CompanyOverride(company_id=company.id, industry='Finance & Banking'))
    db.commit()
    regrade(db, WITH_MODEL, job.id)
    db.commit()
    job = db.get(Posting, job.id)
    assert (job.seniority, job.seniority_source) == ('senior', 'manual')
    assert db.get(CompanyOverride, company.id).industry == 'Finance & Banking'


def test_without_a_model_only_the_rules_run_and_model_results_stay(db, fake):  # noqa: F811
    job = _job(db, '**Your profile**\n* SQL', seniority='lead', seniority_source='llm')
    assert regrade(db, WITHOUT_MODEL, job.id) == {'model': False, 'tokens': 0}
    db.commit()
    job = db.get(Posting, job.id)
    assert _skills(db, job) == ['SQL'] and job.seniority == 'lead' and not fake.llm_calls


def test_the_endpoint_regrades_and_needs_the_header(db, fake, monkeypatch):  # noqa: F811
    from app.api import jobs
    from app.main import app
    monkeypatch.setattr(jobs, 'get_settings', lambda: WITHOUT_MODEL)
    job = _job(db, '**Your profile**\n* Python')
    assert TestClient(app).post(f'/api/jobs/{job.id}/regrade').status_code == 403
    answer = TestClient(app, headers={'X-Requested-With': 'SkillAtlas'}).post(f'/api/jobs/{job.id}/regrade')
    assert answer.status_code == 200 and answer.json()['regraded'] == {'model': False, 'tokens': 0}
    assert [s['name'] for s in answer.json()['skills']] == ['Python']
