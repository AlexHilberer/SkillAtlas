from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import json

import pytest
from sqlalchemy import func, select, text

from app import foundry
from app.config import get_settings
from app.dictionary import reject_decision
from app.models import (BronzePosting, Company, CompanyOverride, Posting, PostingSkill, Profile, ProfileSkill, Run, Skill,
                        SkillDecision, TitleDecision)
from app.pipeline import run as daily
from app.pipeline import scrape, signals
from app.pipeline.purge import purge
from app.taxonomy import find_skill
from tests.fixtures.postings import GERMAN, payload

NEW_SKILL = GERMAN.replace('Python und SQL', 'Python und Zorblax')
OFFICE = '**Ihr Profil**\n* Mindestens 3 Jahre Erfahrung im Sekretariat\n* Sicherer Umgang mit Microsoft Excel'


@pytest.fixture
def fake(monkeypatch):
    """Foundry answers per task: every term is a tool except "Noise", every company is in Insurance, a law office job is
    outside IT and every job without a level is a lead. llm_calls holds (task, items) of every call."""
    state = SimpleNamespace(llm_calls=[], rows=[
        payload(n, company=f'Firma {n}', title=title, description=NEW_SKILL)
        for n, title in enumerate(('Data Engineer', 'Data Analyst', 'DevOps Engineer'))],
                            confidence=0.95, judge_confidence=0.9, disagree=False, conversations=0, skills={'required': [], 'preferred': []})

    def structured(settings, *, instructions, content, schema):
        import json
        [(task, items)] = json.loads(content).items()
        state.llm_calls.append((task, items))
        sure = state.judge_confidence
        answer = {
            'companies': lambda i: {'industry': 'Insurance', 'confidence': 0.9},
            'titles': lambda i: {'on_topic': 'Kanzlei' not in i['title'], 'confidence': sure},
            'job_types': lambda i: {'job_type': 'other' if 'Kanzlei' in i['title'] else 'software', 'confidence': sure},
            'levels': lambda i: {'level': 'none' if 'Unklar' in i['title'] else 'lead', 'confidence': sure},
            'skills': lambda i: dict(state.skills),
            'certifications': lambda i: {'names': []}}[task]
        return {task: [{'id': i['id']} | answer(i) for i in items]}, 500
    monkeypatch.setattr(foundry, 'structured', structured)

    def respond(settings, *, instructions, input, tools):
        """The skill agent. Unknown terms: it proposes Zorblax and nothing else. Sparse job: it searches, then proposes Zorblax Analyse."""
        first = json.loads(input[0]['content'])
        step = sum(o.get('type') == 'function_call_output' for o in input)
        if isinstance(first, list):
            state.llm_calls.append(('terms', [{'term': t['term']} for t in first]))
            state.conversations += step == 0
            kind = 'technical' if state.disagree and state.conversations % 2 == 0 else 'tool'
            name, args, wanted = 'propose_skill', {'name': 'Zorblax', 'kind': kind, 'category': 'bi', 'aliases': ['Zorblax'],
                                                   'confidence': state.confidence}, any(t['term'] == 'Zorblax' for t in first) and step == 0
        else:
            state.llm_calls.append(('requirements', [{'title': first['title']}]))
            wanted = 'Zorblax Analyse' in first['text'] and step < 2
            name = 'search_skills' if step == 0 else 'propose_skill'
            args = {'query': 'Zorblax Analyse'} if step == 0 else {
                'name': 'Zorblax Analyse', 'kind': 'tool', 'category': 'bi', 'aliases': ['Zorblax Analyse'], 'confidence': state.confidence}
        output = [{'type': 'function_call', 'call_id': f'c{step}', 'name': name, 'arguments': json.dumps(args)}] if wanted else \
            [{'type': 'message', 'content': [{'type': 'output_text', 'text': 'done'}]}]
        return {'output': output, 'usage': {'total_tokens': 500}}
    monkeypatch.setattr(foundry, 'respond', respond)
    monkeypatch.setattr('app.pipeline.embed.embed', lambda settings, texts: ([[1.0] + [0.0] * 511 for _ in texts], len(texts)))
    monkeypatch.setattr(scrape, 'fetch', lambda site, *a: (state.rows if site == 'indeed' else [], None))
    return state


