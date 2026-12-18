"""Industries with my fit in them, and which skills a company asks for clearly more often than the others."""
from .common import NOT_SET, ChartSelection, differs, rows

JOBS = 'fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id'
SHOWN, FEWEST_NAMING, INDUSTRIES = 6, 3, 10


def industries(db, f: ChartSelection) -> list[dict]:
    """Jobs, companies and my fit per industry, with its largest companies. Ignores its own industry selection."""
    return rows(db, f"""
        WITH jobs AS (
            SELECT coalesce(c.industry, '{NOT_SET}') AS industry, c.id AS company_id, c.name AS company, ft.qualification, ft.score
            FROM {JOBS} LEFT JOIN fact_fit ft ON ft.posting_id = p.id WHERE {f.base} AND {f.picked('industries')}),
        ranked AS (
            SELECT industry, company, row_number() OVER (PARTITION BY industry ORDER BY count(*) DESC, company) AS rank
            FROM jobs WHERE company IS NOT NULL GROUP BY industry, company)
        SELECT industry, count(*) AS jobs, count(DISTINCT company_id) AS companies,
               count(*) FILTER (WHERE qualification = 'qualified') AS qualified, count(*) FILTER (WHERE qualification = 'stretch') AS stretch,
               count(*) FILTER (WHERE qualification = 'not_yet') AS not_yet, round(avg(score))::int AS score_avg,
               (SELECT array_agg(r.company ORDER BY r.rank) FROM ranked r WHERE r.industry = j.industry AND r.rank <= 3) AS top
        FROM jobs j GROUP BY industry ORDER BY jobs DESC, industry LIMIT :most""", most=INDUSTRIES, **f.params)


def distinct(db, f: ChartSelection, company_ids: list[int], per_company: int) -> dict[int, list[dict]]:
    """Skills named clearly more often in a company's jobs than in all other jobs, the largest gap first."""
    jobs = f"SELECT p.id, p.company_id FROM {JOBS} WHERE p.has_signals AND {f.base} AND {f.picked('companies')}"
    params = f.params | {'ids': company_ids}
    [total] = rows(db, f'SELECT count(*) AS n FROM ({jobs}) j', **params)
    sizes = {r['company_id']: r['n'] for r in rows(db, f'SELECT company_id, count(*) AS n FROM ({jobs}) j WHERE company_id = ANY(:ids) GROUP BY 1', **params)}
    everywhere = {r['skill_id']: r['n'] for r in rows(db, f"""SELECT b.skill_id, count(DISTINCT j.id) AS n FROM ({jobs}) j
                                                              JOIN bridge_posting_skill b ON b.posting_id = j.id GROUP BY 1""", **params)}
    found: dict[int, list[dict]] = {i: [] for i in company_ids}
    for r in rows(db, f"""SELECT j.company_id, s.id, s.name, count(DISTINCT j.id) AS jobs,
                                 EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known
                          FROM ({jobs}) j JOIN bridge_posting_skill b ON b.posting_id = j.id
                          JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'
                          WHERE j.company_id = ANY(:ids) GROUP BY 1, 2, 3 HAVING count(DISTINCT j.id) >= :fewest""",
                      fewest=FEWEST_NAMING, **params):
        n, others_n = sizes[r['company_id']], total['n'] - sizes[r['company_id']]
        others = everywhere[r['id']] - r['jobs']
        share, other_share = r['jobs'] / n, others / (others_n or 1)
        if share > other_share and differs(r['jobs'], n, others, others_n):
            found[r['company_id']].append({'id': r['id'], 'name': r['name'], 'known': r['known'], 'jobs': r['jobs'], 'share': share,
                                           'others': other_share, 'lift': share / other_share if other_share else None})
    # By the gap in share, so that a skill in half of their jobs outranks a rare one with a high factor.
    return {i: sorted(k, key=lambda s: s['others'] - s['share'])[:per_company] for i, k in found.items()}
