"""StepStone through the stepstone package: a search lists postings without text, the detail queue reads their pages."""
import logging
import math
import re

from .detail_queue import is_transient
from .rows import clean_row

log = logging.getLogger('app.scrape')
PAUSE_SECONDS = 3  # between any two requests to StepStone
NATIONWIDE = {'deutschland', 'deutschlandweit', 'bundesweit', 'home-office', 'homeoffice', 'remote'}
_client = None


def client():
    global _client
    if _client is None:
        from stepstone import Client
        _client = Client(pause=PAUSE_SECONDS)
    return _client


def search(term: str, location, hours_old: int, limit: int) -> list[dict]:
    if location.indeed_country != 'germany':
        raise ValueError(f'StepStone searches Germany only, not {location.name}')
    place = location.indeed_location or location.name
    jobs = client().search(term, place, radius_km=location.radius_km, max_results=limit, max_age_days=math.ceil(hours_old / 24))
    return [row(job, place) for job in jobs]


def fetch_one(source_id: str) -> tuple[dict, bool]:
    from stepstone import Blocked
    try:
        job = client().details(source_id.removeprefix('ss-'))
    except Blocked:
        return {}, True
    except Exception as e:  # one unreadable page must not stop the board's lane
        if is_transient(e):
            log.warning('StepStone page %s: %s, trying again later', source_id, e)
            return {}, True
        log.exception('StepStone page %s could not be read', source_id)
        return {}, False
    return {key: value for key, value in row(job).items() if key in ('description', 'job_type', 'contract_type')}, False


def row(job, searched: str | None = None) -> dict:
    """'66113 Saarbrücken' becomes 'Saarbrücken, Germany'. Of several towns the searched one wins, else the first."""
    towns = [re.sub(r'^\d{5}\s+', '', part.strip()) for part in (job.location or '').split(',')]
    towns = [town for town in towns if town and town.lower() not in NATIONWIDE]
    town = searched if searched in towns else towns[0] if towns else None
    return clean_row({'id': f'ss-{job.id}', 'job_url': job.url, 'title': job.title, 'company': job.company,
                      'location': f'{town}, Germany' if town else 'Germany', 'date_posted': job.date_posted,
                      'description': job.description, 'job_type': job.job_type, 'contract_type': job.contract_type})
