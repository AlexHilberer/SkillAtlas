"""Jobs: recommendations, list, details and what can be done with them."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import BronzePosting, DuplicateCandidate, Posting, PostingDismissal
from ..postings import merge_postings, split_source
from ..regrade import regrade
from .employers import scope
from .common import ChartSelection, JobFilter, row_or_404, rows
from .profile import Seniority

router = APIRouter(prefix='/api')
DISMISSED = 'EXISTS (SELECT 1 FROM posting_dismissal d WHERE d.posting_id = p.id)'
COLUMNS = f"""p.id, p.title, p.company_id, c.name AS company, c.industry, p.seniority, p.years_min, p.years_max,
    p.education, p.employment_type, p.workload, p.working_model,
    p.language AS ad_language, p.posted_on, p.first_seen, p.last_seen, p.status, {DISMISSED} AS dismissed,
    f.score, f.qualification, f.level_fit, f.gaps, f.matched, f.missing, f.required_coverage, f.similarity,
    (SELECT array_agg(DISTINCT b.site) FROM silver_posting_source s JOIN bronze_posting b ON b.id = s.bronze_id
     WHERE s.posting_id = p.id) AS sites,
    (SELECT array_agg(ci.name ORDER BY ci.name) FROM bridge_posting_city b JOIN dim_city ci ON ci.id = b.city_id
     WHERE b.posting_id = p.id) AS cities,
    (SELECT json_agg(json_build_object('language', l.language, 'level', l.level, 'importance', l.importance)
                     ORDER BY l.importance DESC, l.language) FROM posting_language l WHERE l.posting_id = p.id) AS languages"""
SOURCE = """FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id LEFT JOIN fact_fit f ON f.posting_id = p.id"""
# Jobs at my level first, then by category, so an internship never outranks a job that suits my experience.
ORDER = {'fit': f"{DISMISSED}, f.qualification = 'unclear', f.level_fit IS DISTINCT FROM 'fits', array_position(ARRAY['qualified', 'stretch', 'not_yet', 'unclear'], f.qualification), f.score DESC",
         'score': f'{DISMISSED}, f.score DESC NULLS LAST', 'posted': 'p.posted_on DESC', 'title': 'lower(p.title)',
         'company': 'lower(c.name) NULLS LAST'}


@router.get('/recommendations')
def recommendations(f: JobFilter = Depends(), limit: int = Query(5, ge=1, le=20), db: Session = Depends(get_db)):
    """Highest scores among jobs I qualify or nearly qualify for and did not mark as inactive or uninteresting."""
    return rows(db, f"SELECT {COLUMNS} {SOURCE} WHERE p.status <> 'retired' AND NOT {DISMISSED} AND f.qualification IN ('qualified', 'stretch') AND {f.where} "
                    f"ORDER BY f.score DESC, p.id DESC LIMIT :limit", limit=limit, **f.params)


@router.get('/jobs')
def jobs(f: ChartSelection = Depends(), q: str = '', status: Literal['open', 'offline', 'retired'] | None = None,
         sort: Literal['fit', 'score', 'posted', 'title', 'company'] = 'fit', company_id: int | None = None,
         field: Literal['all', 'data', 'platform', 'software'] | None = None, country: Literal['all', 'lu', 'de'] | None = None,
         limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    where = f.where
    params = f.params | {'limit': limit, 'offset': offset}
    if field or country:  # the jobs behind a row of the employers page
        condition, scope_params = scope(field or 'all', country or 'all')
        where += f' AND {condition}'
        params |= scope_params
    for value, condition, name in ((f'%{q}%' if q else None, '(p.title ILIKE :q OR c.name ILIKE :q)', 'q'),
                                   (status, 'p.status = :status', 'status'),
                                   (company_id, 'p.company_id = :company_id', 'company_id')):
        if value is not None:
            where += f' AND {condition}'
            params[name] = value
    total = rows(db, f'SELECT count(*) AS n {SOURCE} WHERE {where}', **params)[0]['n']
    return {'total': total, 'jobs': rows(db, f'SELECT {COLUMNS} {SOURCE} WHERE {where} ORDER BY {ORDER[sort]}, p.id DESC '
                                             'LIMIT :limit OFFSET :offset', **params)}


@router.get('/jobs/{job_id}')
def job(job_id: int, db: Session = Depends(get_db)):
    posting = row_or_404(db, Posting, job_id)
    detail = rows(db, f'SELECT {COLUMNS} {SOURCE} WHERE p.id = :id', id=job_id)[0]
    return detail | {
        'text': posting.text, 'seniority_source': posting.seniority_source,
        'sources': rows(db, """SELECT b.id, b.site, b.url, b.first_seen, b.last_seen, s.match_rule, s.score,
                                      b.payload IS NOT NULL AS splittable FROM silver_posting_source s
                               JOIN bronze_posting b ON b.id = s.bronze_id WHERE s.posting_id = :id ORDER BY b.id""", id=job_id),
        'skills': rows(db, """SELECT s.id, s.name, s.kind, s.category, b.importance, u.skill_id IS NOT NULL AS known
                              FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id
                              LEFT JOIN profile_skill u ON u.skill_id = s.id WHERE b.posting_id = :id ORDER BY s.name""", id=job_id),
        'certifications': [r['name'] for r in rows(db, """SELECT k.name FROM posting_certification pc JOIN certification k
                           ON k.id = pc.certification_id WHERE pc.posting_id = :id ORDER BY k.name""", id=job_id)],
        'responsibilities': [r['name'] for r in rows(db, """SELECT r.name FROM posting_responsibility pr JOIN responsibility r
                             ON r.id = pr.responsibility_id WHERE pr.posting_id = :id ORDER BY pr.score DESC""", id=job_id)]}


class LevelBody(BaseModel):
    seniority: Seniority


@router.put('/jobs/{job_id}/level')
def set_level(job_id: int, body: LevelBody, db: Session = Depends(get_db)):
    """A level set by hand is never overwritten by the rules or the model."""
    posting = row_or_404(db, Posting, job_id)
    posting.seniority, posting.seniority_source, posting.seniority_suggested = body.seniority, 'manual', None
    db.commit()
    return job(job_id, db)


@router.post('/jobs/{job_id}/regrade')
def regrade_job(job_id: int, db: Session = Depends(get_db)):
    row_or_404(db, Posting, job_id)
    result = regrade(db, get_settings(), job_id)
    db.commit()
    return job(job_id, db) | {'regraded': result}


@router.post('/jobs/{job_id}/retire')
def retire(job_id: int, db: Session = Depends(get_db)):
    row_or_404(db, Posting, job_id).retired_at = datetime.now(timezone.utc)
    db.commit()
    return job(job_id, db)


@router.post('/jobs/{job_id}/dismiss')
def dismiss(job_id: int, db: Session = Depends(get_db)):
    """Uninteresting for me: never recommended again, while the job stays in the statistics."""
    row_or_404(db, Posting, job_id)
    if db.get(PostingDismissal, job_id) is None:
        db.add(PostingDismissal(posting_id=job_id))
        db.commit()
    return job(job_id, db)


@router.post('/jobs/{job_id}/undismiss')
def undismiss(job_id: int, db: Session = Depends(get_db)):
    row_or_404(db, Posting, job_id)
    dismissal = db.get(PostingDismissal, job_id)
    if dismissal is not None:
        db.delete(dismissal)
        db.commit()
    return job(job_id, db)


@router.post('/jobs/{job_id}/reopen')
def reopen(job_id: int, db: Session = Depends(get_db)):
    """The ad is online, so it counts as seen now. It goes offline again 30 days later."""
    posting = row_or_404(db, Posting, job_id)
    posting.retired_at, posting.last_seen = None, datetime.now(timezone.utc)
    db.commit()
    return job(job_id, db)


@router.post('/jobs/{keep_id}/merge/{drop_id}')
def merge(keep_id: int, drop_id: int, db: Session = Depends(get_db)):
    if keep_id == drop_id:
        raise HTTPException(422, 'a job cannot be merged with itself')
    merge_postings(db, keep=row_or_404(db, Posting, keep_id), drop=row_or_404(db, Posting, drop_id), rule='manual')
    db.commit()
    return {'id': keep_id}


@router.post('/duplicates/{a}/{b}/different')
def different(a: int, b: int, db: Session = Depends(get_db)):
    row_or_404(db, DuplicateCandidate, (a, b)).status = 'different'
    db.commit()
    return {'ok': True}


@router.post('/sources/{bronze_id}/split')
def split(bronze_id: int, db: Session = Depends(get_db)):
    row_or_404(db, BronzePosting, bronze_id)
    if not split_source(db, bronze_id):
        raise HTTPException(409, 'only possible while the raw posting exists and the job has several sources')
    db.commit()
    return {'ok': True}
