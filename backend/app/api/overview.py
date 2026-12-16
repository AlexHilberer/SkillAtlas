"""Start page: the last 90 days at a glance."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from .common import NOT_SET, PERIOD_DAYS, rows

router = APIRouter(prefix='/api')
DEMAND = """
    SELECT s.id, s.name, s.kind, s.category, count(*) AS jobs, count(*) FILTER (WHERE b.importance = 'required') AS required,
           EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known
    FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id
    WHERE b.posting_id = ANY(:ids) AND {condition}
    GROUP BY s.id, s.name, s.kind, s.category ORDER BY jobs DESC, required DESC, s.name LIMIT :limit"""


def skill_demand(db, ids: list[int], condition: str, limit: int) -> list[dict]:
    return rows(db, DEMAND.format(condition=condition), ids=ids, limit=limit)


@router.get('/overview')
def overview(db: Session = Depends(get_db)):
    period = {'days': PERIOD_DAYS}
    ids = [r['id'] for r in rows(db, 'SELECT id FROM fact_posting WHERE has_signals AND posted_on > current_date - :days', **period)]
    return {
        'days': PERIOD_DAYS, 'sample': len(ids),
        'kpis': rows(db, """
            SELECT count(*) AS jobs, count(*) FILTER (WHERE status = 'open') AS open, count(DISTINCT company_id) AS companies,
                   coalesce(sum(ads), 0)::int - count(*) AS repeated_ads,
                   count(*) FILTER (WHERE posted_on > current_date - 7) AS week,
                   count(*) FILTER (WHERE posted_on <= current_date - 7 AND posted_on > current_date - 14) AS week_before,
                   (SELECT min(started_at)::date FROM run) AS tracking_since
            FROM fact_posting WHERE posted_on > current_date - :days""", **period)[0],
        'daily': rows(db, """
            SELECT d.date, count(p.id) AS jobs FROM dim_date d LEFT JOIN fact_posting p ON p.posted_on = d.date
            WHERE d.date > current_date - :days GROUP BY 1 ORDER BY 1""", **period),
        'skills': skill_demand(db, ids, "s.kind <> 'soft' AND s.category <> 'platform'", 10),
        'platforms': skill_demand(db, ids, "s.category = 'platform'", 8),
        'cities': rows(db, """
            SELECT ci.id, ci.name, ci.country, ci.lat, ci.lon, count(*) AS jobs, count(DISTINCT p.company_id) AS companies
            FROM fact_posting p JOIN bridge_posting_city b ON b.posting_id = p.id JOIN dim_city ci ON ci.id = b.city_id
            WHERE p.posted_on > current_date - :days AND ci.lat IS NOT NULL
            GROUP BY 1, 2, 3, 4, 5 ORDER BY jobs DESC""", **period),
        'without_place': rows(db, """
            SELECT count(*) AS n FROM fact_posting p WHERE p.posted_on > current_date - :days AND NOT EXISTS (
                SELECT 1 FROM bridge_posting_city b JOIN dim_city ci ON ci.id = b.city_id
                WHERE b.posting_id = p.id AND ci.lat IS NOT NULL)""", **period)[0]['n']}


@router.get('/filters')
def filters(db: Session = Depends(get_db)):
    """Values that occur, with the number of jobs in the last 90 days."""
    period = {'days': PERIOD_DAYS}
    return {
        'sites': rows(db, """
            SELECT b.site AS name, count(DISTINCT s.posting_id) AS jobs FROM bronze_posting b
            JOIN silver_posting_source s ON s.bronze_id = b.id JOIN fact_posting p ON p.id = s.posting_id
            WHERE p.posted_on > current_date - :days GROUP BY 1 ORDER BY 2 DESC, 1""", **period),
        'industries': rows(db, f"""
            SELECT coalesce(c.industry, '{NOT_SET}') AS name, count(*) AS jobs FROM fact_posting p
            LEFT JOIN dim_company c ON c.id = p.company_id WHERE p.posted_on > current_date - :days
            GROUP BY 1 ORDER BY bool_or(c.industry IS NULL), jobs DESC, 1""", **period),
        'cities': rows(db, """
            SELECT ci.id, ci.name, ci.country, count(*) AS jobs FROM dim_city ci JOIN bridge_posting_city b ON b.city_id = ci.id
            JOIN fact_posting p ON p.id = b.posting_id WHERE p.posted_on > current_date - :days
            GROUP BY 1, 2, 3 ORDER BY ci.country, jobs DESC, ci.name""", **period),
        'skills': rows(db, """
            SELECT s.id, s.name, count(*) AS jobs FROM dim_skill s JOIN bridge_posting_skill b ON b.skill_id = s.id
            JOIN fact_posting p ON p.id = b.posting_id WHERE p.posted_on > current_date - :days
            GROUP BY 1, 2 ORDER BY jobs DESC, s.name""", **period),
        'languages': [r['language'] for r in rows(db, 'SELECT language FROM posting_language GROUP BY 1 ORDER BY count(*) DESC')]}
