"""Fetches LinkedIn descriptions slowly, once per posting. Newest first."""
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from ..models import BronzePosting
from .scrape import _clean_row

log = logging.getLogger('app.linkedin')
PASSES = 3
BLOCK_PAUSE_FACTOR = 4
MAX_BLOCKS_IN_A_ROW = 5
GIVE_UP_AFTER_DAYS = 3
LOG_EVERY = 20


def missing_description():
    return func.coalesce(BronzePosting.payload['description'].astext, '') == ''


def fetch_details(db, settings, fetch_one=None) -> dict:
    """Stops when LinkedIn keeps blocking; the remaining postings wait for the next run."""
    since = datetime.now(timezone.utc) - timedelta(days=GIVE_UP_AFTER_DAYS)
    waiting = db.scalars(select(BronzePosting).where(
        BronzePosting.site == 'linkedin', BronzePosting.payload.is_not(None), missing_description(),
        BronzePosting.last_seen >= since)).all()
    if not waiting:
        return {'details': 0, 'details_waiting': 0}
    waiting.sort(key=lambda b: (b.payload.get('date_posted') or '', b.id), reverse=True)
    fetch_one = fetch_one or _jobspy_fetcher()
    queue = waiting[:settings.linkedin_details_per_run]
    done = blocked_in_a_row = tried = 0
    for _ in range(PASSES):
        blocked_ones = []
        for posting in queue:
            details, blocked = fetch_one(posting.source_id)
            tried += 1
            if tried % LOG_EVERY == 0:
                log.info('linkedin details: %d tried, %d fetched, %d queued', tried, done, len(queue))
            if details.get('description'):
                posting.payload = {**posting.payload, **_clean_row(details)}
                posting.processed = False
                done += 1
                db.commit()
            if blocked:
                blocked_ones.append(posting)
            blocked_in_a_row = blocked_in_a_row + 1 if blocked else 0
            if blocked_in_a_row == MAX_BLOCKS_IN_A_ROW:
                log.warning('LinkedIn keeps blocking, %d postings wait for the next run', len(waiting) - done)
                return {'details': done, 'details_waiting': len(waiting) - done}
            time.sleep(settings.linkedin_detail_pause_seconds * (BLOCK_PAUSE_FACTOR if blocked else 1))
        queue = blocked_ones
    return {'details': done, 'details_waiting': len(waiting) - done}


def _jobspy_fetcher():
    from jobspy.linkedin import LinkedIn, RequestsRotating, create_session, headers
    from jobspy.model import ScraperInput, Site
    scraper = LinkedIn()
    scraper.scraper_input = ScraperInput(site_name=[Site.LINKEDIN])
    scraper.session = create_session(RequestsRotating([], clear_cookies=True), scraper.scraper_input, headers)

    def fetch_one(source_id: str) -> tuple[dict, bool]:
        scraper.warnings.clear()
        # Workaround: JobSpy fetches details without pauses and gets blocked. See CLAUDE.md#pitfalls
        details = scraper._fetch_details(source_id.removeprefix('li-'))
        blocked = any(code in w for w in scraper.warnings for code in ('429', '403', '999'))
        job_type = details.get('job_type')
        if job_type:
            details['job_type'] = ', '.join(t.value for t in job_type)
        for key in ('interval', 'currency'):
            if hasattr(details.get(key), 'value'):
                details[key] = details[key].value
        return details, blocked
    return fetch_one
