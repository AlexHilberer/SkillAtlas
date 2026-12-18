"""Which companies are posting more, and which skills a company asks for clearly more often than the others."""
from .common import ChartSelection, differs, rows
from .history import EARLIER_WEEKS, RECENT_WEEKS

JOBS = 'fact_posting p LEFT JOIN dim_company c ON c.id = p.company_id'
SHOWN, FEWEST_JOBS, FEWEST_NAMING = 6, 3, 3


def growth(db, f: ChartSelection) -> dict:
    """A company's share of all jobs, the last weeks against the weeks before. Ignores the period like the trends."""
    where = f"{f.filter.any_time} AND {f.picked('companies')} AND p.posted_on > current_date - 7 * :weeks"
    params = f.params | {'weeks': RECENT_WEEKS + EARLIER_WEEKS, 'recent': RECENT_WEEKS}
    recent_since = 'p.posted_on > current_date - 7 * :recent'
    [total] = rows(db, f"""SELECT count(*) FILTER (WHERE {recent_since}) AS recent, count(*) FILTER (WHERE NOT {recent_since}) AS earlier
                           FROM {JOBS} WHERE {where}""", **params)
    found = []
    for r in rows(db, f"""SELECT c.id, c.name, count(*) FILTER (WHERE {recent_since}) AS recent, count(*) FILTER (WHERE NOT {recent_since}) AS earlier
                          FROM {JOBS} WHERE p.company_id IS NOT NULL AND {where} GROUP BY c.id, c.name
                          HAVING count(*) >= :fewest""", fewest=FEWEST_JOBS, **params):
        before, now = r['earlier'] / (total['earlier'] or 1), r['recent'] / (total['recent'] or 1)
        found.append(r | {'before': before, 'now': now, 'clear': differs(r['recent'], total['recent'], r['earlier'], total['earlier'])})
    ranked = lambda rising: sorted((k for k in found if (k['now'] > k['before']) == rising and k['now'] != k['before']),  # noqa: E731
                                   key=lambda k: (not k['clear'], -abs(k['now'] - k['before'])))[:SHOWN]
    return {'more': ranked(True), 'less': ranked(False)}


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
