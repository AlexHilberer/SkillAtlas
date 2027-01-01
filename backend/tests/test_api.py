from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.models import City, Company, DuplicateCandidate, Posting, PostingCity, PostingSkill, Run, SearchLocation, SearchRole, Skill, SkillDecision
from app.pipeline import run as daily
from app.pipeline import scrape
from app.taxonomy import find_skill
from tests.fixtures.postings import ENGLISH, payload
from tests.test_learning import fake  # noqa: F401


@pytest.fixture
def client(db, fake):  # noqa: F811
    fake.rows = [payload(), payload(2, title='Senior DevOps Engineer', company='Beispiel AG', description=ENGLISH,
                                    location='Luxembourg, L0L, Luxembourg')]
    daily.run_daily(get_settings())
    db.expire_all()
    from app.main import app
    with TestClient(app, headers={'X-Requested-With': 'SkillAtlas'}) as c:
        yield c



def _qualify_for_everything(db):
    """The top 5 shows only jobs I qualify or nearly qualify for."""
    from app.models import Profile, ProfileSkill
    db.execute(insert(ProfileSkill).from_select(['skill_id'], select(PostingSkill.skill_id).distinct()).on_conflict_do_nothing())
    profile = db.get(Profile, 1)
    profile.languages, profile.years_experience, profile.education = {'de': 'C2', 'en': 'C2', 'fr': 'C2'}, 10, 'phd'
    db.commit()


def test_writes_need_the_header(client):
    assert client.post('/api/profile/skills', json={'name': 'x'}, headers={'X-Requested-With': ''}).status_code == 403


def test_status_shows_failed_sites(client, db, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([], 'blocked') if site == 'linkedin' else ([], None))
    daily.run_daily(get_settings())
    run = client.get('/api/status').json()['run']
    db.add(Run(status='ok', finished_at=datetime.now(timezone.utc)))
    db.commit()
    assert client.get('/api/status').json()['run'] == run, 'a run without searches hides the blocked one'
    assert run['status'] == 'partial' and len(run['sites']['linkedin']['problems']) == db.scalar(select(func.count(SearchRole.id))) * db.scalar(select(func.count(SearchLocation.id))) and not run['sites']['indeed']['problems']


def test_overview_counts_every_day_and_places_cities(client, db):
    first = db.scalar(select(Posting).order_by(Posting.id))
    first.date_posted = date.today() - timedelta(days=3)
    db.commit()
    data = client.get('/api/overview').json()
    assert len(data['daily']) == 30 and [d['jobs'] for d in data['daily'][-4:]] == [1, 0, 0, 1]
    assert {c['name']: round(c['lat']) for c in data['cities']} == {'Saarbrücken': 49, 'Luxembourg': 50}
    db.execute(update(City).where(City.name == 'Saarbrücken').values(lat=49.44, lon=7.77))  # where Kaiserslautern is
    db.commit()
    moved = client.get('/api/overview').json()
    assert [c['name'] for c in moved['cities']] == ['Luxembourg'] and moved['without_place'] == data['without_place'] + 1, 'off the map'
    assert 'AWS' in [p['name'] for p in data['platforms']] and 'AWS' not in [s['name'] for s in data['skills']]
    names = {k: {s['name'] for s in data[k]} for k in ('skills', 'tools', 'methods')}
    assert 'Python' in names['tools'] and 'Python' not in names['skills'] | names['methods']
    assert not names['skills'] & names['tools'] and not names['tools'] & names['methods']


def test_deepdive_separates_technical_and_general_skills(client):
    data = client.get('/api/deepdive', params={'cities': [c['id'] for c in client.get('/api/filters').json()['cities'] if c['country'] == 'Germany']}).json()
    names = {s['name']: s for s in data['skills']}
    assert data['total'] == 1 and names['Python']['required'] == 1 and 'Ansible' not in names
    assert [i['jobs'] for i in data['language_sets']['items'] if 'de' in i['name']] == [1]
    assert client.get('/api/deepdive', params={'skills': [names['Databricks']['id']]}).json()['total'] == 1


def test_several_industries_can_be_chosen(client, db):
    a, b = db.scalars(select(Company).order_by(Company.id))
    a.industry, b.industry = 'Automotive', None
    db.commit()
    total = lambda *names: client.get('/api/jobs', params={'industries': names}).json()['total']  # noqa: E731
    assert [total(), total('Automotive'), total('none'), total('Automotive', 'none'), total('Legal')] == [2, 1, 1, 2, 0]
    _qualify_for_everything(db)
    assert len(client.get('/api/recommendations', params={'industries': ['Automotive']}).json()) == 1


def test_jobs_can_be_filtered_by_job_board(client, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: ([payload(7, site='linkedin')] if site == 'linkedin' else [], None))
    daily.run_daily(get_settings())
    assert {s['name']: s['jobs'] for s in client.get('/api/filters').json()['sites']} == {'indeed': 2, 'linkedin': 1}
    total = lambda *names: client.get('/api/jobs', params={'sites': names}).json()['total']  # noqa: E731
    assert [total('indeed'), total('linkedin'), total('indeed', 'linkedin')] == [2, 1, 2]


def test_retired_job_stays_retired_and_leaves_only_the_recommendations(client, db):
    _qualify_for_everything(db)
    job = client.get('/api/recommendations').json()[0]
    assert client.post(f'/api/jobs/{job["id"]}/retire').json()['status'] == 'retired'
    daily.run_daily(get_settings())
    assert job['id'] not in [j['id'] for j in client.get('/api/recommendations').json()]
    assert client.get('/api/overview').json()['kpis']['jobs'] == 2
    assert client.post(f'/api/jobs/{job["id"]}/reopen').json()['status'] == 'open'


