import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models import BronzePosting, DetailQueue, Run
from app.pipeline import detail_queue, scrape
from tests.test_scrape import clock, row  # noqa: F401  (clock is a fixture)

PAGE = ({'description': 'SQL', 'salary_source': None}, False)
BLOCKED = ({}, True)


@pytest.fixture
def run(db):
    r = Run()
    db.add(r)
    db.commit()
    return r


@pytest.fixture(autouse=True)
def no_searches(monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], None))


def queued(db, status=None):
    query = select(DetailQueue.bronze_id).where(DetailQueue.status == status) if status else select(DetailQueue.bronze_id)
    return {db.get(BronzePosting, i).source_id for i in db.scalars(query)}


def add(db, site, n, **kw):
    scrape.store(db, site, row(site, n, **kw))
    db.commit()


def test_only_recent_linkedin_postings_without_text_are_queued_once(db):
    add(db, 'linkedin', 1, description=None)
    add(db, 'linkedin', 2)
    add(db, 'indeed', 3, description=None)
    add(db, 'linkedin', 4, description=None)
    db.get(BronzePosting, db.scalar(select(BronzePosting.id).where(BronzePosting.source_id == 'linkedin-4'))).first_seen = \
        datetime.now(timezone.utc) - timedelta(days=4)
    db.commit()
    detail_queue.enqueue_missing(db, 'linkedin')
    detail_queue.enqueue_missing(db, 'linkedin')
    assert queued(db) == {'linkedin-1'}


def test_a_posting_that_waited_too_long_is_given_up(db):
    add(db, 'linkedin', 1, description=None)
    detail_queue.enqueue_missing(db, 'linkedin')
    db.scalar(select(BronzePosting)).first_seen = datetime.now(timezone.utc) - timedelta(days=4)
    db.commit()
    detail_queue.enqueue_missing(db, 'linkedin')
    assert queued(db, 'gave_up') == {'linkedin-1'}


def test_a_page_is_read_once_and_its_text_is_kept(db, run):
    add(db, 'linkedin', 1, description=None)
    calls = []
    fetch_one = lambda source_id: calls.append(source_id) or PAGE  # noqa: E731
    totals = scrape.scrape(db, get_settings(), run.id, fetch_one=fetch_one)
    assert (totals['details'], totals['details_waiting'], calls) == (1, 0, ['linkedin-1'])
    posting = db.scalar(select(BronzePosting))
    assert posting.payload['description'] == 'SQL' and posting.processed is False
    assert queued(db, 'done') == {'linkedin-1'}
    scrape.scrape(db, get_settings(), run.id, fetch_one=fetch_one)
    assert calls == ['linkedin-1']


def test_a_blocked_page_is_tried_five_times_after_waits_from_one_to_five_minutes(db, run, clock, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), 'linkedin_block_wait_seconds', 60)
    add(db, 'linkedin', 1, description=None)
    times = []
    fetch_one = lambda source_id: times.append(clock[0]) or BLOCKED  # noqa: E731
    scrape.scrape(db, get_settings(), run.id, fetch_one=fetch_one)
    assert [b - a for a, b in zip(times, times[1:])] == [60, 120, 240, 300]
    entry = db.scalar(select(DetailQueue))
    assert (entry.status, entry.attempts, entry.last_error) == ('pending', 5, 'blocked')


def test_the_next_page_is_tried_when_one_stays_blocked(db, run, clock):  # noqa: F811
    add(db, 'linkedin', 1, description=None)
    add(db, 'linkedin', 2, description=None)
    calls = []
    fetch_one = lambda source_id: calls.append(source_id) or (BLOCKED if source_id == 'linkedin-2' else PAGE)  # noqa: E731
    scrape.scrape(db, get_settings(), run.id, fetch_one=fetch_one)
    assert calls == ['linkedin-2'] * 5 + ['linkedin-1']
    assert queued(db, 'done') == {'linkedin-1'} and queued(db, 'pending') == {'linkedin-2'}


def test_pages_are_read_while_the_other_boards_search(db, run, monkeypatch):
    for n in range(3):
        add(db, 'linkedin', n, description=None)
    page_read = threading.Event()
    seen = []

    def fetch(site, *a):
        if site != 'linkedin':
            seen.append(page_read.wait(10))  # Indeed and Glassdoor are held up until LinkedIn reads its first page
        return [], None
    monkeypatch.setattr(scrape, 'fetch', fetch)
    scrape.scrape(db, get_settings(), run.id, fetch_one=lambda source_id: page_read.set() or PAGE)
    assert seen and set(seen) == {True} and queued(db, 'done') == {'linkedin-0', 'linkedin-1', 'linkedin-2'}


def test_jobs_lu_pages_go_through_the_same_queue_in_their_own_lane(db, run, monkeypatch):
    add(db, 'jobslu', 1, description=None)
    add(db, 'linkedin', 2, description=None)
    lanes = {}
    fetch_one = lambda source_id: lanes.setdefault(threading.current_thread().name, []).append(source_id) or PAGE  # noqa: E731
    totals = scrape.scrape(db, get_settings(), run.id, fetch_one=fetch_one)
    assert totals['details'] == 2 and queued(db, 'done') == {'jobslu-1', 'linkedin-2'}
    assert sorted(lanes.values()) == [['jobslu-1'], ['linkedin-2']], 'each board reads its own pages'
