"""Start page: the jobs that match one filter at a glance."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from .common import NOT_SET, SEARCH_NAME, JobFilter, rows

router = APIRouter(prefix='/api')
# The map frame in projection.ts plus the Eifel and Hunsrück at its edges; towns further out count as without a town.
ON_MAP = 'ci.lon BETWEEN 5.65 AND 7.5 AND ci.lat BETWEEN 49.05 AND 50.45'
DEMAND = """
    SELECT s.id, s.name, s.kind, s.category, count(*) AS jobs, count(*) FILTER (WHERE b.importance = 'required') AS required,
           EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known
    FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id
    WHERE b.posting_id = ANY(:ids) AND {condition}
    GROUP BY s.id, s.name, s.kind, s.category ORDER BY jobs DESC, required DESC, s.name LIMIT :limit"""


def skill_demand(db, ids: list[int], condition: str, limit: int) -> list[dict]:
    return rows(db, DEMAND.format(condition=condition), ids=ids, limit=limit)


@router.get('/overview')
def overview(f: JobFilter = Depends(), db: Session = Depends(get_db)):
    ids = f.ids(db)
    jobs = 'fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id'
    return {
        'days': f.days, 'sample': len(ids),
        'kpis': rows(db, f"""
            SELECT count(*) AS jobs, count(*) FILTER (WHERE p.status = 'open') AS open, count(DISTINCT p.company_id) AS companies,
                   coalesce(sum(p.ads), 0)::int - count(*) AS repeated_ads,
                   (SELECT min(started_at)::date FROM run) AS tracking_since,
                   (SELECT max(finished_at) FROM run WHERE status IN ('ok', 'partial')) AS updated_at
            FROM {jobs} WHERE {f.where}""", **f.params)[0] | rows(db, f"""
            SELECT count(*) FILTER (WHERE p.posted_on > current_date - 7) AS week,
                   count(*) FILTER (WHERE p.posted_on <= current_date - 7) AS week_before
            FROM {jobs} WHERE {f.any_time} AND p.posted_on > current_date - 14""", **f.params)[0],
        'daily': rows(db, f"""
            SELECT d.date, count(j.id) AS jobs FROM generate_series(current_date - :days + 1, current_date, interval '1 day') AS d(date)
            LEFT JOIN (SELECT p.id, p.posted_on FROM {jobs} WHERE {f.where}) j ON j.posted_on = d.date::date
            GROUP BY 1 ORDER BY 1""", **f.params),
        'skills': skill_demand(db, ids, "s.kind = 'technical' AND s.category <> 'platform'", 10),
        'tools': skill_demand(db, ids, "s.kind = 'tool' AND s.category <> 'platform'", 10),
        'methods': skill_demand(db, ids, "s.kind = 'methodology' AND s.category <> 'platform'", 10),
        'platforms': skill_demand(db, ids, "s.category = 'platform'", 8),
        'cities': rows(db, f"""
            SELECT ci.id, ci.name, ci.country, ci.lat, ci.lon, count(*) AS jobs, count(DISTINCT p.company_id) AS companies,
                   array_agg(current_date - p.posted_on ORDER BY p.posted_on DESC) AS ages
            FROM {jobs} JOIN bridge_posting_city b ON b.posting_id = p.id JOIN dim_city ci ON ci.id = b.city_id
            WHERE {f.where} AND {ON_MAP}
            GROUP BY 1, 2, 3, 4, 5 ORDER BY jobs DESC, ci.name""", **f.params),
        'without_place': rows(db, f"""
            SELECT count(*) AS n FROM {jobs} WHERE {f.where} AND NOT EXISTS (
                SELECT 1 FROM bridge_posting_city b JOIN dim_city ci ON ci.id = b.city_id
                WHERE b.posting_id = p.id AND {ON_MAP})""", **f.params)[0]['n']}


@router.get('/filters')
def filters(db: Session = Depends(get_db)):
    """Values that occur, with their number of jobs."""
    return {
        'sites': rows(db, """
            SELECT b.site AS name, count(DISTINCT s.posting_id) AS jobs FROM bronze_posting b
            JOIN silver_posting_source s ON s.bronze_id = b.id JOIN fact_posting p ON p.id = s.posting_id
            GROUP BY 1 ORDER BY 2 DESC, 1"""),
        'searches': rows(db, f"""
            SELECT coalesce({SEARCH_NAME}, '{NOT_SET}') AS name, d.place, d.term, count(DISTINCT p.id) AS jobs FROM fact_posting p
            LEFT JOIN bridge_posting_search b ON b.posting_id = p.id
            LEFT JOIN dim_search d ON d.role_id = b.role_id AND d.location_id = b.location_id
            GROUP BY 1, 2, 3, d.location_id ORDER BY d.location_id IS NULL, d.location_id, jobs DESC, 1"""),
        'industries': rows(db, f"""
            SELECT coalesce(c.industry, '{NOT_SET}') AS name, count(*) AS jobs FROM fact_posting p
            LEFT JOIN dim_company c ON c.id = p.company_id
            GROUP BY 1 ORDER BY bool_or(c.industry IS NULL), jobs DESC, 1"""),
        'cities': rows(db, """
            SELECT ci.id, ci.name, ci.country, count(*) AS jobs FROM dim_city ci JOIN bridge_posting_city b ON b.city_id = ci.id
            JOIN fact_posting p ON p.id = b.posting_id
            GROUP BY 1, 2, 3 ORDER BY ci.country, jobs DESC, ci.name"""),
        'skills': rows(db, """
            SELECT s.id, s.name, count(*) AS jobs FROM dim_skill s JOIN bridge_posting_skill b ON b.skill_id = s.id
            JOIN fact_posting p ON p.id = b.posting_id
            GROUP BY 1, 2 ORDER BY jobs DESC, s.name"""),
        'languages': rows(db, """
            SELECT l.language AS name, count(*) AS jobs FROM posting_language l JOIN fact_posting p ON p.id = l.posting_id
            WHERE l.importance <> 'preferred' GROUP BY 1 ORDER BY 2 DESC, 1""")}