def test_a_job_marked_as_uninteresting_is_not_recommended_but_stays_in_the_list(client, db):
    _qualify_for_everything(db)
    job = client.get('/api/recommendations').json()[0]
    assert client.post(f'/api/jobs/{job["id"]}/dismiss').json()['dismissed'] is True
    assert job['id'] not in [j['id'] for j in client.get('/api/recommendations').json()]
    listed = {j['id']: j for j in client.get('/api/jobs').json()['jobs']}
    assert listed[job['id']]['dismissed'] is True and client.get('/api/overview').json()['kpis']['jobs'] == 2
    assert list(listed)[-1] == job['id'], 'it sorts after the jobs that are still interesting'
    assert client.post(f'/api/jobs/{job["id"]}/dismiss').status_code == 200, 'marking twice is harmless'
    assert client.post(f'/api/jobs/{job["id"]}/undismiss').json()['dismissed'] is False
    assert job['id'] in [j['id'] for j in client.get('/api/recommendations').json()]


def test_job_goes_offline_30_days_after_it_was_last_seen(client, db):
    posting = db.scalar(select(Posting).order_by(Posting.id))
    posting.last_seen = datetime.now(timezone.utc) - timedelta(days=31)
    db.commit()
    assert client.get(f'/api/jobs/{posting.id}').json()['status'] == 'offline'
    _qualify_for_everything(db)
    assert posting.id in [j['id'] for j in client.get('/api/recommendations').json()], 'only a job marked by hand leaves them'


def test_adding_my_skills_changes_the_qualification(client):
    def job():
        return client.get('/api/jobs', params={'cities': [c['id'] for c in client.get('/api/filters').json()['cities'] if c['country'] == 'Germany']}).json()['jobs'][0]
    assert job()['qualification'] == 'not_yet' and 'Python' in job()['missing']
    client.put('/api/profile', json={'years_experience': 5, 'education': 'master', 'languages': {'de': 'C2', 'en': 'C1'}})
    client.post('/api/profile/skills', json={'name': 'python'})
    assert 'SQL' in [g['name'] for g in client.get('/api/deepdive').json()['gaps']]
    client.post('/api/profile/skills', json={'name': 'SQL'})
    assert job()['qualification'] == 'qualified' and set(job()['matched']) == {'Python', 'SQL'}


def test_unknown_skill_of_mine_is_found_in_stored_jobs_after_the_next_run(client, db):
    profile = client.post('/api/profile/skills', json={'name': 'Fachinformatiker', 'kind': 'soft'}).json()
    assert profile['skills'][0]['jobs'] == 0
    daily.run_daily(get_settings())
    assert client.get('/api/profile').json()['skills'][0]['jobs'] == 1


def test_profile_rejects_invalid_levels(client):
    assert client.put('/api/profile', json={'languages': {'de': 'fluent'}}).status_code == 422


def test_job_detail_and_company_override(client, db):
    job = client.get('/api/jobs', params={'q': 'muster'}).json()['jobs'][0]
    detail = client.get(f'/api/jobs/{job["id"]}').json()
    assert detail['text'] and detail['sources'][0]['url'].startswith('https://') and detail['cities'] == ['Saarbrücken']
    url = f'/api/companies/{job["company_id"]}'
    assert client.put(url, json={'industry': 'Nonsense'}).status_code == 422
    assert client.put(url, json={'website': 'javascript:alert(1)'}).status_code == 422
    saved = client.put(url, json={'industry': 'Automotive', 'address': 'Teststr. 1'}).json()
    assert (saved['industry'], saved['industry_source'], saved['address']) == ('Automotive', 'manual', 'Teststr. 1')
    assert client.put(url, json={'industry': ''}).json()['industry'] == 'Insurance'


def test_companies_and_jobs_can_be_merged(client, db):
    a, b = db.scalars(select(Company.id).order_by(Company.id)).all()
    assert client.post(f'/api/companies/{a}/merge/{a}').status_code == 422
    client.post(f'/api/companies/{a}/merge/{b}')
    assert [c['jobs'] for c in client.get('/api/companies').json()['companies']] == [2]
    x, y = db.scalars(select(Posting.id).order_by(Posting.id)).all()
    client.post(f'/api/jobs/{x}/merge/{y}')
    assert client.get('/api/jobs').json()['total'] == 1 and client.get(f'/api/jobs/{y}').status_code == 404


def test_review_accepts_and_rejects(client, db):
    db.add(SkillDecision(term='c/d', display='C/D', verdict='skill', target='C/D', kind='tool', confidence=.5, postings=3,
                         status='pending', decided_by='llm'))
    ids = db.scalars(select(Posting.id).order_by(Posting.id)).all()
    db.add(DuplicateCandidate(posting_a=ids[0], posting_b=ids[1], text_similarity=.6))
    db.commit()
    assert len(client.get('/api/review').json()['duplicates']) == 1
    client.post(f'/api/duplicates/{ids[0]}/{ids[1]}/different')
    result = client.post('/api/decisions/c/d/accept', json={'target': 'CeeDee', 'kind': 'tool'}).json()
    assert result['pending'] == result['duplicates'] == [] and find_skill(db, 'c/d').name == 'CeeDee'
    client.post('/api/decisions/c/d/reject')
    db.expire_all()
    assert find_skill(db, 'c/d') is None


def test_review_cases_come_with_a_recommendation_and_links_to_the_ads(client, db):
    ids = db.scalars(select(Posting.id).order_by(Posting.id)).all()
    db.add(DuplicateCandidate(posting_a=ids[0], posting_b=ids[1], text_similarity=.6, cosine=.5))
    db.commit()
    [pair] = client.get('/api/review').json()['duplicates']
    assert pair['hint']['action'] == 'unsure' and pair['sources_a'][0]['url'].startswith('https://') and pair['sources_b']
    assert isinstance(pair['same_company'], bool)


