"""Overview, role profiles and trends."""
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Run, SearchLocation, SearchRole, Skill
from .common import JobFilter, row_or_404, rows

router = APIRouter(prefix='/api')
TREND_WEEKS = 26
APPROXIMATE_BEFORE = timedelta(days=30)


@router.get('/overview')
def overview(db: Session = Depends(get_db)):
    kpis = rows(db, """
        SELECT count(*) FILTER (WHERE coalesce(date_posted, first_seen::date) > current_date - 7) AS new_week,
               count(*) FILTER (WHERE coalesce(date_posted, first_seen::date) > current_date - 30) AS new_month,
               count(*) AS jobs, count(DISTINCT company_id) AS companies,
               (SELECT count(*) FROM silver_posting_source) AS sources,
               (SELECT count(*) FROM skill WHERE active) AS skills,
               (SELECT count(*) FROM skill WHERE origin = 'llm') AS learned_skills
        FROM gold_posting""")[0]
    qualified = rows(db, """
        SELECT f.qualification, count(*) AS jobs FROM gold_job_fit f JOIN gold_posting p ON p.id = f.posting_id
        WHERE coalesce(p.date_posted, p.first_seen::date) > current_date - 30 GROUP BY 1""")
    by_role = rows(db, """
        SELECT role_id, role, count(*) AS jobs FROM gold_posting
        WHERE coalesce(date_posted, first_seen::date) > current_date - 30 GROUP BY 1, 2 ORDER BY 3 DESC""")
    return {'kpis': kpis, 'qualification': {q['qualification']: q['jobs'] for q in qualified}, 'roles': by_role,
            'emerging': _emerging(db), 'learned': _learned(db), 'runs': _runs(db), 'storage': _storage(db)}


def _emerging(db) -> dict:
    """Share of jobs in the last 4 weeks against the 12 weeks before. Needs enough older jobs to compare."""
    result = rows(db, """
        WITH jobs AS (SELECT id, first_seen > now() - interval '28 days' AS recent FROM gold_posting
                      WHERE has_signals AND first_seen > now() - interval '112 days'),
        total AS (SELECT count(*) FILTER (WHERE recent) AS now, count(*) FILTER (WHERE NOT recent) AS before FROM jobs)
        SELECT s.id, s.name, s.kind, count(*) FILTER (WHERE recent) AS jobs, t.now AS total, t.before AS total_before,
               count(*) FILTER (WHERE recent)::float / nullif(t.now, 0) AS share,
               count(*) FILTER (WHERE NOT recent)::float / nullif(t.before, 0) AS share_before
        FROM posting_skill ps JOIN jobs ON jobs.id = ps.posting_id JOIN skill s ON s.id = ps.skill_id CROSS JOIN total t
        WHERE s.active AND t.before >= 30 GROUP BY s.id, t.now, t.before
        HAVING count(*) FILTER (WHERE recent) >= 4
        ORDER BY count(*) FILTER (WHERE recent)::float / nullif(t.now, 0)
                 - count(*) FILTER (WHERE NOT recent)::float / nullif(t.before, 0) DESC LIMIT 10""")
    return {'enough_history': bool(result), 'skills': [r for r in result if r['share'] > (r['share_before'] or 0)]}


def _learned(db) -> list[dict]:
    return rows(db, """
        SELECT s.id, s.name, s.kind, s.created_at, count(ps.posting_id) AS jobs FROM skill s
        LEFT JOIN posting_skill ps ON ps.skill_id = s.id WHERE s.origin = 'llm'
        GROUP BY s.id ORDER BY s.created_at DESC, jobs DESC LIMIT 10""")


def _runs(db) -> list[dict]:
    names = {r.id: r.term for r in db.scalars(select(SearchRole))}
    places = {p.id: p.name for p in db.scalars(select(SearchLocation))}
    result = []
    for run in db.scalars(select(Run).order_by(Run.id.desc()).limit(14)):
        sites: dict[str, dict] = {}
        for s in run.searches:
            site = sites.setdefault(s.site, {'ok': 0, 'problem': 0, 'rows': 0, 'errors': []})
            site['ok' if s.status == 'ok' else 'problem'] += 1
            site['rows'] += s.rows
            if s.error:
                site['errors'].append(f'{names.get(s.search_role_id)}, {places.get(s.search_location_id)}: {s.error}')
        result.append({'id': run.id, 'started_at': run.started_at, 'finished_at': run.finished_at, 'status': run.status,
                       'error': run.error, 'counts': run.counts, 'llm_tokens': run.llm_tokens,
                       'embedding_tokens': run.embedding_tokens, 'sites': sites})
    return result


def _storage(db) -> dict:
    """Measured text size, projected to a year with the number of jobs posted in the last 30 days."""
    row = rows(db, """
        SELECT count(text) AS texts, coalesce(avg(pg_column_size(text)), 0)::int AS bytes_per_text,
               coalesce(sum(pg_column_size(text)), 0)::bigint AS text_bytes,
               count(*) FILTER (WHERE coalesce(date_posted, first_seen::date) > current_date - 30) AS month_jobs,
               (SELECT sum(pg_total_relation_size(c.oid))::bigint FROM pg_class c
                WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind = 'r') AS database_bytes
        FROM silver_posting""")[0]
    jobs_per_year = round(row['month_jobs'] * 365 / 30)
    return row | {'jobs_per_year': jobs_per_year, 'text_bytes_per_year': jobs_per_year * row['bytes_per_text'],
                  'text_retention_days': get_settings().text_retention_days}


