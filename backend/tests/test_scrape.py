import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import BronzePosting, PostingSearch, Run, RunSearch, SearchLocation, SearchRole
from app.pipeline import scrape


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
    assert totals['new_sources'] == 5, 'one each on Indeed, Glassdoor, jobs.lu, StepStone and Moovijob'


@pytest.fixture
def clock(monkeypatch):
    """Time only moves when the scraper waits, and the random spread of the waits is off."""
    now = [0.0]
    monkeypatch.setattr(scrape, 'time', SimpleNamespace(monotonic=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s)))
    monkeypatch.setattr(scrape.random, 'uniform', lambda a, b: 1.0)
    return now


def fast_boards_done(db, monkeypatch, linkedin):
    """A fetch in which the fast boards count their searches and LinkedIn is given `linkedin(everything_done)`."""
    total = len(db.scalars(select(SearchRole)).all()) * len(db.scalars(select(SearchLocation)).all())
    counts, lock, everything_done = {'indeed': 0, 'glassdoor': 0}, threading.Lock(), threading.Event()

    def fetch(site, *a):
        if site == 'linkedin':
            return linkedin(everything_done)
        with lock:
            counts[site] += 1
            if min(counts.values()) == total:
                everything_done.set()
        return [], None
    monkeypatch.setattr(scrape, 'fetch', fetch)
    return total


def test_the_fast_boards_do_not_wait_for_linkedin(db, run, monkeypatch):
    seen = []

    def linkedin(everything_done):
        seen.append(everything_done.wait(10))  # LinkedIn is held up until Indeed and Glassdoor are through
        return [], None
    fast_boards_done(db, monkeypatch, linkedin)
    scrape.scrape(db, get_settings(), run.id)
    assert seen[0] is True and {s.status for s in searches(db, 'linkedin')} == {'ok'}


def test_a_failing_lane_stops_the_others_and_the_error_surfaces(db, run, monkeypatch):
    total = fast_boards_done(db, monkeypatch, lambda _: (time.sleep(0.05), ([], None))[1])
    monkeypatch.setattr(scrape, '_window_hours', lambda *a: (_ for _ in ()).throw(RuntimeError('database gone')) if a[-1] == 'glassdoor' else 48)
    with pytest.raises(RuntimeError, match='database gone'):
        scrape.scrape(db, get_settings(), run.id)
    assert len(searches(db, 'linkedin')) < total


def test_a_term_is_searched_only_by_the_job_boards_it_chose(db, run, monkeypatch):
    first = db.scalars(select(SearchRole).order_by(SearchRole.id)).first()
    first.sites = ['indeed']
    db.commit()
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id)
    used = {site: {s.search_role_id for s in searches(db, site)} for site in ('linkedin', 'indeed', 'glassdoor')}
    assert first.id in used['indeed'] and first.id not in used['linkedin'] | used['glassdoor']


def test_a_place_is_searched_only_by_the_job_boards_it_chose(db, run, monkeypatch):
    places = db.scalars(select(SearchLocation).order_by(SearchLocation.id)).all()
    for place in places[1:]:
        place.sites = ['indeed', 'glassdoor']
    db.commit()
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id)
    assert {s.search_location_id for s in searches(db, 'linkedin')} == {places[0].id}
    assert {s.search_location_id for s in searches(db, 'indeed')} == {p.id for p in places}


def test_a_partial_search_is_tried_again_from_the_page_that_failed(db, run, monkeypatch):
    calls = []

    def fetch(site, term, location, hours_old, limit, offset=0):
        if site != 'linkedin':
            return [], None
        calls.append((limit, offset))
        if len(calls) == 1:
            return [row('linkedin', n) for n in range(25)], 'status code 429'
        return [row('linkedin', 100 + n) for n in range(5)], None

    monkeypatch.setattr(scrape, 'fetch', fetch)
    scrape.scrape(db, get_settings(), run.id)
    first = searches(db, 'linkedin')[0]
    assert calls[:2] == [(get_settings().results_per_search, 0), (get_settings().results_per_search - 20, 20)]
    assert (first.status, first.rows, first.new_rows) == ('ok', 25, 30)


def test_a_backfill_can_be_limited_to_some_boards(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id, backfill_days=90, sites=('indeed', 'glassdoor'))
    assert not searches(db, 'linkedin') and {s.hours_old for s in searches(db, 'indeed') + searches(db, 'glassdoor')} == {90 * 24}