def test_a_term_comes_with_the_ads_that_contain_it(client, db):
    db.add(SkillDecision(term='terraform', display='Terraform', verdict='skill', target='Terraform', kind='tool', confidence=.8, postings=1,
                         status='pending', decided_by='llm'))
    db.commit()
    examples = client.get('/api/decisions/terraform/examples').json()
    assert 1 <= len(examples) <= 4
    example = examples[0]
    assert example['match'] == 'Terraform' and example['before'] and example['sources']
    assert client.get('/api/decisions/unknown/examples').status_code == 404


def test_a_title_comes_with_its_jobs(client, db):
    key = db.scalar(select(Posting.title_key).order_by(Posting.id))
    from app.models import TitleDecision
    db.merge(TitleDecision(title_key=key, title='Data Engineer', on_topic=False, confidence=.9, decided_by='llm'))
    db.commit()
    [job] = client.get(f'/api/titles/{key}/jobs').json()
    assert job['start'] and job['sources'] and client.get('/api/titles/none/jobs').status_code == 404


def test_searches_are_editable(client):
    assert client.post('/api/searches/roles', json={'term': 'Data Engineer'}).status_code == 409
    roles = client.post('/api/searches/roles', json={'term': 'Cloud Architect'}).json()['roles']
    assert roles[-1]['term'] == 'Cloud Architect' and roles[-1]['sites'] == ['linkedin', 'indeed', 'glassdoor', 'jobslu', 'stepstone', 'moovijob']
    chosen = client.put(f'/api/searches/roles/{roles[-1]["id"]}', json={'term': 'Cloud Architect', 'sites': ['indeed']}).json()['roles']
    assert chosen[-1]['sites'] == ['indeed']
    assert client.put(f'/api/searches/roles/{roles[-1]["id"]}', json={'term': 'Cloud Architect', 'sites': []}).status_code == 422
    assert len(client.delete(f'/api/searches/roles/{roles[-1]["id"]}').json()['roles']) == len(roles) - 1


def test_filter_by_search_controls_both_pages(client, fake, db, monkeypatch):  # noqa: F811
    from app.models import PostingSearch
    ai = payload(3, title='AI Engineer', description=ENGLISH)
    ads = {('Saarland', 'Data Engineer'): [payload()], ('Saarland', 'AI Engineer'): [ai], ('Luxembourg', 'AI Engineer'): [payload(), ai]}
    db.query(PostingSearch).delete()
    db.commit()
    monkeypatch.setattr(scrape, 'fetch', lambda site, term, place, *a: (ads.get((place.name, term), []) if site == 'indeed' else [], None))
    daily.run_daily(get_settings())
    found = [(s['place'], s['term'], s['jobs']) for s in client.get('/api/filters').json()['searches']]
    assert found == [('Saarland', 'AI Engineer', 1), ('Saarland', 'Data Engineer', 1), ('Luxembourg', 'AI Engineer', 2), (None, None, 1)], 'grouped by place'

    def totals(*terms):
        params = {'searches': terms}
        overview = client.get('/api/overview', params=params).json()
        assert overview['kpis']['jobs'] == sum(d['jobs'] for d in overview['daily']) == sum(len(c['ages']) for c in overview['cities'])
        return overview['kpis']['jobs'], client.get('/api/jobs', params=params).json()['total'], client.get('/api/deepdive', params=params).json()['total']
    assert totals('Saarland / Data Engineer') == (1, 1, 1) and totals('Luxembourg / AI Engineer') == (2, 2, 2)
    assert totals('Saarland / AI Engineer') == (1, 1, 1), 'the same term at another place is another search'
    assert totals('Saarland / Data Engineer', 'Saarland / AI Engineer') == (2, 2, 2) and totals('none') == (1, 1, 1) and totals() == (3, 3, 3)
    _qualify_for_everything(db)
    assert len(client.get('/api/recommendations', params={'searches': 'Saarland / Data Engineer'}).json()) == 1


def test_overview_follows_the_period(client, db):
    db.scalar(select(Posting).order_by(Posting.id)).date_posted = date.today() - timedelta(days=10)
    cities = db.scalars(select(City.id)).all()
    db.execute(insert(PostingCity).values([(p, c) for p in db.scalars(select(Posting.id)) for c in cities]).on_conflict_do_nothing())
    db.commit()
    assert all(len(c['ages']) == 2 and c['ages'][0] < c['ages'][1] == 10 for c in client.get('/api/overview').json()['cities']), 'newest first'
    data = client.get('/api/overview', params={'days': 7}).json()
    assert len(data['daily']) == 7 and data['kpis']['jobs'] == 1
    assert (data['kpis']['week'], data['kpis']['week_before']) == (1, 1)


def test_history_reaches_back_ten_years(client, db):
    old = db.scalar(select(Posting).order_by(Posting.id))
    old.date_posted = date.today() - timedelta(days=365 * 6)
    db.commit()
    data = client.get('/api/history').json()
    months = (date.today().year - old.date_posted.year) * 12 + date.today().month - old.date_posted.month + 1
    assert data['step'] == 'month' and len(data['points']) == months, 'starts with the first job'
    assert [p['jobs'] for p in data['points'] if p['date'] == old.date_posted.replace(day=1).isoformat()] == [1]
    total = lambda **q: sum(p['jobs'] for p in client.get('/api/history', params=q).json()['points'])  # noqa: E731
    cities = [c['id'] for c in client.get('/api/filters').json()['cities']]
    assert total() == 2 and total(years=1) == 1 and total(days=7) == 2 and total(cities=cities) == 2 and total(cities=cities[:1]) == 1
    assert total(searches=['Saarland / Data Engineer']) == 2 and total(searches=['none']) == 0


