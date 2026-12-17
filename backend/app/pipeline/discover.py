"""Finds new skill names by statistics and has the LLM judge them, with at most one call per run."""
import json
import logging
import re
from collections import Counter, defaultdict
from datetime import date

from sqlalchemy import func, select

from .. import foundry
from ..dictionary import apply_decision
from ..models import Company, Posting, Run, SkillDecision, TitleDecision
from ..scales import SENIORITY
from ..taxonomy import CATEGORIES, load
from .clean import parse_lines
from .skills import build_matcher
from .terms import candidate_terms

log = logging.getLogger('app.discover')
MIN_COMPANIES = 3
MAX_TERMS = 40
MAX_COMPANIES = 20
MAX_TITLES = 150
OFF_TOPIC = 0.7
MAX_LEVELS = 100
LEVEL_SURE = 0.7
REQUIREMENTS = 400
# Titles the rules already place in the field are not asked.
UNSURE_TYPES = ('other', 'engineering', 'consulting')
AUTO_APPLY = 0.8
SNIPPET = 45
KINDS = ['technical', 'tool', 'methodology', 'soft']

INSTRUCTIONS = """You maintain a skill dictionary built from German, English and French IT job postings.
For every term decide the verdict:
- skill: a concrete skill, technology, product, method or certification that a person can have.
- noise: everything else, such as job titles, degrees, fields of study, spoken languages, companies, places, generic nouns
  ("Management", "Cloud", "API", "Entwicklung"), verbs, parts of a longer name, or words from boilerplate text.
canonical: the established English name. Use the common name if the term is a spelling, abbreviation or translation
("Postgres DB" -> "PostgreSQL"). For noise repeat the term.
kind: technical (language, field of knowledge), tool (product, platform, library), methodology (process, practice, standard), soft.
category: platform (cloud, data or business platform), database (storage, query engines), bi (reporting, analysis), pipeline (data
integration, modeling, governance), ai (machine learning, LLMs), devops (infrastructure, operations), language (programming), other.
confidence: 0 to 1.
For every company choose the industry from its name and text. Use a low confidence when you are guessing.
For every job title decide on_topic: true if the job is IT work, such as data, analytics, AI, software, cloud, infrastructure,
IT support, IT consulting, business intelligence or IT studies; false if it is outside IT, such as sales, marketing, HR, finance,
office work, mechanical or electrical engineering, architecture of buildings, or natural science.
For every job choose its level from title and requirements: intern, junior, mid, senior or lead. Lead only when the job leads
people or a team. Use a low confidence when the text gives no hint."""


def schema() -> dict:
    def items(properties: dict) -> dict:
        return {'type': 'array', 'items': {'type': 'object', 'properties': properties, 'required': list(properties),
                                           'additionalProperties': False}}
    number = {'type': 'number'}
    return {'type': 'object', 'additionalProperties': False, 'required': ['terms', 'companies', 'titles', 'levels'], 'properties': {
        'terms': items({'id': {'type': 'integer'}, 'verdict': {'type': 'string', 'enum': ['skill', 'noise']},
                        'canonical': {'type': 'string'}, 'kind': {'type': 'string', 'enum': KINDS},
                        'category': {'type': 'string', 'enum': CATEGORIES}, 'confidence': number}),
        'companies': items({'id': {'type': 'integer'}, 'confidence': number,
                            'industry': {'type': 'string', 'enum': list(load('industries'))}}),
        'titles': items({'id': {'type': 'integer'}, 'on_topic': {'type': 'boolean'}, 'confidence': number}),
        'levels': items({'id': {'type': 'integer'}, 'level': {'type': 'string', 'enum': list(SENIORITY)}, 'confidence': number})}}


