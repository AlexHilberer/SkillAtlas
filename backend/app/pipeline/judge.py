"""Small single-task LLM calls for what the rules leave open: jobs outside IT, missing levels, company industries."""
import json
import logging
from datetime import date

from sqlalchemy import func, select

from .. import foundry
from ..models import Company, Posting, Run, TitleDecision
from ..scales import SENIORITY
from ..taxonomy import load
from . import signals
from .clean import parse_lines

log = logging.getLogger('app.judge')
BATCH = 25
MAX_TITLES, MAX_LEVELS, MAX_COMPANIES = 150, 100, 20
SURE, UNSURE = 0.7, 0.4  # from SURE a verdict applies, between UNSURE and SURE it waits for review
INDUSTRY_SURE = 0.6
ANSWER_TOKENS = 30  # per item, so that the estimate also counts the answer
REQUIREMENTS = 400
# Titles the job type rules already place in IT are never judged.
UNSURE_TYPES = ('other', 'engineering', 'consulting')

TITLES = """Decide for every job title whether it is IT work.
on_topic true: data, analytics, AI, software, cloud, infrastructure, IT support, IT consulting, business intelligence, IT studies.
on_topic false: sales, marketing, HR, finance, office work, mechanical or electrical engineering, building architecture, natural science.
Examples: "Salesforce Solution Architect" true, "Marketingleitung" false, "Kooperatives Studium Informatik" true.
confidence: 0 to 1, low when the title alone does not tell."""
LEVELS = """Choose the level of every job from its title and requirements: intern, junior, mid, senior or lead.
lead only when the job leads people or a team. junior for first experience or graduates, mid for several years,
senior for many years or expert knowledge.
Examples: "erste Erfahrung mit Python" junior, "mehrjährige Erfahrung" mid, "führst ein Team von 5" lead.
confidence: 0 to 1, low when title and text give no hint."""
COMPANIES = """Choose the industry of every company from its name and text.
confidence: 0 to 1, low when you are guessing."""


class Budget:
    """The day's LLM tokens, shared by all calls of a run."""

    def __init__(self, db, settings):
        self.cap = settings.llm_daily_token_cap
        self.used = db.scalar(select(func.coalesce(func.sum(Run.llm_tokens), 0)).where(func.date(Run.started_at) == date.today()))
        self.spent = 0

    def allows(self, prompt: str, items: int) -> bool:
        return self.used + self.spent + len(prompt) // 3 + ANSWER_TOKENS * items <= self.cap


def ask(settings, budget: Budget, task: str, instructions: str, items: list[dict], fields: dict) -> list[dict]:
    """One call per batch of items, each with only this task. Stops at the daily token cap."""
    schema = {'type': 'object', 'additionalProperties': False, 'required': [task], 'properties': {task: {
        'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['id', *fields],
                                   'properties': {'id': {'type': 'integer'}, **fields}}}}}
    verdicts = []
    for start in range(0, len(items), BATCH):
        batch = items[start:start + BATCH]
        content = json.dumps({task: batch}, ensure_ascii=False)
        if not budget.allows(instructions + content, len(batch)):
            log.warning('daily token cap reached, %s stops after %d of %d', task, start, len(items))
            break
        answer, tokens = foundry.structured(settings, instructions=instructions, content=content, schema=schema)
        budget.spent += tokens
        verdicts += answer[task]
    return verdicts


def judge_jobs(db, settings, budget: Budget) -> dict:
    """Rules settle the obvious titles first; the LLM sees the rest, then the levels of the jobs still shown."""
    counts = {'titles_off_topic': 0, 'titles_to_review': 0, 'levels_inferred': 0, 'levels_to_review': 0}
    _settle_obvious_titles(db)
    _judge_titles(db, settings, budget, counts)
    _judge_levels(db, settings, budget, counts)
    db.flush()
    return counts


