import pytest
from sqlalchemy import select

from app.models import Posting, PostingLanguage, PostingSkill, Skill, TermWeek
from app.pipeline import signals
from app.pipeline.clean import Line, detect_languages, parse_location, title_key
from app.pipeline.dedup import build_silver
from app.pipeline.extract import extract
from app.pipeline.scrape import store
from tests.fixtures.postings import ENGLISH, FRENCH, GERMAN, payload


def process(db, text, **kw):
    store(db, 'indeed', payload(description=text, **kw))
    build_silver(db)
    extract(db)
    db.commit()
    posting = db.scalar(select(Posting))
    skills = dict(db.execute(select(Skill.name, PostingSkill.importance).join(PostingSkill)).all())
    spoken = {row.language: (row.level, row.importance) for row in db.scalars(select(PostingLanguage))}
    return posting, skills, spoken


def test_german_posting(db):
    p, skills, spoken = process(db, GERMAN)
    assert (p.language, p.years_min, p.education, p.workload) == ('de', 3, 'vocational', 'flexible')
    assert (p.employment_type, p.working_model) == ('permanent', 'hybrid')
    assert (p.salary_min, p.salary_max, p.salary_source) == (65000, 80000, 'text')
    assert skills['Python'] == skills['SQL'] == 'required'
    assert skills['Golang'] == skills['Rust'] == skills['Terraform'] == skills['Kubernetes'] == 'preferred'
    assert skills['Databricks'] == 'unspecified' and 'Data Vault' in skills
    assert 'Tableau' not in skills, 'benefits are not requirements'
    assert spoken['de'] == ('C1', 'required') and spoken['en'] == ('B2', 'required')
    assert spoken['fr'][1] == 'preferred' and 'es' not in spoken


def test_english_posting(db):
    p, skills, spoken = process(db, ENGLISH, title='Senior DevOps Engineer')
    assert (p.language, p.years_min, p.seniority, p.working_model) == ('en', 5, 'senior', 'remote')
    assert skills['Golang'] == skills['Terraform'] == 'required' and skills['Ansible'] == 'preferred'
    assert not {'R', 'React', 'Microsoft Excel', 'SAFe', 'GitLab'} & skills.keys()
    assert spoken['en'] == ('C1', 'required') and spoken['lb'][1] == 'preferred'
    assert spoken['fr'][1] == spoken['de'][1] == 'alternative'


def test_french_posting(db):
    p, skills, spoken = process(db, FRENCH)
    assert (p.language, p.years_min, p.education, p.employment_type, p.working_model) == \
        ('fr', 4, 'master', 'permanent', 'hybrid')
    assert skills['Snowflake'] == 'required' and skills['dbt'] == 'preferred'
    assert spoken['fr'] == ('C1', 'required') and spoken['en'] == ('B2', 'required') and spoken['de'][1] == 'preferred'


@pytest.mark.parametrize(('text', 'expected'), [
    ('English, German and Luxembourgish are considered assets', {'en': 'preferred', 'de': 'preferred', 'lb': 'preferred'}),
    ('Good command of French or German', {'fr': 'alternative', 'de': 'alternative'}),
    ('excellent communication skills and an ability to navigate the dynamics of a team in the Luxembourgish context', {}),
    ('Traveling around Germany and Poland', {}),
    ('A good command of French is not a pre-requisite', {}),
])
def test_language_importance(text, expected):
    found = signals.languages([Line('requirements', text, True, False)])
    assert {k: v[1] for k, v in found.items()} == expected


@pytest.mark.parametrize(('text', 'expected'), [
    ('Deutsch (C1) und Englisch (B2)', {'de': 'C1', 'en': 'B2'}),
    ('Sehr gute Deutsch- und Englischkenntnisse', {'de': 'C1', 'en': 'C1'}),
    ('Languages: French Fluent mandatory, English professional', {'fr': 'C1', 'en': 'B2'}),
])
def test_language_level(text, expected):
    found = signals.languages([Line('requirements', text, True, False)])
    assert {k: v[0] for k, v in found.items()} == expected


