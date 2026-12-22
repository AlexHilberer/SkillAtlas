"""Scrapes every search term x location x site into bronze_posting and records how each search went."""
import hashlib
import json
import logging
import math
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..db import SessionLocal, is_outage, recover
from ..models import BronzePosting, DetailQueue, PostingSearch, RunSearch, SearchLocation, SearchRole
from .browser import use_chrome_for_linkedin
from . import jobs_lu, moovijob_lu, stepstone_de
from .lane_log import set_lane
from .detail_queue import enqueue_missing, jobspy_fetcher, pending, read_page
from .rows import clean_row

log = logging.getLogger('app.scrape')
SITES = ('indeed', 'glassdoor', 'linkedin', 'jobslu', 'stepstone', 'moovijob')  # also the choices of SearchRole.sites and SearchLocation.sites
OWN = {'jobslu': jobs_lu, 'stepstone': stepstone_de, 'moovijob': moovijob_lu}  # boards with a library of our own
QUEUED = {'linkedin': jobspy_fetcher, **{site: (lambda board=board: board.fetch_one) for site, board in OWN.items()}}  # boards that list postings without text
GLASSDOOR_COUNTRIES = {'luxembourg': 'germany'}  # no site of its own, but the German one covers it
MAX_WINDOW_HOURS = 48
OVERLAP_HOURS = 6
MAX_TRIES = 5          # a search or page is tried five times in a row, a search that got further starts counting again
MAX_BACKOFF_STEPS = 5  # the wait doubles with every search in a row that went wrong, up to 32 pauses
MAX_BLOCK_WAIT_FACTOR = 5  # the wait after a 429 stops growing at this multiple of the first one
LOG_EVERY = 20
LINKEDIN_PAGE = 10     # results per LinkedIn page in JobSpy
KM_PER_MILE = 1.609


def scrape(db, settings, run_id: int, backfill_days: int | None = None, fetch_one=None, work: threading.Event | None = None,
           sites: tuple[str, ...] | None = None) -> dict:
    """One lane per job board, each at its own pace. `work` is set whenever a lane has stored something new."""
    roles = db.scalars(select(SearchRole).where(SearchRole.enabled).order_by(SearchRole.id)).all()
    locations = db.scalars(select(SearchLocation).where(SearchLocation.enabled).order_by(SearchLocation.id)).all()
    for item in (*roles, *locations):
        db.expunge(item)  # the lanes only read them, each with a session of its own
    db.commit()  # no transaction stays open while the lanes run for hours
    pairs = [(role, location) for location in locations for role in roles]
    # A board searches a term at a place only if both chose it.
    lanes = {site: [Turn(site, *pair) for pair in pairs if site in pair[0].sites and site in pair[1].sites] for site in SITES if sites is None or site in sites}
    for site, turns in lanes.items():
        log.info('plan: %-9s %s', site, _plan(turns, roles))
    work, stop = work or threading.Event(), threading.Event()
    with ThreadPoolExecutor(max_workers=max(1, len(lanes))) as pool:
        futures = [pool.submit(_lane, site, turns, settings, run_id, backfill_days, fetch_one, work, stop) for site, turns in lanes.items()]
    totals = {'scraped': 0, 'new_sources': 0, 'details': 0, 'details_waiting': 0}
    for future in futures:
        for key, value in future.result().items():
            totals[key] += value
    return totals


def _lane(site: str, turns: list, settings, run_id: int, backfill_days: int | None, fetch_one, work, stop) -> dict:
    db = SessionLocal()
    try:
        return _drive(db, site, turns, settings, run_id, backfill_days, fetch_one, work, stop)
    except BaseException:
        stop.set()  # the other lanes end at their next turn
        raise
    finally:
        set_lane()
        db.close()