def asked(fake, task):
    return [[i.get('title') or i.get('term') or i.get('name') for i in items] for t, items in fake.llm_calls if t == task]


def skills_of(db, name):
    return db.scalar(select(func.count()).select_from(PostingSkill).join(Skill).where(Skill.name == name))


def test_new_skill_is_learned_and_applied_to_stored_jobs(db, fake):
    assert daily.run_daily(get_settings()) == 'ok'
    db.expire_all()
    assert find_skill(db, 'zorblax').category == 'bi' and skills_of(db, 'Zorblax') == 3
    assert {c.industry for c in db.scalars(select(Company))} == {'Insurance'}
    run = db.scalar(select(Run))
    assert run.llm_tokens == 500 * len(fake.llm_calls) and run.counts['new_skills'] == 1
    assert {task for task, _ in fake.llm_calls} == {'terms', 'companies', 'requirements', 'titles', 'job_types', 'levels', 'skills'}, 'every title is asked once'


def test_a_term_is_only_applied_when_two_runs_of_the_agent_agree(db, fake):
    fake.disagree = True
    assert daily.run_daily(get_settings()) == 'ok'
    db.expire_all()
    assert find_skill(db, 'zorblax') is None, 'the two runs name different kinds, so nothing is applied'
    decision = db.get(SkillDecision, 'zorblax')
    assert decision.status == 'pending' and db.scalar(select(Run)).counts['terms_to_review'] >= 1


def test_a_term_once_stored_as_noise_is_judged_again_and_only_once(db, fake):
    from app.pipeline import discover
    now = datetime.now(timezone.utc)
    db.add(Posting(title='Job', title_key='job', text='We use Zorblax every day.', first_seen=now, last_seen=now))
    db.add(SkillDecision(term='zorblax', display='Zorblax', verdict='noise', target='Zorblax', confidence=0.8, postings=5, status='applied', decided_by='llm'))
    db.commit()
    dry = discover.rejudge_noise(db, get_settings(), dry_run=True)
    assert dry['judged'] == 1 and dry['changes'][0][1] == 'agreed'
    db.rollback()
    assert db.get(SkillDecision, 'zorblax').verdict == 'noise' and find_skill(db, 'zorblax') is None, 'a dry run is rolled back by the caller'
    result = discover.rejudge_noise(db, get_settings())
    db.commit()
    assert result['judged'] == 1 and result['applied'] == 1
    assert db.get(SkillDecision, 'zorblax').verdict == 'skill' and find_skill(db, 'zorblax').kind == 'tool'
    assert discover.rejudge_noise(db, get_settings()).get('judged', 0) == 0, 'every term is judged again only once'


def test_sparse_job_is_read_once_and_its_terms_join_the_dictionary(db, fake):
    fake.rows = [payload(1, company='Firma 1', title='Data Analyst', description='**Profil**\n* Erfahrung mit Python\n* Kenntnisse in Zorblax Analyse')]
    daily.run_daily(get_settings())
    db.expire_all()
    assert set(map(tuple, asked(fake, 'requirements'))) == {('Data Analyst',)} and skills_of(db, 'Zorblax Analyse') == 1
    calls = len(fake.llm_calls)
    daily.run_daily(get_settings())
    assert len(fake.llm_calls) == calls


def test_second_run_adds_no_jobs_and_asks_nothing_again(db, fake):
    daily.run_daily(get_settings())
    jobs, calls = db.scalar(select(func.count()).select_from(Posting)), len(fake.llm_calls)
    daily.run_daily(get_settings())
    assert len(fake.llm_calls) == calls
    assert db.scalar(select(func.count()).select_from(Posting)) == jobs == 3


