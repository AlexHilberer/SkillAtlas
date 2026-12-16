"""Whether the last run worked, and what the data costs in tokens and space."""
from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Run, SearchLocation, SearchRole
from .common import rows

router = APIRouter(prefix='/api')


@router.get('/status')
def status(db: Session = Depends(get_db)):
    # Runs that only process say nothing about the job boards.
    run = db.scalar(select(Run).where(Run.status != 'running', or_(Run.searches.any(), Run.error.is_not(None))).order_by(Run.id.desc()).limit(1))
    return {
        'run': _run(db, run) if run else None,
        **rows(db, """
            SELECT (SELECT coalesce(sum(llm_tokens), 0)::int FROM run) AS llm_tokens,
                   (SELECT coalesce(sum(embedding_tokens), 0)::int FROM run) AS embedding_tokens,
                   (SELECT sum(pg_total_relation_size(c.oid))::bigint FROM pg_class c
                    WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind = 'r') AS database_bytes""")[0]}


def _run(db, run: Run) -> dict:
    terms = {r.id: r.term for r in db.scalars(select(SearchRole))}
    places = {p.id: p.name for p in db.scalars(select(SearchLocation))}
    sites: dict[str, dict] = {}
    for s in run.searches:
        site = sites.setdefault(s.site, {'searches': 0, 'problems': []})
        site['searches'] += 1
        if s.status != 'ok':
            site['problems'].append(f'{terms.get(s.search_role_id)}, {places.get(s.search_location_id)}: {s.error or s.status}')
    return {'started_at': run.started_at, 'status': run.status, 'error': run.error, 'new_jobs': run.counts.get('new_jobs', 0), 'sites': sites}
