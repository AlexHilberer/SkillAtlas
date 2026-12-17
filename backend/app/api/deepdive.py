"""Second page: everything about the jobs that match the filter and what was clicked in the charts."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from .common import LANGUAGE_SET, NOT_SET, ChartSelection, at_least, differs, rows
from .overview import DEMAND

router = APIRouter(prefix='/api')
NETWORK_SKILLS = 36
NETWORK_LINKS = 110
PAIRS = 10
PAIR_JOBS = 5
PAIR_SHARE = .04
LEVEL_SKILL_JOBS = 4
MOST_FOCUS = 4
FOCUS_NEIGHBOURS = 14


@router.get('/deepdive')
def deepdive(s: ChartSelection = Depends(), db: Session = Depends(get_db)):
    """Every value comes twice: "base" for the filter alone and "jobs" with what was clicked in the other charts."""
    base = s.ids(db, s.base)
    selected = s.ids(db, s.where) if s.active else base
    without_own = {name: s.ids(db, f'{s.base} AND {s.picked(name)}') if len(s.active) > 1 else base for name in s.active}

    def both(sql: str, ids: list[int], key: tuple[str, ...], **params) -> list[dict]:
        result = rows(db, sql, ids=base, **params)
        if ids is base:
            return [r | {'base': r['jobs']} for r in result]
        now = {tuple(r[k] for k in key): r for r in rows(db, sql, ids=ids, **(params | ({'limit': None} if 'limit' in params else {})))}
        nothing = {'jobs': 0, 'required': 0}
        return [r | {k: now.get(tuple(r[n] for n in key), nothing)[k] for k in nothing if k in r} | {'base': r['jobs']} for r in result]

    def chart(name: str, sql: str, limit: int | None = None) -> dict:
        ids = without_own.get(name, selected)
        return {'total': len(ids), 'items': both(f'{sql} ORDER BY 2 DESC, 1 LIMIT :limit', ids, ('name',), limit=limit)}

    def column(name: str, column: str) -> dict:
        return chart(name, f"SELECT coalesce({column}::text, '{NOT_SET}') AS name, count(*) AS jobs FROM fact_posting p "
                           'LEFT JOIN dim_company c ON c.id = p.company_id WHERE p.id = ANY(:ids) GROUP BY 1')

    hard = both(DEMAND.format(condition="s.kind <> 'soft'"), selected, ('id',), limit=None)
    return {
        'total': len(selected), 'base_total': len(base), 'skills': hard, 'network_skills': NETWORK_SKILLS,
        'general': both(DEMAND.format(condition="s.kind = 'soft'"), selected, ('id',), limit=12),
        'links': both("""
            SELECT a.skill_id AS a, b.skill_id AS b, count(*) AS jobs FROM bridge_posting_skill a
            JOIN bridge_posting_skill b ON b.posting_id = a.posting_id AND b.skill_id > a.skill_id
            WHERE a.posting_id = ANY(:ids) AND a.skill_id = ANY(:nodes) AND b.skill_id = ANY(:nodes)
            GROUP BY 1, 2 HAVING count(*) >= 2 OR CAST(:limit AS int) IS NULL ORDER BY jobs DESC, 1, 2 LIMIT :limit""",
                      selected, ('a', 'b'), nodes=[s['id'] for s in hard[:NETWORK_SKILLS]], limit=NETWORK_LINKS),
        'focus': _focus(db, selected, list(dict.fromkeys(s.params['s_skills'] + s.params.get('skills', [])))),
        'gaps': _gaps(lambda sql: rows(db, sql, ids=selected)),
        'fit': chart('fit', 'SELECT qualification AS name, count(*) AS jobs FROM fact_fit WHERE posting_id = ANY(:ids) GROUP BY 1'),
        'tasks': chart('tasks', """SELECT r.name, count(*) AS jobs FROM posting_responsibility pr JOIN responsibility r
                                   ON r.id = pr.responsibility_id WHERE pr.posting_id = ANY(:ids) GROUP BY 1""", 10),
        'platform_industry': both(f"""
            SELECT s.id AS platform, coalesce(c.industry, '{NOT_SET}') AS industry, count(*) AS jobs
            FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id AND s.category = 'platform'
            JOIN fact_posting p ON p.id = b.posting_id LEFT JOIN dim_company c ON c.id = p.company_id
            WHERE p.id = ANY(:ids) GROUP BY 1, 2""", without_own.get('industries', selected), ('platform', 'industry')),
        'industries': column('industries', 'c.industry'), 'levels': column('levels', 'p.seniority'),
        'education': column('education', 'p.education'), 'work': column('work', 'p.working_model'), 'years': column('years', 'p.years_min'),
        'language_sets': chart('language_sets', f'SELECT {LANGUAGE_SET} AS name, count(*) AS jobs FROM fact_posting p WHERE p.id = ANY(:ids) GROUP BY 1'),
        'job_types': chart('job_types', "SELECT coalesce(job_type, 'other') AS name, count(*) AS jobs FROM fact_posting WHERE id = ANY(:ids) GROUP BY 1"),
        'level_gap': _level_gap(db, s.ids(db, f"{s.base} AND {s.picked('levels', 'skills')}")),
        'pairs': _pairs(db, without_own.get('skills', selected), s.params['s_skills']),
        'flow': both(f"""
            SELECT coalesce(c.industry, '{NOT_SET}') AS industry, coalesce(p.seniority, '{NOT_SET}') AS level, f.qualification AS fit,
                   count(*) AS jobs FROM fact_posting p JOIN fact_fit f ON f.posting_id = p.id LEFT JOIN dim_company c ON c.id = p.company_id
            WHERE p.id = ANY(:ids) GROUP BY 1, 2, 3""", selected, ('industry', 'level', 'fit'))}


def _gaps(query) -> list[dict]:
    """Skills I lack. "unlocks" counts jobs where this one skill lifts me over the 60% of the qualification rule in fact_fit."""
    return query("""
        WITH need AS (
            SELECT b.posting_id, b.skill_id, s.name, u.skill_id IS NOT NULL AS known
            FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'
            LEFT JOIN profile_skill u ON u.skill_id = b.skill_id
            WHERE b.posting_id = ANY(:ids) AND b.importance = 'required'),
        close AS (
            SELECT n.posting_id FROM need n JOIN fact_fit f ON f.posting_id = n.posting_id
            WHERE f.qualification IN ('stretch', 'not_yet') AND cardinality(f.gaps) = 0 AND f.skills >= 3
            GROUP BY n.posting_id HAVING (count(*) FILTER (WHERE known) + 1)::float / count(*) >= 0.6)
        SELECT n.skill_id AS id, n.name, count(*) AS required,
               count(*) FILTER (WHERE n.posting_id IN (SELECT posting_id FROM close)) AS unlocks
        FROM need n WHERE NOT n.known GROUP BY 1, 2 ORDER BY unlocks DESC, required DESC, n.name LIMIT 12""")


def _focus(db, ids: list[int], focus: list[int]) -> dict:
    """The chosen skills and the skills named most often with them. Empty when none or too many are chosen."""
    if not 0 < len(focus) <= MOST_FOCUS:
        return {'skills': [], 'links': []}
    known = 'EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known'
    skills = rows(db, f"""
        SELECT s.id, s.name, {known}, count(b.posting_id) AS jobs FROM dim_skill s
        LEFT JOIN bridge_posting_skill b ON b.skill_id = s.id AND b.posting_id = ANY(:ids)
        WHERE s.id = ANY(:focus) GROUP BY s.id, s.name ORDER BY jobs DESC, s.name""", ids=ids, focus=focus)
    links = rows(db, f"""
        SELECT a, b, name, known, jobs FROM (
            SELECT f.skill_id AS a, s.id AS b, s.name, {known}, count(*) AS jobs,
                   row_number() OVER (PARTITION BY f.skill_id ORDER BY count(*) DESC, s.name) AS rank
            FROM bridge_posting_skill f JOIN bridge_posting_skill o ON o.posting_id = f.posting_id AND o.skill_id <> f.skill_id
            JOIN dim_skill s ON s.id = o.skill_id AND s.kind <> 'soft'
            WHERE f.posting_id = ANY(:ids) AND f.skill_id = ANY(:focus) GROUP BY f.skill_id, s.id, s.name) x
        WHERE rank <= :most ORDER BY a, jobs DESC, name""", ids=ids, focus=[k['id'] for k in skills], most=max(6, FOCUS_NEIGHBOURS // len(skills)))
    return {'skills': skills, 'links': links}


def _level_gap(db, ids: list[int]) -> dict:
    """Share of junior and of senior jobs that name a skill. Jobs in between or without a level are left out."""
    level = """CASE WHEN p.seniority IN ('intern', 'junior') THEN 'junior' WHEN p.seniority IN ('senior', 'lead') THEN 'senior' END"""
    total = rows(db, f"""SELECT count(*) AS total, count(*) FILTER (WHERE level = 'junior') AS junior, count(*) FILTER (WHERE level = 'senior') AS senior
                         FROM (SELECT {level} AS level FROM fact_posting p WHERE p.id = ANY(:ids)) x""", ids=ids)[0]
    skills = rows(db, f"""
        SELECT s.id, s.name, EXISTS (SELECT 1 FROM profile_skill u WHERE u.skill_id = s.id) AS known,
               count(*) FILTER (WHERE level = 'junior') AS junior, count(*) FILTER (WHERE level = 'senior') AS senior
        FROM (SELECT p.id, {level} AS level FROM fact_posting p WHERE p.id = ANY(:ids)) x
        JOIN bridge_posting_skill b ON b.posting_id = x.id JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'
        WHERE level IS NOT NULL GROUP BY s.id, s.name HAVING count(*) >= :least ORDER BY count(*) DESC, s.name""", ids=ids, least=LEVEL_SKILL_JOBS)
    return total | {'skills': [k | {'clear': differs(k['junior'], total['junior'], k['senior'], total['senior'])} for k in skills]}


def _pairs(db, ids: list[int], chosen: list[int]) -> list[dict]:
    """Skills that come together more often than their own demand explains. With chosen skills: what the jobs that name all of them also name."""
    total = len(ids)
    if chosen:
        found = rows(db, """
            WITH named AS (SELECT b.posting_id, s.id, s.name, s.kind FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id WHERE b.posting_id = ANY(:ids)),
                 picked AS (SELECT posting_id FROM named WHERE id = ANY(:chosen) GROUP BY 1 HAVING count(*) = cardinality(CAST(:chosen AS int[])))
            SELECT CAST(:first AS int) AS a, (SELECT string_agg(name, ' and ' ORDER BY name) FROM dim_skill WHERE id = ANY(:chosen)) AS a_name,
                   (SELECT count(*) FROM picked) AS a_jobs, id AS b, name AS b_name, count(*) AS b_jobs,
                   count(*) FILTER (WHERE posting_id IN (SELECT posting_id FROM picked)) AS jobs
            FROM named WHERE kind <> 'soft' AND id <> ALL(:chosen)
            GROUP BY id, name HAVING count(*) FILTER (WHERE posting_id IN (SELECT posting_id FROM picked)) >= :least""",
                     ids=ids, chosen=chosen, first=chosen[0], least=PAIR_JOBS)
    else:
        found = rows(db, """
            WITH named AS (SELECT b.posting_id, s.id, s.name FROM bridge_posting_skill b JOIN dim_skill s ON s.id = b.skill_id AND s.kind <> 'soft'
                           WHERE b.posting_id = ANY(:ids)),
                 demand AS (SELECT id, name, count(*) AS jobs FROM named GROUP BY 1, 2 HAVING count(*) >= :least)
            SELECT a.id AS a, a.name AS a_name, a.jobs AS a_jobs, b.id AS b, b.name AS b_name, b.jobs AS b_jobs, count(*) AS jobs
            FROM named x JOIN named y ON y.posting_id = x.posting_id AND y.id <> x.id JOIN demand a ON a.id = x.id JOIN demand b ON b.id = y.id
            GROUP BY 1, 2, 3, 4, 5, 6 HAVING count(*) >= :least""", ids=ids, least=max(PAIR_JOBS, total * PAIR_SHARE))
    gain = {(p['a'], p['b']): at_least(p['jobs'], p['a_jobs']) - p['b_jobs'] / total for p in found}
    pairs, uses = [], {}
    for p in sorted(found, key=lambda p: (-gain[p['a'], p['b']], p['a_name'], p['b_name'])):
        names = p['a_name'].lower(), p['b_name'].lower()
        same_thing = names[0] in names[1] or names[1] in names[0]
        mirrored = any((q['a'], q['b']) == (p['b'], p['a']) for q in pairs)
        often_shown = not chosen and max(uses.get(p['a'], 0), uses.get(p['b'], 0)) >= 2
        if gain[p['a'], p['b']] <= 0 or same_thing or mirrored or often_shown:
            continue
        pairs.append(p)
        uses[p['a']], uses[p['b']] = uses.get(p['a'], 0) + 1, uses.get(p['b'], 0) + 1
        if len(pairs) == PAIRS:
            break
    return [p | {'total': total} for p in pairs]
