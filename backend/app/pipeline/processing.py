"""Turns scraped rows into jobs while the scrape lanes are still working, in passes over whatever is ready."""
import logging
import threading
import time
from contextlib import closing

from ..db import SessionLocal, retry_on_outage
from ..models import DictionaryState, Run
from .certify import ask_certifications, certify
from .dedup import build_silver, merge_same_title, resolve_with_embeddings
from .discover import discover, discover_from_sparse_jobs
from .embed import embed_new
from .extract import extract
from .judge import Tokens, judge_companies, judge_jobs

log = logging.getLogger('app.run')


class Processor:
    """The queue is bronze_posting.processed: a row is ready once it has its text. The lanes wake the worker through `work`."""

    def __init__(self, settings, run_id: int) -> None:
        self.settings, self.run_id = settings, run_id
        self.counts: dict = {}
        self.errors: list[str] = []
        self.work, self.done = threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self._loop, name='processing')

    def start(self) -> None:
        self.thread.start()

    def finish(self) -> None:
        """Waits for the last pass, which sees everything the lanes stored."""
        self.done.set()
        self.work.set()
        self.thread.join()

    def _loop(self) -> None:
        last = time.monotonic()  # the first pass also waits, so that it has something to work on
        while True:
            self.work.wait()
            self.done.wait(max(0.0, last + self.settings.processing_interval_seconds - time.monotonic()))
            self.work.clear()
            finishing = self.done.is_set()  # read after the clear, so a late finish() leaves the event set
            self.run_pass()
            last = time.monotonic()
            if finishing:
                return

    def run_pass(self) -> None:
        with closing(SessionLocal()) as db:
            run, usage = db.get(Run, self.run_id), Tokens()

            def embedding_step() -> dict:
                counts, tokens = embed_new(db, self.settings)
                run.embedding_tokens += tokens
                return counts | resolve_with_embeddings(db)

            def learning_step() -> dict:
                before = db.get(DictionaryState, 1).version
                try:
                    counts = judge_jobs(db, self.settings, usage) | discover(db, self.settings, usage) | discover_from_sparse_jobs(db, self.settings, usage) | judge_companies(db, self.settings, usage)
                    counts |= ask_certifications(db, self.settings, usage)
                finally:
                    run.llm_tokens += usage.spent
                if db.get(DictionaryState, 1).version != before:
                    extract(db)
                if counts['certifications_learned']:
                    certify(db)
                return counts

            steps = [('silver', lambda: build_silver(db) | merge_same_title(db)), ('extract', lambda: extract(db)), ('certify', lambda: certify(db))]
            if self.settings.models_enabled:
                steps += [('embed', embedding_step), ('learn', learning_step)]
            for name, action in steps:
                def attempt() -> dict:
                    result = action()
                    db.commit()
                    return result

                try:
                    result = retry_on_outage(db, attempt)
                    self._add(result)
                    log.info('%s: %s', name, result)
                except Exception as e:  # the other steps and later passes must still run
                    log.exception('step %s failed', name)
                    db.rollback()
                    self.errors.append(f'{name}: {type(e).__name__}: {e}'[:500])

    def _add(self, result: dict) -> None:
        for key, value in result.items():
            self.counts[key] = self.counts.get(key, 0) + value if isinstance(value, (int, float)) else value
