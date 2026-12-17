from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models import BronzePosting, PostingSearch, Run, RunSearch, SearchRole
from app.pipeline import scrape
from app.pipeline.linkedin_details import fetch_details


def row(site='indeed', n=1, **kw):
    return {'id': f'{site}-{n}', 'job_url': f'https://example.org/{site}/{n}', 'title': 'Data Engineer',
            'company': 'Muster GmbH', 'location': 'Saarbrücken, SL, Germany', 'description': 'Python', **kw}


@pytest.fixture
def run(db):
    r = Run()
    db.add(r)
    db.commit()
    return r


def searches(db, site):
    return db.scalars(select(RunSearch).where(RunSearch.site == site).order_by(RunSearch.id)).all()


def test_blocked_site_is_recorded_as_failed_and_the_other_site_still_works(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([], 'status code 429') if site == 'linkedin' else ([row()], None))
    totals = scrape.scrape(db, get_settings(), run.id)
    assert {s.status for s in searches(db, 'indeed')} == {'ok'}
    assert [s.status for s in searches(db, 'linkedin')][:3] == ['failed', 'failed', 'skipped']
    assert totals['new_sources'] == 2, 'one on Indeed, one on Glassdoor'


@pytest.fixture
def clock(monkeypatch):
    """Time only moves when the scraper waits, and the random spread of the waits is off."""
    now = [0.0]
    monkeypatch.setattr(scrape, 'time', SimpleNamespace(monotonic=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)))
    monkeypatch.setattr(scrape.random, 'uniform', lambda a, b: 1.0)
    return now