def test_unsure_verdict_waits_for_review(db, fake):
    fake.confidence = 0.5
    daily.run_daily(get_settings())
    assert db.get(SkillDecision, 'zorblax').status == 'pending' and find_skill(db, 'zorblax') is None


def test_learned_skill_can_be_undone(db, fake):
    daily.run_daily(get_settings())
    db.expire_all()
    reject_decision(db, db.get(SkillDecision, 'zorblax'))
    db.commit()
    calls = len(fake.llm_calls)
    daily.run_daily(get_settings())
    assert find_skill(db, 'zorblax') is None and len(fake.llm_calls) == calls


def test_manual_industry_survives_the_next_scrape(db, fake):
    daily.run_daily(get_settings())
    company = db.scalar(select(Company))
    db.add(CompanyOverride(company_id=company.id, industry='Automotive'))
    db.commit()
    fake.rows = [payload(50, company=company.name, title='Data Analyst', company_industry='Banks')]
    daily.run_daily(get_settings())
    assert db.scalar(text('SELECT industry FROM dim_company WHERE id = :id'), {'id': company.id}) == 'Automotive'


def test_the_model_checks_the_industry_a_board_names_and_a_scrape_keeps_its_answer(db, fake):
    fake.rows = [payload(60, company='Firma 60', title='Data Analyst', company_industry='Banks'),
                 payload(61, company='Firma 61', title='Data Engineer', company_industry='Banks')]
    daily.run_daily(get_settings())
    companies = {c.name: c for c in db.scalars(select(Company))}
    assert {c.industry for c in companies.values()} == {'Insurance'} and {c.industry_source for c in companies.values()} == {'llm'}
    fake.rows = [payload(62, company='Firma 60', title='Cloud Engineer', company_industry='Banks')]
    daily.run_daily(get_settings())
    db.expire_all()
    assert (db.get(Company, companies['Firma 60'].id).industry, db.get(Company, companies['Firma 60'].id).industry_source) == ('Insurance', 'llm')


def test_failing_foundry_does_not_block_the_purge(db, fake, monkeypatch):
    def broken(*a, **kw):
        raise RuntimeError('down')
    monkeypatch.setattr('app.pipeline.embed.embed', broken)
    assert daily.run_daily(get_settings()) == 'failed'
    run = db.scalar(select(Run))
    assert 'embed' in run.error and 'raw_deleted' in run.counts


def test_all_searches_failing_fails_the_run(db, fake, monkeypatch):
    monkeypatch.setattr(scrape, 'fetch', lambda *a: ([], 'blocked'))
    assert daily.run_daily(get_settings()) == 'failed'


@pytest.mark.parametrize(('days', 'kept'), [(30, 0), (0, 1)])
def test_purge(db, fake, monkeypatch, days, kept):
    fake.rows = fake.rows[:1]
    daily.run_daily(get_settings())
    old = datetime.now(timezone.utc) - timedelta(days=31)
    db.scalar(select(BronzePosting)).last_seen = db.scalar(select(Posting)).last_seen = old
    db.commit()
    monkeypatch.setattr(get_settings(), 'text_retention_days', days)
    before = db.scalar(select(func.count()).select_from(PostingSkill))
    purge(db, get_settings())
    db.commit()
    db.expire_all()
    assert db.scalar(select(func.count(BronzePosting.payload))) == 0
    assert db.scalar(select(func.count(Posting.text))) == kept
    assert db.scalar(select(func.count()).select_from(PostingSkill)) == before > 0