def discover(db, settings) -> tuple[dict, int]:
    """Returns (counts, tokens)."""
    terms = find_terms(db)[:MAX_TERMS]
    companies = db.scalars(select(Company).where(Company.industry_source.is_(None))
                           .join(Posting, Posting.company_id == Company.id)
                           .group_by(Company.id).order_by(func.count().desc(), Company.id).limit(MAX_COMPANIES)).all()
    titles = db.execute(select(Posting.title_key, func.max(Posting.title)).where(
        Posting.job_type.in_(UNSURE_TYPES), Posting.title_key.not_in(select(TitleDecision.title_key)))
        .group_by(Posting.title_key).order_by(func.max(Posting.first_seen).desc()).limit(MAX_TITLES)).all()
    unlevelled = db.scalars(select(Posting).where(
        Posting.seniority.is_(None), Posting.seniority_source.is_(None), Posting.extracted_version.is_not(None),
        Posting.title_key.not_in(select(TitleDecision.title_key).where(TitleDecision.on_topic.is_(False))))
        .order_by(Posting.first_seen.desc()).limit(MAX_LEVELS)).all()
    counts = {'terms_judged': 0, 'new_skills': 0, 'terms_to_review': 0, 'companies_classified': 0, 'titles_off_topic': 0,
              'levels_inferred': 0}
    if not terms and not companies and not titles and not unlevelled:
        return counts, 0
    content = json.dumps({
        'terms': [{'id': i, 'term': t['display'], 'context': t['snippet']} for i, t in enumerate(terms)],
        'companies': [{'id': c.id, 'name': c.name, 'text': (c.industry_raw or c.description or '')[:120]}
                      for c in companies],
        'titles': [{'id': i, 'title': title} for i, (_, title) in enumerate(titles)],
        'levels': [{'id': i, 'title': p.title, 'requirements': _requirements(p.text)} for i, p in enumerate(unlevelled)]}, ensure_ascii=False)
    used_today = db.scalar(select(func.coalesce(func.sum(Run.llm_tokens), 0)).where(func.date(Run.started_at) == date.today()))
    if used_today + len(content) // 3 > settings.llm_daily_token_cap:
        log.warning('daily token cap reached, skipping the LLM step')
        return counts, 0
    answer, tokens = foundry.structured(settings, instructions=INSTRUCTIONS, content=content, schema=schema())
    _store_verdicts(db, terms, answer['terms'], counts)
    by_id = {c.id: c for c in companies}
    for verdict in answer['companies']:
        company = by_id.get(verdict['id'])
        if company:
            company.industry_source = 'llm'  # also set when unsure, so that it is not asked again
            if verdict['confidence'] >= 0.6:
                company.industry = verdict['industry']
                counts['companies_classified'] += 1
    for verdict in answer['titles']:
        if 0 <= verdict['id'] < len(titles):
            key, title = titles[verdict['id']]
            # Unsure verdicts keep the job visible.
            off = not verdict['on_topic'] and verdict['confidence'] >= OFF_TOPIC
            db.merge(TitleDecision(title_key=key, title=title, on_topic=not off, confidence=verdict['confidence'], decided_by='llm'))
            counts['titles_off_topic'] += off
    for verdict in answer['levels']:
        if 0 <= verdict['id'] < len(unlevelled):
            posting = unlevelled[verdict['id']]
            posting.seniority_source = 'llm'  # also when unsure, so that it is not asked again
            if verdict['confidence'] >= LEVEL_SURE:
                posting.seniority = verdict['level']
                counts['levels_inferred'] += 1
    db.flush()
    return counts, tokens


def _requirements(text: str | None) -> str:
    """The requirements part says most about the level, and it keeps the prompt short."""
    lines = parse_lines(text or '')
    return ' '.join(line.text for line in lines if line.section == 'requirements')[:REQUIREMENTS] or (text or '')[:REQUIREMENTS]


def _store_verdicts(db, terms: list[dict], verdicts: list[dict], counts: dict) -> None:
    for verdict in verdicts:
        if not 0 <= verdict['id'] < len(terms) or db.get(SkillDecision, terms[verdict['id']]['term']):
            continue
        term = terms[verdict['id']]
        decision = SkillDecision(
            term=term['term'], display=term['display'], verdict=verdict['verdict'], target=verdict['canonical'].strip(),
            kind=verdict['kind'], category=verdict['category'], confidence=verdict['confidence'], postings=term['postings'], status='pending',
            decided_by='llm')
        db.add(decision)
        counts['terms_judged'] += 1
        if verdict['verdict'] == 'noise':
            decision.status = 'applied'
        elif verdict['confidence'] >= AUTO_APPLY:
            apply_decision(db, decision)
            counts['new_skills'] += 1
        else:
            counts['terms_to_review'] += 1
        db.flush()


def find_terms(db) -> list[dict]:
    """Undecided terms of at least 3 companies that mostly occur in the job part of postings. Most frequent first."""
    matcher = build_matcher(db)
    decided = set(db.scalars(select(SkillDecision.term)))
    companies, display, snippet = defaultdict(set), {}, {}
    postings, elsewhere, lower_case = Counter(), Counter(), Counter()
    rows = db.execute(select(Posting.company_id, Posting.text).where(Posting.text.is_not(None))).all()
    for company_id, text in rows:
        lines = parse_lines(text)
        lower_case.update(set(re.findall(r'(?<!\w)[a-zà-ÿ][\wà-ÿ\-]+', text)))
        other_text = ' '.join(line.text for line in lines if line.section in ('about', 'benefits', 'other')).lower()
        for term, spelling in candidate_terms(lines, matcher).items():
            if term in decided:
                continue
            companies[term].add(company_id)
            display.setdefault(term, spelling)
            postings[term] += 1
            elsewhere[term] += term in other_text
            if term not in snippet:
                line = next((line.text for line in lines if spelling in line.text), spelling)
                at = line.index(spelling)
                snippet[term] = line[max(0, at - SNIPPET):at + len(spelling) + SNIPPET]
    found = [t for t, c in companies.items() if len(c) >= MIN_COMPANIES
             and elsewhere[t] < postings[t] / 2
             and all(lower_case[w] < postings[t] for w in t.split())]
    found.sort(key=lambda t: (-len(companies[t]), t))
    return [{'term': t, 'display': display[t], 'postings': postings[t], 'snippet': snippet[t]} for t in found]
