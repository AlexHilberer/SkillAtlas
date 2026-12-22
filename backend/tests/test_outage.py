import psycopg
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError

from app import db as database
from app.config import get_settings
from app.models import Run, RunSearch
from app.pipeline import run as daily
from app.pipeline import scrape
from tests.test_scrape import row


def outage():
    return OperationalError('SELECT 1', {}, psycopg.OperationalError('consuming input failed: server closed the connection unexpectedly'))


class Session:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1


@pytest.fixture(autouse=True)
def no_models(monkeypatch):
    monkeypatch.setattr(type(get_settings()), 'models_enabled', property(lambda self: False))


@pytest.fixture
def waited(monkeypatch):
    """Counts the waits for the database instead of making them."""
    calls = []
    monkeypatch.setattr(database, 'wait_for_db', lambda checks, pause: calls.append((checks, pause)))
    return calls


def test_only_a_lost_connection_or_a_restarting_server_counts_as_an_outage():
    assert database.is_outage(outage())
    assert not database.is_outage(OperationalError('x', {}, psycopg.errors.DeadlockDetected('deadlock')))
    assert not database.is_outage(IntegrityError('x', {}, psycopg.errors.UniqueViolation('duplicate')))
    assert not database.is_outage(ValueError('no database involved'))


def test_an_action_is_done_again_once_the_database_is_back(waited):
    db, calls = Session(), []

    def action():
        calls.append(1)
        if len(calls) < 3:
            raise outage()
        return 'done'

    assert database.retry_on_outage(db, action) == 'done'
    assert len(calls) == 3 and db.rollbacks == 2 and len(waited) == 2


def test_an_action_that_keeps_failing_ends_with_the_error(waited):
    with pytest.raises(OperationalError):
        database.retry_on_outage(Session(), lambda: (_ for _ in ()).throw(outage()), attempts=3)
    assert len(waited) == 2


def test_other_errors_are_not_retried(waited):
    with pytest.raises(ValueError):
        database.retry_on_outage(Session(), lambda: (_ for _ in ()).throw(ValueError('bug')))
    assert waited == []


def test_waiting_for_the_database_checks_once_a_minute_up_to_ten_times(monkeypatch):
    sleeps, tries = [], []
    monkeypatch.setattr(database.time, 'sleep', sleeps.append)

    def connect():
        tries.append(1)
        raise outage()

    monkeypatch.setattr(database, 'engine', lambda: type('E', (), {'connect': staticmethod(connect)}))
    with pytest.raises(OperationalError):
        database.wait_for_db()
    assert len(tries) == 10 and sleeps == [60.0] * 9


def test_waiting_ends_as_soon_as_the_database_answers(monkeypatch):
    sleeps = []
    monkeypatch.setattr(database.time, 'sleep', sleeps.append)
    database.wait_for_db()
    assert sleeps == []


def test_a_lane_does_its_search_again_after_an_outage(db, monkeypatch, waited):
    run = Run()
    db.add(run)
    db.commit()
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([row(site, 1)] if site == 'indeed' else [], None))
    real, failed = scrape.store, []

    def store(*args):
        if not failed:
            failed.append(1)
            raise outage()
        return real(*args)

    monkeypatch.setattr(scrape, 'store', store)
    scrape.scrape(db, get_settings(), run.id)
    assert failed and {s.status for s in db.scalars(select(RunSearch).where(RunSearch.site == 'indeed'))} == {'ok'}
    assert len(waited) == 1


def test_a_step_of_the_run_is_done_again_after_an_outage(db, monkeypatch, waited):
    calls = []

    def purge(*args):
        calls.append(1)
        if len(calls) == 1:
            raise outage()
        return {'purged': 0}

    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([], None))
    monkeypatch.setattr(daily, 'purge', purge)
    assert daily.run_daily(get_settings()) == 'ok'
    assert len(calls) == 2 and len(waited) == 1


def test_the_run_lock_is_exclusive_and_holds_no_transaction_open():
    from app.pipeline.run import run_lock
    with run_lock() as first:
        assert first
        with run_lock() as second:
            assert not second
        with database.engine().connect() as conn:
            idle = conn.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND state = 'idle in transaction'"))
        assert idle == 0, 'the lock must not keep a transaction open'
    with run_lock() as again:
        assert again, 'the lock is free again after the run'
