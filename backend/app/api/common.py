"""Shared pieces of the API: request guard and the job filter used by every statistic."""
from datetime import date

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy import text

NOT_SET = 'none'
PERIOD_DAYS = 30
CONFIDENCE = 1.96
# "en+de/fr" is English and one of German or French. A single alternative means the ad's own language is enough.
LANGUAGE_SET = f"""(SELECT coalesce(nullif(concat_ws('+', string_agg(l.language, '+' ORDER BY l.language) FILTER (WHERE l.importance = 'required'),
                         CASE WHEN count(*) FILTER (WHERE l.importance = 'alternative') > 1
                              THEN string_agg(l.language, '/' ORDER BY l.language) FILTER (WHERE l.importance = 'alternative') END), ''), '{NOT_SET}')
                     FROM posting_language l WHERE l.posting_id = p.id)"""


def guard_writes(request: Request) -> None:
    """Other websites cannot send this header, so they cannot change data through the browser."""
    if request.method not in ('GET', 'HEAD') and request.headers.get('x-requested-with') != 'SkillAtlas':
        raise HTTPException(403, 'missing X-Requested-With header')


def rows(db, sql: str, **params) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), params).mappings()]


def row_or_404(db, model, key):
    found = db.get(model, key)
    if found is None:
        raise HTTPException(404, f'{model.__name__} {key} not found')
    return found


def differs(a: int, n: int, b: int, m: int) -> bool:
    """Whether two shares differ by more than chance usually explains (two-sided 5%)."""
    if not n or not m or a + b in (0, n + m):
        return False
    share = (a + b) / (n + m)
    return abs(a / n - b / m) > CONFIDENCE * (share * (1 - share) * (1 / n + 1 / m)) ** .5


def at_least(a: int, n: int) -> float:
    """The share that a of n safely reaches (Wilson bound), so that a few jobs don't outrank many."""
    z = CONFIDENCE
    return (a / n + z * z / (2 * n) - z * ((a * (n - a) / n + z * z / 4) / n ** 2) ** .5) / (1 + z * z / n)


SEARCH_NAME = "d.place || ' / ' || d.term"  # one search, such as 'Luxembourg / AI Engineer'


class JobFilter:
    """Conditions on fact_posting p and dim_company c."""

    def __init__(self, days: int = Query(PERIOD_DAYS, ge=1, le=3650), industries: list[str] = Query([]),
                 sites: list[str] = Query([], description='job boards; a job on several boards matches each of them'),
                 searches: list[str] = Query([], description="searches that found the job, as 'place / term'"),
                 cities: list[int] = Query([]), seniority: str | None = None,
                 languages: list[str] = Query([], description='jobs that require no other language than these'),
                 working_model: str | None = None,
                 skills: list[int] = Query([], description='jobs that name at least one of them')):
        parts = []
        self.days, self.params = days, {'days': days}

        def add(value, condition: str, name: str) -> None:
            if value not in (None, '', []):
                parts.append(condition)
                self.params[name] = value

        add(industries, f"coalesce(c.industry, '{NOT_SET}') = ANY(:industries)", 'industries')
        add(sites, 'p.id IN (SELECT s.posting_id FROM silver_posting_source s JOIN bronze_posting b ON b.id = s.bronze_id '
                   'WHERE b.site = ANY(:sites))', 'sites')
        add(searches, f"(p.id IN (SELECT b.posting_id FROM bridge_posting_search b JOIN dim_search d ON d.role_id = b.role_id "
                      f"AND d.location_id = b.location_id WHERE {SEARCH_NAME} = ANY(:searches)) OR '{NOT_SET}' = ANY(:searches) "
                      "AND NOT EXISTS (SELECT 1 FROM bridge_posting_search b WHERE b.posting_id = p.id))", 'searches')
        add(cities, 'p.id IN (SELECT posting_id FROM bridge_posting_city WHERE city_id = ANY(:cities))', 'cities')
        add(seniority, 'p.seniority = :seniority', 'seniority')
        add(working_model, 'p.working_model = :working_model', 'working_model')
        add(skills, 'p.id IN (SELECT posting_id FROM bridge_posting_skill WHERE skill_id = ANY(:skills))', 'skills')
        add(languages, "NOT EXISTS (SELECT 1 FROM posting_language l WHERE l.posting_id = p.id AND l.importance = 'required' "
                       "AND l.language <> ALL(:languages)) AND (SELECT coalesce(bool_or(l.language = ANY(:languages)), true) "
                       "FROM posting_language l WHERE l.posting_id = p.id AND l.importance = 'alternative')", 'languages')
        self.any_time = ' AND '.join(parts) or 'true'
        self.where = f'p.posted_on > current_date - :days AND {self.any_time}'

    def ids(self, db) -> list[int]:
        """Jobs whose text was read, the basis of every share."""
        return [r['id'] for r in rows(db, f'SELECT p.id FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id '
                                          f'WHERE p.has_signals AND {self.where}', **self.params)]