def test_several_skills_match_jobs_with_any_of_them(client):
    ids = {s['name']: s['id'] for s in client.get('/api/filters').json()['skills']}
    total = lambda *names: client.get('/api/jobs', params={'skills': [ids[n] for n in names]}).json()['total']  # noqa: E731
    assert total('Databricks') == 1 and total('Databricks', 'Python') >= 1 and total(*ids) == 2


def test_language_filter_hides_jobs_that_need_another_language(client, db):
    from app.models import PostingLanguage
    german, english = db.scalars(select(Posting).order_by(Posting.id))
    db.query(PostingLanguage).delete()
    db.add_all([PostingLanguage(posting_id=german.id, language='de', level='C1', importance='required'),
                PostingLanguage(posting_id=german.id, language='fr', level=None, importance='preferred'),
                PostingLanguage(posting_id=english.id, language='en', level='C1', importance='required'),
                PostingLanguage(posting_id=english.id, language='fr', level='B2', importance='alternative'),
                PostingLanguage(posting_id=english.id, language='de', level='B2', importance='alternative')])
    db.commit()
    total = lambda *names: client.get('/api/jobs', params={'languages': names}).json()['total']  # noqa: E731
    assert [total(), total('de'), total('en'), total('en', 'fr'), total('de', 'en'), total('lb')] == [2, 1, 0, 1, 2, 0]


@pytest.fixture
def select_in_charts(client, db):
    """Two jobs: German in Automotive, English in Finance. Returns the values of one chart for a selection."""
    a, b = db.scalars(select(Company).order_by(Company.id))
    a.industry, b.industry = 'Automotive', 'Finance'
    db.commit()

    def read(chart: str | None = None, **selection):
        data = client.get('/api/deepdive', params=selection).json()
        return {i['name']: (i['jobs'], i['base']) for i in data[chart]['items']} if chart else data
    return read


def test_a_chart_ignores_its_own_selection_and_follows_the_others(select_in_charts):
    assert select_in_charts('industries', s_industries='Automotive') == {'Automotive': (1, 1), 'Finance': (1, 1)}
    assert select_in_charts('language_sets', s_industries='Finance')['de+en'] == (0, 1)
    assert select_in_charts('industries', s_language_sets='de+en') == {'Automotive': (1, 1), 'Finance': (0, 1)}
    assert select_in_charts('industries', s_language_sets='de+en', s_industries='Finance') == {'Automotive': (1, 1), 'Finance': (0, 1)}
    flow = select_in_charts(s_industries='Automotive')['flow']
    assert {f['industry']: (f['jobs'], f['base']) for f in flow} == {'Automotive': (1, 1), 'Finance': (0, 1)}


def test_chart_values_widen_and_skills_narrow_the_selection(client, select_in_charts):
    assert select_in_charts(s_industries=['Automotive', 'Finance'])['total'] == 2
    data = select_in_charts()
    ids = {s['name']: s['id'] for s in data['skills']}
    assert data['total'] == data['base_total'] == 2
    both, one = select_in_charts(s_skills=[ids['Databricks'], ids['AWS']]), select_in_charts(s_skills=ids['AWS'])
    assert (both['total'], one['total'], one['base_total']) == (0, 1, 2)
    assert {s['id']: s['base'] for s in one['skills']} == {s['id']: s['jobs'] for s in data['skills']}
    assert client.get('/api/jobs', params={'s_skills': ids['AWS']}).json()['total'] == 1


def test_values_that_are_not_stated_can_be_selected(client, db, select_in_charts):
    first, second = db.scalars(select(Posting).order_by(Posting.id))
    first.education, second.education = None, 'master'
    db.commit()
    assert select_in_charts('education')['none'] == (1, 1)
    assert select_in_charts(s_education='none')['total'] == client.get('/api/jobs', params={'s_education': 'none'}).json()['total'] == 1


def test_filter_and_selection_work_together(client, select_in_charts):
    data = select_in_charts(industries='Finance', s_language_sets='de+en')
    assert (data['total'], data['base_total']) == (0, 1)


def test_history_span_replaces_the_period(client, db, select_in_charts):
    old = db.scalar(select(Posting).order_by(Posting.id))
    old.date_posted = date.today() - timedelta(days=700)
    db.commit()
    span = {'s_from': (old.date_posted - timedelta(days=5)).isoformat(), 's_to': (old.date_posted + timedelta(days=5)).isoformat()}
    assert select_in_charts()['total'] == 1 and select_in_charts(**span)['total'] == 1
    assert client.get('/api/jobs', params=span).json()['jobs'][0]['id'] == old.id
    points = client.get('/api/history', params=span | {'s_industries': 'Finance'}).json()['points']
    assert (sum(p['jobs'] for p in points), sum(p['base'] for p in points)) == (1, 2)


def test_a_language_combination_matches_exactly(client, select_in_charts):
    sets = select_in_charts('language_sets')
    assert set(sets) == {'de+en', 'en+de/fr'}
    assert select_in_charts(s_language_sets='en+de/fr')['total'] == 1 and select_in_charts(s_language_sets='de')['total'] == 0
    assert select_in_charts('language_sets', s_language_sets='en+de/fr') == sets
    assert client.get('/api/jobs', params={'s_language_sets': 'en+de/fr'}).json()['total'] == 1


