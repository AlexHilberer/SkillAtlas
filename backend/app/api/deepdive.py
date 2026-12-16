"""Second page: everything about the jobs that match the filter and what was clicked in the charts."""
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Skill
from .common import NOT_SET, ChartSelection, row_or_404, rows
from .overview import DEMAND

router = APIRouter(prefix='/api')
APPROXIMATE_BEFORE = timedelta(days=30)
NETWORK_SKILLS = 36
NETWORK_LINKS = 110


@router.get('/deepdive')
def deepdive(s: ChartSelection = Depends(), db: Session = Depends(get_db)):
    """Every value comes twice: "base" for the filter alone and "jobs" with what was clicked in the other charts."""
    base = s.ids(db, s.base)
    selected = s.ids(db, s.where) if s.active else base
    without_own = {name: s.ids(db, f'{s.base} AND {s.picked(skip=name)}') if len(s.active) > 1 else base for name in s.active}

    def both(sql: str, ids: list[int], key: tuple[str, ...], **params) -> list[dict]:
        result = rows(db, sql, ids=base, **params)
        if ids is base:
            return [r | {'base': r['jobs']} for r in result]
        now = {tuple(r[k] for k in key): r for r in rows(db, sql, ids=ids, **(params | ({'limit': None} if 'limit' in params else {})))}
        nothing = {'jobs': 0, 'required': 0}
        return [r | {k: now.get(tuple(r[n] for n in key), nothing)[k] for k in nothing if k in r} | {'base': r['jobs']} for r in result]

    def chart(name: str, sql: str, limit: int | None = None) -> dict:
        ids = without_own.get(name, selected)
        return {'total': len(ids), 'items': both(f'{sql} ORDER BY 2 DESC, 1 LIMIT :limit', ids, ('name',), limit=limit)}

    def column(name: str, column: str) -> dict:
        return chart(name, f"SELECT coalesce({column}::text, '{NOT_SET}') AS name, count(*) AS jobs FROM fact_posting p "
                           'LEFT JOIN dim_company c ON c.id = p.company_id WHERE p.id = ANY(:ids) GROUP BY 1')

    hard = both(DEMAND.format(condition="s.kind <> 'soft'"), selected, ('id',), limit=None)
    return {
        'total': len(selected), 'base_total': len(base), 'skills': hard, 'network_skills': NETWORK_SKILLS,
        'general': both(DEMAND.format(condition="s.kind = 'soft'"), selected, ('id',), limit=12),
        'links': both("""
            SELECT a.skill_id AS a, b.skill_id AS b, count(*) AS jobs FROM bridge_posting_skill a
            JOIN bridge_posting_skill b ON b.posting_id = a.posting_id AND b.skill_id > a.skill_id
            WHERE a.posting_id = ANY(:ids) AND a.skill_id = ANY(:nodes) AND b.skill_id = ANY(:nodes)
            GROUP BY 1, 2 HAVING count(*) >= 2 OR CAST(:limit AS int) IS NULL ORDER BY jobs DESC, 1, 2 LIMIT :limit""",
                      selected, ('a', 'b'), nodes=[s['id'] for s in hard[:NETWORK_SKILLS]], limit=NETWORK_LINKS),
        'gaps': _gaps(lambda sql: rows(db, sql, ids=selected)),
        'fit': chart('fit', 'SELECT qualification AS name, count(*) AS jobs FROM fact_fit WHERE posting_id = ANY(:ids) GROUP BY 1'),
        'tasks': chart('tasks', """SELECT r.name, count(*) AS jobs FROM posting_responsibility pr JOIN responsibility r
                                   ON r.id = pr.responsibility_id WHERE pr.posting_id = ANY(:ids) GROUP BY 1""", 10),
        'platform_industry': both(f"""
            SELECT s.id AS platform, coalesce(c.industry, '{NOT_SET}') AS industry, count(*) AS jobs
            FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id AND s.category = 'platform'
            JOIN fact_posting p ON p.id = b.posting_id LEFT JOIN dim_company c ON c.id = p.company_id
            WHERE p.id = ANY(:ids) GROUP BY 1, 2""", without_own.get('industries', selected), ('platform', 'industry')),
        'industries': column('industries', 'c.industry'), 'levels': column('levels', 'p.seniority'),
        'education': column('education', 'p.education'), 'work': column('work', 'p.working_model'), 'years': column('years', 'p.years_min'),
        'languages': chart('languages', """
            SELECT language AS name, count(*) AS jobs, mode() WITHIN GROUP (ORDER BY level) AS usual_level
            FROM posting_language WHERE importance = 'required' AND posting_id = ANY(:ids) GROUP BY 1"""),
        'flow': both(f"""
            SELECT coalesce(c.industry, '{NOT_SET}') AS industry, coalesce(p.seniority, '{NOT_SET}') AS level, f.qualification AS fit,
                   count(*) AS jobs FROM fact_posting p JOIN fact_fit f ON f.posting_id = p.id LEFT JOIN dim_company c ON c.id = p.company_id
            WHERE p.id = ANY(:ids) GROUP BY 1, 2, 3""", selected, ('industry', 'level', 'fit'))}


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
def history(s: ChartSelection = Depends(), years: int = Query(10, ge=1, le=10), db: Session = Depends(get_db)):
    """Postings per week or month as far back as asked. The period of the filter and the span chosen here do not apply."""
    step = 'week' if years == 1 else 'month'
    return {
        'step': step, 'tracking_since': rows(db, 'SELECT min(started_at)::date AS day FROM run')[0]['day'],
        'points': rows(db, f"""
            SELECT d::date AS date, count(j.id) FILTER (WHERE j.picked) AS jobs, count(j.id) AS base
            FROM generate_series(date_trunc(:step, current_date - make_interval(years => :years)), current_date, ('1 ' || :step)::interval) d
            LEFT JOIN (SELECT p.id, date_trunc(:step, p.posted_on) AS at, {s.picked()} AS picked FROM fact_posting p
                       LEFT JOIN dim_company c ON c.id = p.company_id WHERE {s.filter.any_time}) j ON j.at = d
            GROUP BY 1 ORDER BY 1""", **(s.params | {'step': step, 'years': years}))}
