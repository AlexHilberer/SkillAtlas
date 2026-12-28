"""Small single-task LLM calls for what the rules leave open: jobs outside IT, missing levels, company industries."""
import json
import logging
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update

from .. import foundry
from ..models import Company, DictionaryState, Posting, PostingSkill, TitleDecision
from ..scales import SENIORITY
from ..taxonomy import load
from . import signals
from .clean import parse_lines
from .skills import build_matcher, model_skills

log = logging.getLogger('app.judge')
BATCH = 25
MAX_TITLES, MAX_LEVELS, MAX_COMPANIES, MAX_JOB_TYPES, MAX_SKILLS = 150, 100, 100, 150, 60
SURE, UNSURE = 0.7, 0.4  # from SURE a verdict applies, between UNSURE and SURE it waits for review
INDUSTRY_SURE = 0.6
REQUIREMENTS = 400
JOB_TYPE_TEXT = 1200
SKILLS_TEXT = 6000

JOB_TYPES = """Choose the job type of every IT job by what the person mainly does.
data_engineering: builds data pipelines, ETL, data platforms, warehouses or lakehouses.
ai: machine learning, data science, LLM or NLP, AI engineering.
analytics: business intelligence, reporting, data or business analysis.
engineering: engineering outside software: mechanical, electrical, process, civil, aerospace.
cloud: devops, SRE, platform, cloud, network, system or infrastructure engineering, IT operations and support.
data: database administration, data modelling, data governance and other data management.
software: software, web and app development, testing and QA, embedded software.
consulting: IT or management consulting, architects, project, product and programme management, scrum.
other: anything that fits none, including jobs outside IT.
Judge by the duties described in the ad, not by single words of the title. The company only helps when the duties are unclear.
confidence: 0 to 1."""

TITLES = """Decide for every job title whether it is IT work.
on_topic true: data, analytics, AI, software, cloud, infrastructure, IT support, IT consulting, business intelligence, IT studies.
on_topic false: sales, marketing, HR, finance, office work, mechanical or electrical engineering, building architecture, natural science.
Examples: "Salesforce Solution Architect" true, "Marketingleitung" false, "Kooperatives Studium Informatik" true.
confidence: 0 to 1, low when the title alone does not tell."""
LEVELS = """Choose the level of every job from its title and requirements: intern, junior, mid, senior, lead or none.
intern: internship, working student, thesis, trainee programme. junior: up to about 2 years or first experience.
mid: about 2 to 5 years. senior: about 5 or more years, expert, owns architecture or decisions.
lead: leads people or a team (head of, manager of people). none: neither the title nor the requirements give any hint of the level. Use the years of experience the ad asks for; a senior title wins over years.
Examples: "erste Erfahrung mit Python" junior, "mehrjährige Erfahrung" mid, "führst ein Team von 5" lead.
confidence: 0 to 1, low when title and text give no hint."""
JOB_TYPE_FIELDS = {'job_type': {'type': 'string', 'enum': [name for name, _ in signals.JOB_TYPES] + ['other']}, 'confidence': {'type': 'number'}}
TITLE_FIELDS = {'on_topic': {'type': 'boolean'}, 'confidence': {'type': 'number'}}
LEVEL_FIELDS = {'level': {'type': 'string', 'enum': [*SENIORITY, 'none']}, 'confidence': {'type': 'number'}}
SKILLS = """List the skills of every job ad: required = skills, technologies, tools, methods, domain skills and soft skills the ad demands, plus the core technologies of the role named in the duties; preferred = named as nice-to-have, plus or bonus.
Use the usual short English standard name (Python, SQL, Power BI, Microsoft Azure, Docker, Machine Learning, Scrum, Communication, Teamwork). One entry per skill. Not skills: spoken languages, degrees, job titles, years of experience, benefits, company names, generic words like experience or knowledge."""
SKILL_LIST = {'type': 'array', 'items': {'type': 'string'}}
SKILL_FIELDS = {'required': SKILL_LIST, 'preferred': SKILL_LIST}
COMPANIES = """Choose the industry of every company from its name and text.
confidence: 0 to 1, low when you are guessing."""


@dataclass
class Tokens:
    """LLM tokens used by the calls of one processing pass, stored with the run."""
    spent: int = 0


