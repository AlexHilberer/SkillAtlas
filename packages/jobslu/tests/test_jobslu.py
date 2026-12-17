from datetime import date
from types import SimpleNamespace

import pytest

import jobslu

TODAY = date(2026, 12, 17)


def listing(job_id, title, age, location='Luxembourg', company='Muster S.A.'):
    return f"""<article class="job-list-item" id="job-id-{job_id}"><span class="date"> {age} </span>
      <span class="job"><h2><a href="https://en.jobs.lu/ApplyForJob.aspx?Id={job_id}" class="job-title">{title}</a></h2></span>
      <span class="company"><span class="name"><h3><a href="/x/" class="recruiter-name">{company}</a></h3></span></span>
      <span class="location">{location}</span></article>"""


JOB_PAGE = """<div class="job-details-header"><h1 class="job-title">Data Engineer (m/f)</h1>
  <div class="c1"><dl><dd class="company-name"> Muster S.A. </dd><dt>Location:</dt><dd>Kirchberg, Luxembourg</dd>
  <dt>Last updated:</dt><dd>16 December 2026</dd></dl></div>
  <div class="c2"><dl><dt>Contract Type:</dt><dd>Permanent</dd><dt>Hours:</dt><dd>Full Time</dd></dl></div></div>
  <div class="job-description"><h2>Job Description</h2><div class="inner-padding job-html-description">
  <p>We build <strong>pipelines</strong>.</p><ul><li>Python</li><li>SQL</li></ul></div></div>"""


@pytest.mark.parametrize(('text', 'expected'), [
    ('Today', TODAY), ('1 Day Ago', date(2026, 12, 16)), ('3 Days Ago', date(2026, 12, 14)), ('2 Weeks Ago', date(2026, 12, 3)),
    ('15 Dec', date(2026, 12, 15)), ('20 Dec', date(2025, 12, 20)), ('soon', None)])
def test_age_becomes_a_date(text, expected):
    assert jobslu.parse_age(text, TODAY) == expected


def test_results_page_is_read():
    [job] = jobslu.parse_results(listing(289588, 'Data Engineer', '1 Day Ago', 'Kirchberg, Luxembourg'), TODAY)
    assert job == jobslu.Job(id='289588', url='https://en.jobs.lu/ApplyForJob.aspx?Id=289588', title='Data Engineer',
                             company='Muster S.A.', location='Kirchberg, Luxembourg', date_posted=date(2026, 12, 16))


def test_job_page_is_read():
    job = jobslu.parse_job(JOB_PAGE, '1')
    assert (job.title, job.company, job.location, job.date_posted) == ('Data Engineer (m/f)', 'Muster S.A.', 'Kirchberg, Luxembourg', date(2026, 12, 16))
    assert (job.contract_type, job.job_type) == ('Permanent', 'fulltime')
    assert '**pipelines**' in job.description and '* Python' in job.description and 'Job Description' not in job.description


class FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, params, timeout):
        self.calls.append(params)
        page = self.pages[len(self.calls) - 1]
        return SimpleNamespace(status_code=page if isinstance(page, int) else 200, text='' if isinstance(page, int) else page,
                               raise_for_status=lambda: None)


def test_search_pages_until_the_jobs_are_too_old():
    pages = [listing(1, 'A', 'Today') + listing(2, 'B', '1 Day Ago'), listing(3, 'C', '2 Days Ago') + listing(4, 'D', '5 Days Ago'),
             listing(5, 'E', '6 Days Ago')]
    session = FakeSession(pages)
    jobs = jobslu.Client(pause=0, session=session).search('data engineer', region='luxembourg', max_age_days=2, today=TODAY)
    assert [j.id for j in jobs] == ['1', '2', '3'] and len(session.calls) == 3
    assert session.calls[0] == {'Keywords': 'data engineer', 'hd_searchbutton': 'true', 'sort': 'Date', 'Page': 1, 'Regions': 1}


def test_search_stops_at_a_repeated_page_the_limit_and_the_end():
    page = listing(1, 'A', 'Today') + listing(2, 'B', 'Today')
    assert len(jobslu.Client(pause=0, session=FakeSession([page, page])).search('x', today=TODAY)) == 2
    assert len(jobslu.Client(pause=0, session=FakeSession([page])).search('x', max_results=1, today=TODAY)) == 1
    assert len(jobslu.Client(pause=0, session=FakeSession([page, 404])).search('x', today=TODAY)) == 2, 'past the last page'


def test_refusal_raises_blocked():
    with pytest.raises(jobslu.Blocked, match='429'):
        jobslu.Client(pause=0, session=FakeSession([429])).details('1')
