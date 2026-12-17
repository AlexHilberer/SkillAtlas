"""Decisions that need me: new skills, possible duplicates and jobs hidden as outside the field."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..dictionary import apply_decision, reject_decision
from ..models import Posting, SkillDecision, TitleDecision
from .common import row_or_404, rows

router = APIRouter(prefix='/api')


class Accept(BaseModel):
    target: str = Field(min_length=1, max_length=80)
    kind: Literal['technical', 'tool', 'methodology', 'soft']


@router.get('/review')
def review(db: Session = Depends(get_db)):
    titles = """SELECT d.title_key, d.title, d.confidence, d.decided_by, count(p.id) AS jobs FROM title_decision d
                 JOIN silver_posting p ON p.title_key = d.title_key WHERE {where}
                 GROUP BY d.title_key, d.title, d.confidence, d.decided_by ORDER BY count(p.id) DESC, d.title"""
    decisions = """SELECT term, display, verdict, target, kind, category, confidence, postings, status, decided_by, decided_at
                   FROM skill_decision WHERE """
    return {
        'pending': rows(db, decisions + "status = 'pending' ORDER BY postings DESC"),
        'learned': rows(db, decisions + "status = 'applied' AND verdict <> 'noise' ORDER BY decided_at DESC LIMIT 100"),
        'noise': rows(db, decisions + "(status = 'rejected' OR verdict = 'noise') ORDER BY decided_at DESC LIMIT 200"),
        'duplicates': rows(db, """
            SELECT d.posting_a, d.posting_b, d.text_similarity, d.cosine, a.title AS title_a, b.title AS title_b,
                   ca.name AS company_a, cb.name AS company_b, a.language AS language_a, b.language AS language_b
            FROM duplicate_candidate d JOIN fact_posting a ON a.id = d.posting_a JOIN fact_posting b ON b.id = d.posting_b
            LEFT JOIN dim_company ca ON ca.id = a.company_id LEFT JOIN dim_company cb ON cb.id = b.company_id
            WHERE d.status = 'pending' ORDER BY d.cosine DESC NULLS LAST"""),
        'off_topic': rows(db, titles.format(where='NOT d.on_topic')),
        'off_topic_pending': rows(db, titles.format(where="d.on_topic AND d.status = 'pending'")),
        'level_suggestions': rows(db, """
            SELECT p.id, p.title, c.name AS company, s.seniority_suggested AS level FROM fact_posting p
            JOIN silver_posting s ON s.id = p.id LEFT JOIN dim_company c ON c.id = p.company_id
            WHERE s.seniority_source = 'suggested' ORDER BY p.posted_on DESC""")}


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
