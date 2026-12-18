"""Skills an industry asks for clearly more often than the others, and the skills each company uses most."""
from .common import NOT_SET, ChartSelection, differs, rows

JOBS = 'fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id'
INDUSTRY = f"coalesce(c.industry, '{NOT_SET}')"
SHOWN_INDUSTRIES, FEWEST_NAMING = 6, 3
SKILLS = """JOIN bridge_posting_skill b ON b.posting_id = j.id JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'"""
KNOWN = 'EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known'


def industry_skills(db, f: ChartSelection, per: int = 5) -> dict[str, list[dict]]:
    """Skills named clearly more often in an industry's jobs than in all other jobs, the largest gap first.

    Ignores its own industry selection, so that the others stay all other jobs."""
    jobs = f"SELECT p.id, {INDUSTRY} AS industry FROM {JOBS} WHERE p.has_signals AND {f.base} AND {f.picked('industries')}"
    params = f.params
    sizes = {r['industry']: r['n'] for r in rows(db, f'SELECT industry, count(*) AS n FROM ({jobs}) j GROUP BY 1 ORDER BY 2 DESC', **params)}
    total = sum(sizes.values())
    shown = [i for i in f.params['s_industries'] if i in sizes] or [i for i in sizes if i != NOT_SET][:SHOWN_INDUSTRIES]
    everywhere = {r['skill_id']: r['n'] for r in rows(db, f"""SELECT b.skill_id, count(DISTINCT j.id) AS n FROM ({jobs}) j
                                                              JOIN bridge_posting_skill b ON b.posting_id = j.id GROUP BY 1""", **params)}
    found: dict[str, list[dict]] = {i: [] for i in shown}
    for r in rows(db, f"""SELECT j.industry, s.id, s.name, count(DISTINCT j.id) AS jobs, {KNOWN} FROM ({jobs}) j {SKILLS}
                          WHERE j.industry = ANY(:shown) GROUP BY 1, 2, 3 HAVING count(DISTINCT j.id) >= :fewest""",
                      shown=shown, fewest=FEWEST_NAMING, **params):
        n, others_n = sizes[r['industry']], total - sizes[r['industry']]
        others = everywhere[r['id']] - r['jobs']
        share, other_share = r['jobs'] / n, others / (others_n or 1)
        if share > other_share and differs(r['jobs'], n, others, others_n):
            found[r['industry']].append({'id': r['id'], 'name': r['name'], 'known': r['known'], 'jobs': r['jobs'], 'share': share, 'others': other_share})
    # By the gap in share, so that a skill in half of their jobs outranks a rare one with a high factor.
    return {i: {'jobs': sizes[i], 'skills': sorted(k, key=lambda s: s['others'] - s['share'])[:per]} for i, k in found.items()}


def company_skills(db, f: ChartSelection, company_ids: list[int], per: int = 8) -> dict[int, list[dict]]:
    """The skills a company names most often, as a share of its jobs."""
    jobs = f"SELECT p.id, p.company_id FROM {JOBS} WHERE p.has_signals AND {f.base} AND {f.picked('companies')} AND p.company_id = ANY(:ids)"
    params = f.params | {'ids': company_ids}
    sizes = {r['company_id']: r['n'] for r in rows(db, f'SELECT company_id, count(*) AS n FROM ({jobs}) j GROUP BY 1', **params)}
    found: dict[int, list[dict]] = {i: [] for i in company_ids}
    for r in rows(db, f"""SELECT j.company_id, s.id, s.name, count(DISTINCT j.id) AS jobs, {KNOWN} FROM ({jobs}) j {SKILLS}
                          GROUP BY 1, 2, 3 ORDER BY 4 DESC, 3""", **params):
        if len(found[r['company_id']]) < per:
            found[r['company_id']].append(r | {'share': r['jobs'] / sizes[r['company_id']]})
    return {i: [{k: v for k, v in s.items() if k != 'company_id'} for s in k] for i, k in found.items()}
