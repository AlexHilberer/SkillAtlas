"""Searches: every enabled role is searched at every enabled location, on the job boards both chose."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import SearchLocation, SearchRole
from .common import row_or_404

router = APIRouter(prefix='/api/searches')


Site = Literal['linkedin', 'indeed', 'glassdoor', 'jobslu', 'stepstone', 'moovijob']


class RoleBody(BaseModel):
    term: str = Field(min_length=2, max_length=80)
    enabled: bool = True
    sites: list[Site] = Field(['linkedin', 'indeed', 'glassdoor', 'jobslu', 'stepstone', 'moovijob'], min_length=1)


class LocationBody(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    linkedin_location: str = Field(min_length=2, max_length=120)
    indeed_country: Literal['germany', 'luxembourg', 'france', 'belgium', 'netherlands', 'austria', 'switzerland']
    indeed_location: str | None = Field(None, max_length=120)
    radius_km: int = Field(40, ge=0, le=200)
    enabled: bool = True
    sites: list[Site] = Field(['linkedin', 'indeed', 'glassdoor'], min_length=1)


MODELS = {'roles': SearchRole, 'locations': SearchLocation}


@router.get('')
def searches(db: Session = Depends(get_db)):
    return {'roles': [{'id': r.id} | {k: getattr(r, k) for k in RoleBody.model_fields}
                      for r in db.scalars(select(SearchRole).order_by(SearchRole.id))],
            'locations': [{'id': loc.id} | {k: getattr(loc, k) for k in LocationBody.model_fields}
                          for loc in db.scalars(select(SearchLocation).order_by(SearchLocation.id))]}


def _save(db, entry, body: BaseModel):
    for key, value in body.model_dump().items():
        setattr(entry, key, value.strip() or None if isinstance(value, str) else value)
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'this name already exists') from None
    return searches(db)


@router.post('/roles')
def add_role(body: RoleBody, db: Session = Depends(get_db)):
    return _save(db, SearchRole(), body)


@router.put('/roles/{entry_id}')
def save_role(entry_id: int, body: RoleBody, db: Session = Depends(get_db)):
    return _save(db, row_or_404(db, SearchRole, entry_id), body)


@router.post('/locations')
def add_location(body: LocationBody, db: Session = Depends(get_db)):
    return _save(db, SearchLocation(), body)


@router.put('/locations/{entry_id}')
def save_location(entry_id: int, body: LocationBody, db: Session = Depends(get_db)):
    return _save(db, row_or_404(db, SearchLocation, entry_id), body)


@router.delete('/{kind}/{entry_id}')
def delete(kind: Literal['roles', 'locations'], entry_id: int, db: Session = Depends(get_db)):
    db.delete(row_or_404(db, MODELS[kind], entry_id))
    db.commit()
    return searches(db)
