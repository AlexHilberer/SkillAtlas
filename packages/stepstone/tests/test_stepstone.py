import json
from datetime import date
from types import SimpleNamespace

import pytest

import stepstone

TODAY = date(2026, 12, 17)


def item(job_id, section='main', posted='2026-12-16T09:14:51.223Z', location='Saarbrücken'):
    return {'id': job_id, 'section': section, 'title': f'Job {job_id}', 'companyName': 'Muster GmbH', 'location': location,
            'url': f'https://www.stepstone.de/stellenangebote--Job--{job_id}-inline.html?rltr=1_1', 'datePosted': posted}


def results(items, pages=1):
    state = {'searchResults': {'items': items, 'unifiedPagination': {'page': 1, 'pageCount': pages}}}
    return f'<script>window.__PRELOADED_STATE__["app-unifiedResultlist"] = {json.dumps(state)};</script>'


JOB_PAGE = '<script type="application/ld+json">' + json.dumps({
    '@context': 'https://schema.org', '@type': 'JobPosting', 'title': 'Data Engineer (m/w/d)', 'datePosted': '2026-12-06T19:03:25.03Z',
    'employmentType': ['FULL_TIME', 'PART_TIME'], 'hiringOrganization': {'@type': 'Organization', 'name': 'Muster GmbH'},
    'jobLocation': {'@type': 'Place', 'address': {'addressLocality': '66113 Saarbrücken', 'addressCountry': 'de'}},
    'description': '<h4>Aufgaben</h4><p>Wir bauen <b>Pipelines</b>.</p><ul><li>Python</li></ul>'}) + '</script>' \
    '<span data-at="metadata-contract-type">Feste Anstellung</span>'


class FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, params, timeout):
        self.calls.append((url, params))
        page = self.pages[len(self.calls) - 1]
        return SimpleNamespace(status_code=page if isinstance(page, int) else 200, text='' if isinstance(page, int) else page,
                               raise_for_status=lambda: None)


def test_results_page_keeps_only_the_matching_jobs():
    jobs, pages = stepstone.parse_results(results([item(1), item(2, 'regional', location='bundesweit'), item(3, 'semantic')], pages=4))
    assert pages == 4 and jobs == [stepstone.Job(id='1', url='https://www.stepstone.de/stellenangebote--Job--1-inline.html',
                                                 title='Job 1', company='Muster GmbH', location='Saarbrücken', date_posted=date(2026, 12, 16))]


def test_page_without_results_counts_as_blocked():
    with pytest.raises(stepstone.Blocked):
        stepstone.parse_results('<html>Please verify you are a human</html>')


def test_job_page_is_read():
    job = stepstone.parse_job(JOB_PAGE, '7')
    assert (job.title, job.company, job.location, job.date_posted) == ('Data Engineer (m/w/d)', 'Muster GmbH', '66113 Saarbrücken', date(2026, 12, 6))
    assert (job.contract_type, job.job_type) == ('Feste Anstellung', 'fulltime, parttime')
    assert '#### Aufgaben' in job.description and '**Pipelines**' in job.description and '* Python' in job.description


def test_gone_job_has_no_description():
    session = FakeSession([404])
    assert stepstone.Client(pause=0, session=session).details('7').description is None
    assert session.calls[0][0] == 'https://www.stepstone.de/stellenangebote--job--7-inline.html'


@pytest.mark.parametrize(('text', 'expected'), [('Saarbrücken', 'saarbruecken'), ('Landau in der Pfalz', 'landau-in-der-pfalz'),
                                                ('Power BI', 'power-bi'), ('Straße', 'strasse')])
def test_slug_matches_stepstone_addresses(text, expected):
    assert stepstone.slug(text) == expected


def test_search_pages_until_the_matching_jobs_end_and_drops_old_ones():
    pages = [results([item(1), item(2, posted='2026-12-01T00:00:00Z')], pages=3), results([item(3), item(4, 'semantic')], pages=3),
             results([item(5, 'semantic')], pages=3)]
    session = FakeSession(pages)
    jobs = stepstone.Client(pause=0, session=session).search('Data Engineer', 'Saarbrücken', radius_km=40, max_age_days=2, today=TODAY)
    assert [j.id for j in jobs] == ['1', '3'] and len(session.calls) == 3
    assert session.calls[0] == ('https://www.stepstone.de/jobs/data-engineer/in-saarbruecken', {'radius': 40, 'orderByField': 'date', 'page': 1})


def test_search_stops_at_the_last_page_and_the_limit():
    page = results([item(1), item(2)], pages=1)
    assert len(stepstone.Client(pause=0, session=FakeSession([page])).search('x', 'y', today=TODAY)) == 2
    assert len(stepstone.Client(pause=0, session=FakeSession([page])).search('x', 'y', max_results=1, today=TODAY)) == 1


def test_refusal_raises_blocked():
    with pytest.raises(stepstone.Blocked, match='403'):
        stepstone.Client(pause=0, session=FakeSession([403])).details('1')


def test_job_page_with_raw_line_breaks_or_odd_values_is_still_read():
    page = ('<script type="application/ld+json">{"@type": "JobPosting", "title": "A", "datePosted": "gestern",'
            ' "hiringOrganization": "Muster", "description": "<p>Zeile 1\nZeile 2</p>"}</script>'
            '<script type="application/ld+json">{broken</script>')
    job = stepstone.parse_job(page, '1')
    assert (job.title, job.company, job.date_posted, job.description) == ('A', None, None, 'Zeile 1\nZeile 2')


def test_search_stops_at_a_page_without_fresh_jobs():
    pages = [results([item(1, posted='2026-12-01T00:00:00Z')], pages=5)]
    session = FakeSession(pages)
    assert stepstone.Client(pause=0, session=session).search('x', 'y', max_age_days=2, today=TODAY) == [] and len(session.calls) == 1
