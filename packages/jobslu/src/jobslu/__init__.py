"""Searches jobs.lu and reads its job pages, slowly and with the TLS fingerprint and headers of Chrome."""
import random
import re
import time
from dataclasses import dataclass
from datetime import date, timedelta

from bs4 import BeautifulSoup
from curl_cffi import requests
from markdownify import markdownify

__all__ = ['REGIONS', 'Blocked', 'Client', 'Job', 'parse_job', 'parse_results']

BASE = 'https://en.jobs.lu'
REGIONS = {'luxembourg': 1, 'belgium': 2, 'rheinland-pfalz': 3, 'saarland': 4, 'lorraine': 5}
MONTHS = {name: number for number, name in enumerate(
    ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
HOURS = {'full time': 'fulltime', 'part time': 'parttime'}


class Blocked(Exception):
    """jobs.lu refused the request (403 or 429)."""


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
    job_type: str | None = None  # fulltime | parttime, as in JobSpy


class Client:
    """One browser-like session. Every request waits `pause` seconds (±25 %) after the previous one."""

    def __init__(self, pause: float = 3.0, impersonate: str = 'chrome', session=None):
        self.session = session or requests.Session(impersonate=impersonate)
        self.pause = pause
        self._ready = 0.0

    def search(self, keywords: str, region: str | None = None, max_results: int = 50, max_age_days: int | None = None,
               today: date | None = None) -> list[Job]:
        """Newest first. Stops at `max_results`, or at the first page without a job young enough."""
        today = today or date.today()
        jobs: list[Job] = []
        seen: set[str] = set()
        page = 1
        while len(jobs) < max_results:
            params = {'Keywords': keywords, 'hd_searchbutton': 'true', 'sort': 'Date', 'Page': page}
            if region:
                params['Regions'] = REGIONS[region]
            found = [job for job in parse_results(self._get('/Jobs.aspx', params, past_the_end_ok=True), today) if job.id not in seen]
            fresh = [job for job in found if max_age_days is None or job.date_posted is None
                     or (today - job.date_posted).days <= max_age_days]
            if not fresh:
                break
            jobs += fresh
            seen |= {job.id for job in found}
            page += 1
        return jobs[:max_results]

    def details(self, job_id: str) -> Job:
        return parse_job(self._get('/ApplyForJob.aspx', {'Id': job_id}), job_id)

    def _get(self, path: str, params: dict, past_the_end_ok: bool = False) -> str:
        time.sleep(max(0.0, self._ready - time.monotonic()))
        try:
            response = self.session.get(BASE + path, params=params, timeout=30)
        finally:
            self._ready = time.monotonic() + self.pause * random.uniform(0.75, 1.25)
        if response.status_code in (403, 429):
            raise Blocked(f'jobs.lu answered {response.status_code} for {path}')
        if past_the_end_ok and response.status_code == 404:  # a page number after the last one
            return ''
        response.raise_for_status()
        return response.text


def parse_results(html: str, today: date) -> list[Job]:
    jobs = []
    for item in BeautifulSoup(html, 'html.parser').select('article.job-list-item'):
        link = item.select_one('a.job-title')
        if link is None:
            continue
        job_id = (item.get('id') or '').removeprefix('job-id-') or re.sub(r'\D', '', link['href'].rsplit('=', 1)[-1])
        jobs.append(Job(id=job_id, url=f'{BASE}/ApplyForJob.aspx?Id={job_id}', title=_text(link),
                        company=_text(item.select_one('.recruiter-name') or item.select_one('.company .name')),
                        location=_text(item.select_one('.location')), date_posted=parse_age(_text(item.select_one('.date')), today)))
    return jobs


def parse_job(html: str, job_id: str) -> Job:
    soup = BeautifulSoup(html, 'html.parser')
    facts = {_text(dt).rstrip(':').lower(): _text(dt.find_next_sibling('dd')) for dt in soup.select('.job-details-header dt')}
    body = soup.select_one('.job-html-description') or soup.select_one('.job-description')
    return Job(id=job_id, url=f'{BASE}/ApplyForJob.aspx?Id={job_id}', title=_text(soup.select_one('h1.job-title')) or '',
               company=_text(soup.select_one('.company-name')), location=facts.get('location'),
               date_posted=_full_date(facts.get('last updated')),
               description=markdownify(str(body), heading_style='ATX').strip() if body else None,
               contract_type=facts.get('contract type'), job_type=HOURS.get((facts.get('hours') or '').lower()))


def parse_age(text: str | None, today: date) -> date | None:
    """'Today', '3 Days Ago', '15 Dec'. A day and month without year lie in the past."""
    text = (text or '').strip().lower()
    if text == 'today':
        return today
    if text == 'yesterday':
        return today - timedelta(days=1)
    if match := re.fullmatch(r'(\d+) (day|week)s? ago', text):
        return today - timedelta(days=int(match[1]) * (7 if match[2] == 'week' else 1))
    if (match := re.fullmatch(r'(\d{1,2}) ([a-z]{3})[a-z]*', text)) and match[2] in MONTHS:
        day = date(today.year, MONTHS[match[2]], int(match[1]))
        return day if day <= today else day.replace(year=today.year - 1)
    return None


def _full_date(text: str | None) -> date | None:
    match = re.fullmatch(r'(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4})', (text or '').strip())
    return date(int(match[3]), MONTHS[match[2].lower()], int(match[1])) if match and match[2].lower() in MONTHS else None


def _text(node) -> str | None:
    return re.sub(r'\s+', ' ', node.get_text(' ')).strip() or None if node else None