def _drive(db, site: str, turns: list, settings, run_id: int, backfill_days: int | None, fetch_one, work, stop) -> dict:
    """A board in QUEUED works through its searches, then the page of every queued posting. No board waits for another."""
    totals = {'scraped': 0, 'new_sources': 0, 'details': 0, 'details_waiting': 0}
    ready_at = 0.0
    bad_streak = failures_in_a_row = blocked_pages = tried_pages = 0
    pages_loaded = False
    while not stop.is_set():
        turn = None  # set once a turn is taken, so that an outage can put it back
        try:
            if site in QUEUED and not turns and not pages_loaded:
                enqueue_missing(db, site)
                turns.extend(Turn(site, kind='page', entry=entry, posting=posting) for entry, posting in pending(db, site))
                totals['details_waiting'], pages_loaded = len(turns), True
            if not turns:
                break
            turn = turns.pop(0)
            db.commit()  # the wait must not hold a transaction open
            _sleep_until(ready_at, stop)
            if stop.is_set():
                break
            if turn.kind == 'page':
                set_lane(site, f'page {turn.posting.source_id}', f'try {turn.attempt + 1}/{MAX_TRIES}')
                fetch_one = fetch_one or QUEUED[site]()
                outcome = read_page(db, turn.entry, turn.posting, fetch_one)
                work.set()
                tried_pages += 1
                if tried_pages % LOG_EVERY == 0:
                    log.info('%s pages: %d read, %d fetched, %d waiting', site, tried_pages, totals['details'], totals['details_waiting'])
                blocked_pages = blocked_pages + 1 if outcome == 'blocked' else 0
                pause = settings.linkedin_detail_pause_seconds if site == 'linkedin' else 0  # our own clients keep their own pace
                wait = _block_wait(settings, blocked_pages) if blocked_pages else pause * random.uniform(0.75, 1.25)
                ready_at = time.monotonic() + wait
                if outcome == 'done':
                    totals['details'] += 1
                    totals['details_waiting'] -= 1
                elif outcome == 'blocked' and turn.attempt + 1 < MAX_TRIES:
                    log.warning('blocked, %d pages blocked in a row, next try in %.0f s', blocked_pages, wait)
                    turn.attempt += 1
                    turns.insert(0, turn)
                elif outcome == 'blocked':
                    log.warning('%s page %s stays queued, still blocked after %d tries', site, turn.posting.source_id, MAX_TRIES)
                continue
            if turn.search is None:
                turn.search = RunSearch(run_id=run_id, search_role_id=turn.role.id, search_location_id=turn.location.id, site=site,
                                        started_at=datetime.now(timezone.utc), rows=0, new_rows=0,
                                        hours_old=backfill_days * 24 if backfill_days else _window_hours(db, turn.role.id, turn.location.id, site))
            search = turn.search
            set_lane(site, turn.role.term, turn.location.name, f'try {turn.attempt + 1}/{MAX_TRIES}',
                     f'from row {search.rows}' if search.rows else None, f'{search.hours_old} h back')
            if failures_in_a_row >= 2:
                search.status, search.error = 'skipped', f'{site} failed twice in a row'
            else:
                rows_before = search.rows
                _search(db, settings, search, turn.role, turn.location)
                if search.rows > rows_before:
                    turn.attempt = 0
                bad_streak = 0 if search.status == 'ok' else bad_streak + 1
                if site == 'linkedin':
                    wait = _block_wait(settings, bad_streak) if bad_streak else settings.search_pause_seconds * random.uniform(0.75, 1.25)
                else:  # the fast boards only slow down after a search that went wrong
                    wait = settings.search_pause_seconds / 10 * 2 ** min(bad_streak, MAX_BACKOFF_STEPS) * random.uniform(0.75, 1.25) if bad_streak else 0
                ready_at = time.monotonic() + wait
                if search.status != 'ok' and turn.attempt + 1 < MAX_TRIES:
                    log.warning('%s, %d rows, %d new so far, %d bad searches in a row, next try in %.0f s: %s', search.status,
                                search.rows, search.new_rows, bad_streak, wait, search.error)
                    turn.attempt += 1
                    turns.insert(0, turn)
                    continue
                failures_in_a_row = failures_in_a_row + 1 if search.status == 'failed' else 0
            db.add(search)
            db.commit()
            work.set()
            totals['scraped'] += search.rows
            totals['new_sources'] += search.new_rows
            (log.info if search.status == 'ok' else log.warning)('%s, %d rows, %d new%s', search.status, search.rows, search.new_rows,
                                                                 f': {search.error}' if search.error else '')
        except Exception as e:
            if not is_outage(e):
                raise
            log.warning('database connection lost, waiting for it: %s', str(e.orig).strip()[:200])
            recover(db)
            if turn is not None:  # the rolled-back work is done again, a search from its first page
                turn.search, turn.attempt = None, 0
                turns.insert(0, turn)
    return totals


def _plan(turns: list, roles: list) -> str:
    """Which places and terms a board searches, such as '36 searches | places: Saarland, Luxembourg | terms: all 18'."""
    if not turns:
        return 'no searches'
    places = list(dict.fromkeys(turn.location.name for turn in turns))
    used = list(dict.fromkeys(turn.role.term for turn in turns))
    left_out = [role.term for role in roles if role.term not in used]
    if not left_out:
        terms = f'all {len(roles)}'
    elif len(left_out) <= len(used):
        terms = f'{len(used)} of {len(roles)} (without {", ".join(left_out)})'
    else:
        terms = f'{len(used)} of {len(roles)}: {", ".join(used)}'
    return f'{len(turns)} searches | places: {", ".join(places)} | terms: {terms}'


