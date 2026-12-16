"""Scrapes every search term x location x site into bronze_posting and records how each search went."""
import hashlib
import json
import logging
import math
import time
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..models import BronzePosting, RunSearch, SearchLocation, SearchRole

log = logging.getLogger('app.scrape')
SITES = ('indeed', 'linkedin')
MAX_WINDOW_HOURS = 30 * 24
OVERLAP_HOURS = 6
RETRY_PAUSE_FACTOR = 4
KM_PER_MILE = 1.609
DROPPED_FIELDS = {'emails', 'company_logo'}


def scrape(db, settings, run_id: int, backfill_days: int | None = None) -> dict:
    roles = db.scalars(select(SearchRole).where(SearchRole.enabled).order_by(SearchRole.id)).all()
    locations = db.scalars(select(SearchLocation).where(SearchLocation.enabled).order_by(SearchLocation.id)).all()
    totals = {'scraped': 0, 'new_sources': 0}
    for site in SITES:
        failures_in_a_row = 0
        for location in locations:
            for role in roles:
                search = RunSearch(run_id=run_id, search_role_id=role.id, search_location_id=location.id, site=site,
                                   started_at=datetime.now(timezone.utc), rows=0, new_rows=0,
                                   hours_old=backfill_days * 24 if backfill_days else _window_hours(db, role.id, location.id, site))
                if failures_in_a_row >= 2:
                    search.status, search.error = 'skipped', f'{site} failed twice in a row'
                else:
                    _search(db, settings, search, role, location)
                    if search.status == 'failed':
                        time.sleep(settings.search_pause_seconds * RETRY_PAUSE_FACTOR)
                        _search(db, settings, search, role, location)
                    failures_in_a_row = failures_in_a_row + 1 if search.status == 'failed' else 0
                    time.sleep(settings.search_pause_seconds if site == 'linkedin' else settings.search_pause_seconds / 10)
                db.add(search)
                db.commit()
                totals['scraped'] += search.rows
                totals['new_sources'] += search.new_rows
                log.info('%s | %s | %s: %s, %d rows, %d new %s', site, role.term, location.name, search.status,
                         search.rows, search.new_rows, search.error or '')
    return totals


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
    search.new_rows = sum(store(db, search.site, row) for row in rows)
    if error:
        search.status, search.error = ('partial' if rows else 'failed'), error[:1000]
    else:
        search.status = 'ok'


def fetch(site: str, term: str, location: SearchLocation, hours_old: int, limit: int) -> tuple[list[dict], str | None]:
    """Returns (rows, error). JobSpy reports blocked searches in `attrs`, not as exceptions."""
    from jobspy import scrape_jobs
    df = scrape_jobs(
        site_name=[site], search_term=term, results_wanted=limit, hours_old=hours_old,
        location=location.linkedin_location if site == 'linkedin' else location.indeed_location,
        country_indeed=location.indeed_country, distance=round(location.radius_km / KM_PER_MILE),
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


def store(db, site: str, row: dict) -> bool:
    """Upserts one posting, returns True if it is new. A sighting without description keeps the stored one."""
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()
    now = datetime.now(timezone.utc)
    existing = db.scalar(select(BronzePosting).where(BronzePosting.site == site,
                                                     BronzePosting.source_id == str(row['id'])))
    if existing is None:
        db.execute(insert(BronzePosting).values(site=site, source_id=str(row['id']), url=row['job_url'], payload=row,
                                                payload_hash=digest, first_seen=now, last_seen=now))
        return True
    existing.last_seen = now
    existing.processed = False
    had_text = existing.payload and existing.payload.get('description')
    if row.get('description') or not had_text:
        existing.payload, existing.payload_hash = row, digest
    return False
