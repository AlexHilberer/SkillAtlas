"""Searches StepStone (stepstone.de) and reads its job pages, slowly and with the TLS fingerprint and headers of Chrome."""
import json
import random
import re
import time
from dataclasses import dataclass
from datetime import date

from bs4 import BeautifulSoup
from curl_cffi import requests
from markdownify import markdownify

__all__ = ['Blocked', 'Client', 'Job', 'parse_job', 'parse_results', 'slug']

BASE = 'https://www.stepstone.de'
STATE = re.compile(r'window\.__PRELOADED_STATE__\["app-unifiedResultlist"\]\s*=\s*')
JOB_TYPES = {'FULL_TIME': 'fulltime', 'PART_TIME': 'parttime', 'CONTRACTOR': 'contract', 'TEMPORARY': 'temporary',
             'INTERN': 'internship'}
UMLAUTS = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})


class Blocked(Exception):
    """StepStone refused the request (403 or 429), or sent a page without its search results."""


@dataclass
class Job:
    id: str
    url: str
    title: str
    company: str | None = None
    location: str | None = None
    date_posted: date | None = None
    description: str | None = None
    contract_type: str | None = None
    job_type: str | None = None  # fulltime, parttime, contract, temporary or internship, as in JobSpy


class Client:
    """One browser-like session. Every request waits `pause` seconds (±25 %) after the previous one."""

    def __init__(self, pause: float = 3.0, impersonate: str = 'chrome', session=None):
        self.session = session or requests.Session(impersonate=impersonate)
        self.pause = pause
        self._ready = 0.0

    def search(self, keywords: str, place: str, radius_km: int = 30, max_results: int = 50, max_age_days: int | None = None,
               today: date | None = None) -> list[Job]:
        """Only the jobs that match the keywords within the radius, without the nationwide and related ones StepStone adds."""
        today = today or date.today()
        jobs: list[Job] = []
        page = 1
        while len(jobs) < max_results:
            html = self._get(f'/jobs/{slug(keywords)}/in-{slug(place)}', {'radius': radius_km, 'orderByField': 'date', 'page': page})
            found, pages = parse_results(html)
            fresh = [job for job in found if max_age_days is None or job.date_posted is None
                     or (today - job.date_posted).days <= max_age_days]
            jobs += fresh
            if not fresh or page >= pages:  # the matching jobs come first, the pages after them hold only the added ones
                break
            page += 1
        return jobs[:max_results]

    def details(self, job_id: str) -> Job:
        """A job that is gone comes back without description."""
        return parse_job(self._get(f'/stellenangebote--job--{job_id}-inline.html', {}, missing_ok=True), job_id)

    def _get(self, path: str, params: dict, missing_ok: bool = False) -> str:
        time.sleep(max(0.0, self._ready - time.monotonic()))
        try:
            response = self.session.get(BASE + path, params=params, timeout=30)
        finally:
            self._ready = time.monotonic() + self.pause * random.uniform(0.75, 1.25)
        if response.status_code in (403, 429):
            raise Blocked(f'StepStone answered {response.status_code} for {path}')
        if missing_ok and response.status_code == 404:
            return ''
        response.raise_for_status()
        return response.text


def parse_results(html: str) -> tuple[list[Job], int]:
    """The matching jobs of one results page, and the number of pages."""
    match = STATE.search(html)
    if match is None:
        raise Blocked('StepStone sent a page without search results')
    results = json.JSONDecoder().raw_decode(html, match.end())[0]['searchResults']
    jobs = [Job(id=str(item['id']), url=item['url'].split('?')[0], title=item['title'], company=item.get('companyName'),
                location=item.get('location'), date_posted=_day(item.get('datePosted')))
            for item in results['items'] if item.get('section') == 'main']
    return jobs, results['unifiedPagination']['pageCount']


def parse_job(html: str, job_id: str) -> Job:
    """Reads the schema.org JobPosting that StepStone puts on every job page."""
    soup = BeautifulSoup(html, 'html.parser')
    posting = next((data for script in soup.find_all('script', type='application/ld+json')
                    if isinstance(data := _json(script.string), dict) and data.get('@type') == 'JobPosting'), {})
    company = posting.get('hiringOrganization')
    contract = soup.select_one('[data-at="metadata-contract-type"]')
    kinds = posting.get('employmentType') or []
    address = ((posting.get('jobLocation') or {}).get('address') or {}) if isinstance(posting.get('jobLocation'), dict) else {}
    return Job(id=job_id, url=posting.get('url') or f'{BASE}/stellenangebote--job--{job_id}-inline.html',
               title=posting.get('title') or '', company=company.get('name') if isinstance(company, dict) else None,
               location=address.get('addressLocality'), date_posted=_day(posting.get('datePosted')),
               description=markdownify(posting['description'], heading_style='ATX').strip() if posting.get('description') else None,
               contract_type=contract.get_text(' ', strip=True) if contract else None,
               job_type=', '.join(JOB_TYPES[kind] for kind in ([kinds] if isinstance(kinds, str) else kinds) if kind in JOB_TYPES) or None)


def slug(text: str) -> str:
    """'Saarbrücken' becomes 'saarbruecken', 'Power BI' becomes 'power-bi', as in StepStone's own addresses."""
    return re.sub(r'[^a-z0-9]+', '-', text.lower().translate(UMLAUTS)).strip('-')


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text[:10]) if text else None
    except ValueError:
        return None


def _json(text: str | None):
    """Job texts often hold raw line breaks, which strict JSON refuses; a block that still fails is skipped."""
    try:
        return json.loads(text or 'null', strict=False)
    except ValueError:
        return None
