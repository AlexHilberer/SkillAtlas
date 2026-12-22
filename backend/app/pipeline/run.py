"""The daily run. Every step commits on its own, so a failed run continues where it stopped the next time."""
import logging
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from .. import taxonomy
from ..db import SessionLocal, engine, retry_on_outage
from ..models import Run, RunSearch
from .processing import Processor
from .purge import purge
from .scrape import scrape

log = logging.getLogger('app.run')
LOCK_ID = 715001


@contextmanager
def run_lock():
    """Yields whether this process got the lock. It is held on a connection without a transaction, so that it blocks no vacuum or index build."""
    lock = engine().connect().execution_options(isolation_level='AUTOCOMMIT')
    got = False
    try:
        got = bool(lock.scalar(text('SELECT pg_try_advisory_lock(:id)'), {'id': LOCK_ID}))
        yield got
    finally:
        try:
            if got:
                lock.scalar(text('SELECT pg_advisory_unlock(:id)'), {'id': LOCK_ID})
            lock.close()
        except DBAPIError:  # the connection died with the database, and the lock with it
            log.warning('the lock connection was lost')


def run_daily(settings, with_scrape: bool = True, backfill_days: int | None = None, sites: tuple[str, ...] | None = None) -> str:
    """Returns the status: ok, partial (some searches failed), failed, or locked (another run is active)."""
    with run_lock() as got:
        if not got:
            log.warning('another run is active')
            return 'locked'
        db = SessionLocal()
        try:
            return _run(db, settings, with_scrape, backfill_days, sites)
        finally:
            db.close()


def _run(db, settings, with_scrape: bool, backfill_days: int | None, sites: tuple[str, ...] | None) -> str:
    db.execute(update(Run).where(Run.status == 'running').values(status='failed', error='interrupted'))
    taxonomy.sync(db)
    run = Run(llm_tokens=0, embedding_tokens=0, counts={})
    db.add(run)
    db.commit()
    errors = []

    def step(name: str, action, retry: bool = True) -> None:
        def attempt() -> dict:
            result = action()
            run.counts = {**run.counts, **result}
            db.commit()
            return result

        try:
            result = retry_on_outage(db, attempt) if retry else attempt()
            log.info('%s: %s', name, result)
        except Exception as e:  # later steps, above all the purge, must still run
            log.exception('step %s failed', name)
            db.rollback()
            errors.append(f'{name}: {type(e).__name__}: {e}'[:500])

    processor = Processor(settings, run.id)

    def scrape_step() -> dict:
        processor.start()
        try:
            return scrape(db, settings, run.id, backfill_days, work=processor.work, sites=sites)
        finally:
            processor.finish()

    if with_scrape:
        step('scrape', scrape_step, retry=False)  # the lanes wait out an outage themselves
    else:
        processor.run_pass()

    def add_counts() -> None:
        run.counts = {**run.counts, **processor.counts}
        db.commit()

    errors += processor.errors
    retry_on_outage(db, add_counts)
    step('purge', lambda: purge(db, settings))

    def finish() -> str:
        searches = db.scalars(select(RunSearch.status).where(RunSearch.run_id == run.id)).all()
        if errors or (searches and 'ok' not in searches and 'partial' not in searches):
            run.status = 'failed'
        else:
            run.status = 'ok' if all(s == 'ok' for s in searches) else 'partial'
        run.error = '\n'.join(errors) or None
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        return run.status

    return retry_on_outage(db, finish)
