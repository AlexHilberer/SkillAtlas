"""Scrapes every search term x location x site into bronze_posting and records how each search went."""
import hashlib
import json
import logging
import math
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from ..models import BronzePosting, PostingSearch, RunSearch, SearchLocation, SearchRole

log = logging.getLogger('app.scrape')
SITES = ('indeed', 'glassdoor', 'linkedin')
GLASSDOOR_COUNTRIES = {'luxembourg': 'germany'}  # no site of its own, but the German one covers it
MAX_WINDOW_HOURS = 30 * 24
OVERLAP_HOURS = 6
RETRIES = 2            # a failed search is tried up to two more times, each time after a longer wait
MAX_BACKOFF_STEPS = 5  # the wait doubles with every search in a row that went wrong, up to 32 pauses
KM_PER_MILE = 1.609
DROPPED_FIELDS = {'emails', 'company_logo'}


def scrape(db, settings, run_id: int, backfill_days: int | None = None) -> dict:
    roles = db.scalars(select(SearchRole).where(SearchRole.enabled).order_by(SearchRole.id)).all()
    locations = db.scalars(select(SearchLocation).where(SearchLocation.enabled).order_by(SearchLocation.id)).all()
    totals = {'scraped': 0, 'new_sources': 0}
    todo = [Turn(*t) for t in _turns(db, settings, roles, locations, backfill_days)]
    ready_at: dict[str, float] = defaultdict(float)
    bad_streak: dict[str, int] = defaultdict(int)
    failures_in_a_row: dict[str, int] = defaultdict(int)
    while todo:
        turn = next((t for t in todo if ready_at[t.site] <= time.monotonic()), None)
        if turn is None:
            time.sleep(max(0.0, min(ready_at[t.site] for t in todo) - time.monotonic()))
            continue
        todo.remove(turn)
        site = turn.site
        if turn.search is None:
            turn.search = RunSearch(run_id=run_id, search_role_id=turn.role.id, search_location_id=turn.location.id, site=site,
                                    started_at=datetime.now(timezone.utc), rows=0, new_rows=0,
                                    hours_old=backfill_days * 24 if backfill_days else _window_hours(db, turn.role.id, turn.location.id, site))
        search = turn.search
        if failures_in_a_row[site] >= 2:
            search.status, search.error = 'skipped', f'{site} failed twice in a row'
        else:
            _search(db, settings, search, turn.role, turn.location)
            bad_streak[site] = 0 if search.status == 'ok' else bad_streak[site] + 1
            pause = settings.search_pause_seconds if site == 'linkedin' else settings.search_pause_seconds / 10
            ready_at[site] = time.monotonic() + pause * 2 ** min(bad_streak[site], MAX_BACKOFF_STEPS) * random.uniform(0.75, 1.25)
            if search.status == 'failed' and turn.attempt < RETRIES:
                turn.attempt += 1
                todo.insert(0, turn)
                continue
            failures_in_a_row[site] = failures_in_a_row[site] + 1 if search.status == 'failed' else 0
        db.add(search)
        db.commit()
        totals['scraped'] += search.rows
        totals['new_sources'] += search.new_rows
        log.info('%s | %s | %s: %s, %d rows, %d new %s', site, turn.role.term, turn.location.name, search.status,
                 search.rows, search.new_rows, search.error or '')
    return totals


@dataclass
class Turn:
    site: str
    role: SearchRole
    location: SearchLocation
    attempt: int = 0
    search: RunSearch | None = None


def _turns(db, settings, roles, locations, backfill_days) -> list[tuple]:
    """A LinkedIn search comes before every search of Indeed and Glassdoor, which take turns, so LinkedIn rests in between."""
    pairs = [(role, location) for location in locations for role in roles]
    linkedin = _longest_waiting(db, 'linkedin', pairs)[:None if backfill_days else settings.linkedin_searches_per_run]
    others = [(site, *pair) for pair in pairs for site in ('indeed', 'glassdoor')]
    turns = []
    waiting = [('linkedin', *pair) for pair in linkedin]
    for other in others:
        turns += [waiting.pop(0)] if waiting else []
        turns.append(other)
    return turns + waiting


def _longest_waiting(db, site: str, pairs: list) -> list:
    """Searches never tried come first, then the ones tried longest ago."""
    tried = {(role_id, location_id): at for role_id, location_id, at in db.execute(
        select(RunSearch.search_role_id, RunSearch.search_location_id, func.max(RunSearch.started_at))
        .where(RunSearch.site == site, RunSearch.status != 'skipped')
        .group_by(RunSearch.search_role_id, RunSearch.search_location_id))}
    never = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(pairs, key=lambda pair: tried.get((pair[0].id, pair[1].id), never))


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
    try:
        rows, error = fetch(search.site, role.term, location, search.hours_old, settings.results_per_search)
    except Exception as e:  # any JobSpy failure concerns only this search
        log.exception('search failed')
        rows, error = [], f'{type(e).__name__}: {e}'
    search.rows, search.error = len(rows), None
    search.new_rows = sum(store(db, search.site, row, role.id) for row in rows)
    if error:
        search.status, search.error = ('partial' if rows else 'failed'), error[:1000]
    else:
        search.status = 'ok'


def fetch(site: str, term: str, location: SearchLocation, hours_old: int, limit: int) -> tuple[list[dict], str | None]:
    """Returns (rows, error). JobSpy reports blocked searches in `attrs`, not as exceptions."""
    from jobspy import scrape_jobs
    place = {'linkedin': location.linkedin_location, 'indeed': location.indeed_location,
             'glassdoor': location.indeed_location or location.name}[site]
    country = location.indeed_country
    df = scrape_jobs(
        site_name=[site], search_term=term, results_wanted=limit, hours_old=hours_old, location=place,
        country_indeed=GLASSDOOR_COUNTRIES.get(country, country) if site == 'glassdoor' else country,
        fetch_description=site == 'glassdoor', distance=round(location.radius_km / KM_PER_MILE),
        description_format='markdown', verbose=0)
    errors = df.attrs.get('errors') or {}
    return [_clean_row(r) for r in df.to_dict('records')], (str(errors[site]) if errors.get(site) else None)


def _clean_row(row: dict) -> dict:
    out = {}
    for key, value in row.items():
        if key in DROPPED_FIELDS or value is None or (isinstance(value, float) and math.isnan(value)):
            continue
        if isinstance(value, (date, datetime)):
            value = value.isoformat()[:10]
        elif hasattr(value, 'item'):
            value = value.item()
        out[key] = value
    return out


def store(db, site: str, row: dict, search_role_id: int | None = None) -> bool:
    """Upserts one posting, returns True if it is new. A sighting without description keeps the stored one."""
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()
    now = datetime.now(timezone.utc)
    existing = db.scalar(select(BronzePosting).where(BronzePosting.site == site,
                                                     BronzePosting.source_id == str(row['id'])))
    bronze_id = existing.id if existing else db.scalar(
        insert(BronzePosting).values(site=site, source_id=str(row['id']), url=row['job_url'], payload=row, payload_hash=digest,
                                     first_seen=now, last_seen=now).returning(BronzePosting.id))
    if search_role_id:
        db.execute(insert(PostingSearch).values(bronze_id=bronze_id, search_role_id=search_role_id).on_conflict_do_nothing())
    if existing is None:
        return True
    existing.last_seen = now
    existing.processed = False
    had_text = existing.payload and existing.payload.get('description')
    if row.get('description') or not had_text:
        existing.payload, existing.payload_hash = row, digest
    return False