@pytest.mark.parametrize(('text', 'expected'), [
    ('Gehalt: 70k - 90k €', (70000, 90000)), ('Salary €70,000–€90,000 per year', (70000, 90000)),
    ('Gehalt ab 4.500 € brutto im Monat', (54000, 54000)), ('Umsatz von 70.000 € bis 90.000 €', None),
])
def test_salary(text, expected):
    assert signals.salary_from_text(text) == expected


def test_source_salary_is_converted_to_a_year():
    assert signals.salary_from_source({'interval': 'hourly', 'min_amount': 30.0, 'currency': 'EUR'}) == (62400, 62400)


def test_unknown_terms_are_counted_once_per_job(db):
    process(db, GERMAN.replace('Python und SQL', 'Python und Zorblax'))
    posting = db.scalar(select(Posting))
    posting.extracted_version = None
    extract(db)
    row = db.scalar(select(TermWeek).where(TermWeek.term == 'zorblax'))
    assert row.postings == 1 and db.scalar(select(TermWeek).where(TermWeek.term == 'python')) is None


def test_title_and_location_keys():
    assert title_key('Data Engineer (m/w/d) Saarbrücken', ['Saarbrücken']) == title_key('Data Engineer (all genders)')
    assert parse_location('Luxemburg, L0L, Luxembourg') == {'name': 'Luxembourg', 'region': None, 'country': 'Luxembourg'}
    assert parse_location('Luxembourg')['name'] == 'Unspecified'
    assert parse_location('Luxem...') == {'name': 'Unspecified', 'region': None, 'country': 'Luxembourg'}
    assert parse_location('Trier, Germ…')['country'] == 'Germany' and parse_location('Foo, X...')['country'] == 'X...'


def test_every_ad_language_is_required_at_b2(db):
    _, _, spoken = process(db, GERMAN.replace('Deutsch', 'Sprache') + '\n\n' + ENGLISH)
    assert spoken['de'] == spoken['en'] == ('B2', 'required')


@pytest.mark.parametrize(('text', 'expected'), [
    (GERMAN, ['de']), (ENGLISH, ['en']), (FRENCH, ['fr']), (GERMAN + '\n\n' + ENGLISH, ['de', 'en']),
    (ENGLISH + '\n\nBewerben Sie sich mit Ihrem Lebenslauf und wir melden uns bei Ihnen.', ['en']), ('', [])])
def test_languages_of_a_text(text, expected):
    assert detect_languages(text) == expected


@pytest.mark.parametrize('title, expected', [
    ('Senior Cloud Data Engineer - Databricks (all genders)', 'data_engineering'), ('Ingénieur Data Senior', 'data_engineering'),
    ('AI & Automation Consultant SAP', 'ai'), ('IA Engineer / Développeur (H/F)', 'ai'), ('Data Scientist (gn)', 'ai'),
    ('Cloud/DevOps Engineer – Rejoins une entreprise AI native', 'cloud'), ('Systemadministrator (m/w/d)', 'cloud'),
    ('System Manager Data Center Windows', 'cloud'), ('Security Engineer', 'cloud'), ('Analyste de données', 'analytics'),
    ('Enterprise Data Governance Lead', 'data'), ('Senior Fullstack Entwickler (m/w/d)', 'software'),
    ('Mechanical Engineer - Fire suppression', 'engineering'), ('Senior Product Owner (m/w/d)', 'consulting'), ('In-house Legal Counsel', 'other'),
    ('Development Lead C#/.NET', 'software'), ('Consultant C++', 'software'), ('Senior Lead Researcher – Polymer Chemist', 'other'),
    ('Data Center - Supply Chain Manager', 'data'), ('Senior Engineer, Embedded Software / Linux', 'software')])
def test_job_type_from_the_title(title, expected):
    assert signals.job_type(title) == expected


def test_job_board_industry_labels_map_to_the_right_industry():
    from app.pipeline.dedup import map_industry
    assert map_industry('Anlage- & Vermögensverwaltung') == 'Finance & Banking'
    assert map_industry('Herstellung von Transportmitteln') == 'Manufacturing & Engineering'
    assert map_industry('Verwaltung') == 'Public Sector'


