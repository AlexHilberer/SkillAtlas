"""Decisions that need me: new skills, possible duplicates and jobs hidden as outside the field."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..dictionary import apply_decision, reject_decision
from ..models import SkillDecision, TitleDecision
from .common import row_or_404, rows

router = APIRouter(prefix='/api')


class Accept(BaseModel):
    target: str = Field(min_length=1, max_length=80)
    kind: Literal['technical', 'tool', 'methodology', 'soft']


@router.get('/review')
def review(db: Session = Depends(get_db)):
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
        'off_topic': rows(db, """
            SELECT d.title_key, d.title, d.confidence, count(p.id) AS jobs FROM title_decision d
            JOIN silver_posting p ON p.title_key = d.title_key WHERE NOT d.on_topic
            GROUP BY d.title_key, d.title, d.confidence ORDER BY count(p.id) DESC, d.title""")}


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
    decision = row_or_404(db, TitleDecision, title_key)
    decision.on_topic, decision.decided_by = True, 'manual'
    db.commit()
    return review(db)
