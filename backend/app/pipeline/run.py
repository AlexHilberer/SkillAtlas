"""The daily run. Every step commits on its own, so a failed run continues where it stopped the next time."""
import logging
from datetime import datetime, timezone

from sqlalchemy import select, text, update

from .. import taxonomy
from ..db import SessionLocal, engine
from ..models import DictionaryState, Run, RunSearch
from .dedup import build_silver, resolve_with_embeddings
from .discover import discover
from .embed import embed_new
from .extract import extract
from .judge import Budget, judge_companies, judge_jobs
from .purge import purge
from .scrape import scrape

log = logging.getLogger('app.run')
LOCK_ID = 715001


def run_daily(settings, with_scrape: bool = True, backfill_days: int | None = None) -> str:
    """Returns the status: ok, partial (some searches failed), failed, or locked (another run is active)."""
    with engine().connect() as lock:
        if not lock.scalar(text('SELECT pg_try_advisory_xact_lock(:id)'), {'id': LOCK_ID}):
            log.warning('another run is active')
            return 'locked'
        db = SessionLocal()
        try:
            return _run(db, settings, with_scrape, backfill_days)
        finally:
            db.close()


def _run(db, settings, with_scrape: bool, backfill_days: int | None) -> str:
    db.execute(update(Run).where(Run.status == 'running').values(status='failed', error='interrupted'))
    taxonomy.sync(db)
    run = Run(llm_tokens=0, embedding_tokens=0, counts={})
    db.add(run)
    db.commit()
    errors = []

    def step(name: str, action) -> None:
        try:
            result = action()
            run.counts = {**run.counts, **result}
            db.commit()
            log.info('%s: %s', name, result)
        except Exception as e:  # later steps, above all the purge, must still run
            log.exception('step %s failed', name)
            db.rollback()
            errors.append(f'{name}: {type(e).__name__}: {e}'[:500])

    def embedding_step() -> dict:
        counts, run.embedding_tokens = embed_new(db, settings)
        return counts | resolve_with_embeddings(db)

    def learning_step() -> dict:
        before, budget = db.get(DictionaryState, 1).version, Budget(db, settings)
        try:
            counts = judge_jobs(db, settings, budget) | discover(db, settings, budget) | judge_companies(db, settings, budget)
        finally:
            run.llm_tokens = budget.spent
        if db.get(DictionaryState, 1).version != before:
            extract(db)
        return counts

    if with_scrape:
        step('scrape', lambda: scrape(db, settings, run.id, backfill_days))
    step('silver', lambda: build_silver(db))
    step('extract', lambda: extract(db))
    if settings.models_enabled:
        step('embed', embedding_step)
        step('learn', learning_step)
    step('purge', lambda: purge(db, settings))

    searches = db.scalars(select(RunSearch.status).where(RunSearch.run_id == run.id)).all()
    if errors or (searches and 'ok' not in searches and 'partial' not in searches):
        run.status = 'failed'
    else:
        run.status = 'ok' if all(s == 'ok' for s in searches) else 'partial'
    run.error = '\n'.join(errors) or None
    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    return run.status