def test_fit_compares_skills_languages_and_experience(db, fake):
    fake.rows = [payload()]
    daily.run_daily(get_settings())
    profile = db.get(Profile, 1)
    profile.years_experience, profile.education, profile.languages = 1, 'master', {'de': 'C2', 'en': 'B1'}
    db.add_all(ProfileSkill(skill_id=find_skill(db, n).id) for n in ('Python', 'SQL'))
    db.commit()
    fit = db.execute(text('SELECT * FROM fact_fit')).mappings().one()
    assert set(fit['matched']) == {'Python', 'SQL'} and 'Databricks' in fit['missing']
    assert fit['gaps'] == ['language:en B2', 'experience:3'] and fit['required_coverage'] == 1
    assert fit['qualification'] == 'not_yet'
    profile.years_experience, profile.languages = 4, {'de': 'C2', 'en': 'C1'}
    db.commit()
    assert db.scalar(text('SELECT qualification FROM fact_fit')) == 'qualified'


def test_profile_import_reads_no_personal_details(db, tmp_path):
    from app.profile_import import import_profile
    f = tmp_path / 'resume.yaml'
    f.write_text("""
person: {full_name: Erika Muster, email: erika@example.org}
experience: [{role: Data Engineer, company: Geheim AG, start: '2020-01', end: '2022-12', bullets: [Built dbt models]}]
education: [{degree: Master of Science}]
skills: [{category: x, items: [Python, 'Docker, Kubernetes', Frobnicate]}]
languages: [{language: German, proficiency: Native}, {language: English, proficiency: C1}]
""")
    result = import_profile(db, f)
    db.commit()
    profile = db.get(Profile, 1)
    assert result['skills'] == 4 and result['unknown'] == ['Frobnicate']
    assert (profile.years_experience, profile.education, profile.languages) == (3.0, 'master', {'de': 'C2', 'en': 'C1'})
    assert not any(secret in profile.summary for secret in ('Erika', 'Geheim'))


def test_jobs_outside_the_field_are_hidden_until_shown_again(db, fake):
    from fastapi.testclient import TestClient

    from app.main import app
    client = TestClient(app, headers={'X-Requested-With': 'SkillAtlas'})
    fake.rows.append(payload(9, company='Kanzlei', title='Kanzleiassistenz (m/w/d)', description=OFFICE))
    daily.run_daily(get_settings())
    daily.run_daily(get_settings())
    titles = [j['title'] for j in client.get('/api/jobs').json()['jobs']]
    assert 'Kanzleiassistenz (m/w/d)' not in titles and len(titles) == 3
    assert sorted(asked(fake, 'titles')[0]) == ['Data Analyst', 'Data Engineer', 'DevOps Engineer', 'Kanzleiassistenz (m/w/d)']
    assert len(asked(fake, 'titles')) == 1, 'known titles are not asked again'
    [hidden] = client.get('/api/review').json()['off_topic']
    client.post(f"/api/titles/{hidden['title_key']}/on-topic")
    assert len(client.get('/api/jobs').json()['jobs']) == 4


def _levels_of(db):
    db.expire_all()
    return {p.title: (p.seniority, p.seniority_source) for p in db.scalars(select(Posting))}


def test_level_comes_from_the_title_then_the_years_while_the_model_is_unsure(db, fake):
    fake.judge_confidence = 0.5
    no_years = NEW_SKILL.replace('Mindestens 3 Jahre Erfahrung', 'Erfahrung')
    fake.rows += [payload(7, company='Firma 7', title='Cloud Engineer', description=no_years),
                  payload(8, company='Firma 8', title='Senior Cloud Engineer', description=NEW_SKILL)]
    daily.run_daily(get_settings())
    daily.run_daily(get_settings())
    level = _levels_of(db)
    assert level['Data Engineer'] == ('mid', 'years') and level['Senior Cloud Engineer'] == ('senior', 'title')
    assert level['Cloud Engineer'] == (None, 'suggested'), 'no rule level, so the unsure answer waits for review'
    assert sorted(i for batch in asked(fake, 'levels') for i in batch).count('Senior Cloud Engineer') == 1, 'every job is asked once'


