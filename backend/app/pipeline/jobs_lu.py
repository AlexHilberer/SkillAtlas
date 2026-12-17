"""jobs.lu through the jobslu package: a search lists postings without text, the detail queue reads their pages."""
import logging
import math
import re

from .detail_queue import is_transient
from .rows import clean_row

log = logging.getLogger('app.scrape')
PAUSE_SECONDS = 3  # between any two requests to jobs.lu
COUNTRIES = {'luxembourg': 'Luxembourg', 'saarland': 'Germany', 'rheinland-pfalz': 'Germany', 'belgium': 'Belgium', 'lorraine': 'France'}
_client = None


def client():
    global _client
    if _client is None:
        from jobslu import Client
        _client = Client(pause=PAUSE_SECONDS)
    return _client


def region(location) -> str:
    """jobs.lu filters by its own regions only, so a place maps to one by country or name."""
    for key in (location.indeed_country, location.name.lower()):
        if key in COUNTRIES:
            return key
    raise ValueError(f'jobs.lu has no region for {location.name}')


def search(term: str, location, hours_old: int, limit: int) -> list[dict]:
    area = region(location)
    jobs = client().search(term, region=area, max_results=limit, max_age_days=math.ceil(hours_old / 24))
    return [row(job, COUNTRIES[area]) for job in jobs]


def fetch_one(source_id: str) -> tuple[dict, bool]:
    from jobslu import Blocked
    try:
        job = client().details(source_id.removeprefix('jl-'))
    except Blocked:
        return {}, True
    except Exception as e:  # one unreadable page must not stop the board's lane
        if is_transient(e):
            log.warning('jobs.lu page %s: %s, trying again later', source_id, e)
            return {}, True
        log.exception('jobs.lu page %s could not be read', source_id)
        return {}, False
    return {key: value for key, value in row(job).items() if key in ('description', 'job_type', 'contract_type')}, False


def row(job, country: str | None = None) -> dict:
    """In the shape of a JobSpy row. 'Mamer (LU)' becomes 'Mamer, Luxembourg', which the place parser understands."""
    place = re.sub(r'\s*\([^)]*\)', '', job.location or '').strip() or None
    if place and country and ',' not in place and place != country:
        place = f'{place}, {country}'
    return clean_row({'id': f'jl-{job.id}', 'job_url': job.url, 'title': job.title, 'company': job.company, 'location': place,
                      'date_posted': job.date_posted, 'description': job.description, 'job_type': job.job_type,
                      'contract_type': job.contract_type})
