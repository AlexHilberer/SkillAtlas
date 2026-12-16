"""How the market changes: postings, skills, job types and companies over time. The period of the filter does not apply."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from .common import ChartSelection, differs, rows

router = APIRouter(prefix='/api')
RECENT_WEEKS, EARLIER_WEEKS = 4, 8
TREND_JOBS = 8
TOP_COMPANIES = 12
JOBS = 'fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id'
# Empty months before the first job are left out.
BUCKETS = """generate_series(date_trunc(:step, greatest(current_date - make_interval(years => :years), (SELECT min(posted_on) FROM fact_posting))),
                             current_date, ('1 ' || :step)::interval)"""


def _step(years: int) -> str:
    return 'week' if years == 1 else 'month'


@router.get('/history')
def history(s: ChartSelection = Depends(), years: int = Query(10, ge=1, le=10), db: Session = Depends(get_db)):
    """Postings per week or month as far back as asked. The span chosen in the chart itself does not apply either."""
    step = _step(years)
    return {
        'step': step, 'tracking_since': rows(db, 'SELECT min(started_at)::date AS day FROM run')[0]['day'],
        'points': rows(db, f"""
            SELECT d::date AS date, count(j.id) FILTER (WHERE j.picked) AS jobs, count(j.id) AS base FROM {BUCKETS} d
            LEFT JOIN (SELECT p.id, date_trunc(:step, p.posted_on) AS at, {s.picked()} AS picked FROM {JOBS}
                       WHERE {s.filter.any_time}) j ON j.at = d
            GROUP BY 1 ORDER BY 1""", **(s.params | {'step': step, 'years': years}))}


@router.get('/trends')
def trends(s: ChartSelection = Depends(), years: int = Query(1, ge=1, le=10), db: Session = Depends(get_db)):
    """Each part ignores what was selected in itself, like the charts of the deep dive."""
    params = s.params | {'step': _step(years), 'years': years}

    def jobs(skip: str) -> str:
        return f'p.has_signals AND {s.filter.any_time} AND {s.picked(skip=skip)}'

    dates = [r['d'] for r in rows(db, f'SELECT d::date AS d FROM {BUCKETS} d ORDER BY 1', **params)]

    def counted(skip: str, key: str, name: str, limit: int | None = None) -> list[dict]:
        lines: dict = {}
        for r in rows(db, f"""SELECT {key} AS key, {name} AS name, date_trunc(:step, p.posted_on)::date AS at, count(*) AS jobs FROM {JOBS}
                              WHERE {jobs(skip)} AND {key} IS NOT NULL AND p.posted_on >= :first GROUP BY 1, 2, 3""", first=dates[0], **params):
            lines.setdefault(r['key'], {'key': r['key'], 'name': r['name'], 'jobs': [0] * len(dates)})['jobs'][dates.index(r['at'])] = r['jobs']
        ranked = sorted((k | {'total': sum(k['jobs'])} for k in lines.values()), key=lambda k: (-k['total'], k['name']))
        return ranked[:limit]

    return {
        'step': params['step'], 'dates': dates,
        'job_types': counted('job_types', "coalesce(p.job_type, 'other')", "coalesce(p.job_type, 'other')"),
        'companies': counted('companies', 'p.company_id', 'c.name', TOP_COMPANIES),
        'skills': _skill_shifts(db, jobs('skills'), s.params)}


def _skill_shifts(db, where: str, params: dict) -> dict:
    """Share of jobs that name a skill: the last weeks against the weeks before, with the values per week."""
    weeks = RECENT_WEEKS + EARLIER_WEEKS
    # Week 0 is the oldest, and each week ends today or a multiple of seven days ago.
    picked = f"""picked AS (SELECT p.id, :weeks - 1 - (current_date - p.posted_on) / 7 AS week FROM {JOBS}
                            WHERE {where} AND p.posted_on > current_date - 7 * :weeks)"""
    values = params | {'weeks': weeks}
    totals = [0] * weeks
    for r in rows(db, f'WITH {picked} SELECT week, count(*) AS jobs FROM picked GROUP BY 1', **values):
        totals[r['week']] = r['jobs']
    before, now = sum(totals[:EARLIER_WEEKS]), sum(totals[EARLIER_WEEKS:])
    skills: dict[int, dict] = {}
    for r in rows(db, f"""WITH {picked} SELECT s.id, s.name, week, count(*) AS jobs,
                                 EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known
                          FROM picked x JOIN bridge_posting_skill b ON b.posting_id = x.id
                          JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft' GROUP BY 1, 2, 3""", **values):
        skill = skills.setdefault(r['id'], {'id': r['id'], 'name': r['name'], 'known': r['known'], 'weeks': [0] * weeks})
        skill['weeks'][r['week']] = r['jobs']
    items = []
    for k in skills.values():
        k['before'], k['now'] = sum(k['weeks'][:EARLIER_WEEKS]), sum(k['weeks'][EARLIER_WEEKS:])
        if k['before'] + k['now'] >= TREND_JOBS:
            items.append(k | {'clear': differs(k['now'], now, k['before'], before)})
    return {'before': before, 'now': now, 'totals': totals, 'items': sorted(items, key=lambda k: (-(k['now'] + k['before']), k['name']))}
