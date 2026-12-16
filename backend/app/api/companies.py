"""Companies with the values entered by hand on top of scraped ones."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Company, CompanyOverride
from ..postings import merge_companies
from ..taxonomy import load
from .common import row_or_404, rows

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
        FROM gold_company c LEFT JOIN silver_posting p ON p.company_id = c.id
        WHERE c.name ILIKE :q AND (CAST(:industry AS text) IS NULL OR c.industry = :industry
                                   OR (:industry = 'none' AND c.industry IS NULL))
        GROUP BY c.id, c.name, c.industry, c.industry_source, c.size, c.revenue, c.website, c.address, c.description, c.notes
        ORDER BY jobs DESC, c.name LIMIT 300""", q=f'%{q}%', industry=industry)
    return {'companies': found, 'industries': list(load('industries'))}


@router.get('/{company_id}')
def company(company_id: int, db: Session = Depends(get_db)):
    scraped = row_or_404(db, Company, company_id)
    override = db.get(CompanyOverride, company_id)
    return rows(db, 'SELECT * FROM gold_company WHERE id = :id', id=company_id)[0] | {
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


@router.post('/{keep_id}/merge/{drop_id}')
def merge(keep_id: int, drop_id: int, db: Session = Depends(get_db)):
    if keep_id == drop_id:
        raise HTTPException(422, 'a company cannot be merged with itself')
    merge_companies(db, keep=row_or_404(db, Company, keep_id), drop=row_or_404(db, Company, drop_id))
    db.commit()
    return {'id': keep_id}
