"""How the data got here: rows per layer, run health, tokens and storage."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Run, SearchLocation, SearchRole
from .common import rows

router = APIRouter(prefix='/api')


@router.get('/pipeline')
def pipeline(db: Session = Depends(get_db)):
    return {
        'sources': rows(db, """
            WITH used AS (SELECT bronze_id, bronze_id = min(bronze_id) OVER (PARTITION BY posting_id) AS first FROM silver_posting_source)
            SELECT b.site, count(*) FILTER (WHERE u.first) AS jobs, count(*) FILTER (WHERE NOT u.first) AS repeated,
                   count(*) FILTER (WHERE u.bronze_id IS NULL) AS waiting
            FROM bronze_posting b LEFT JOIN used u ON u.bronze_id = b.id GROUP BY 1 ORDER BY 1"""),
        'status': rows(db, 'SELECT status AS name, count(*) AS jobs FROM fact_posting GROUP BY 1 ORDER BY 2 DESC'),
        'counts': rows(db, """
            SELECT (SELECT count(*) FROM silver_posting) AS jobs, (SELECT count(*) FROM silver_company) AS companies,
                   (SELECT count(*) FROM bridge_posting_skill) AS skill_links, (SELECT count(*) FROM dim_skill) AS skills,
                   (SELECT count(*) FROM dim_skill WHERE origin = 'llm') AS learned,
                   (SELECT coalesce(sum(llm_tokens), 0)::int FROM run) AS llm_tokens,
                   (SELECT coalesce(sum(embedding_tokens), 0)::int FROM run) AS embedding_tokens""")[0],
        'merged_by': rows(db, "SELECT match_rule AS rule, count(*) AS ads FROM silver_posting_source WHERE match_rule <> 'new' "
                              'GROUP BY 1 ORDER BY 2 DESC'),
        'learned': rows(db, """
            SELECT s.id, s.name, s.category, count(b.posting_id) AS jobs FROM dim_skill s LEFT JOIN bridge_posting_skill b
            ON b.skill_id = s.id WHERE s.origin = 'llm' GROUP BY 1, 2, 3, s.created_at ORDER BY s.created_at DESC LIMIT 12"""),
        'runs': _runs(db), 'storage': _storage(db)}


def _runs(db) -> list[dict]:
    terms = {r.id: r.term for r in db.scalars(select(SearchRole))}
    places = {p.id: p.name for p in db.scalars(select(SearchLocation))}
    result = []
    for run in db.scalars(select(Run).order_by(Run.id.desc()).limit(14)):
        sites: dict[str, dict] = {}
        for s in run.searches:
            site = sites.setdefault(s.site, {'ok': 0, 'problem': 0, 'rows': 0, 'errors': []})
            site['ok' if s.status == 'ok' else 'problem'] += 1
            site['rows'] += s.rows
            if s.error:
                site['errors'].append(f'{terms.get(s.search_role_id)}, {places.get(s.search_location_id)}: {s.error}')
        result.append({'id': run.id, 'started_at': run.started_at, 'finished_at': run.finished_at, 'status': run.status,
                       'error': run.error, 'counts': run.counts, 'llm_tokens': run.llm_tokens,
                       'embedding_tokens': run.embedding_tokens, 'sites': sites})
    return result


def _storage(db) -> dict:
    """Measured text size, projected to a year with the number of jobs posted in the last 30 days."""
    row = rows(db, """
        SELECT count(text) AS texts, coalesce(avg(pg_column_size(text)), 0)::int AS bytes_per_text,
               (SELECT count(*) FROM fact_posting WHERE posted_on > current_date - 30) AS month_jobs,
               (SELECT sum(pg_total_relation_size(c.oid))::bigint FROM pg_class c
                WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind = 'r') AS database_bytes
        FROM silver_posting""")[0]
    return row | {'text_bytes_per_year': round(row['month_jobs'] * 365 / 30) * row['bytes_per_text'],
                  'text_retention_days': get_settings().text_retention_days}