def test_a_level_the_model_is_sure_of_wins_over_title_and_years_but_not_over_a_manual_one(db, fake):
    fake.rows += [payload(8, company='Firma 8', title='Senior Cloud Engineer', description=NEW_SKILL)]
    daily.run_daily(get_settings())
    assert _levels_of(db)['Senior Cloud Engineer'] == ('lead', 'llm') and _levels_of(db)['Data Engineer'] == ('lead', 'llm')
    senior = db.scalar(select(Posting).where(Posting.title == 'Senior Cloud Engineer'))
    senior.seniority, senior.seniority_source = 'junior', 'manual'
    db.commit()
    daily.run_daily(get_settings())
    assert _levels_of(db)['Senior Cloud Engineer'] == ('junior', 'manual')
    assert _levels_of(db)['Data Engineer'] == ('lead', 'llm'), 'the rules run again but do not take the model\'s level back'


def _client():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app, headers={'X-Requested-With': 'SkillAtlas'})


def test_obvious_titles_and_levels_are_settled_without_the_llm(db, fake):
    skilled = '**Ihr Profil**\n* Python, SQL, Docker, Kubernetes, Terraform und Git\n* Erste Berufserfahrung mit Daten'
    fake.rows += [payload(7, company='Firma 7', title='Sekretär (m/w/d)', description=NEW_SKILL),
                  payload(8, company='Firma 8', title='IT Consultant', description=skilled)]
    daily.run_daily(get_settings())
    db.expire_all()
    decisions = {d.title: (d.on_topic, d.decided_by) for d in db.scalars(select(TitleDecision))}
    assert decisions['Sekretär (m/w/d)'] == (False, 'rule') and decisions['IT Consultant'] == (True, 'llm')
    consultant = db.scalar(select(Posting).where(Posting.title == 'IT Consultant'))
    assert (consultant.seniority, consultant.seniority_source) == ('lead', 'llm'), 'the model was sure, so it wins over the wording'
    assert 'IT Consultant' in asked(fake, 'titles')[0] and 'Sekretär (m/w/d)' in [i for batch in asked(fake, 'levels') for i in batch], 'hidden jobs get a level too, for when they are shown'
    assert not signals.OFF_TOPIC_TITLES.search('IT Consultant') and signals.IT_WORDS.search('Consultant Microsoft Dynamics 365 Finance')


def test_titles_are_asked_in_small_batches(db, fake, monkeypatch):
    from app.pipeline import judge
    monkeypatch.setattr(judge, 'BATCH', 2)
    fake.rows += [payload(10 + n, company=f'Kanzlei {n}', title=f'Kanzleiassistenz {n}', description=OFFICE) for n in range(5)]
    daily.run_daily(get_settings())
    assert [len(batch) for batch in asked(fake, 'titles')] == [2, 2, 2, 2]
    assert all(len(items) <= 2 for task, items in fake.llm_calls if task != 'terms')


def test_unsure_titles_and_levels_wait_for_review(db, fake):
    fake.judge_confidence = 0.5
    no_years = NEW_SKILL.replace('Mindestens 3 Jahre Erfahrung', 'Erfahrung')
    fake.rows += [payload(7, company='Kanzlei', title='Kanzleiassistenz (m/w/d)', description=OFFICE),
                  payload(8, company='Firma 8', title='Cloud Engineer', description=no_years)]
    daily.run_daily(get_settings())
    client = _client()
    review = client.get('/api/review').json()
    [maybe], [suggestion] = review['off_topic_pending'], review['level_suggestions']
    assert len(client.get('/api/jobs').json()['jobs']) == 5, 'unsure jobs stay visible'
    assert (suggestion['title'], suggestion['level']) == ('Cloud Engineer', 'lead')
    client.post(f"/api/titles/{maybe['title_key']}/hide")
    review = client.post(f"/api/jobs/{suggestion['id']}/level/accept").json()
    assert review['off_topic_pending'] == [] and review['level_suggestions'] == []
    assert len(client.get('/api/jobs').json()['jobs']) == 4
    db.expire_all()
    cloud = db.get(Posting, suggestion['id'])
    assert (cloud.seniority, cloud.seniority_source) == ('lead', 'manual')


