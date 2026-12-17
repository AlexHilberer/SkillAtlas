"""Searches Moovijob (moovijob.com, Luxembourg) and reads its job pages, slowly and with the TLS fingerprint and headers of Chrome."""
import json
import random
import re
import time
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests
from markdownify import markdownify

__all__ = ['Blocked', 'Client', 'Job', 'parse_age', 'parse_job', 'parse_results']

BASE = 'https://en.moovijob.com'
OFFERS = f'{BASE}/job-offers/'
JOB_TYPES = {'FULL_TIME': 'fulltime', 'PART_TIME': 'parttime', 'CONTRACTOR': 'contract', 'TEMPORARY': 'temporary',
             'INTERN': 'internship'}
DAYS = {'h': 0, 'd': 1, 'w': 7, 'mo': 30, 'y': 365}


class Blocked(Exception):
    """Moovijob refused the request (403 or 429)."""


@dataclass
class Job:
    id: str  # the path of the job page, such as 'sogeti/data-engineer-a5483', which has no address by number
    url: str
    title: str
    company: str | None = None
    location: str | None = None
    date_posted: date | None = None
    description: str | None = None
    contract_type: str | None = None
    job_type: str | None = None  # fulltime, parttime, contract, temporary or internship, as in JobSpy
    country: str | None = None  # ISO code from the job page, Moovijob also lists jobs across the border


class Client:
    """One browser-like session. Every request waits `pause` seconds (±25 %) after the previous one."""

    def __init__(self, pause: float = 3.0, impersonate: str = 'chrome', session=None):
        self.session = session or requests.Session(impersonate=impersonate)
        self.pause = pause
        self._ready = 0.0

    def search(self, keywords: str, max_results: int = 50, max_age_days: int | None = None, today: date | None = None) -> list[Job]:
        """Newest first, after a few promoted jobs on the first page. Stops at the first page without a job young enough."""
        today = today or date.today()
        jobs: list[Job] = []
        seen: set[str] = set()
        page = 1
        while len(jobs) < max_results:
            found = [job for job in parse_results(self._get('/job-offers/jobs-luxembourg', {'q': keywords, 'page': page}), today)
                     if job.id not in seen]
            fresh = [job for job in found if max_age_days is None or job.date_posted is None
                     or (today - job.date_posted).days <= max_age_days]
            if not fresh:
                break
            jobs += fresh
            seen |= {job.id for job in found}
            page += 1
        return jobs[:max_results]

    def details(self, job_id: str) -> Job:
        """A job that is gone comes back without description."""
        return parse_job(self._get(f'/job-offers/{job_id}', {}, missing_ok=True), job_id)

    def _get(self, path: str, params: dict, missing_ok: bool = False) -> str:
        time.sleep(max(0.0, self._ready - time.monotonic()))
        try:
            response = self.session.get(BASE + path, params=params, timeout=30)
        finally:
            self._ready = time.monotonic() + self.pause * random.uniform(0.75, 1.25)
        if response.status_code in (403, 429):
            raise Blocked(f'Moovijob answered {response.status_code} for {path}')
        if missing_ok and response.status_code == 404:
            return ''
        response.raise_for_status()
        return response.text


def parse_results(html: str, today: date) -> list[Job]:
    """The result list only, not the carousel of featured jobs. The page holds the list twice, for phone and desktop."""
    jobs: dict[str, Job] = {}
    for card in BeautifulSoup(html, 'html.parser').select('.content-results a.card-job-offer-new[href]'):
        link = urlparse(card['href'])
        job_id = link.path.removeprefix('/job-offers/')
        if link.netloc not in ('', 'en.moovijob.com') or job_id == link.path or '..' in job_id:
            continue
        badges = [_text(badge) for badge in card.select('.badge.bg-primary-500, .badge.bg-primary-400')]
        jobs.setdefault(job_id, Job(id=job_id, url=OFFERS + job_id, title=_text(card.select_one('.card-job-offer-new-title')) or '',
                                    company=_text(card.select_one('.company-name')), location=badges[0] if badges else None,
                                    date_posted=parse_age(_text(card.select_one('.published_ago')), today),
                                    contract_type=', '.join(badges[1:]) or None))
    return list(jobs.values())


def parse_job(html: str, job_id: str) -> Job:
    """Reads the schema.org JobPosting that Moovijob puts on every job page."""
    soup = BeautifulSoup(html, 'html.parser')
    posting = next((data for script in soup.find_all('script', type='application/ld+json')
                    if isinstance(data := _json(script.string), dict) and data.get('@type') == 'JobPosting'), {})
    company = posting.get('hiringOrganization')
    kinds = posting.get('employmentType') or []
    address = ((posting.get('jobLocation') or {}).get('address') or {}) if isinstance(posting.get('jobLocation'), dict) else {}
    return Job(id=job_id, url=OFFERS + job_id, title=posting.get('title') or '',
               company=company.get('name') if isinstance(company, dict) else None, location=address.get('addressLocality'),
               country=address.get('addressCountry'), date_posted=_day(posting.get('datePosted')),
               description=markdownify(posting['description'], heading_style='ATX').strip() if posting.get('description') else None,
               job_type=', '.join(JOB_TYPES[kind] for kind in ([kinds] if isinstance(kinds, str) else kinds) if kind in JOB_TYPES) or None)


def parse_age(text: str | None, today: date) -> date | None:
    """'9h ago', '1d ago', '2w ago', '3mo ago'."""
    match = re.fullmatch(r'(\d+)\s*(h|d|w|mo|y)\w* ago', (text or '').strip().lower())
    return today - timedelta(days=int(match[1]) * DAYS[match[2]]) if match else None


def _text(node) -> str | None:
    return re.sub(r'\s+', ' ', node.get_text(' ')).strip() or None if node else None


def _json(text: str | None):
    """Job texts often hold raw line breaks, which strict JSON refuses; a block that still fails is skipped."""
    try:
        return json.loads(text or 'null', strict=False)
    except ValueError:
        return None


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text[:10]) if text else None
    except ValueError:
        return None