def test_job_types_and_companies_can_be_selected(client, db, select_in_charts):
    first, second = db.scalars(select(Posting).order_by(Posting.id))
    first.job_type, second.job_type = 'ai', 'cloud'
    db.commit()
    assert select_in_charts('job_types', s_job_types='ai') == {'ai': (1, 1), 'cloud': (1, 1)}
    assert select_in_charts('job_types', s_companies=second.company_id) == {'ai': (0, 1), 'cloud': (1, 1)}
    assert [j['id'] for j in client.get('/api/jobs', params={'s_job_types': 'cloud'}).json()['jobs']] == [second.id]
    trends = client.get('/api/trends', params={'s_job_types': 'ai'}).json()
    assert {t['key']: t['total'] for t in trends['job_types']} == {'ai': 1, 'cloud': 1}
    assert [(c['key'], c['total']) for c in trends['companies']] == [(first.company_id, 1)]
    assert all(len(t['jobs']) == len(trends['dates']) and sum(t['jobs']) == t['total'] for t in trends['job_types'])


def _many_jobs(db, specs):
    """Adds jobs as (level, days ago, skills)."""
    from app.models import PostingSkill
    for level, days, names in specs:
        p = Posting(title='x', title_key='x', seniority=level, date_posted=date.today() - timedelta(days=days), extracted_version=1,
                    first_seen=datetime.now(timezone.utc), last_seen=datetime.now(timezone.utc))
        db.add(p)
        db.flush()
        db.add_all(PostingSkill(posting_id=p.id, skill_id=find_skill(db, n).id, importance='required', dictionary_version=1) for n in names)
    db.commit()


def test_level_gap_compares_juniors_with_seniors(client, db):
    db.query(Posting).delete()
    _many_jobs(db, [('junior', 1, ['Git', 'SQL'])] * 8 + [('intern', 1, ['Git'])] * 2 + [('lead', 1, ['SQL', 'Kafka'])] * 10 + [(None, 1, ['Git'])] * 5)
    gap = client.get('/api/deepdive', params={'s_levels': 'senior', 's_skills': find_skill(db, 'Kafka').id}).json()['level_gap']
    skills = {k['name']: (k['junior'], k['senior'], k['clear']) for k in gap['skills']}
    assert (gap['junior'], gap['senior'], gap['total']) == (10, 10, 25), 'its own levels and skills do not narrow it'
    assert skills['Git'] == (10, 0, True) and skills['SQL'] == (8, 10, False)


def test_pairs_start_from_the_selected_skill(client, db):
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Terraform', 'Ansible'])] * 6 + [(None, 1, ['Python'])] * 6)
    ids = {n: find_skill(db, n).id for n in ('Terraform', 'Ansible', 'Python')}
    [pair] = client.get('/api/deepdive').json()['pairs']
    assert {pair['a'], pair['b']} == {ids['Terraform'], ids['Ansible']} and (pair['jobs'], pair['a_jobs'], pair['b_jobs'], pair['total']) == (6, 6, 6, 12)
    [pair] = client.get('/api/deepdive', params={'s_skills': ids['Ansible']}).json()['pairs']
    assert (pair['a'], pair['b'], pair['total']) == (ids['Ansible'], ids['Terraform'], 12)
    assert client.get('/api/deepdive', params={'s_skills': ids['Python']}).json()['pairs'] == []


def test_pairs_of_several_skills_count_jobs_that_name_all_of_them(client, db):
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Terraform', 'Ansible', 'Git'])] * 5 + [(None, 1, ['Terraform', 'Python'])] * 6 + [(None, 1, ['SQL'])] * 6)
    chosen = [find_skill(db, n).id for n in ('Terraform', 'Ansible')]
    [pair] = client.get('/api/deepdive', params={'s_skills': chosen}).json()['pairs']
    assert (pair['a_name'], pair['a_jobs'], pair['b_name'], pair['jobs'], pair['total']) == ('Ansible and Terraform', 5, 'Git', 5, 17)


def test_a_single_alternative_language_is_not_needed(client, db, select_in_charts):
    from app.models import PostingLanguage
    db.query(PostingLanguage).filter_by(importance='alternative', language='fr').delete()
    db.commit()
    assert set(select_in_charts('language_sets')) == {'de+en', 'en'}


def test_experience_against_the_level_ranks_and_labels_jobs(client, db):
    db.query(Posting).delete()
    skills = ['Python', 'SQL', 'Git']
    _many_jobs(db, [('intern', 1, skills), ('junior', 2, skills), ('senior', 3, skills)])
    for name in skills:
        client.post('/api/profile/skills', json={'name': name})
    client.put('/api/profile', json={'years_experience': 1.5})
    jobs = {j['seniority']: j for j in client.get('/api/jobs').json()['jobs']}
    assert [j['seniority'] for j in client.get('/api/recommendations').json()][0] == 'junior'
    assert (jobs['intern']['level_fit'], jobs['junior']['level_fit'], jobs['senior']['level_fit']) == ('over', 'fits', 'under')
    assert jobs['intern']['score'] < jobs['junior']['score'] and 'experience:5' in jobs['senior']['gaps']
    assert jobs['junior']['qualification'] == 'qualified' and jobs['senior']['qualification'] != 'qualified'
    client.put('/api/profile', json={'years_experience': None})
    assert {j['level_fit'] for j in client.get('/api/jobs').json()['jobs']} == {'fits'}


def test_research_institutes_are_known_by_name(db):
    from app.taxonomy import industry_from_name
    assert industry_from_name('Universität des Saarlandes') == 'Research & Academia'
    assert industry_from_name('Fraunhofer-Institut für Biomedizinische Technik') == 'Research & Academia'
    assert industry_from_name('Universitätsklinikum des Saarlandes') == 'Healthcare & Pharma'
    assert industry_from_name('univativ') is None
    assert industry_from_name('International Committee of the Red Cross - ICRC') == 'Healthcare & Pharma'
    assert industry_from_name('Lux-Advisory') == 'Consulting'


