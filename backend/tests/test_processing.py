import pytest
from sqlalchemy import select

from app.config import get_settings
from app.models import BronzePosting, Posting, Run
from app.pipeline import run as daily
from app.pipeline import scrape
from app.pipeline.processing import Processor
from tests.test_scrape import row


@pytest.fixture
def run(db):
    r = Run(llm_tokens=0, embedding_tokens=0, counts={})
    db.add(r)
    db.commit()
    return r


@pytest.fixture(autouse=True)
def no_models(monkeypatch):
    monkeypatch.setattr(type(get_settings()), 'models_enabled', property(lambda self: False))


def own_text(site, n):
    return ' '.join(f'{site}{n}wort{i}' for i in range(40))


def add(db, site, n, **kw):
    scrape.store(db, site, row(site, n, **{'company': f'Firma {n}', 'description': own_text(site, n), **kw}))
    db.commit()


def processed(db):
    db.expire_all()
    return {b.source_id: b.processed for b in db.scalars(select(BronzePosting))}


def test_a_pass_takes_the_ready_rows_and_leaves_a_linkedin_row_without_text(db, run):
    add(db, 'indeed', 1)
    add(db, 'linkedin', 2, description=None)
    processor = Processor(get_settings(), run.id)
    processor.run_pass()
    assert processed(db) == {'indeed-1': True, 'linkedin-2': False} and processor.counts['new_jobs'] == 1


def test_the_linkedin_row_follows_once_its_text_has_arrived_and_the_counts_add_up(db, run):
    add(db, 'indeed', 1)
    add(db, 'linkedin', 2, description=None)
    processor = Processor(get_settings(), run.id)
    processor.run_pass()
    add(db, 'linkedin', 2, description='SQL und Python')
    add(db, 'indeed', 3)
    processor.run_pass()
    assert set(processed(db).values()) == {True} and processor.counts['new_jobs'] == 3
    assert len(db.scalars(select(Posting)).all()) == 3


def test_a_failing_step_is_reported_and_the_next_step_still_runs(db, run, monkeypatch):
    monkeypatch.setattr('app.pipeline.processing.build_silver', lambda db: 1 / 0)
    processor = Processor(get_settings(), run.id)
    processor.run_pass()
    assert processor.errors[0].startswith('silver: ZeroDivisionError') and 'extracted' in processor.counts


def test_the_last_pass_runs_after_the_lanes_have_stored_everything(db, run):
    processor = Processor(get_settings(), run.id)
    processor.start()
    add(db, 'indeed', 1)
    processor.work.set()  # the interval of an hour keeps the worker waiting
    processor.finish()
    assert processed(db) == {'indeed-1': True}


def test_a_run_processes_what_the_fast_boards_found(db, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([row(site, 1)] if site != 'linkedin' else [], None))
    assert daily.run_daily(get_settings()) == 'ok'
    db.expire_all()
    assert db.scalar(select(Run)).counts['new_jobs'] >= 1


def test_lanes_and_passes_that_touch_the_same_rows_do_not_deadlock(db, monkeypatch):
    import random
    monkeypatch.setattr(get_settings(), 'processing_interval_seconds', 0)
    rows = {site: [row(site, n, company=f'Firma {n}', description=own_text(site, n)) for n in range(80)] for site in ('indeed', 'glassdoor')}
    shuffler = random.Random(7)

    def fetch(site, *a):
        found = rows.get(site, [])[:]
        shuffler.shuffle(found)
        return found, None

    monkeypatch.setattr(scrape, 'fetch', fetch)
    assert daily.run_daily(get_settings()) == 'ok'
