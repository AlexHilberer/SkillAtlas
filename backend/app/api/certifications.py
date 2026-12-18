"""Certifications named in the filtered jobs, grouped by vendor, with their jobs; and the corrections made by hand."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Certification, PostingCertification
from .common import ChartSelection, row_or_404, rows

router = APIRouter(prefix='/api/certifications')
JOBS_PER_CERTIFICATION = 30
GENERAL = re.compile(r'\b(certification|zertifizierung)$', re.I)


@router.get('')
def certifications(f: ChartSelection = Depends(), db: Session = Depends(get_db)):
    jobs = f'SELECT p.id FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id WHERE {f.where}'
    [total] = rows(db, f"""SELECT count(*) AS jobs, count(*) FILTER (WHERE EXISTS (
                               SELECT 1 FROM posting_certification pc WHERE pc.posting_id = j.id)) AS naming FROM ({jobs}) j""", **f.params)
    vendors: dict[str | None, dict] = {}
    for r in rows(db, f"""SELECT k.id AS certification_id, k.name AS certification, k.vendor, k.origin, k.vendor_manual,
                                 p.id, p.title, c.name AS company, p.posted_on, ft.score, ft.qualification
                          FROM posting_certification pc JOIN certification k ON k.id = pc.certification_id
                          JOIN fact_posting p ON p.id = pc.posting_id AND p.id IN ({jobs})
                          LEFT JOIN dim_company c ON c.id = p.company_id LEFT JOIN fact_fit ft ON ft.posting_id = p.id
                          ORDER BY p.posted_on DESC, p.id DESC""", **f.params):
        vendor = vendors.setdefault(r['vendor'], {'name': r['vendor'], 'job_ids': set(), 'certifications': {}})
        certification = vendor['certifications'].setdefault(r['certification_id'], {
            'id': r['certification_id'], 'name': r['certification'], 'origin': r['origin'], 'vendor_manual': r['vendor_manual'],
            'is_general': bool(GENERAL.search(r['certification'])), 'jobs': 0, 'postings': []})
        vendor['job_ids'].add(r['id'])
        certification['jobs'] += 1
        if len(certification['postings']) < JOBS_PER_CERTIFICATION:
            certification['postings'].append({k: r[k] for k in ('id', 'title', 'company', 'posted_on', 'score', 'qualification')})
    result = [{'name': v['name'], 'jobs': len(v['job_ids']),
               'certifications': sorted(v['certifications'].values(), key=lambda c: (c['is_general'], -c['jobs'], c['name']))}
              for v in vendors.values()]
    choices = db.execute(select(Certification.id, Certification.name, Certification.vendor).where(
        Certification.hidden.is_(False), Certification.merged_into.is_(None)).order_by(Certification.name)).all()
    return total | {'vendors': sorted(result, key=lambda v: (v['name'] is None, -v['jobs'], v['name'] or '')),
                    'choices': [{'id': c.id, 'name': c.name, 'vendor': c.vendor} for c in choices]}


class VendorBody(BaseModel):
    vendor: str | None = Field(default=None, max_length=120)


class RenameBody(VendorBody):
    current: str | None = Field(default=None, max_length=120)


def _clean(vendor: str | None) -> str | None:
    return (vendor or '').strip() or None


@router.put('/vendors')
def rename_vendor(body: RenameBody, db: Session = Depends(get_db)):
    """Renames a vendor, or merges it into another when that name exists already."""
    current = _clean(body.current)
    matches = Certification.vendor.is_(None) if current is None else Certification.vendor == current
    db.execute(update(Certification).where(matches).values(vendor=_clean(body.vendor), vendor_manual=True))
    db.commit()
    return {'ok': True}


@router.put('/{certification_id}/vendor')
def set_vendor(certification_id: int, body: VendorBody, db: Session = Depends(get_db)):
    certification = row_or_404(db, Certification, certification_id)
    certification.vendor, certification.vendor_manual = _clean(body.vendor), True
    db.commit()
    return {'ok': True}


@router.post('/{certification_id}/merge/{into_id}')
def merge(certification_id: int, into_id: int, db: Session = Depends(get_db)):
    """The jobs count for the other certification from now on, also when a later ad names this one."""
    certification, into = row_or_404(db, Certification, certification_id), row_or_404(db, Certification, into_id)
    if into.id == certification.id or into.merged_into is not None or into.hidden:
        raise HTTPException(400, f'cannot merge {certification.name} into {into.name}')
    db.execute(text("""INSERT INTO posting_certification (posting_id, certification_id, source)
                       SELECT posting_id, :into, source FROM posting_certification WHERE certification_id = :id
                       ON CONFLICT DO NOTHING"""), {'id': certification.id, 'into': into.id})
    db.execute(delete(PostingCertification).where(PostingCertification.certification_id == certification.id))
    db.execute(update(Certification).where(Certification.merged_into == certification.id).values(merged_into=into.id))
    certification.merged_into = into.id
    db.commit()
    return {'ok': True}


@router.post('/{certification_id}/hide')
def hide(certification_id: int, db: Session = Depends(get_db)):
    """Not a certification: its links go, and the name is never linked again."""
    certification = row_or_404(db, Certification, certification_id)
    db.execute(delete(PostingCertification).where(PostingCertification.certification_id == certification.id))
    db.execute(update(Certification).where(Certification.merged_into == certification.id).values(hidden=True, merged_into=None))
    certification.hidden = True
    db.commit()
    return {'ok': True}