def _sleep_until(moment: float, stop: threading.Event) -> None:
    """Sleeps in slices, so that a lane notices at once when another one has failed."""
    while not stop.is_set() and (left := moment - time.monotonic()) > 0:
        time.sleep(min(left, 1.0))


def _block_wait(settings, blocked_in_a_row: int) -> float:
    first = settings.linkedin_block_wait_seconds
    return min(first * MAX_BLOCK_WAIT_FACTOR, first * 2 ** (blocked_in_a_row - 1) * random.uniform(0.75, 1.25))


@dataclass
class Turn:
    site: str
    role: SearchRole | None = None
    location: SearchLocation | None = None
    attempt: int = 0
    search: RunSearch | None = None
    kind: str = 'search'  # search | page
    entry: DetailQueue | None = None
    posting: BronzePosting | None = None


def _window_hours(db, role_id: int, location_id: int, site: str) -> int:
    last = db.scalar(select(RunSearch.started_at)
                     .where(RunSearch.search_role_id == role_id, RunSearch.search_location_id == location_id,
                            RunSearch.site == site, RunSearch.status == 'ok')
                     .order_by(RunSearch.started_at.desc()).limit(1))
    if last is None:
        return MAX_WINDOW_HOURS
    hours = math.ceil((datetime.now(timezone.utc) - last).total_seconds() / 3600) + OVERLAP_HOURS
    return min(hours, MAX_WINDOW_HOURS)


def _search(db, settings, search: RunSearch, role: SearchRole, location: SearchLocation) -> None:
    offset = search.rows // LINKEDIN_PAGE * LINKEDIN_PAGE if search.site == 'linkedin' else 0  # a retry skips the pages that came through
    try:
        rows, error = fetch(search.site, role.term, location, search.hours_old, max(1, settings.results_per_search - offset), offset)
    except Exception as e:  # any JobSpy failure concerns only this search
        log.exception('search raised')
        rows, error = [], f'{type(e).__name__}: {e}'
    search.rows, search.error = max(search.rows, offset + len(rows)), None
    db.execute(select(BronzePosting.id).where(BronzePosting.site == search.site, BronzePosting.source_id.in_([str(r['id']) for r in rows]))
               .order_by(BronzePosting.id).with_for_update())  # locks in id order, like the processing pass, so the two never deadlock
    search.new_rows += sum(store(db, search.site, row, role.id, location.id) for row in rows)
    if error:
        search.status, search.error = ('partial' if search.rows else 'failed'), error[:1000]
    else:
        search.status = 'ok'


def fetch(site: str, term: str, location: SearchLocation, hours_old: int, limit: int, offset: int = 0) -> tuple[list[dict], str | None]:
    """Returns (rows, error). JobSpy reports blocked searches in `attrs`, not as exceptions."""
    if site in OWN:
        return OWN[site].search(term, location, hours_old, limit), None
    from jobspy import scrape_jobs
    if site == 'linkedin':
        use_chrome_for_linkedin()
    place = {'linkedin': location.linkedin_location, 'indeed': location.indeed_location,
             'glassdoor': location.indeed_location or location.name}[site]
    country = location.indeed_country
    df = scrape_jobs(
        site_name=[site], search_term=term, results_wanted=limit, hours_old=hours_old, offset=offset, location=place,
        country_indeed=GLASSDOOR_COUNTRIES.get(country, country) if site == 'glassdoor' else country,
        fetch_description=site == 'glassdoor', distance=round(location.radius_km / KM_PER_MILE),
        description_format='markdown', verbose=0)
    errors = df.attrs.get('errors') or {}
    return [clean_row(r) for r in df.to_dict('records')], (str(errors[site]) if errors.get(site) else None)


def store(db, site: str, row: dict, search_role_id: int | None = None, search_location_id: int | None = None) -> bool:
    """Upserts one posting, returns True if it is new. A sighting without description keeps the stored one."""
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()
    now = datetime.now(timezone.utc)
    existing = db.scalar(select(BronzePosting).where(BronzePosting.site == site,
                                                     BronzePosting.source_id == str(row['id'])))
    bronze_id = existing.id if existing else db.scalar(
        insert(BronzePosting).values(site=site, source_id=str(row['id']), url=row['job_url'], payload=row, payload_hash=digest,
                                     first_seen=now, last_seen=now).returning(BronzePosting.id))
    if search_role_id and search_location_id:
        db.execute(insert(PostingSearch).values(bronze_id=bronze_id, search_role_id=search_role_id,
                                                search_location_id=search_location_id).on_conflict_do_nothing())
    if existing is None:
        return True
    existing.last_seen = now
    existing.processed = False
    had_text = existing.payload and existing.payload.get('description')
    if row.get('description') or not had_text:
        existing.payload, existing.payload_hash = row, digest
    return False