def company_fields() -> dict:
    return {'industry': {'type': 'string', 'enum': list(load('industries'))}, 'confidence': {'type': 'number'}}


def ask(settings, usage: Tokens, task: str, instructions: str, items: list[dict], fields: dict) -> list[dict]:
    """One call per batch of items, each with only this task."""
    schema = {'type': 'object', 'additionalProperties': False, 'required': [task], 'properties': {task: {
        'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['id', *fields],
                                   'properties': {'id': {'type': 'integer'}, **fields}}}}}
    verdicts = []
    for start in range(0, len(items), BATCH):
        batch = items[start:start + BATCH]
        content = json.dumps({task: batch}, ensure_ascii=False)
        answer, tokens = foundry.structured(settings, instructions=instructions, content=content, schema=schema)
        usage.spent += tokens
        verdicts += answer[task]
    return verdicts


def judge_jobs(db, settings, usage: Tokens) -> dict:
    """Rules settle the obvious titles first; the LLM sees the rest, then the levels of the jobs still shown."""
    counts = {'titles_off_topic': 0, 'titles_to_review': 0, 'levels_inferred': 0, 'levels_to_review': 0}
    _settle_obvious_titles(db)
    _judge_titles(db, settings, usage, counts)
    _judge_job_types(db, settings, usage)
    _judge_levels(db, settings, usage, counts)
    _judge_skills(db, settings, usage)
    db.flush()
    return counts


def judge_companies(db, settings, usage: Tokens) -> dict:
    counts = {'companies_classified': 0}
    _judge_companies(db, settings, usage, counts)
    db.flush()
    return counts


def _settle_obvious_titles(db, title_keys: list[str] | None = None) -> None:
    open_titles = db.execute(select(Posting.title_key, func.max(Posting.title)).where(
        Posting.title_key.not_in(select(TitleDecision.title_key)),
        Posting.title_key.in_(title_keys) if title_keys is not None else True).group_by(Posting.title_key)).all()
    for key, title in open_titles:
        if signals.OFF_TOPIC_TITLES.search(title) and not signals.IT_WORDS.search(title):
            db.add(TitleDecision(title_key=key, title=title, on_topic=False, confidence=1, decided_by='rule'))
    db.flush()


def job_type_item(index: int, posting: Posting, company: str | None) -> dict:
    return {'id': index, 'title': posting.title, 'company': company, 'text': (posting.text or '')[:JOB_TYPE_TEXT]}


def _judge_job_types(db, settings, usage: Tokens, ids: list[int] | None = None) -> None:
    """The model gives every job its type from title, company and the start of the text, hidden jobs too."""
    rows = db.execute(select(Posting, Company.name).outerjoin(Company, Company.id == Posting.company_id).where(
        Posting.job_type_asked.is_(False), Posting.id.in_(ids) if ids is not None else True)
        .order_by(Posting.first_seen.desc()).limit(MAX_JOB_TYPES)).all()
    verdicts = ask(settings, usage, 'job_types', JOB_TYPES, [job_type_item(i, p, company) for i, (p, company) in enumerate(rows)], JOB_TYPE_FIELDS)
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(rows):
            posting = rows[verdict['id']][0]
            posting.job_type_model = posting.job_type = verdict['job_type']
            posting.job_type_asked = True
    db.flush()


def _judge_titles(db, settings, usage: Tokens, counts: dict, title_keys: list[str] | None = None) -> None:
    titles = db.execute(select(Posting.title_key, func.max(Posting.title)).where(
        Posting.title_key.not_in(select(TitleDecision.title_key)),
        Posting.title_key.in_(title_keys) if title_keys is not None else True)
        .group_by(Posting.title_key).order_by(func.max(Posting.first_seen).desc()).limit(MAX_TITLES)).all()
    verdicts = ask(settings, usage, 'titles', TITLES, [{'id': i, 'title': title} for i, (_, title) in enumerate(titles)],
                   TITLE_FIELDS)
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(titles):
            key, title = titles[verdict['id']]
            outside = not verdict['on_topic'] and verdict['confidence'] >= UNSURE
            hidden = outside and verdict['confidence'] >= SURE
            db.merge(TitleDecision(title_key=key, title=title, on_topic=not hidden, confidence=verdict['confidence'], decided_by='llm',
                                   status='pending' if outside and not hidden else 'applied'))
            counts['titles_off_topic'] += hidden
            counts['titles_to_review'] += outside and not hidden
    db.flush()