def judge_companies(db, settings, budget: Budget) -> dict:
    counts = {'companies_classified': 0}
    _judge_companies(db, settings, budget, counts)
    db.flush()
    return counts


def _settle_obvious_titles(db) -> None:
    open_titles = db.execute(select(Posting.title_key, func.max(Posting.title)).where(
        Posting.job_type.in_(UNSURE_TYPES), Posting.title_key.not_in(select(TitleDecision.title_key))).group_by(Posting.title_key)).all()
    for key, title in open_titles:
        if signals.OFF_TOPIC_TITLES.search(title) and not signals.IT_WORDS.search(title):
            db.add(TitleDecision(title_key=key, title=title, on_topic=False, confidence=1, decided_by='rule'))
    db.flush()


def _judge_titles(db, settings, budget: Budget, counts: dict) -> None:
    titles = db.execute(select(Posting.title_key, func.max(Posting.title)).where(
        Posting.job_type.in_(UNSURE_TYPES), Posting.title_key.not_in(select(TitleDecision.title_key)))
        .group_by(Posting.title_key).order_by(func.max(Posting.first_seen).desc()).limit(MAX_TITLES)).all()
    verdicts = ask(settings, budget, 'titles', TITLES, [{'id': i, 'title': title} for i, (_, title) in enumerate(titles)],
                   {'on_topic': {'type': 'boolean'}, 'confidence': {'type': 'number'}})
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


def _judge_levels(db, settings, budget: Budget, counts: dict) -> None:
    postings = db.scalars(select(Posting).where(
        Posting.seniority.is_(None), Posting.seniority_source.is_(None), Posting.extracted_version.is_not(None),
        Posting.title_key.not_in(select(TitleDecision.title_key).where(TitleDecision.on_topic.is_(False))))
        .order_by(Posting.first_seen.desc()).limit(MAX_LEVELS)).all()
    verdicts = ask(settings, budget, 'levels', LEVELS,
                   [{'id': i, 'title': p.title, 'requirements': _requirements(p.text)} for i, p in enumerate(postings)],
                   {'level': {'type': 'string', 'enum': list(SENIORITY)}, 'confidence': {'type': 'number'}})
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(postings):
            posting = postings[verdict['id']]
            if verdict['confidence'] >= SURE:
                posting.seniority, posting.seniority_source = verdict['level'], 'llm'
                counts['levels_inferred'] += 1
            elif verdict['confidence'] >= UNSURE:
                posting.seniority_suggested, posting.seniority_source = verdict['level'], 'suggested'
                counts['levels_to_review'] += 1
            else:
                posting.seniority_source = 'llm'  # asked, so that it is not asked again


def _judge_companies(db, settings, budget: Budget, counts: dict) -> None:
    companies = db.scalars(select(Company).where(Company.industry_source.is_(None))
                           .join(Posting, Posting.company_id == Company.id)
                           .group_by(Company.id).order_by(func.count().desc(), Company.id).limit(MAX_COMPANIES)).all()
    verdicts = ask(settings, budget, 'companies', COMPANIES,
                   [{'id': i, 'name': c.name, 'text': (c.industry_raw or c.description or '')[:120]} for i, c in enumerate(companies)],
                   {'industry': {'type': 'string', 'enum': list(load('industries'))}, 'confidence': {'type': 'number'}})
    for verdict in verdicts:
        if 0 <= verdict['id'] < len(companies):
            company = companies[verdict['id']]
            company.industry_source = 'llm'  # also when unsure, so that it is not asked again
            if verdict['confidence'] >= INDUSTRY_SURE:
                company.industry = verdict['industry']
                counts['companies_classified'] += 1


def _requirements(posting_text: str | None) -> str:
    """The requirements part says most about the level, and it keeps the prompt short."""
    lines = parse_lines(posting_text or '')
    return ' '.join(line.text for line in lines if line.section == 'requirements')[:REQUIREMENTS] or (posting_text or '')[:REQUIREMENTS]
