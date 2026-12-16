"""Jobs ranked by how well they fit the profile."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import BronzePosting, DuplicateCandidate, Posting
from ..postings import merge_postings, split_source
from .common import JobFilter, row_or_404, rows

router = APIRouter(prefix='/api')
COLUMNS = """p.id, p.title, p.company_id, p.company, p.industry, p.role, p.role_id, p.seniority, p.years_min, p.years_max,
    p.education, p.employment_type, p.workload, p.working_model, p.salary_min, p.salary_max, p.salary_source,
    p.language AS ad_language, p.date_posted, p.first_seen, p.last_seen,
    f.score, f.qualification, f.gaps, f.matched, f.missing, f.required_coverage, f.similarity,
    (SELECT array_agg(c.name ORDER BY c.name) FROM posting_city pc JOIN city c ON c.id = pc.city_id WHERE pc.posting_id = p.id) AS cities,
    (SELECT json_agg(json_build_object('language', l.language, 'level', l.level, 'importance', l.importance)
                     ORDER BY l.importance DESC, l.language) FROM posting_language l WHERE l.posting_id = p.id) AS languages"""
ORDER = {'fit': "array_position(ARRAY['qualified', 'stretch', 'not_yet', 'unclear'], f.qualification), f.score DESC",
         'score': 'f.score DESC NULLS LAST', 'new': 'coalesce(p.date_posted, p.first_seen::date) DESC'}


@router.get('/jobs')
def jobs(f: JobFilter = Depends(), q: str = '', qualification: str | None = None, company_id: int | None = None,
         skill_id: int | None = None, sort: Literal['fit', 'score', 'new'] = 'fit',
         limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    where = f.where()
    params = f.params | {'limit': limit, 'offset': offset}
    if q:
        where += ' AND (p.title ILIKE :q OR p.company ILIKE :q)'
        params['q'] = f'%{q}%'
    if qualification:
        where += ' AND f.qualification = :qualification'
        params['qualification'] = qualification
    if company_id is not None:
        where += ' AND p.company_id = :company_id'
        params['company_id'] = company_id
    if skill_id is not None:
        where += ' AND p.id IN (SELECT posting_id FROM posting_skill WHERE skill_id = :skill_id)'
        params['skill_id'] = skill_id
    source = f'FROM gold_posting p LEFT JOIN gold_job_fit f ON f.posting_id = p.id WHERE {where}'
    total = rows(db, f'SELECT count(*) AS n {source}', **params)[0]['n']
    return {'total': total, 'jobs': rows(db, f'SELECT {COLUMNS} {source} ORDER BY {ORDER[sort]}, p.id DESC '
                                             'LIMIT :limit OFFSET :offset', **params)}


@router.get('/jobs/{job_id}')
def job(job_id: int, db: Session = Depends(get_db)):
    posting = row_or_404(db, Posting, job_id)
    detail = rows(db, f'SELECT {COLUMNS} FROM gold_posting p LEFT JOIN gold_job_fit f ON f.posting_id = p.id WHERE p.id = :id',
                  id=job_id)[0]
    return detail | {
        'text': posting.text,
        'sources': rows(db, """SELECT b.id, b.site, b.url, b.first_seen, b.last_seen, s.match_rule, s.score,
                                      b.payload IS NOT NULL AS splittable FROM silver_posting_source s
                               JOIN bronze_posting b ON b.id = s.bronze_id WHERE s.posting_id = :id ORDER BY b.id""", id=job_id),
        'skills': rows(db, """SELECT s.id, s.name, s.kind, ps.importance, u.skill_id IS NOT NULL AS known FROM posting_skill ps
                              JOIN skill s ON s.id = ps.skill_id AND s.active LEFT JOIN profile_skill u ON u.skill_id = s.id
                              WHERE ps.posting_id = :id ORDER BY s.name""", id=job_id),
        'responsibilities': [r['name'] for r in rows(db, """SELECT r.name FROM posting_responsibility pr JOIN responsibility r
                             ON r.id = pr.responsibility_id WHERE pr.posting_id = :id ORDER BY pr.score DESC""", id=job_id)]}


@router.get('/learn-next')
def learn_next(f: JobFilter = Depends(), db: Session = Depends(get_db)):
    """Missing skills of the 50 best matching jobs. Required ones weigh more."""
    return rows(db, f"""
        WITH best AS (SELECT p.id FROM gold_posting p JOIN gold_job_fit f ON f.posting_id = p.id
                      WHERE f.qualification <> 'unclear' AND {f.where()} ORDER BY f.score DESC LIMIT 50)
        SELECT s.id, s.name, s.kind, count(*) AS jobs, count(*) FILTER (WHERE ps.importance = 'required') AS required
        FROM best JOIN posting_skill ps ON ps.posting_id = best.id
        JOIN skill s ON s.id = ps.skill_id AND s.active AND s.kind <> 'soft'
        WHERE s.id NOT IN (SELECT skill_id FROM profile_skill)
        GROUP BY s.id ORDER BY sum(CASE ps.importance WHEN 'required' THEN 3 WHEN 'preferred' THEN 1 ELSE 2 END) DESC, s.name
        LIMIT 12""", **f.params)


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