def test_linkedin_and_the_others_strictly_alternate(db, run, monkeypatch):
    sites = []
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: sites.append(site) or ([], None))
    scrape.scrape(db, get_settings(), run.id)
    pairs = 2 * get_settings().linkedin_searches_per_run
    assert sites[:pairs:2] == ['linkedin'] * (pairs // 2) and 'linkedin' not in sites[1:pairs:2]
    assert sites[1:6:2] == ['indeed', 'glassdoor', 'indeed']


def test_a_failed_search_is_tried_again_after_longer_and_longer_waits(db, run, clock, monkeypatch):
    monkeypatch.setattr(get_settings(), 'search_pause_seconds', 20)
    linkedin_calls = []

    def fetch(site, *a):
        if site != 'linkedin':
            return [], None
        linkedin_calls.append(clock[0])
        return ([row('linkedin')], None) if len(linkedin_calls) >= 3 else ([], 'status code 429')

    monkeypatch.setattr(scrape, 'fetch', fetch)
    scrape.scrape(db, get_settings(), run.id)
    assert {s.status for s in searches(db, 'linkedin')} == {'ok'}
    assert linkedin_calls[1] - linkedin_calls[0] >= 40 and linkedin_calls[2] - linkedin_calls[1] >= 80


def test_window_reaches_back_to_the_last_successful_search(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id)
    first = searches(db, 'indeed')[0]
    assert first.hours_old == scrape.MAX_WINDOW_HOURS
    first.started_at = datetime.now(timezone.utc) - timedelta(hours=49.5)
    db.add(RunSearch(run_id=run.id, search_role_id=first.search_role_id, search_location_id=first.search_location_id,
                     site='indeed', status='failed', hours_old=1, started_at=datetime.now(timezone.utc)))
    db.commit()
    assert scrape._window_hours(db, first.search_role_id, first.search_location_id, 'indeed') == 56


def test_sighting_without_description_keeps_the_stored_text(db):
    assert scrape.store(db, 'linkedin', row('linkedin')) is True
    db.commit()
    assert scrape.store(db, 'linkedin', row('linkedin', description=None)) is False
    assert db.scalar(select(BronzePosting)).payload['description'] == 'Python'


def test_details_are_retried_later_and_fetched_once(db):
    for n in (1, 2):
        scrape.store(db, 'linkedin', row('linkedin', n, description=None))
    db.commit()
    calls = []

    def fetch_one(source_id):
        calls.append(source_id)
        blocked = calls.count(source_id) == 1 and source_id == 'linkedin-1'
        return ({}, True) if blocked else ({'description': 'SQL', 'salary_source': None}, False)

    assert fetch_details(db, get_settings(), fetch_one) == {'details': 2, 'details_waiting': 0}
    assert calls.count('linkedin-2') == 1 and calls.count('linkedin-1') == 2
    assert fetch_details(db, get_settings(), fetch_one)['details'] == 0


def test_details_stop_when_blocked_for_good(db):
    for n in range(9):
        scrape.store(db, 'linkedin', row('linkedin', n, description=None))
    db.commit()
    calls = []
    result = fetch_details(db, get_settings(), lambda i: (calls.append(i) or {}, True))
    assert result == {'details': 0, 'details_waiting': 9} and len(calls) == 5


def test_details_log_their_progress(db, monkeypatch, caplog):
    monkeypatch.setattr('app.pipeline.linkedin_details.time.sleep', lambda s: None)
    for n in range(45):
        scrape.store(db, 'linkedin', row('linkedin', n, description=None))
    db.commit()
    with caplog.at_level('INFO', logger='app.linkedin'):
        fetch_details(db, get_settings(), lambda i: ({'description': 'SQL', 'salary_source': None}, False))
    lines = [r.getMessage() for r in caplog.records if 'linkedin details' in r.getMessage()]
    assert len(lines) == 2 and lines[0].startswith('linkedin details: 20 tried, 19 fetched')


def test_fetch_reads_errors_from_jobspy_attributes(monkeypatch):
    import jobspy
    import pandas as pd
    df = pd.DataFrame([row(min_amount=float('nan'), emails=['a@example.org'])])
    df.attrs['errors'] = {'indeed': 'blocked'}
    monkeypatch.setattr(jobspy, 'scrape_jobs', lambda **kw: df)
    location = SimpleNamespace(name='', linkedin_location='', indeed_location='', indeed_country='germany', radius_km=40)
    rows, error = scrape.fetch('indeed', 'x', location, 24, 5)
    assert error == 'blocked' and 'min_amount' not in rows[0] and 'emails' not in rows[0]


def test_every_term_that_finds_an_ad_is_kept(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda site, term, *a: ([row()] if term in ('Data Engineer', 'AI Engineer') else [], None))
    scrape.scrape(db, get_settings(), run.id)
    terms = db.scalars(select(SearchRole.term).join(PostingSearch).join(BronzePosting).where(BronzePosting.site == 'indeed'))
    assert sorted(terms) == ['AI Engineer', 'Data Engineer']


def test_linkedin_terms_take_turns(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    settings = get_settings()
    everything = len(db.scalars(select(SearchRole)).all()) * 4
    done = []
    for n in range(1, 7):
        scrape.scrape(db, settings, run.id)
        done = [(s.search_role_id, s.search_location_id) for s in searches(db, 'linkedin')]
        assert len(done) == n * settings.linkedin_searches_per_run
    assert len(set(done)) == everything == 76


def test_backfill_runs_every_linkedin_search(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id, backfill_days=90)
    assert {s.hours_old for s in searches(db, 'linkedin')} == {90 * 24} and len(searches(db, 'linkedin')) == 76


def test_glassdoor_searches_luxembourg_on_the_german_site(monkeypatch):
    import jobspy
    import pandas as pd
    calls = []
    monkeypatch.setattr(jobspy, 'scrape_jobs', lambda **kw: calls.append(kw) or pd.DataFrame())
    location = SimpleNamespace(name='Luxembourg', linkedin_location='Luxembourg', indeed_location=None, indeed_country='luxembourg', radius_km=40)
    for site in ('glassdoor', 'indeed'):
        scrape.fetch(site, 'x', location, 24, 5)
    assert [(c['country_indeed'], c['location'], c['fetch_description']) for c in calls] == [
        ('germany', 'Luxembourg', True), ('luxembourg', None, False)]