def _judge_levels(db, settings, usage: Tokens, counts: dict, ids: list[int] | None = None) -> None:
    postings = db.scalars(select(Posting).where(
        Posting.level_asked.is_(False), Posting.seniority_source.is_distinct_from('manual'), Posting.extracted_version.is_not(None),
        Posting.id.in_(ids) if ids is not None else True)
        .order_by(Posting.first_seen.desc()).limit(MAX_LEVELS)).all()
    verdicts = ask(settings, usage, 'levels', LEVELS,
                   [{'id': i, 'title': p.title, 'requirements': _requirements(p.text)} for i, p in enumerate(postings)],
                   LEVEL_FIELDS)
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(postings):
            posting = postings[verdict['id']]
            posting.level_asked = True
            if verdict['level'] != 'none' and verdict['confidence'] >= SURE:
                posting.seniority_model = posting.seniority = verdict['level']
                posting.seniority_source, posting.seniority_suggested = 'llm', None
                counts['levels_inferred'] += 1
            elif posting.seniority is not None:
                continue  # a rule gave a level and the model is not sure enough to replace it
            elif verdict['level'] != 'none' and verdict['confidence'] >= UNSURE:
                posting.seniority_suggested, posting.seniority_source = verdict['level'], 'suggested'
                counts['levels_to_review'] += 1
            else:
                posting.seniority_source = 'llm'  # no hint or too unsure, asked once


def skills_item(index: int, posting: Posting) -> dict:
    return {'id': index, 'title': posting.title, 'text': (posting.text or '')[:SKILLS_TEXT]}


def _judge_skills(db, settings, usage: Tokens, ids: list[int] | None = None) -> None:
    """The model reads every extracted ad once; the skills it names that the dictionary knows replace the matcher's."""
    postings = db.scalars(select(Posting).where(
        Posting.skills_model.is_(None), Posting.text.is_not(None), Posting.extracted_version.is_not(None),
        Posting.id.in_(ids) if ids is not None else True).order_by(Posting.first_seen.desc()).limit(MAX_SKILLS)).all()
    verdicts = ask(settings, usage, 'skills', SKILLS, [skills_item(i, p) for i, p in enumerate(postings)], SKILL_FIELDS)
    matcher, version = build_matcher(db), db.get(DictionaryState, 1).version
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(postings):
            posting = postings[verdict['id']]
            posting.skills_model = {'required': verdict['required'], 'preferred': verdict['preferred']}
            if named := model_skills(posting.skills_model, matcher):
                db.execute(delete(PostingSkill).where(PostingSkill.posting_id == posting.id))
                db.add_all(PostingSkill(posting_id=posting.id, skill_id=skill_id, importance=level, dictionary_version=version)
                           for skill_id, level in named.items())
    db.flush()


def _judge_companies(db, settings, usage: Tokens, counts: dict) -> None:
    companies = db.scalars(select(Company).where(Company.industry_source.is_(None) | (Company.industry_source == 'source'))
                           .join(Posting, Posting.company_id == Company.id)
                           .group_by(Company.id).order_by(func.count().desc(), Company.id).limit(MAX_COMPANIES)).all()
    verdicts = ask(settings, usage, 'companies', COMPANIES,
                   [{'id': i, 'name': c.name, 'text': (c.industry_raw or c.description or '')[:120]} for i, c in enumerate(companies)],
                   company_fields())
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(companies):
            company = companies[verdict['id']]
            company.industry_source = 'llm'  # also when unsure, so that it is not asked again; an unsure answer keeps the board's label
            if verdict['confidence'] >= INDUSTRY_SURE:
                company.industry = verdict['industry']
                counts['companies_classified'] += 1


def _requirements(posting_text: str | None) -> str:
    """The requirements part says most about the level, and it keeps the prompt short."""
    lines = parse_lines(posting_text or '')
    return ' '.join(line.text for line in lines if line.section == 'requirements')[:REQUIREMENTS] or (posting_text or '')[:REQUIREMENTS]
