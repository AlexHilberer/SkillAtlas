"""Companies with the values entered by hand on top of scraped ones."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Company, CompanyOverride
from ..postings import merge_companies
from ..taxonomy import load
from .common import ChartSelection, row_or_404, rows
from .company_analysis import SHOWN, distinct, industries

router = APIRouter(prefix='/api/companies')


class Override(BaseModel):
    """Empty values fall back to the scraped ones."""
    name: str | None = None
    industry: str | None = None
    size: str | None = None
    website: str | None = None
    address: str | None = None
    notes: str | None = None


@router.get('')
def companies(q: str = '', industry: str | None = None, db: Session = Depends(get_db)):
    found = rows(db, """
        SELECT c.*, count(p.id) AS jobs, max(p.last_seen) AS last_seen,
               (SELECT array_agg(DISTINCT ci.name) FROM silver_posting x JOIN posting_city pc ON pc.posting_id = x.id
                JOIN city ci ON ci.id = pc.city_id WHERE x.company_id = c.id) AS cities
        FROM dim_company c LEFT JOIN silver_posting p ON p.company_id = c.id
        WHERE c.name ILIKE :q AND (CAST(:industry AS text) IS NULL OR c.industry = :industry
                                   OR (:industry = 'none' AND c.industry IS NULL))
        GROUP BY c.id, c.name, c.industry, c.industry_source, c.size, c.revenue, c.website, c.address, c.description, c.notes
        ORDER BY jobs DESC, c.name LIMIT 300""", q=f'%{q}%', industry=industry)
    return {'companies': found, 'industries': list(load('industries'))}


@router.get('/overview')
def overview(f: ChartSelection = Depends(), db: Session = Depends(get_db)):
    """Who posts in the filtered jobs: how many, how often, at what salary and with which skills."""
    end = f.params['s_to'] if f.has_span else date.today()
    days = (end - f.params['s_from']).days + 1 if f.has_span else f.filter.days
    found = rows(db, f"""
        WITH jobs AS (
            SELECT p.id, p.company_id, p.posted_on, p.salary_min, p.salary_max, ft.qualification, ft.score FROM fact_posting p
            LEFT JOIN dim_company c ON c.id = p.company_id LEFT JOIN fact_fit ft ON ft.posting_id = p.id
            WHERE p.company_id IS NOT NULL AND {f.base} AND {f.picked('companies')}),
        ranked AS (
            SELECT j.company_id, s.name, row_number() OVER (PARTITION BY j.company_id ORDER BY count(*) DESC, s.name) AS rank
            FROM jobs j JOIN bridge_posting_skill b ON b.posting_id = j.id JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'
            GROUP BY j.company_id, s.name)
        SELECT c.id, c.name, c.industry, count(*) AS jobs, max(j.posted_on) AS last_posted,
               array_agg(j.posted_on) AS posted, min(j.salary_min) AS salary_min,
               max(coalesce(j.salary_max, j.salary_min)) AS salary_max, count(j.salary_min) AS salary_jobs,
               count(*) FILTER (WHERE j.qualification = 'qualified') AS qualified, count(*) FILTER (WHERE j.qualification = 'stretch') AS stretch,
               count(*) FILTER (WHERE j.qualification = 'not_yet') AS not_yet, round(avg(j.score))::int AS score_avg,
               (SELECT coalesce(array_agg(r.name ORDER BY r.rank), '{{}}') FROM ranked r
                WHERE r.company_id = c.id AND r.rank <= 5) AS skills
        FROM jobs j JOIN dim_company c ON c.id = j.company_id
        GROUP BY c.id, c.name, c.industry ORDER BY jobs DESC, c.name LIMIT 300""", **f.params)
    weeks = max(1, -(-days // 7))
    for company in found:
        counts = [0] * weeks
        for posted in company.pop('posted'):
            counts[min(weeks - 1, (end - posted).days // 7)] += 1
        company['weeks'] = counts[::-1]  # oldest week first
        company['per_week'] = round(company['jobs'] / (days / 7), 1)
    picked = f.params['s_companies']
    shown = picked or [c['id'] for c in found[:SHOWN]]
    return {'days': days, 'companies': found, 'industries': industries(db, f), 'distinct': distinct(db, f, shown, 10 if picked else 4)}


@router.get('/{company_id}')
def company(company_id: int, db: Session = Depends(get_db)):
    scraped = row_or_404(db, Company, company_id)
    override = db.get(CompanyOverride, company_id)
    return rows(db, 'SELECT * FROM dim_company WHERE id = :id', id=company_id)[0] | {
        'scraped': {k: getattr(scraped, k) for k in ('name', 'industry', 'industry_raw', 'size', 'website', 'address')},
        'override': {k: getattr(override, k) for k in Override.model_fields} if override else {},
        'aliases': [r['key'] for r in rows(db, 'SELECT key FROM company_alias WHERE company_id = :id ORDER BY 1', id=company_id)],
        'skills': rows(db, """SELECT s.name, count(*) AS jobs FROM silver_posting p JOIN posting_skill ps ON ps.posting_id = p.id
                              JOIN skill s ON s.id = ps.skill_id AND s.active AND s.kind <> 'soft' WHERE p.company_id = :id
                              GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 15""", id=company_id)}


@router.put('/{company_id}')
def save(company_id: int, body: Override, db: Session = Depends(get_db)):
    row_or_404(db, Company, company_id)
    values = {k: (v or '').strip() or None for k, v in body.model_dump().items()}
    if values['industry'] and values['industry'] not in load('industries'):
        raise HTTPException(422, f'unknown industry: {values["industry"]}')
    if values['website'] and not values['website'].startswith(('http://', 'https://')):
        raise HTTPException(422, f'not a web address: {values["website"]}')
    override = db.get(CompanyOverride, company_id) or CompanyOverride(company_id=company_id)
    for key, value in values.items():
        setattr(override, key, value)
    db.add(override)
    db.commit()
    return company(company_id, db)


class IndustryBody(BaseModel):
    industry: str | None


@router.put('/{company_id}/industry')
def set_industry(company_id: int, body: IndustryBody, db: Session = Depends(get_db)):
    """Only the industry, for the job panel. None falls back to the scraped one."""
    row_or_404(db, Company, company_id)
    if body.industry and body.industry not in load('industries'):
        raise HTTPException(422, f'unknown industry: {body.industry}')
    override = db.get(CompanyOverride, company_id) or CompanyOverride(company_id=company_id)
    override.industry = body.industry
    db.add(override)
    db.commit()
    return {'industry': body.industry}


@router.post('/{keep_id}/merge/{drop_id}')
def merge(keep_id: int, drop_id: int, db: Session = Depends(get_db)):
    if keep_id == drop_id:
        raise HTTPException(422, 'a company cannot be merged with itself')
    merge_companies(db, keep=row_or_404(db, Company, keep_id), drop=row_or_404(db, Company, drop_id))
    db.commit()
    return {'id': keep_id}