def test_network_centres_on_the_chosen_skill(client, db):
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python', 'SQL', 'Git'])] * 4 + [(None, 1, ['Python', 'Docker'])] * 2 + [(None, 1, ['Kafka'])] * 3)
    python, sql = find_skill(db, 'Python').id, find_skill(db, 'SQL').id
    assert client.get('/api/deepdive').json()['focus'] == {'skills': [], 'links': []}
    focus = client.get('/api/deepdive', params={'s_skills': python}).json()['focus']
    assert [(k['name'], k['jobs']) for k in focus['skills']] == [('Python', 6)]
    assert [(n['name'], n['jobs']) for n in focus['links']] == [('Git', 4), ('SQL', 4), ('Docker', 2)]
    both = client.get('/api/deepdive', params={'s_skills': python, 'skills': sql}).json()['focus']
    assert {k['name'] for k in both['skills']} == {'Python', 'SQL'}


def test_few_skills_still_get_a_class_and_a_missing_language_caps_at_stretch(client, db):
    from app.models import PostingLanguage
    db.query(Posting).delete()
    _many_jobs(db, [('junior', 1, ['Python']), ('junior', 2, ['Python'])])
    client.post('/api/profile/skills', json={'name': 'Python'})
    client.put('/api/profile', json={'languages': {'de': 'C2', 'en': 'C1'}, 'years_experience': None})
    french = db.query(Posting).order_by(Posting.id.desc()).first()
    db.add(PostingLanguage(posting_id=french.id, language='fr', level='C1', importance='required'))
    db.commit()
    jobs = {j['id']: j['qualification'] for j in client.get('/api/jobs').json()['jobs']}
    assert jobs.pop(french.id) == 'stretch' and list(jobs.values()) == ['qualified']
    db.add(PostingSkill(posting_id=french.id, skill_id=db.scalar(select(Skill.id).where(Skill.name == 'SQL')), importance='required',
                        dictionary_version=french.extracted_version))
    db.commit()
    assert {j['id']: j['qualification'] for j in client.get('/api/jobs').json()['jobs']}[french.id] == 'not_yet', \
        'a missing language needs more than 90 % of the required skills for stretch'


def test_desired_levels_rank_other_levels_lower(client, db):
    db.query(Posting).delete()
    skills = ['Python', 'SQL', 'Git']
    _many_jobs(db, [('junior', 1, skills), ('mid', 2, skills), ('senior', 3, skills), (None, 4, skills)])
    for name in skills:
        client.post('/api/profile/skills', json={'name': name})
    client.put('/api/profile', json={'years_experience': 10, 'levels': ['mid']})
    jobs = {j['seniority']: j for j in client.get('/api/jobs').json()['jobs']}
    assert {k: j['level_fit'] for k, j in jobs.items()} == {'junior': 'over', 'mid': 'fits', 'senior': 'under', None: 'fits'}
    assert jobs['mid']['score'] > jobs['senior']['score'] == jobs['junior']['score']
    assert client.get('/api/profile').json()['levels'] == ['mid']
    assert client.put('/api/profile', json={'levels': ['expert']}).status_code == 422


def test_a_focus_skill_counts_three_times(client, db):
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python', 'Kafka']), (None, 2, ['SQL', 'Kafka'])])
    profile = client.post('/api/profile/skills', json={'name': 'Python'}).json()
    profile = client.post('/api/profile/skills', json={'name': 'SQL'}).json()
    python = next(s for s in profile['skills'] if s['name'] == 'Python')
    scores = lambda: {tuple(j['matched']): j['score'] for j in client.get('/api/jobs').json()['jobs']}
    assert scores()[('Python',)] == scores()[('SQL',)]
    assert next(s for s in client.patch(f'/api/profile/skills/{python["id"]}', json={'focus': True}).json()['skills'] if s['name'] == 'Python')['focus']
    assert scores()[('Python',)] > scores()[('SQL',)]


def test_top_five_ranks_by_score_among_qualified_and_stretch(client, db):
    from app.models import PostingLanguage
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python', 'SQL', 'Git']), (None, 2, ['Python', 'Kafka']), (None, 3, ['Kafka', 'Docker', 'Spark'])])
    for name in ('Python', 'SQL', 'Git'):
        client.post('/api/profile/skills', json={'name': name})
    client.put('/api/profile', json={'languages': {'de': 'C2'}, 'years_experience': None})
    full, half, none = db.query(Posting).order_by(Posting.id)
    db.add(PostingLanguage(posting_id=full.id, language='fr', level='C1', importance='required'))
    db.commit()
    jobs = {j['id']: j for j in client.get('/api/jobs').json()['jobs']}
    assert (jobs[full.id]['qualification'], jobs[half.id]['qualification'], jobs[none.id]['qualification']) == ('stretch', 'stretch', 'not_yet')
    assert [j['id'] for j in client.get('/api/recommendations').json()] == [full.id, half.id], 'a better stretch beats a worse one, not yet stays out'


def test_companies_show_their_rhythm_salary_and_skills(client, db):
    from app.models import Company
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python', 'SQL']), (None, 9, ['Python']), (None, 2, ['Kafka'])])
    acme, other = Company(name='Acme', industry='IT & Software'), Company(name='Other')
    db.add_all([acme, other])
    db.flush()
    first, second, third = db.query(Posting).order_by(Posting.id)
    first.company_id = second.company_id = acme.id
    third.company_id = other.id
    first.salary_min, first.salary_max, second.salary_min = 60000, 75000, 55000
    db.commit()
    data = client.get('/api/companies/overview', params={'days': 14}).json()
    found = {c['name']: c for c in data['companies']}
    assert list(found) == ['Acme', 'Other'] and data['days'] == 14
    assert (found['Acme']['jobs'], found['Acme']['weeks'], found['Acme']['per_week']) == (2, [1, 1], 1.0)
    assert (found['Acme']['salary_min'], found['Acme']['salary_max'], found['Acme']['salary_jobs']) == (55000, 75000, 2)
    assert [k['name'] for k in found['Acme']['skills']] == ['Python', 'SQL'] and found['Other']['salary_min'] is None
    narrowed = client.get('/api/companies/overview', params={'days': 14, 's_skills': find_skill(db, 'Kafka').id}).json()
    assert [c['name'] for c in narrowed['companies']] == ['Other']
    picked = client.get('/api/companies/overview', params={'days': 14, 's_companies': acme.id}).json()
    assert len(picked['companies']) == 2, 'the tab ignores its own selection'


