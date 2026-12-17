"""Moovijob through the moovijob package: a search lists postings without text, the detail queue reads their pages."""
import logging
import math

from .detail_queue import is_transient
from .rows import clean_row

log = logging.getLogger('app.scrape')
PAUSE_SECONDS = 3  # between any two requests to Moovijob
COUNTRIES = {'LU': 'Luxembourg', 'FR': 'France', 'BE': 'Belgium', 'DE': 'Germany'}
_client = None


def client():
    global _client
    if _client is None:
        from moovijob import Client
        _client = Client(pause=PAUSE_SECONDS)
    return _client


def search(term: str, location, hours_old: int, limit: int) -> list[dict]:
    if location.indeed_country != 'luxembourg':
        raise ValueError(f'Moovijob searches Luxembourg only, not {location.name}')
    return [row(job) for job in client().search(term, max_results=limit, max_age_days=math.ceil(hours_old / 24))]


def fetch_one(source_id: str) -> tuple[dict, bool]:
    from moovijob import Blocked
    try:
        job = client().details(source_id.removeprefix('mj-'))
    except Blocked:
        return {}, True
    except Exception as e:  # one unreadable page must not stop the board's lane
        if is_transient(e):
            log.warning('Moovijob page %s: %s, trying again later', source_id, e)
            return {}, True
        log.exception('Moovijob page %s could not be read', source_id)
        return {}, False
    details = {key: value for key, value in row(job).items() if key in ('description', 'job_type', 'contract_type')}
    if job.location and job.country in COUNTRIES:  # the result list names the town only, the page also its country
        details['location'] = f'{job.location}, {COUNTRIES[job.country]}'
    return details, False


def row(job) -> dict:
    """'LUXEMBOURG' and 'Luxembourg, Esch-sur-Alzette' become 'Luxembourg' and 'Esch-sur-Alzette, Luxembourg'."""
    towns = [part.strip() for part in (job.location or '').split(',') if part.strip() and part.strip().lower() != 'luxembourg']
    return clean_row({'id': f'mj-{job.id}', 'job_url': job.url, 'title': job.title, 'company': job.company,
                      'location': f'{towns[0]}, Luxembourg' if towns else 'Luxembourg', 'date_posted': job.date_posted,
                      'description': job.description, 'job_type': job.job_type, 'contract_type': job.contract_type})