class ChartSelection:
    """What was clicked in the charts, on top of the filter. Each chart can be read without its own selection."""

    def __init__(self, f: JobFilter = Depends(), s_skills: list[int] = Query([], description='jobs that name all of them'),
                 s_industries: list[str] = Query([]), s_tasks: list[str] = Query([]), s_fit: list[str] = Query([]),
                 s_levels: list[str] = Query([]), s_years: list[str] = Query([]), s_work: list[str] = Query([]),
                 s_education: list[str] = Query([]), s_language_sets: list[str] = Query([], description='exactly these languages, like de+en or en+de/fr'),
                 s_job_types: list[str] = Query([]), s_companies: list[int] = Query([]),
                 s_cities: list[int] = Query([]), s_from: date | None = None, s_to: date | None = None):
        self.filter = f
        self.params = f.params | {'s_skills': list(set(s_skills)), 's_industries': s_industries, 's_tasks': s_tasks, 's_fit': s_fit,
                                  's_levels': s_levels, 's_years': s_years, 's_work': s_work, 's_education': s_education,
                                  's_language_sets': s_language_sets, 's_job_types': s_job_types, 's_companies': s_companies, 's_cities': s_cities, 's_from': s_from, 's_to': s_to}
        conditions = {
            'skills': 'p.id IN (SELECT posting_id FROM bridge_posting_skill WHERE skill_id = ANY(:s_skills) '
                      'GROUP BY posting_id HAVING count(DISTINCT skill_id) = cardinality(:s_skills))',
            'industries': f"coalesce(c.industry, '{NOT_SET}') = ANY(:s_industries)",
            'tasks': 'p.id IN (SELECT pr.posting_id FROM posting_responsibility pr JOIN responsibility r '
                     'ON r.id = pr.responsibility_id WHERE r.name = ANY(:s_tasks))',
            'fit': 'p.id IN (SELECT posting_id FROM fact_fit WHERE qualification = ANY(:s_fit))',
            'levels': f"coalesce(p.seniority, '{NOT_SET}') = ANY(:s_levels)",
            'years': f"coalesce(p.years_min::text, '{NOT_SET}') = ANY(:s_years)",
            'work': f"coalesce(p.working_model, '{NOT_SET}') = ANY(:s_work)",
            'education': f"coalesce(p.education, '{NOT_SET}') = ANY(:s_education)",
            'language_sets': f'{LANGUAGE_SET} = ANY(:s_language_sets)',
            'job_types': "coalesce(p.job_type, 'other') = ANY(:s_job_types)",
            'companies': 'p.company_id = ANY(:s_companies)',
            'cities': 'p.id IN (SELECT posting_id FROM bridge_posting_city WHERE city_id = ANY(:s_cities))'}
        self.active = {name: sql for name, sql in conditions.items() if self.params[f's_{name}']}
        self.has_span = s_from is not None and s_to is not None
        # A span chosen in the history replaces the period, because it usually lies outside of it.
        self.base = f'{f.any_time} AND p.posted_on BETWEEN :s_from AND :s_to' if self.has_span else f.where

    def picked(self, *skip: str) -> str:
        parts = [sql for name, sql in self.active.items() if name not in skip]
        return ' AND '.join(['p.has_signals', *parts]) if parts or self.has_span else 'true'

    @property
    def where(self) -> str:
        return f'{self.base} AND {self.picked()}'

    def ids(self, db, where: str) -> list[int]:
        return [r['id'] for r in rows(db, f'SELECT p.id FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id '
                                          f'WHERE p.has_signals AND {where}', **self.params)]
