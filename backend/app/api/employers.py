"""Who hires in-house: employers ranked by the jobs in a field, with the languages they ask for and the platforms and certifications they name."""
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from .common import JobFilter, rows

router = APIRouter(prefix='/api/employers')
SERVICE_INDUSTRIES = ['Consulting', 'Staffing', 'Research & Academia']
FIELDS = {'data': ['data_engineering', 'data', 'analytics', 'ai'], 'platform': ['cloud', 'engineering'], 'software': ['software']}
STACKS = ['Microsoft Azure', 'AWS', 'Google Cloud', 'Databricks', 'Snowflake', 'Microsoft Fabric', 'Kubernetes']
# dim_city.country is not clean (it also holds 'Saarland' and 'Kirchberg'), so the countries are grouped here.
COUNTRIES = {'lu': ['Luxembourg', 'Kirchberg'], 'de': ['Germany', 'Saarland']}
LANGUAGES = ('de', 'fr', 'en')
LISTED = 40
CERTIFICATIONS = 10
# The kinds shown on the overview; platforms are listed on their own (STACKS).
KINDS = {'skills': 'technical', 'tools': 'tool', 'methods': 'methodology'}
TOP_OVERALL, TOP_PER_EMPLOYER = 10, 5


def scope(field: str, country: str) -> tuple[str, dict]:
    """Jobs whose text was read, in a field and a country; shared by this page and the job list behind it. A job placed in both countries counts in both."""
    condition = ("p.has_signals AND (cardinality(CAST(:types AS text[])) = 0 OR p.job_type = ANY(CAST(:types AS text[]))) "
                 "AND (cardinality(CAST(:countries AS text[])) = 0 OR p.id IN (SELECT b.posting_id FROM bridge_posting_city b "
                 "JOIN dim_city ci ON ci.id = b.city_id WHERE ci.country = ANY(CAST(:countries AS text[]))))")
    return condition, {'types': FIELDS.get(field, []), 'countries': COUNTRIES.get(country, [])}


@router.get('')
def employers(f: JobFilter = Depends(), field: Literal['all', 'data', 'platform', 'software'] = 'all', country: Literal['all', 'lu', 'de'] = 'all',
              in_house: bool = True, db: Session = Depends(get_db)):
    """`in_house` leaves out consultancies, staffing agencies and research; a language counts when the ad requires it."""
    scoped, scope_params = scope(field, country)
    params = f.params | scope_params | {'service': SERVICE_INDUSTRIES, 'stacks': STACKS}
    jobs = f"""SELECT p.id, p.company_id, p.posted_on, ft.qualification, ft.score,
                      {', '.join(f"EXISTS (SELECT 1 FROM posting_language l WHERE l.posting_id = p.id AND l.importance = 'required' AND l.language = '{lang}') AS {lang}" for lang in LANGUAGES)},
                      NOT EXISTS (SELECT 1 FROM posting_language l WHERE l.posting_id = p.id AND l.importance = 'required' AND l.language <> 'en') AS english_only
               FROM fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id LEFT JOIN fact_fit ft ON ft.posting_id = p.id
               WHERE {scoped} AND {f.where}
                 AND (NOT :in_house OR coalesce(c.industry, '') <> ALL(:service))"""
    params['in_house'] = in_house
    totals = rows(db, f"""SELECT count(*) AS jobs, count(*) FILTER (WHERE de) AS de, count(*) FILTER (WHERE fr) AS fr, count(*) FILTER (WHERE en) AS en,
                                 count(*) FILTER (WHERE english_only) AS english_only FROM ({jobs}) j""", **params)[0]
    named = rows(db, f"""SELECT j.id, j.company_id, s.name FROM ({jobs}) j JOIN bridge_posting_skill b ON b.posting_id = j.id
                         JOIN dim_skill s ON s.id = b.skill_id WHERE s.name = ANY(:stacks)""", **params)
    by_kind = rows(db, f"""SELECT j.company_id, s.id, s.name, s.kind, count(*) AS jobs FROM ({jobs}) j JOIN bridge_posting_skill b ON b.posting_id = j.id
                           JOIN dim_skill s ON s.id = b.skill_id WHERE s.kind = ANY(:kinds) AND s.category IS DISTINCT FROM 'platform'
                           GROUP BY j.company_id, s.id, s.name, s.kind""", **params, kinds=list(KINDS.values()))
    certifications = rows(db, f"""SELECT k.name, k.vendor, count(DISTINCT j.id) AS jobs FROM ({jobs}) j JOIN posting_certification pc ON pc.posting_id = j.id
                                  JOIN certification k ON k.id = pc.certification_id AND NOT k.hidden AND k.merged_into IS NULL
                                  GROUP BY k.name, k.vendor ORDER BY jobs DESC, k.name LIMIT {CERTIFICATIONS}""", **params)
    companies = rows(db, f"""SELECT c.id, c.name, c.industry, count(*) AS jobs, max(j.posted_on) AS last_posted,
                                    count(*) FILTER (WHERE j.qualification = 'qualified') AS qualified, count(*) FILTER (WHERE j.qualification = 'stretch') AS stretch,
                                    round(avg(j.score))::int AS score_avg, count(*) FILTER (WHERE j.de) AS de, count(*) FILTER (WHERE j.fr) AS fr,
                                    count(*) FILTER (WHERE j.en) AS en, count(*) FILTER (WHERE j.english_only) AS english_only
                             FROM ({jobs}) j JOIN dim_company c ON c.id = j.company_id
                             GROUP BY c.id, c.name, c.industry ORDER BY jobs DESC, avg(j.score) DESC NULLS LAST, c.name LIMIT {LISTED}""", **params)
    per_company: dict[int, dict[str, int]] = {}
    overall: dict[str, int] = {}
    for r in named:
        overall[r['name']] = overall.get(r['name'], 0) + 1
        per_company.setdefault(r['company_id'], {}).setdefault(r['name'], 0)
        per_company[r['company_id']][r['name']] += 1
    names, overall_kinds, company_kinds = {}, {}, {}
    for r in by_kind:
        names[r['id']] = r['name']
        overall_kinds.setdefault(r['kind'], {}).setdefault(r['id'], 0)
        overall_kinds[r['kind']][r['id']] += r['jobs']
        company_kinds.setdefault(r['company_id'], {}).setdefault(r['kind'], {})[r['id']] = r['jobs']

    def ranked(counts: dict[int, int], limit: int) -> list[dict]:
        return [{'id': i, 'name': names[i], 'jobs': n} for i, n in sorted(counts.items(), key=lambda x: (-x[1], names[x[0]]))[:limit]]

    for company in companies:
        company['top'] = {label: ranked(company_kinds.get(company['id'], {}).get(kind, {}), TOP_PER_EMPLOYER) for label, kind in KINDS.items()}
        company['stacks'] = [{'name': n, 'jobs': c} for n, c in sorted(per_company.get(company['id'], {}).items(), key=lambda x: (-x[1], x[0]))]
    return {**totals, 'stacks': [{'name': n, 'jobs': c} for n, c in sorted(overall.items(), key=lambda x: (-x[1], x[0]))],
            'certifications': certifications, 'employers': companies,
            'top': {label: ranked(overall_kinds.get(kind, {}), TOP_OVERALL) for label, kind in KINDS.items()}}