def test_a_search_is_tried_five_times_at_most(db, run, monkeypatch):
    calls = []

    def fetch(site, *a):
        calls.append(site)
        return [], ('status code 429' if site == 'linkedin' else None)

    monkeypatch.setattr(scrape, 'fetch', fetch)
    scrape.scrape(db, get_settings(), run.id)
    assert calls.count('linkedin') == 2 * scrape.MAX_TRIES, 'two failed searches, then the rest is skipped'


def test_a_search_that_gets_further_counts_its_tries_again(db, run, monkeypatch):
    calls = []

    def fetch(site, term, location, hours_old, limit, offset=0):
        if site != 'linkedin':
            return [], None
        calls.append(offset)
        if len(calls) <= 8:
            return [row('linkedin', len(calls) * 10 + n) for n in range(10)], 'status code 429'
        return [], None

    monkeypatch.setattr(scrape, 'fetch', fetch)
    scrape.scrape(db, get_settings(), run.id)
    assert calls[:9] == [0, 10, 20, 30, 40, 50, 60, 70, 80]
    assert searches(db, 'linkedin')[0].status == 'ok'


def test_a_failed_search_is_tried_again_after_longer_and_longer_waits(db, run, clock, monkeypatch):
    monkeypatch.setattr(get_settings(), 'linkedin_block_wait_seconds', 60)
    linkedin_calls = []

    def fetch(site, *a):
        if site != 'linkedin':
            return [], None
        linkedin_calls.append(clock[0])
        return ([row('linkedin')], None) if len(linkedin_calls) >= 3 else ([], 'status code 429')

    monkeypatch.setattr(scrape, 'fetch', fetch)
    scrape.scrape(db, get_settings(), run.id)
    assert {s.status for s in searches(db, 'linkedin')} == {'ok'}
    assert linkedin_calls[1] - linkedin_calls[0] == 60 and linkedin_calls[2] - linkedin_calls[1] == 120


def test_window_reaches_back_to_the_last_successful_search_but_not_past_48_hours(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id)
    first = searches(db, 'indeed')[0]
    assert first.hours_old == scrape.MAX_WINDOW_HOURS == 48
    first.started_at = datetime.now(timezone.utc) - timedelta(hours=49.5)
    db.add(RunSearch(run_id=run.id, search_role_id=first.search_role_id, search_location_id=first.search_location_id,
                     site='indeed', status='failed', hours_old=1, started_at=datetime.now(timezone.utc)))
    db.commit()
    assert scrape._window_hours(db, first.search_role_id, first.search_location_id, 'indeed') == 48
    first.started_at = datetime.now(timezone.utc) - timedelta(hours=9.5)
    db.commit()
    assert scrape._window_hours(db, first.search_role_id, first.search_location_id, 'indeed') == 16


def test_sighting_without_description_keeps_the_stored_text(db):
    assert scrape.store(db, 'linkedin', row('linkedin')) is True
    db.commit()
    assert scrape.store(db, 'linkedin', row('linkedin', description=None)) is False
    assert db.scalar(select(BronzePosting)).payload['description'] == 'Python'


def test_fetch_reads_errors_from_jobspy_attributes(monkeypatch):
    import jobspy
    import pandas as pd
    df = pd.DataFrame([row(min_amount=float('nan'), emails=['a@example.org'])])
    df.attrs['errors'] = {'indeed': 'blocked'}
    monkeypatch.setattr(jobspy, 'scrape_jobs', lambda **kw: df)
    location = SimpleNamespace(name='', linkedin_location='', indeed_location='', indeed_country='germany', radius_km=40)
    rows, error = scrape.fetch('indeed', 'x', location, 24, 5)
    assert error == 'blocked' and 'min_amount' not in rows[0] and 'emails' not in rows[0]


def test_every_search_that_finds_an_ad_is_kept_with_its_place(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda site, term, *a: ([row()] if term in ('Data Engineer', 'AI Engineer') else [], None))
    scrape.scrape(db, get_settings(), run.id)
    found = db.execute(select(SearchRole.term, SearchLocation.name).select_from(PostingSearch).join(SearchRole).join(SearchLocation)
                       .join(BronzePosting).where(BronzePosting.site == 'indeed')).all()
    places = db.scalars(select(SearchLocation.name).where(SearchLocation.sites.any('indeed'))).all()
    assert sorted(found) == sorted((term, place) for term in ('AI Engineer', 'Data Engineer') for place in places), 'every term at every place'