def test_employers_rank_in_house_jobs_with_languages_platforms_and_certifications(client, db):
    from app.models import Certification, PostingCertification, PostingLanguage
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python', 'Kubernetes']), (None, 2, ['Python']), (None, 3, ['Kubernetes']), (None, 4, ['Python'])])
    bank, agency = Company(name='Bank', industry='Finance & Banking'), Company(name='Agency', industry='Consulting')
    db.add_all([bank, agency])
    db.flush()
    first, second, third, fourth = db.query(Posting).order_by(Posting.id)
    first.company_id = second.company_id = bank.id
    third.company_id = fourth.company_id = agency.id
    first.job_type, second.job_type, third.job_type, fourth.job_type = 'data_engineering', 'software', 'cloud', 'cloud'
    db.add_all([PostingLanguage(posting_id=first.id, language='fr', importance='required'), PostingLanguage(posting_id=first.id, language='en', importance='required'),
                PostingLanguage(posting_id=second.id, language='en', importance='required'), PostingLanguage(posting_id=second.id, language='de', importance='alternative')])
    cert = Certification(name='CKA', vendor='CNCF', origin='seed')
    db.add(cert)
    db.flush()
    db.add(PostingCertification(posting_id=first.id, certification_id=cert.id, source='rule'))
    db.commit()
    data = client.get('/api/employers', params={'days': 14}).json()
    assert [e['name'] for e in data['employers']] == ['Bank'] and data['jobs'] == 2, 'consultancies are left out'
    assert (data['fr'], data['en'], data['de'], data['english_only']) == (1, 2, 0, 1)
    assert data['stacks'] == [{'name': 'Kubernetes', 'jobs': 1}] and data['employers'][0]['stacks'] == data['stacks']
    assert [(c['name'], c['jobs']) for c in data['certifications']] == [('CKA', 1)]
    assert [(x['name'], x['jobs']) for x in data['top']['tools']][:1] == [('Python', 2)] and data['employers'][0]['top']['tools'][0]['name'] == 'Python'
    everyone = client.get('/api/employers', params={'days': 14, 'in_house': False}).json()
    assert everyone['jobs'] == 4 and [e['name'] for e in everyone['employers']] == ['Agency', 'Bank']
    assert client.get('/api/employers', params={'days': 14, 'field': 'data'}).json()['jobs'] == 1
    assert client.get('/api/employers', params={'days': 14, 'field': 'platform', 'in_house': False}).json()['jobs'] == 2
    from app.models import City, PostingCity
    lux = db.query(City).filter_by(name='Luxembourg', country='Luxembourg').first() or City(name='Luxembourg', country='Luxembourg')
    saar = db.query(City).filter_by(name='Saarbrücken', country='Saarland').first() or City(name='Saarbrücken', country='Saarland')
    db.add_all([lux, saar])
    db.flush()
    db.add_all([PostingCity(posting_id=first.id, city_id=lux.id), PostingCity(posting_id=second.id, city_id=saar.id), PostingCity(posting_id=second.id, city_id=lux.id)])
    db.commit()
    lu = client.get('/api/employers', params={'days': 14, 'country': 'lu'}).json()
    assert lu['jobs'] == 2 and client.get('/api/employers', params={'days': 14, 'country': 'de'}).json()['jobs'] == 1, 'a job in both countries counts in both'
    listed = client.get('/api/jobs', params={'days': 14, 'company_id': bank.id, 'country': 'de', 'field': 'all'}).json()
    assert [j['id'] for j in listed['jobs']] == [second.id] and listed['total'] == 1, 'the list behind an employer follows the same scope'


def test_a_missing_language_lowers_the_score(client, db):
    from app.models import PostingLanguage
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python', 'SQL']), (None, 2, ['Python', 'SQL'])])
    for name in ('Python', 'SQL'):
        client.post('/api/profile/skills', json={'name': name})
    client.put('/api/profile', json={'languages': {'de': 'C2'}, 'years_experience': None})
    french, plain = db.query(Posting).order_by(Posting.id)
    db.add(PostingLanguage(posting_id=french.id, language='fr', level='C1', importance='required'))
    db.commit()
    scores = {j['id']: j['score'] for j in client.get('/api/jobs').json()['jobs']}
    assert scores[french.id] == round(scores[plain.id] * 0.6)


