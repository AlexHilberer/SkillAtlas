import json
from datetime import date
from types import SimpleNamespace

import pytest

import moovijob

TODAY = date(2026, 12, 17)


def card(path, title, age, badges=('Bertrange', 'Permanent contract')):
    tags = ''.join(f'<small class="badge text-white bg-primary-{500 if i == 0 else 400}">{b}</small>' for i, b in enumerate(badges))
    return f"""<li><a class="card card-job-offer-new" data-id="1" href="https://en.moovijob.com/job-offers/{path}">
      <p class="card-job-offer-new-title">{title}</p><p class="company-name"><small>Muster S.A.</small></p>
      <div>{tags}<small class="badge text-white bg-secondary-600">Between 70k and 90k €</small></div>
      <div class="published_ago"><small> {age} </small></div></a></li>"""


def page(*cards, featured=''):
    """Like Moovijob: a carousel of featured jobs, then the result list twice, for phone and desktop."""
    listing = '<div class="col-lg-8 col-md-12 content-results"><ul>' + ''.join(cards) + '</ul></div>'
    return f'<div class="swiper-wrapper">{featured}</div>' + listing + listing


JOB_PAGE = '<script type="application/ld+json">' + json.dumps({
    '@context': 'https://schema.org', '@type': 'JobPosting', 'title': 'Data Engineer', 'datePosted': '2026-12-08T12:59:45+01:00',
    'employmentType': ['FULL_TIME'], 'hiringOrganization': {'@type': 'Organization', 'name': 'Muster S.A.'},
    'jobLocation': {'@type': 'Place', 'address': {'addressLocality': 'Bertrange', 'addressCountry': 'LU'}},
    'description': '<p>We build <strong>pipelines</strong>.</p><ul><li>Python</li></ul>'}) + '</script>'


class FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, params, timeout):
        self.calls.append((url, params))
        answer = self.pages[len(self.calls) - 1]
        return SimpleNamespace(status_code=answer if isinstance(answer, int) else 200, text='' if isinstance(answer, int) else answer,
                               raise_for_status=lambda: None)


@pytest.mark.parametrize(('text', 'expected'), [
    ('9h ago', TODAY), ('1d ago', date(2026, 12, 16)), ('2w ago', date(2026, 12, 3)), ('1mo ago', date(2026, 11, 17)), ('soon', None)])
def test_age_becomes_a_date(text, expected):
    assert moovijob.parse_age(text, TODAY) == expected


def test_results_page_skips_the_carousel_and_the_second_copy():
    jobs = moovijob.parse_results(page(card('muster/data-engineer-a1', 'Data Engineer', '1d ago'),
                                       featured=card('other/featured-z9', 'Featured', '1h ago')), TODAY)
    assert jobs == [moovijob.Job(id='muster/data-engineer-a1', url='https://en.moovijob.com/job-offers/muster/data-engineer-a1',
                                 title='Data Engineer', company='Muster S.A.', location='Bertrange', date_posted=date(2026, 12, 16),
                                 contract_type='Permanent contract')]


def test_job_page_is_read():
    job = moovijob.parse_job(JOB_PAGE, 'muster/data-engineer-a1')
    assert (job.title, job.company, job.location, job.date_posted, job.job_type) == (
        'Data Engineer', 'Muster S.A.', 'Bertrange', date(2026, 12, 8), 'fulltime')
    assert '**pipelines**' in job.description and '* Python' in job.description


def test_search_pages_until_the_jobs_are_too_old():
    pages = [page(card('a/old-promoted', 'Promoted', '2w ago'), card('a/one', 'A', '9h ago')),
             page(card('a/two', 'B', '2d ago'), card('a/three', 'C', '1w ago')), page(card('a/four', 'D', '2w ago'))]
    session = FakeSession(pages)
    jobs = moovijob.Client(pause=0, session=session).search('data engineer', max_age_days=2, today=TODAY)
    assert [j.id for j in jobs] == ['a/one', 'a/two'] and len(session.calls) == 3
    assert session.calls[0] == ('https://en.moovijob.com/job-offers/jobs-luxembourg', {'q': 'data engineer', 'page': 1})


def test_search_stops_past_the_last_page_and_at_the_limit():
    first = page(card('a/one', 'A', '1h ago'), card('a/two', 'B', '1h ago'))
    assert len(moovijob.Client(pause=0, session=FakeSession([first, page()])).search('x', today=TODAY)) == 2
    assert len(moovijob.Client(pause=0, session=FakeSession([first])).search('x', max_results=1, today=TODAY)) == 1


def test_gone_job_has_no_description_and_refusal_raises_blocked():
    assert moovijob.Client(pause=0, session=FakeSession([404])).details('a/one').description is None
    with pytest.raises(moovijob.Blocked, match='429'):
        moovijob.Client(pause=0, session=FakeSession([429])).details('a/one')


def test_links_to_other_hosts_or_paths_are_skipped():
    html = page(card('a/one', 'A', '1h ago')).replace('https://en.moovijob.com/job-offers/a/one', 'https://evil.example/job-offers/a/one') \
        + page(card('../admin', 'B', '1h ago')) + page(card('a/two', 'C', '1h ago')).replace('/job-offers/a/two', '/company/a')
    assert moovijob.parse_results(html, TODAY) == []


def test_job_page_gives_the_country_and_survives_raw_line_breaks():
    job = moovijob.parse_job(JOB_PAGE.replace('<ul>', '\n<ul>').replace('"LU"', '"FR"'), 'a/one')
    assert job.country == 'FR' and '* Python' in job.description