def test_company_names_decide_the_industry():
    from app.taxonomy import industry_from_name
    assert industry_from_name('ING') == 'Finance & Banking' and industry_from_name('Engineering AG') is None
    assert industry_from_name('Amazon EU Sarl - A84') == 'Retail & E-Commerce'
    assert industry_from_name('Amazon Logistik Zweibruecken-Contwig GmbH') == 'Transport & Logistics'


def test_unusual_headings_and_soft_skills_count_as_required(db):
    text = """# Risk Analyst

We handle risk for funds.

**We're looking for someone who:**

* Is curious, collaborative and proactive.
* Brings strong analytical, problem-solving and communication skills.
* Works with attention to detail and can work autonomously.
* Knows financial markets, IFRS and fund accounting.

**What we offer**

* Flexible hours and a team that values collaboration.
"""
    _, skills, _ = process(db, text, title='Risk Analyst')
    expected = ['Willingness to Learn', 'Collaboration', 'Initiative', 'Analytical Thinking', 'Problem Solving', 'Communication',
                'Attention to Detail', 'Independence', 'Financial Markets', 'IFRS', 'Fund Accounting']
    assert {name: skills.get(name) for name in expected} == dict.fromkeys(expected, 'required')


def test_german_soft_skills_and_domain_terms(db):
    text = """# Sachbearbeiter

Wir suchen Verstärkung.

## Dein Profil

* Du hast teamorientiertes Denken, sicheres Auftreten und Organisationsgeschick.
* Du arbeitest sorgfältig, belastbar und serviceorientiert.
* Du bringst Kenntnisse in Buchhaltung, Controlling und Vertragsmanagement mit.
"""
    _, skills, _ = process(db, text, title='Sachbearbeiter')
    expected = ['Team orientation', 'Self-Confidence', 'Organizational skills', 'Attention to Detail', 'Resilience',
                'Service Orientation', 'Financial Accounting', 'Controlling', 'Contract Management']
    assert {name: skills.get(name) for name in expected} == dict.fromkeys(expected, 'required')


def test_bare_adjectives_need_another_skill_in_the_line(db):
    _, skills, _ = process(db, 'We build analytical tools.\n\nThe HR teams use them.\n\n* Experience with Python is required.')
    assert 'Analytical Thinking' not in skills and 'Human Resources' not in skills


def test_bold_words_on_their_own_lines_stay_part_of_the_bullet(db):
    text = """# Test Engineer

**Mandatory Requirements**

* At least
  **7 years of relevant experience**
  in software testing.
* Knowledge of
  **Jira and Docker**
  .
* Experience with
  **Linux**
  and
  **Kubernetes**
  is required.

**Our offer**

* Free coffee
"""
    _, skills, _ = process(db, text, title='Test Engineer')
    assert {skills.get(name) for name in ('Docker', 'Linux', 'Kubernetes')} == {'required'}


def test_ad_without_requirements_section_counts_named_skills_as_required(db):
    text = """# Analyst

Perform analysis of statements.

* Degree in finance, 3 years of Python and SQL.
* Excellent communication skills, a good team player.
* Knowledge of Docker is a plus.
"""
    _, skills, _ = process(db, text, title='Analyst')
    assert (skills['Python'], skills['SQL'], skills['Communication'], skills['Teamwork']) == ('required',) * 4
    assert skills['Docker'] == 'preferred'


def test_bold_phrases_inside_a_sentence_stay_part_of_it(db):
    text = """# Engineer

**Ton profil**
Tu maîtrises
**au moins un domaine**
parmi :
* Linux
* Kubernetes

**Nos avantages**
* Docker
"""
    _, skills, _ = process(db, text, title='Engineer')
    assert (skills['Linux'], skills['Kubernetes']) == ('required', 'required') and 'Docker' not in skills


def test_ideally_heading_starts_the_preferred_part(db):
    text = """# Engineer

**You have**

* Python

**Ideally, you will also have**

* Docker
"""
    _, skills, _ = process(db, text, title='Engineer')
    assert (skills['Python'], skills['Docker']) == ('required', 'preferred')


def test_api_and_rest_api_are_one_skill(db):
    text = 'Requirements\n\n* Experience designing APIs and REST API gateways\n* Knowledge of Python\n'
    _, skills, _ = process(db, text, title='Backend Developer')
    assert skills['REST APIs'] == 'required' and 'API Development' not in skills
