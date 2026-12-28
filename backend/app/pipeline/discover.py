"""Finds new skill names by statistics and has the skill agent judge them; jobs with few skills are read by the agent too."""
import json
import re
from collections import Counter, defaultdict

from sqlalchemy import delete, func, select

from ..models import AgentLog, Posting, PostingSkill, SkillDecision, TitleDecision
from .clean import parse_lines
from .judge import Tokens
from .skill_agent import Turn, _log, _terms, agree, apply_proposal, converse, read_sparse_job, settle
from .skills import build_matcher
from .terms import candidate_terms

MIN_COMPANIES = 3
MAX_TERMS = 40
SNIPPET = 45

TERMS = """Task: the terms below occur in the job part of postings of at least three companies and are not in the dictionary. For every
term that is a skill a person can have, look it up and propose an alias of an existing skill or a new skill (the term goes into its aliases).
A skill is a concrete tool, product, language, framework, method or certification, or a technical or professional field a person works in
("GIS", "Asset Management", "APIs", "Data Centre"). An abbreviation, a spelling or a translation (French, German) of a skill is an alias of it.
When a term is a skill but you doubt its kind or name, still propose it. Only these get no proposal: job titles, degrees, spoken languages,
companies, places, the bare generic words ("Management", "Cloud", "Entwicklung"), verbs, parts of a longer name and boilerplate."""
CHUNK = 20
MAX_SPARSE, SPARSE_SKILLS = 100, 3


def discover(db, settings, usage: Tokens) -> dict:
    """The skill agent judges the unknown terms; what it proposes nothing for is remembered as noise."""
    terms = find_terms(db)[:MAX_TERMS]
    counts = {'terms_judged': 0, 'new_skills': 0, 'terms_to_review': 0}
    for start in range(0, len(terms), CHUNK):
        chunk = terms[start:start + CHUNK]
        result = judge_terms(db, settings, chunk)
        usage.spent += result['tokens']
        for term in chunk:
            if term['term'] in result['proposed']:
                decision = db.get(SkillDecision, term['term'])
                if decision:
                    decision.postings = term['postings']
            elif db.get(SkillDecision, term['term']) is None:
                db.add(SkillDecision(term=term['term'], display=term['display'], verdict='noise', target=term['display'], confidence=0.8,
                                     postings=term['postings'], status='applied', decided_by='llm'))
        counts['terms_judged'] += len(chunk)
        counts['new_skills'] += len(result['applied'])
        counts['terms_to_review'] += result['waiting']
        db.flush()
    return counts


def judge_terms(db, settings, chunk: list[dict], forget_noise: bool = False) -> dict:
    """Two runs of the agent on a chunk of terms: what both propose alike is applied, the rest waits in Review."""
    message = json.dumps([{'term': t['display'], 'context': t['snippet']} for t in chunk], ensure_ascii=False)
    turns, tokens = [], 0
    for _ in range(2):
        turns.append(Turn(db, ' '.join(t['snippet'] for t in chunk)))
        tokens += converse(db, settings, TERMS, message, turns[-1])[1]
    agreed, disputed = agree(turns[0].proposals, turns[1].proposals)
    proposed = {t for turn in turns for p in turn.proposals for t in _terms(p)}
    if forget_noise:
        db.execute(delete(SkillDecision).where(SkillDecision.term.in_(proposed), SkillDecision.verdict == 'noise'))
    applied, waiting = settle(db, agreed)
    seen: set[str] = set()
    for proposal in disputed:
        if not _terms(proposal) & seen:
            apply_proposal(db, proposal, 'llm', 'pending')
            waiting += 1
        seen |= _terms(proposal)
    _log(db, 'terms', f'{len(chunk)} terms', turns[0], applied, tokens)
    return {'applied': applied, 'waiting': waiting, 'proposed': proposed, 'tokens': tokens, 'agreed': agreed, 'disputed': disputed}


def rejudge_noise(db, settings, limit: int = 100, dry_run: bool = False) -> dict:
    """Terms once stored as noise are judged again, with the current prompt and two runs; a term the agent now takes as a skill replaces its noise verdict."""
    done = set(db.scalars(select(AgentLog.subject).where(AgentLog.purpose == 'rejudge')))
    matcher = build_matcher(db)
    rows = db.scalars(select(SkillDecision).where(SkillDecision.verdict == 'noise', SkillDecision.status == 'applied', SkillDecision.decided_by == 'llm')
                      .order_by(SkillDecision.postings.desc(), SkillDecision.term)).all()
    todo = [r for r in rows if r.term not in done and r.term not in matcher.skill_ids][:limit]
    totals = Counter()
    changed = []
    for start in range(0, len(todo), CHUNK):
        part = todo[start:start + CHUNK]
        chunk = [{'term': r.term, 'display': r.display, 'snippet': _snippet(db, r.term, r.display)} for r in part]
        result = judge_terms(db, settings, chunk, forget_noise=True)
        for proposal in result['agreed'] + result['disputed']:
            changed.append((proposal['label'], 'agreed' if proposal in result['agreed'] else 'disputed'))
        if not dry_run:
            db.add_all(AgentLog(purpose='rejudge', subject=r.term) for r in part)
        totals.update(judged=len(part), applied=len(result['applied']), waiting=result['waiting'], tokens=result['tokens'])
        db.flush()
    return dict(totals) | {'changes': changed}


def _snippet(db, term: str, display: str) -> str:
    text = db.scalar(select(Posting.text).where(Posting.text.is_not(None), func.lower(Posting.text).contains(term, autoescape=True)).limit(1)) or display
    at = max(text.lower().find(term), 0)
    return text[max(0, at - SNIPPET):at + len(term) + SNIPPET]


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


def discover_from_sparse_jobs(db, settings, usage: Tokens) -> dict:
    """Jobs with few required skills are read once by the skill agent, which looks into the dictionary first."""
    counts = {'sparse_jobs_read': 0, 'sparse_terms_judged': 0, 'sparse_new_skills': 0}
    required = select(func.count()).select_from(PostingSkill).where(PostingSkill.posting_id == Posting.id, PostingSkill.importance == 'required')
    hidden = select(TitleDecision.title_key).where(TitleDecision.on_topic.is_(False))
    postings = db.scalars(select(Posting).where(
        Posting.text.is_not(None), Posting.extracted_version.is_not(None), Posting.requirements_asked.is_(False),
        required.scalar_subquery() <= SPARSE_SKILLS, Posting.title_key.not_in(hidden))
        .order_by(Posting.first_seen.desc()).limit(MAX_SPARSE)).all()
    for posting in postings:
        result = read_sparse_job(db, settings, posting)
        usage.spent += result['tokens']
        counts['sparse_terms_judged'] += result['proposed']
        counts['sparse_new_skills'] += result['applied']
        posting.requirements_asked = True
    counts['sparse_jobs_read'] = len(postings)
    db.flush()
    return counts
