"""Decisions that need me: new skills, possible duplicates and jobs hidden as outside the field."""
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..dictionary import apply_decision, reject_decision
from ..models import Posting, SkillDecision, TitleDecision
from ..pipeline import signals
from .common import row_or_404, rows
from .review_hints import duplicate_hint, level_hint, term_hint, title_hint

router = APIRouter(prefix='/api')
SNIPPET = 110  # characters around a term


class Accept(BaseModel):
    target: str = Field(min_length=1, max_length=80)
    kind: Literal['technical', 'tool', 'methodology', 'soft']


def sources_of(db, ids: list[int]) -> dict[int, list[dict]]:
    """The ads of each job, to link to the original."""
    found: dict[int, list[dict]] = {i: [] for i in ids}
    for r in rows(db, """SELECT s.posting_id, b.site, b.url FROM silver_posting_source s JOIN bronze_posting b ON b.id = s.bronze_id
                         WHERE s.posting_id = ANY(:ids) ORDER BY b.id""", ids=ids):
        found[r['posting_id']].append({'site': r['site'], 'url': r['url']})
    return found


@router.get('/review')
def review(db: Session = Depends(get_db)):
    titles = """SELECT d.title_key, d.title, d.confidence, d.decided_by, count(p.id) AS jobs,
                       (SELECT avg(n) FROM (SELECT count(ps.skill_id) AS n FROM silver_posting q
                         LEFT JOIN posting_skill ps ON ps.posting_id = q.id WHERE q.title_key = d.title_key GROUP BY q.id) x) AS avg_skills
                FROM title_decision d JOIN silver_posting p ON p.title_key = d.title_key WHERE {where}
                GROUP BY d.title_key, d.title, d.confidence, d.decided_by ORDER BY count(p.id) DESC, d.title"""
    decisions = """SELECT term, display, verdict, target, kind, category, confidence, postings, status, decided_by, decided_at
                   FROM skill_decision WHERE """
    pending = rows(db, decisions + "status = 'pending' ORDER BY postings DESC")
    learned = rows(db, decisions + "status = 'applied' AND verdict <> 'noise' ORDER BY decided_at DESC LIMIT 100")
    off_topic, maybe = rows(db, titles.format(where='NOT d.on_topic')), rows(db, titles.format(where="d.on_topic AND d.status = 'pending'"))
    levels = rows(db, """
        SELECT p.id, p.title, c.name AS company, s.seniority_suggested AS level, s.years_min FROM fact_posting p
        JOIN silver_posting s ON s.id = p.id LEFT JOIN dim_company c ON c.id = p.company_id
        WHERE s.seniority_source = 'suggested' ORDER BY p.posted_on DESC""")
    pairs = rows(db, """
        SELECT d.posting_a, d.posting_b, d.text_similarity, d.cosine, a.title AS title_a, b.title AS title_b,
               ca.name AS company_a, cb.name AS company_b, a.language AS language_a, b.language AS language_b,
               a.company_id = b.company_id AS same_company, sa.title_key = sb.title_key AS same_title
        FROM duplicate_candidate d JOIN fact_posting a ON a.id = d.posting_a JOIN fact_posting b ON b.id = d.posting_b
        JOIN silver_posting sa ON sa.id = d.posting_a JOIN silver_posting sb ON sb.id = d.posting_b
        LEFT JOIN dim_company ca ON ca.id = a.company_id LEFT JOIN dim_company cb ON cb.id = b.company_id
        WHERE d.status = 'pending' ORDER BY d.cosine DESC NULLS LAST""")
    links = sources_of(db, [r['id'] for r in levels] + [i for d in pairs for i in (d['posting_a'], d['posting_b'])])
    return {
        'pending': [d | {'hint': term_hint(d['postings'], d['confidence'], False)} for d in pending],
        'learned': [d | {'hint': term_hint(d['postings'], d['confidence'], True)} for d in learned],
        'noise': rows(db, decisions + "(status = 'rejected' OR verdict = 'noise') ORDER BY decided_at DESC LIMIT 200"),
        'duplicates': [d | {'sources_a': links[d['posting_a']], 'sources_b': links[d['posting_b']],
                            'hint': duplicate_hint(d['same_company'], d['same_title'], d['text_similarity'], d['cosine'])} for d in pairs],
        'off_topic': [o | {'hint': title_hint(o['avg_skills'])} for o in off_topic],
        'off_topic_pending': [o | {'hint': title_hint(o['avg_skills'])} for o in maybe],
        'level_suggestions': [lv | {'sources': links[lv['id']], 'hint': level_hint(lv['level'], lv['years_min'])} for lv in levels]}


