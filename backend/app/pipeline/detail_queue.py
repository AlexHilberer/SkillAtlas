"""The queue of postings whose board lists them without text (LinkedIn and our own boards), and the one-by-one reading of their pages."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from ..models import BronzePosting, DetailQueue
from .browser import ChromeSession, use_chrome_for_linkedin
from .rows import clean_row

GIVE_UP_AFTER_DAYS = 3


def is_transient(error: Exception) -> bool:
    """A timeout, a broken connection or a 5xx answer says nothing about the page, so it is tried again after a pause."""
    from curl_cffi.requests.exceptions import HTTPError, RequestException
    if isinstance(error, HTTPError):
        return (getattr(error.response, 'status_code', 0) or 0) >= 500
    return isinstance(error, RequestException)


def missing_description():
    return func.coalesce(BronzePosting.payload['description'].astext, '') == ''


def enqueue_missing(db, site: str) -> None:
    """Queues every posting of the board still without text, and gives up on those that waited too long."""
    since = datetime.now(timezone.utc) - timedelta(days=GIVE_UP_AFTER_DAYS)
    db.execute(update(DetailQueue).where(DetailQueue.status == 'pending', DetailQueue.bronze_id == BronzePosting.id,
                                         BronzePosting.site == site, BronzePosting.first_seen < since).values(status='gave_up'))
    db.execute(insert(DetailQueue).from_select(['bronze_id'], select(BronzePosting.id).where(
        BronzePosting.site == site, BronzePosting.payload.is_not(None), missing_description(),
        BronzePosting.first_seen >= since)).on_conflict_do_nothing())
    db.commit()


def pending(db, site: str) -> list[tuple[DetailQueue, BronzePosting]]:
    """Newest postings first."""
    rows = db.execute(select(DetailQueue, BronzePosting).join(BronzePosting, BronzePosting.id == DetailQueue.bronze_id)
                      .where(DetailQueue.status == 'pending', BronzePosting.site == site, BronzePosting.payload.is_not(None))).all()
    return sorted(rows, key=lambda r: (r[1].payload.get('date_posted') or '', r[1].id), reverse=True)


def read_page(db, entry: DetailQueue, posting: BronzePosting, fetch_one) -> str:
    """Returns done, blocked, or empty (the page has no text, which retrying will not change)."""
    details, blocked = fetch_one(posting.source_id)
    if details.get('description'):
        posting.payload = {**posting.payload, **clean_row(details)}
        posting.processed = False
        entry.status, entry.done_at = 'done', datetime.now(timezone.utc)
    else:
        entry.attempts += 1
        entry.last_error = 'blocked' if blocked else 'no text on the page'
    db.commit()
    return 'done' if entry.status == 'done' else 'blocked' if blocked else 'empty'


def jobspy_fetcher():
    use_chrome_for_linkedin()
    from jobspy.linkedin import LinkedIn, create_session, headers
    from jobspy.model import ScraperInput, Site
    scraper = LinkedIn()
    scraper.scraper_input = ScraperInput(site_name=[Site.LINKEDIN])
    scraper.session = create_session(ChromeSession([], clear_cookies=True), scraper.scraper_input, headers)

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