def test_the_model_gives_every_job_its_type_from_title_company_and_text(db, fake):
    fake.rows += [payload(7, company='Kanzlei', title='Kanzleiassistenz (m/w/d)', description=OFFICE)]
    daily.run_daily(get_settings())
    engineer = db.scalar(select(Posting).where(Posting.title == 'Data Engineer'))
    assert signals.job_type(engineer.title) == 'data_engineering' and engineer.job_type == 'software'
    assert (engineer.job_type_model, engineer.job_type_asked) == ('software', True)
    office = db.scalar(select(Posting).where(Posting.title == 'Kanzleiassistenz (m/w/d)'))
    assert office.job_type == 'other' and office.job_type_asked, 'hidden jobs too'
    items = [i for task, batch in fake.llm_calls if task == 'job_types' for i in batch]
    assert {i['company'] for i in items} >= {'Kanzlei'} and all(i['text'] for i in items), 'the model sees the company and the text'
    signals.sync_job_types(db)
    db.commit()
    assert db.get(Posting, engineer.id).job_type == 'software', 'the rules do not overwrite the model'
    calls = len(fake.llm_calls)
    daily.run_daily(get_settings())
    assert len([c for c in fake.llm_calls[calls:] if c[0] == 'job_types']) == 0, 'a job is asked once'


def test_the_skills_the_model_reads_replace_the_matchers_and_are_asked_once(db, fake):
    fake.skills = {'required': ['SQL', 'Something Unheard Of'], 'preferred': ['python']}
    daily.run_daily(get_settings())
    engineer = db.scalar(select(Posting).where(Posting.title == 'Data Engineer'))
    found = {name: importance for name, importance in db.execute(
        select(Skill.name, PostingSkill.importance).join(Skill).where(PostingSkill.posting_id == engineer.id))}
    assert found == {'SQL': 'required', 'Python': 'preferred'}, 'the matcher found more, the model decides'
    assert engineer.skills_model == {'required': ['SQL', 'Something Unheard Of'], 'preferred': ['python']}, 'names stay as the model wrote them'
    calls = len(fake.llm_calls)
    daily.run_daily(get_settings())
    assert not [c for c in fake.llm_calls[calls:] if c[0] == 'skills'], 'a job is asked once'


def test_an_empty_answer_of_the_model_keeps_what_the_matcher_found(db, fake):
    daily.run_daily(get_settings())
    db.expire_all()
    assert skills_of(db, 'Zorblax') == 3 and skills_of(db, 'Python') == 3


def test_an_ad_without_a_hint_gets_no_level_and_is_not_asked_again(db, fake):
    no_years = NEW_SKILL.replace('Mindestens 3 Jahre Erfahrung', 'Erfahrung')
    fake.rows += [payload(9, company='Firma 9', title='Cloud Engineer Unklar', description=no_years)]
    daily.run_daily(get_settings())
    posting = db.scalar(select(Posting).where(Posting.title == 'Cloud Engineer Unklar'))
    assert (posting.seniority, posting.seniority_source) == (None, 'llm')
    calls = len(fake.llm_calls)
    daily.run_daily(get_settings())
    assert 'Cloud Engineer Unklar' not in [t for batch in asked(fake, 'levels')[len([1 for c in fake.llm_calls[:calls] if c[0] == 'levels']):] for t in batch]


def test_a_manual_level_survives_the_years_rule(db, fake):
    from app.pipeline.signals import sync_levels
    daily.run_daily(get_settings())
    posting = db.scalar(select(Posting).where(Posting.title == 'Data Engineer'))
    posting.seniority, posting.seniority_source = 'lead', 'manual'
    db.commit()
    sync_levels(db)
    db.expire_all()
    assert db.get(Posting, posting.id).seniority == 'lead'
