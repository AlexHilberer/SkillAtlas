"""Certifications named in the filtered jobs, with the companies and jobs that name them."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from .common import ChartSelection, rows

router = APIRouter(prefix='/api')
JOBS_PER_CERTIFICATION, TOP_COMPANIES = 30, 3


@router.get('/certifications')
def certifications(f: ChartSelection = Depends(), db: Session = Depends(get_db)):
    jobs = f'SELECT p.id FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id WHERE {f.where}'
    [total] = rows(db, f"""SELECT count(*) AS jobs, count(*) FILTER (WHERE EXISTS (
                               SELECT 1 FROM posting_certification pc WHERE pc.posting_id = j.id)) AS naming FROM ({jobs}) j""", **f.params)
    found = rows(db, f"""
        WITH named AS (
            SELECT pc.certification_id, p.id, p.title, p.posted_on, c.name AS company, ft.score, ft.qualification
            FROM posting_certification pc JOIN fact_posting p ON p.id = pc.posting_id AND p.id IN ({jobs})
            LEFT JOIN dim_company c ON c.id = p.company_id LEFT JOIN fact_fit ft ON ft.posting_id = p.id),
        companies AS (
            SELECT certification_id, company, row_number() OVER (PARTITION BY certification_id ORDER BY count(*) DESC, company) AS rank
            FROM named WHERE company IS NOT NULL GROUP BY 1, 2)
        SELECT k.id, k.name, k.vendor, count(*) AS jobs,
               (SELECT coalesce(array_agg(x.company ORDER BY x.rank), '{{}}') FROM companies x
                WHERE x.certification_id = k.id AND x.rank <= :top) AS companies,
               (array_agg(json_build_object('id', n.id, 'title', n.title, 'company', n.company, 'posted_on', n.posted_on,
                                            'score', n.score, 'qualification', n.qualification) ORDER BY n.posted_on DESC, n.id DESC))[1:{JOBS_PER_CERTIFICATION}] AS postings
        FROM named n JOIN certification k ON k.id = n.certification_id
        GROUP BY k.id, k.name, k.vendor ORDER BY jobs DESC, k.name""", top=TOP_COMPANIES, **f.params)
    return total | {'certifications': found}