@router.get('/filters')
def filters(db: Session = Depends(get_db)):
    return {
        'roles': rows(db, 'SELECT r.id, r.name, count(p.id) AS jobs FROM role r LEFT JOIN silver_posting p ON p.role_id = r.id '
                          'GROUP BY r.id ORDER BY jobs DESC, r.name'),
        'cities': rows(db, 'SELECT c.id, c.name, c.country, count(*) AS jobs FROM city c JOIN posting_city ON city_id = c.id '
                           'GROUP BY c.id ORDER BY c.country, jobs DESC, c.name'),
        'industries': [r['industry'] for r in rows(db, 'SELECT DISTINCT industry FROM gold_posting '
                                                       'WHERE industry IS NOT NULL ORDER BY 1')],
        'languages': [r['language'] for r in rows(db, 'SELECT language FROM posting_language GROUP BY 1 ORDER BY count(*) DESC')]}


@router.get('/demand')
def demand(f: JobFilter = Depends(), db: Session = Depends(get_db)):
    """What the filtered jobs ask for: skills, languages, tasks and conditions."""
    where = f.where()
    jobs = f'WITH jobs AS (SELECT p.* FROM gold_posting p WHERE p.has_signals AND {where})'
    total = rows(db, f'{jobs} SELECT count(*) AS n FROM jobs', **f.params)[0]['n']

    def distribution(column: str) -> list[dict]:
        return rows(db, f'{jobs} SELECT {column} AS name, count(*) AS jobs FROM jobs GROUP BY 1 ORDER BY 2 DESC', **f.params)

    return {
        'total': total,
        'skills': rows(db, f"""{jobs}
            SELECT s.id, s.name, s.kind, s.origin, count(*) AS jobs,
                   count(*) FILTER (WHERE ps.importance = 'required') AS required,
                   count(*) FILTER (WHERE ps.importance = 'preferred') AS preferred,
                   bool_or(u.skill_id IS NOT NULL) AS known
            FROM jobs JOIN posting_skill ps ON ps.posting_id = jobs.id JOIN skill s ON s.id = ps.skill_id AND s.active
            LEFT JOIN profile_skill u ON u.skill_id = s.id
            GROUP BY s.id ORDER BY jobs DESC, s.name LIMIT 200""", **f.params),
        'languages': rows(db, f"""{jobs}
            SELECT l.language, count(*) FILTER (WHERE importance = 'required') AS required,
                   count(*) FILTER (WHERE importance = 'alternative') AS alternative,
                   count(*) FILTER (WHERE importance = 'preferred') AS preferred,
                   mode() WITHIN GROUP (ORDER BY level) FILTER (WHERE importance <> 'preferred') AS usual_level
            FROM jobs JOIN posting_language l ON l.posting_id = jobs.id GROUP BY 1 ORDER BY 2 DESC, 3 DESC""", **f.params),
        'responsibilities': rows(db, f"""{jobs}
            SELECT r.name, count(*) AS jobs FROM jobs JOIN posting_responsibility pr ON pr.posting_id = jobs.id
            JOIN responsibility r ON r.id = pr.responsibility_id GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", **f.params),
        'pairs': rows(db, f"""{jobs}
            SELECT a.name AS a, b.name AS b, count(*) AS jobs FROM jobs
            JOIN posting_skill x ON x.posting_id = jobs.id JOIN posting_skill y ON y.posting_id = jobs.id AND y.skill_id <> x.skill_id
            JOIN skill a ON a.id = x.skill_id AND a.active AND a.kind <> 'soft'
            JOIN skill b ON b.id = y.skill_id AND b.active AND b.kind <> 'soft' AND a.name < b.name
            GROUP BY 1, 2 HAVING count(*) >= 3 ORDER BY 3 DESC, 1 LIMIT 12""", **f.params),
        'seniority': distribution('seniority'), 'education': distribution('education'),
        'working_model': distribution('working_model'), 'employment_type': distribution('employment_type'),
        'experience': rows(db, f"""{jobs} SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY years_min) AS median,
            count(years_min) AS jobs FROM jobs""", **f.params)[0],
        'salary': rows(db, f"""{jobs} SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY salary_min) AS low,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY salary_max) AS high, count(salary_min) AS jobs FROM jobs""", **f.params)[0]}


@router.get('/trend/{skill_id}')
def trend(skill_id: int, role_id: int | None = None, db: Session = Depends(get_db)):
    """Weekly share. Before a learned skill existed, the count comes from the stored term statistics."""
    skill = row_or_404(db, Skill, skill_id)
    params = {'skill': skill_id, 'role': role_id, 'weeks': TREND_WEEKS}
    weeks = rows(db, """
        SELECT p.week, count(*) AS total, count(ps.skill_id) AS jobs FROM gold_posting p
        LEFT JOIN posting_skill ps ON ps.posting_id = p.id AND ps.skill_id = :skill
        WHERE p.has_signals AND p.week > current_date - 7 * :weeks AND (CAST(:role AS int) IS NULL OR p.role_id = :role)
        GROUP BY 1 ORDER BY 1""", **params)
    if skill.origin != 'seed':
        first_exact = (skill.created_at - APPROXIMATE_BEFORE).date()
        earlier = {r['week']: r['jobs'] for r in rows(db, """
            SELECT t.week, max(t.n)::int AS jobs FROM (
                SELECT term, week, sum(postings) AS n FROM term_week
                WHERE term IN (SELECT key FROM skill_alias WHERE skill_id = :skill)
                  AND (CAST(:role AS int) IS NULL OR role_id = :role) GROUP BY 1, 2) t GROUP BY 1""",
            skill=skill_id, role=role_id)}
        for w in weeks:
            if w['week'] < first_exact:
                w['jobs'], w['approximate'] = earlier.get(w['week'], 0), True
    return {'name': skill.name, 'weeks': weeks}