def test_companies_show_fit_and_the_skills_of_industries_and_companies(client, db):
    from app.models import Company
    db.query(Posting).delete()
    # Acme posts only lately and always asks for Kafka; the others post evenly and rarely name it.
    _many_jobs(db, [(None, 3, ['Kafka', 'Python'])] * 6 + [(None, 10 + 3 * n, ['Python']) for n in range(20)]
               + [(None, 2, ['Python'])] * 2 + [(None, 40, ['Kafka', 'Python'])])
    acme, other = Company(name='Acme', industry='Retail'), Company(name='Other', industry='Finance & Banking')
    db.add_all([acme, other])
    db.flush()
    jobs = db.query(Posting).order_by(Posting.id).all()
    for p in jobs[:6]:
        p.company_id = acme.id
    for p in jobs[6:]:
        p.company_id = other.id
    db.commit()
    client.post('/api/profile/skills', json={'name': 'Python'})
    client.put('/api/profile', json={'years_experience': None})
    data = client.get('/api/companies/overview', params={'days': 90}).json()
    found = {c['name']: c for c in data['companies']}
    assert (found['Acme']['stretch'], found['Acme']['qualified'] + found['Acme']['not_yet']) == (6, 0)
    assert (found['Other']['qualified'], found['Other']['stretch']) == (22, 1) and found['Other']['score_avg'] > found['Acme']['score_avg']
    retail, finance = data['industry_skills']['Retail'], data['industry_skills']['Finance & Banking']
    assert retail['jobs'] == 6 and [(k['name'], k['share'], round(k['others'], 3)) for k in retail['skills']] == [('Apache Kafka', 1.0, round(1 / 23, 3))]
    assert finance['skills'] == [], 'Python is everywhere, so it sets no industry apart'
    picked = client.get('/api/companies/overview', params={'days': 90, 's_industries': ['Retail']}).json()
    assert list(picked['industry_skills']) == ['Retail'] and picked['industry_skills']['Retail'] == retail, 'the others stay all other jobs'
    assert [c['name'] for c in picked['companies']] == ['Acme']
    assert {(k['name'], k['share'], k['jobs']) for k in found['Acme']['skills']} == {('Apache Kafka', 1.0, 6), ('Python', 1.0, 6)}
    assert [k['name'] for k in found['Other']['skills']] == ['Python', 'Apache Kafka'], 'most frequent first'


def test_a_level_set_by_hand_wins_over_the_rules(client, db):
    from app.models import Company
    from app.pipeline.signals import sync_levels
    db.query(Posting).delete()
    _many_jobs(db, [('junior', 1, ['Python'])])
    job = db.query(Posting).one()
    job.years_min, job.seniority_source, job.company = 8, 'text', Company(name='Acme', industry='Retail')
    db.commit()
    assert client.put(f'/api/jobs/{job.id}/level', json={'seniority': 'mid'}).json()['seniority_source'] == 'manual'
    assert client.put(f'/api/jobs/{job.id}/level', json={'seniority': 'boss'}).status_code == 422
    sync_levels(db)
    db.commit()
    assert client.get(f'/api/jobs/{job.id}').json()['seniority'] == 'mid'
    assert client.get('/api/jobs', params={'s_levels': ['mid']}).json()['total'] == 1


def test_the_industry_can_be_changed_from_a_job(client, db):
    from app.models import Company
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python'])])
    job = db.query(Posting).one()
    job.company = Company(name='Acme', industry='Retail')
    db.commit()
    industry = 'Finance & Banking'
    assert client.put(f'/api/companies/{job.company_id}/industry', json={'industry': 'Nonsense'}).status_code == 422
    client.put(f'/api/companies/{job.company_id}/industry', json={'industry': industry})
    assert client.get(f'/api/jobs/{job.id}').json()['industry'] == industry
    client.put(f'/api/companies/{job.company_id}/industry', json={'industry': None})
    assert client.get(f'/api/jobs/{job.id}').json()['industry'] == 'Retail'


def test_certifications_group_by_vendor_and_can_be_corrected(client, db):
    from app.models import Certification, Company
    from app.pipeline.certify import certify
    db.query(Posting).delete()
    _many_jobs(db, [(None, 1, ['Python'])] * 3 + [(None, 2, ['SQL'])])
    first, second, third, plain = db.query(Posting).order_by(Posting.id)
    first.text, second.text, third.text, plain.text = 'PMP required', 'PMP or PRINCE2 is a plus', 'AZ-104 or AZ-305 or any Azure certification', 'Python only'
    first.company = Company(name='Acme', industry='Retail')
    db.commit()
    certify(db)
    db.commit()
    data = client.get('/api/certifications').json()
    assert (data['jobs'], data['naming']) == (4, 3)
    assert [(v['name'], v['jobs']) for v in data['vendors']] == [('PMI', 2), ('Microsoft', 1), ('PeopleCert', 1)]
    assert [c['name'] for c in data['vendors'][1]['certifications']] == ['AZ-104', 'AZ-305'], 'the general one drops next to named ones'
    assert {j['company'] for j in data['vendors'][0]['certifications'][0]['postings']} == {'Acme', None}
    assert client.get('/api/certifications', params={'s_skills': [find_skill(db, 'SQL').id]}).json()['vendors'] == []
    assert client.get(f'/api/jobs/{second.id}').json()['certifications'] == ['PRINCE2', 'Project Management Professional']

    ids = {c['name']: c['id'] for c in data['choices']}
    assert client.put('/api/certifications/vendors', json={'current': 'PeopleCert', 'vendor': 'PMI'}).status_code == 200
    assert client.post(f"/api/certifications/{ids['AZ-305']}/merge/{ids['AZ-104']}").status_code == 200
    assert client.post(f"/api/certifications/{ids['Project Management Professional']}/hide").status_code == 200
    db.expire_all()
    certify(db)
    db.commit()
    data = client.get('/api/certifications').json()
    assert [(v['name'], [(c['name'], c['jobs']) for c in v['certifications']]) for v in data['vendors']] == [
        ('Microsoft', [('AZ-104', 1)]), ('PMI', [('PRINCE2', 1)])], 'edits survive the next check'
    assert db.scalar(select(Certification.vendor_manual).where(Certification.name == 'PRINCE2'))
    assert client.post(f"/api/certifications/{ids['AZ-104']}/merge/{ids['AZ-104']}").status_code == 400
