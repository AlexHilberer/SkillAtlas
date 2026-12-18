"""Certifications named in the filtered jobs, most named first, with the companies and jobs that name them."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from .common import ChartSelection, rows

router = APIRouter(prefix='/api')
JOBS_PER_COMPANY = 20


@router.get('/certifications')
def certifications(f: ChartSelection = Depends(), db: Session = Depends(get_db)):
    jobs = f'SELECT p.id FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id WHERE {f.where}'
    [total] = rows(db, f"""SELECT count(*) AS jobs, count(*) FILTER (WHERE EXISTS (
                               SELECT 1 FROM posting_certification pc WHERE pc.posting_id = j.id)) AS naming FROM ({jobs}) j""", **f.params)
    found: dict[int, dict] = {}
    for r in rows(db, f"""SELECT k.id AS certification_id, k.name AS certification, k.vendor, c.id AS company_id, c.name AS company,
                                 p.id, p.title, p.posted_on, ft.score, ft.qualification
                          FROM posting_certification pc JOIN certification k ON k.id = pc.certification_id
                          JOIN fact_posting p ON p.id = pc.posting_id AND p.id IN ({jobs})
                          LEFT JOIN dim_company c ON c.id = p.company_id LEFT JOIN fact_fit ft ON ft.posting_id = p.id
                          ORDER BY p.posted_on DESC, p.id DESC""", **f.params):
        certification = found.setdefault(r['certification_id'], {'id': r['certification_id'], 'name': r['certification'],
                                                                  'vendor': r['vendor'], 'jobs': 0, 'companies': {}})
        company = certification['companies'].setdefault(r['company_id'], {'id': r['company_id'], 'name': r['company'], 'jobs': 0, 'postings': []})
        certification['jobs'] += 1
        company['jobs'] += 1
        if len(company['postings']) < JOBS_PER_COMPANY:
            company['postings'].append({k: r[k] for k in ('id', 'title', 'posted_on', 'score', 'qualification')})
    for certification in found.values():
        certification['companies'] = sorted(certification['companies'].values(), key=lambda c: (-c['jobs'], c['name'] is None, c['name'] or ''))
    return total | {'certifications': sorted(found.values(), key=lambda c: (-c['jobs'], c['name']))}