def test_backfill_runs_every_linkedin_search(db, run, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    scrape.scrape(db, get_settings(), run.id, backfill_days=90)
    assert {s.hours_old for s in searches(db, 'linkedin')} == {90 * 24} and len(searches(db, 'linkedin')) == len(db.scalars(select(SearchRole)).all()) * len(db.scalars(select(SearchLocation)).all())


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


def test_jobs_lu_searches_its_region_and_returns_rows_like_jobspy(monkeypatch):
    from datetime import date

    from jobslu import Job

    from app.pipeline import jobs_lu
    calls = []
    found = [Job(id='7', url='https://en.jobs.lu/ApplyForJob.aspx?Id=7', title='Data Engineer', company='Muster S.A.',
                 location='Mamer (LU)', date_posted=date(2026, 12, 16))]
    monkeypatch.setattr(jobs_lu, 'client', lambda: SimpleNamespace(search=lambda term, **kw: calls.append((term, kw)) or found))
    luxembourg = SimpleNamespace(name='Luxembourg', indeed_country='luxembourg')
    rows, error = scrape.fetch('jobslu', 'Data Engineer', luxembourg, 30, 50)
    assert error is None and calls == [('Data Engineer', {'region': 'luxembourg', 'max_results': 50, 'max_age_days': 2})]
    assert rows == [{'id': 'jl-7', 'job_url': 'https://en.jobs.lu/ApplyForJob.aspx?Id=7', 'title': 'Data Engineer',
                     'company': 'Muster S.A.', 'location': 'Mamer, Luxembourg', 'date_posted': '2026-12-16'}]
    with pytest.raises(ValueError, match='no region for Trier'):
        scrape.fetch('jobslu', 'x', SimpleNamespace(name='Trier', indeed_country='germany'), 24, 5)


def test_stepstone_searches_the_town_of_a_german_place_and_returns_rows_like_jobspy(monkeypatch):
    from datetime import date

    from stepstone import Job

    from app.pipeline import stepstone_de
    calls = []
    found = [Job(id='7', url='https://www.stepstone.de/stellenangebote--Data-Engineer--7-inline.html', title='Data Engineer',
                 company='Muster GmbH', location='Köln, 66113 Saarbrücken', date_posted=date(2026, 12, 16)),
             Job(id='8', url='https://www.stepstone.de/stellenangebote--x--8-inline.html', title='Data Analyst', location='bundesweit')]
    monkeypatch.setattr(stepstone_de, 'client', lambda: SimpleNamespace(search=lambda term, place, **kw: calls.append((term, place, kw)) or found))
    saarland = SimpleNamespace(name='Saarland', indeed_country='germany', indeed_location='Saarbrücken', radius_km=40)
    rows, error = scrape.fetch('stepstone', 'Data Engineer', saarland, 30, 50)
    assert error is None and calls == [('Data Engineer', 'Saarbrücken', {'radius_km': 40, 'max_results': 50, 'max_age_days': 2})]
    assert rows[0] == {'id': 'ss-7', 'job_url': 'https://www.stepstone.de/stellenangebote--Data-Engineer--7-inline.html',
                       'title': 'Data Engineer', 'company': 'Muster GmbH', 'location': 'Saarbrücken, Germany', 'date_posted': '2026-12-16'}
    assert rows[1]['location'] == 'Germany', 'a nationwide job has no town'
    with pytest.raises(ValueError, match='Germany only, not Luxembourg'):
        scrape.fetch('stepstone', 'x', SimpleNamespace(name='Luxembourg', indeed_country='luxembourg'), 24, 5)


def test_moovijob_searches_luxembourg_and_puts_the_town_first(monkeypatch):
    from moovijob import Job

    from app.pipeline import moovijob_lu
    found = [Job(id='muster/data-engineer-a1', url='https://en.moovijob.com/job-offers/muster/data-engineer-a1', title='Data Engineer',
                 location='Luxembourg, Esch-sur-Alzette', contract_type='Permanent contract'),
             Job(id='muster/analyst-b2', url='https://en.moovijob.com/job-offers/muster/analyst-b2', title='Analyst', location='LUXEMBOURG')]
    monkeypatch.setattr(moovijob_lu, 'client', lambda: SimpleNamespace(search=lambda term, **kw: found))
    rows, error = scrape.fetch('moovijob', 'Data Engineer', SimpleNamespace(name='Luxembourg', indeed_country='luxembourg'), 24, 5)
    assert [(r['id'], r['location'], r.get('contract_type')) for r in rows] == [
        ('mj-muster/data-engineer-a1', 'Esch-sur-Alzette, Luxembourg', 'Permanent contract'), ('mj-muster/analyst-b2', 'Luxembourg', None)]
    with pytest.raises(ValueError, match='Luxembourg only, not Trier'):
        scrape.fetch('moovijob', 'x', SimpleNamespace(name='Trier', indeed_country='germany'), 24, 5)


def test_an_unreadable_page_counts_as_a_page_without_text(monkeypatch):
    from app.pipeline import moovijob_lu, stepstone_de

    def broken(job_id):
        raise ValueError('odd page')
    monkeypatch.setattr(stepstone_de, 'client', lambda: SimpleNamespace(details=broken))
    assert stepstone_de.fetch_one('ss-7') == ({}, False)
    from moovijob import Job
    page = Job(id='a/one', url='u', title='A', location='Metz', country='FR', description='Text')
    monkeypatch.setattr(moovijob_lu, 'client', lambda: SimpleNamespace(details=lambda job_id: page))
    assert moovijob_lu.fetch_one('mj-a/one') == ({'description': 'Text', 'location': 'Metz, France'}, False)


def test_log_lines_name_the_board_search_and_try(db, run, monkeypatch, caplog):
    import logging

    from app.pipeline import lane_log

    def fetch(site, *a):
        logging.getLogger('jobspy.linkedin').error('response status code 429')
        return [], 'status code 429'
    monkeypatch.setattr(scrape, 'fetch', fetch)
    monkeypatch.setattr(scrape, '_sleep_until', lambda *a: None)
    caplog.handler.addFilter(lane_log.LaneFilter())
    with caplog.at_level(logging.INFO):
        scrape.scrape(db, get_settings(), run.id, sites=('linkedin',))
    lines = [f'{r.lane}{r.getMessage()}' for r in caplog.records]
    term, place = db.scalars(select(SearchRole.term).order_by(SearchRole.id)).first(), db.scalars(select(SearchLocation.name).order_by(SearchLocation.id)).first()
    assert f'[linkedin | {term} | {place} | try 1/5 | 48 h back] response status code 429' in lines, 'JobSpy\'s own line too'
    assert any(line.startswith(f'[linkedin | {term} | {place} | try 2/5') and 'next try in' in line for line in lines)
    assert any(line.startswith(f'[linkedin | {term} | {place} | try 5/5') and line.endswith('failed, 0 rows, 0 new: status code 429') for line in lines)


def test_the_log_starts_with_what_each_board_will_search(db, run, monkeypatch, caplog):
    import logging
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))
    term = db.scalars(select(SearchRole).order_by(SearchRole.id)).first()
    term.sites = ['indeed']
    db.commit()
    with caplog.at_level(logging.INFO):
        scrape.scrape(db, get_settings(), run.id, sites=('linkedin', 'indeed'))
    plans = {r.getMessage().split()[1]: r.getMessage() for r in caplog.records if r.getMessage().startswith('plan:')}
    places = db.scalars(select(SearchLocation.name).where(SearchLocation.sites.any('linkedin')).order_by(SearchLocation.id)).all()
    roles = db.scalar(select(func.count()).select_from(SearchRole))
    assert plans['linkedin'].endswith(f'{(roles - 1) * len(places)} searches | places: {", ".join(places)} | terms: {roles - 1} of {roles} (without {term.term})')
    assert plans['indeed'].endswith(f'terms: all {roles}')


def test_a_timeout_on_a_page_is_blocked_so_that_the_lane_pauses_and_tries_again(monkeypatch):
    from curl_cffi.requests.exceptions import HTTPError, Timeout
    from app.pipeline import jobs_lu, moovijob_lu, stepstone_de

    def fails(error):
        def details(job_id):
            raise error
        return lambda: SimpleNamespace(details=details)
    for board, prefix in ((moovijob_lu, 'mj-'), (jobs_lu, 'jl-'), (stepstone_de, 'ss-')):
        monkeypatch.setattr(board, 'client', fails(Timeout('curl: (28) Operation timed out')))
        assert board.fetch_one(f'{prefix}1') == ({}, True)
        monkeypatch.setattr(board, 'client', fails(HTTPError('gone', response=SimpleNamespace(status_code=404))))
        assert board.fetch_one(f'{prefix}1') == ({}, False)
        monkeypatch.setattr(board, 'client', fails(HTTPError('down', response=SimpleNamespace(status_code=503))))
        assert board.fetch_one(f'{prefix}1') == ({}, True)
