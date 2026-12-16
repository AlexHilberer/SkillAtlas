"""Shared pieces of the API: request guard and the job filter used by every statistic."""
from fastapi import HTTPException, Query, Request
from sqlalchemy import text

NOT_SET = 'none'
PERIOD_DAYS = 90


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


class JobFilter:
    """Conditions on fact_posting p and dim_company c."""

    def __init__(self, days: int = Query(PERIOD_DAYS, ge=1, le=3650), industries: list[str] = Query([]),
                 sites: list[str] = Query([], description='job boards; a job on several boards matches each of them'),
                 searches: list[str] = Query([], description='search terms that found the job'),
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
        add(searches, f"(p.id IN (SELECT b.posting_id FROM bridge_posting_search b JOIN dim_search d ON d.id = b.search_id "
                      f"WHERE d.term = ANY(:searches)) OR '{NOT_SET}' = ANY(:searches) "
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
