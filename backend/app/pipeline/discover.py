"""Finds new skill names by statistics and has the LLM judge them in small batches with only this task."""
import re
from collections import Counter, defaultdict

from sqlalchemy import select

from ..dictionary import apply_decision
from ..models import Posting, SkillDecision
from ..taxonomy import CATEGORIES
from .clean import parse_lines
from .judge import Budget, ask
from .skills import build_matcher
from .terms import candidate_terms

MIN_COMPANIES = 3
MAX_TERMS = 40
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
category: platform (one concrete cloud, data or business platform; an umbrella term for a class of products such as ERP or CRM is
technical and other), database (storage, query engines), bi (reporting, analysis), pipeline (data
integration, modeling, governance), ai (machine learning, LLMs), devops (infrastructure, operations), language (programming), other.
confidence: 0 to 1."""
FIELDS = {'verdict': {'type': 'string', 'enum': ['skill', 'noise']}, 'canonical': {'type': 'string'},
          'kind': {'type': 'string', 'enum': KINDS}, 'category': {'type': 'string', 'enum': CATEGORIES}, 'confidence': {'type': 'number'}}


def discover(db, settings, budget: Budget) -> dict:
    terms = find_terms(db)[:MAX_TERMS]
    counts = {'terms_judged': 0, 'new_skills': 0, 'terms_to_review': 0}
    verdicts = ask(settings, budget, 'terms', INSTRUCTIONS,
                   [{'id': i, 'term': t['display'], 'context': t['snippet']} for i, t in enumerate(terms)], FIELDS)
    _store_verdicts(db, terms, verdicts, counts)
    db.flush()
    return counts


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