@router.get('/decisions/{term:path}/examples')
def examples(term: str, db: Session = Depends(get_db)):
    """Ads that contain the term, with the words around it."""
    decision = row_or_404(db, SkillDecision, term)
    pattern = re.compile(re.escape(decision.display), re.I)
    found = rows(db, """SELECT p.id, p.title, c.name AS company, p.text FROM silver_posting p LEFT JOIN silver_company c ON c.id = p.company_id
                        WHERE p.text ~* :pattern ORDER BY p.last_seen DESC LIMIT 4""", pattern=r'\m' + re.escape(decision.display) + r'\M')
    links = sources_of(db, [f['id'] for f in found])
    result = []
    for f in found:
        m = pattern.search(f['text'])
        if m:
            result.append({'id': f['id'], 'title': f['title'], 'company': f['company'], 'before': f['text'][max(0, m.start() - SNIPPET):m.start()],
                           'match': m.group(), 'after': f['text'][m.end():m.end() + SNIPPET], 'sources': links[f['id']]})
    return result


@router.get('/titles/{title_key:path}/jobs')
def title_jobs(title_key: str, db: Session = Depends(get_db)):
    """Some jobs of a title, also of hidden ones, with the start of their text."""
    row_or_404(db, TitleDecision, title_key)
    found = rows(db, """SELECT p.id, p.title, c.name AS company, left(p.text, 300) AS start FROM silver_posting p
                        LEFT JOIN silver_company c ON c.id = p.company_id WHERE p.title_key = :key ORDER BY p.last_seen DESC LIMIT 5""", key=title_key)
    links = sources_of(db, [f['id'] for f in found])
    return [f | {'sources': links[f['id']]} for f in found]


@router.post('/decisions/{term:path}/accept')
def accept(term: str, body: Accept, db: Session = Depends(get_db)):
    decision = row_or_404(db, SkillDecision, term)
    if decision.status == 'applied' and decision.verdict != 'noise':
        reject_decision(db, decision)
    decision.verdict, decision.target, decision.kind, decision.decided_by = 'skill', body.target.strip(), body.kind, 'manual'
    apply_decision(db, decision)
    db.commit()
    return review(db)


@router.post('/decisions/{term:path}/reject')
def reject(term: str, db: Session = Depends(get_db)):
    reject_decision(db, row_or_404(db, SkillDecision, term))
    db.commit()
    return review(db)


@router.post('/titles/{title_key:path}/on-topic')
def on_topic(title_key: str, db: Session = Depends(get_db)):
    return _decide_title(db, title_key, on_topic=True)


@router.post('/titles/{title_key:path}/hide')
def hide(title_key: str, db: Session = Depends(get_db)):
    return _decide_title(db, title_key, on_topic=False)


def _decide_title(db, title_key: str, on_topic: bool):
    decision = row_or_404(db, TitleDecision, title_key)
    decision.on_topic, decision.decided_by, decision.status = on_topic, 'manual', 'applied'
    db.flush()
    if on_topic:
        for posting in db.scalars(select(Posting).where(Posting.title_key == title_key)):
            posting.job_type = signals.job_type(posting.title)
    else:
        signals.park_hidden(db, [title_key])
    db.commit()
    return review(db)


@router.post('/jobs/{job_id}/level/{answer}')
def level(job_id: int, answer: Literal['accept', 'reject'], db: Session = Depends(get_db)):
    posting = row_or_404(db, Posting, job_id)
    if posting.seniority_source != 'suggested':
        raise HTTPException(409, 'this job has no level suggestion')
    if answer == 'accept':
        posting.seniority, posting.seniority_source = posting.seniority_suggested, 'manual'
    else:
        posting.seniority_source = 'llm'
    posting.seniority_suggested = None
    db.commit()
    return review(db)
