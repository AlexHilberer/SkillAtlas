"""Shared pieces of the API: request guard and the job filter used by every statistic."""
from dataclasses import dataclass, field

from fastapi import HTTPException, Query, Request
from sqlalchemy import text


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


@dataclass
class JobFilter:
    """Conditions on gold_posting p. A job counts in the period in which it was posted, else first seen."""
    role_id: int | None = Query(None)
    city_id: int | None = Query(None)
    country: str | None = Query(None)
    seniority: str | None = Query(None)
    industry: str | None = Query(None)
    working_model: str | None = Query(None)
    language: str | None = Query(None, description='language the job requires')
    days: int = Query(90, ge=1, le=3650)
    params: dict = field(init=False, default_factory=dict)

    def where(self) -> str:
        parts = ["coalesce(p.date_posted, p.first_seen::date) > current_date - :days"]
        self.params = {'days': self.days}
        for column in ('role_id', 'seniority', 'industry', 'working_model'):
            value = getattr(self, column)
            if value is not None:
                parts.append(f'p.{column} = :{column}')
                self.params[column] = value
        if self.city_id is not None:
            parts.append('p.id IN (SELECT posting_id FROM posting_city WHERE city_id = :city_id)')
            self.params['city_id'] = self.city_id
        if self.country:
            parts.append('p.id IN (SELECT posting_id FROM posting_city JOIN city ON city.id = city_id WHERE country = :country)')
            self.params['country'] = self.country
        if self.language:
            parts.append("p.id IN (SELECT posting_id FROM posting_language WHERE language = :language AND importance <> 'preferred')")
            self.params['language'] = self.language
        return ' AND '.join(parts)
