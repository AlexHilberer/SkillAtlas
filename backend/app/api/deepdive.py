"""Second page: everything about the jobs that match one filter."""
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Skill
from .common import NOT_SET, JobFilter, row_or_404, rows
from .overview import skill_demand

router = APIRouter(prefix='/api')
APPROXIMATE_BEFORE = timedelta(days=30)
NETWORK_SKILLS = 36
NETWORK_LINKS = 110


@router.get('/deepdive')
def deepdive(f: JobFilter = Depends(), db: Session = Depends(get_db)):
    ids = f.ids(db)

    def query(sql: str, **params) -> list[dict]:
        return rows(db, sql, ids=ids, **params)

    def distribution(column: str) -> list[dict]:
        return query(f'SELECT {column} AS name, count(*) AS jobs FROM fact_posting WHERE id = ANY(:ids) GROUP BY 1 ORDER BY 2 DESC')

    hard = skill_demand(db, ids, "s.kind <> 'soft'", 120)
    return {
        'total': len(ids), 'skills': hard, 'general': skill_demand(db, ids, "s.kind = 'soft'", 12),
        'links': query("""
            SELECT a.skill_id AS a, b.skill_id AS b, count(*) AS jobs FROM bridge_posting_skill a
            JOIN bridge_posting_skill b ON b.posting_id = a.posting_id AND b.skill_id > a.skill_id
            WHERE a.posting_id = ANY(:ids) AND a.skill_id = ANY(:nodes) AND b.skill_id = ANY(:nodes)
            GROUP BY 1, 2 HAVING count(*) >= 2 ORDER BY jobs DESC, 1, 2 LIMIT :limit""",
                       nodes=[s['id'] for s in hard[:NETWORK_SKILLS]], limit=NETWORK_LINKS),
        'network_skills': NETWORK_SKILLS,
        'gaps': _gaps(query),
        'qualification': query('SELECT qualification AS name, count(*) AS jobs FROM fact_fit WHERE posting_id = ANY(:ids) GROUP BY 1'),
        'tasks': query("""SELECT r.name, count(*) AS jobs FROM posting_responsibility pr JOIN responsibility r
                          ON r.id = pr.responsibility_id WHERE pr.posting_id = ANY(:ids) GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 10"""),
        'platform_industry': query(f"""
            SELECT s.name AS platform, coalesce(c.industry, '{NOT_SET}') AS industry, count(*) AS jobs
            FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id AND s.category = 'platform'
            JOIN fact_posting p ON p.id = b.posting_id LEFT JOIN dim_company c ON c.id = p.company_id
            WHERE p.id = ANY(:ids) GROUP BY 1, 2"""),
        'industries': query(f"""SELECT coalesce(c.industry, '{NOT_SET}') AS name, count(*) AS jobs FROM fact_posting p
            LEFT JOIN dim_company c ON c.id = p.company_id WHERE p.id = ANY(:ids) GROUP BY 1 ORDER BY 2 DESC, 1"""),
        'languages': query("""
            SELECT language, count(*) FILTER (WHERE importance = 'required') AS required,
                   count(*) FILTER (WHERE importance = 'alternative') AS alternative,
                   count(*) FILTER (WHERE importance = 'preferred') AS preferred,
                   mode() WITHIN GROUP (ORDER BY level) FILTER (WHERE importance <> 'preferred') AS usual_level
            FROM posting_language WHERE posting_id = ANY(:ids) GROUP BY 1 ORDER BY 2 DESC, 3 DESC, 4 DESC"""),
        'seniority': distribution('seniority'), 'education': distribution('education'),
        'working_model': distribution('working_model'), 'years': distribution('years_min'),
        'salary': query("""SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY salary_min) AS low,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY coalesce(salary_max, salary_min)) AS high, count(salary_min) AS jobs
            FROM fact_posting WHERE id = ANY(:ids)""")[0]}


def _gaps(query) -> list[dict]:
    """Skills I lack. "unlocks" counts jobs where this one skill lifts me over the 60% of the qualification rule in fact_fit."""
    return query("""
        WITH need AS (
            SELECT b.posting_id, b.skill_id, s.name, u.skill_id IS NOT NULL AS known
            FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'
            LEFT JOIN profile_skill u ON u.skill_id = b.skill_id
            WHERE b.posting_id = ANY(:ids) AND b.importance = 'required'),
        close AS (
            SELECT n.posting_id FROM need n JOIN fact_fit f ON f.posting_id = n.posting_id
            WHERE f.qualification IN ('stretch', 'not_yet') AND cardinality(f.gaps) = 0 AND f.skills >= 3
            GROUP BY n.posting_id HAVING (count(*) FILTER (WHERE known) + 1)::float / count(*) >= 0.6)
        SELECT n.skill_id AS id, n.name, count(*) AS required,
               count(*) FILTER (WHERE n.posting_id IN (SELECT posting_id FROM close)) AS unlocks
        FROM need n WHERE NOT n.known GROUP BY 1, 2 ORDER BY unlocks DESC, required DESC, n.name LIMIT 12""")


@router.get('/trend/{skill_id}')
def trend(skill_id: int, db: Session = Depends(get_db)):
    """Weekly share in the last 26 weeks. For jobs without text, a learned skill is counted from the stored term statistics."""
    skill = row_or_404(db, Skill, skill_id)
    weeks = rows(db, """
        SELECT d.week, count(*) AS total, count(b.skill_id) AS jobs FROM fact_posting p JOIN dim_date d ON d.date = p.posted_on
        LEFT JOIN bridge_posting_skill b ON b.posting_id = p.id AND b.skill_id = :skill
        WHERE p.has_signals AND p.posted_on > current_date - 182 GROUP BY 1 ORDER BY 1""", skill=skill_id)
    if skill.origin != 'seed':
        first_exact = (skill.created_at - APPROXIMATE_BEFORE).date()
        earlier = {r['week']: r['jobs'] for r in rows(db, """
            SELECT week, max(postings) AS jobs FROM term_week
            WHERE term IN (SELECT key FROM skill_alias WHERE skill_id = :skill) GROUP BY 1""", skill=skill_id)}
        for w in weeks:
            if w['week'] < first_exact:
                estimate = min(earlier.get(w['week'], 0), w['total'])
                if estimate > w['jobs']:
                    w['jobs'], w['approximate'] = estimate, True
    return {'name': skill.name, 'weeks': weeks}


@router.get('/history')
def history(f: JobFilter = Depends(), years: int = Query(10, ge=1, le=10), db: Session = Depends(get_db)):
    """Postings per week or month as far back as asked. The period of the filter does not apply here."""
    step = 'week' if years == 1 else 'month'
    start = 'date_trunc(:step, current_date - make_interval(years => :years))'
    return {
        'step': step, 'tracking_since': rows(db, 'SELECT min(started_at)::date AS day FROM run')[0]['day'],
        'points': rows(db, f"""
            SELECT d::date AS date, count(j.id) AS jobs FROM generate_series({start}, current_date, ('1 ' || :step)::interval) d
            LEFT JOIN (SELECT p.id, date_trunc(:step, p.posted_on) AS at FROM fact_posting p
                       LEFT JOIN dim_company c ON c.id = p.company_id WHERE {f.any_time}) j ON j.at = d
            GROUP BY 1 ORDER BY 1""", **(f.params | {'step': step, 'years': years}))}
