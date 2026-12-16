"""Gold views."""
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

VIEWS = {
    'gold_company': """
        SELECT c.id, coalesce(o.name, c.name) AS name,
               coalesce(o.industry, c.industry) AS industry,
               CASE WHEN o.industry IS NOT NULL THEN 'manual' ELSE c.industry_source END AS industry_source,
               coalesce(o.size, c.size) AS size, c.revenue,
               coalesce(o.website, c.website) AS website,
               coalesce(o.address, c.address) AS address,
               c.description, o.notes
        FROM silver_company c LEFT JOIN company_override o ON o.company_id = c.id""",
    'gold_posting': """
        SELECT p.id, p.title, p.company_id, c.name AS company, c.industry, p.role_id,
               coalesce(r.name, 'Other') AS role, p.seniority, p.years_min, p.years_max, p.education,
               p.employment_type, p.workload, p.working_model, p.salary_min, p.salary_max, p.salary_source,
               p.language, p.date_posted, p.first_seen, p.last_seen,
               date_trunc('week', p.first_seen)::date AS week,
               p.extracted_version IS NOT NULL AS has_signals
        FROM silver_posting p
        LEFT JOIN gold_company c ON c.id = p.company_id
        LEFT JOIN role r ON r.id = p.role_id""",
    'gold_skill_demand': """
        SELECT p.role, p.role_id, p.week, s.id AS skill_id, s.name AS skill, s.kind,
               count(*) AS postings,
               count(*) FILTER (WHERE ps.importance = 'required') AS required,
               count(*) FILTER (WHERE ps.importance = 'preferred') AS preferred
        FROM posting_skill ps
        JOIN gold_posting p ON p.id = ps.posting_id
        JOIN skill s ON s.id = ps.skill_id AND s.active
        GROUP BY p.role, p.role_id, p.week, s.id, s.name, s.kind""",
    'gold_job_fit': """
        WITH weighted AS (
            SELECT ps.posting_id, s.name, ps.importance, u.skill_id IS NOT NULL AS known,
                   CASE ps.importance WHEN 'required' THEN 3 WHEN 'preferred' THEN 1 ELSE 2 END AS weight
            FROM posting_skill ps
            JOIN skill s ON s.id = ps.skill_id AND s.active AND s.kind <> 'soft'
            LEFT JOIN profile_skill u ON u.skill_id = ps.skill_id),
        skills AS (
            SELECT posting_id, count(*) AS skills,
                   coalesce(sum(weight) FILTER (WHERE known), 0)::float / sum(weight) AS coverage,
                   avg(known::int) FILTER (WHERE importance = 'required')::float AS required_coverage,
                   coalesce(array_agg(name ORDER BY weight DESC, name) FILTER (WHERE known), '{}') AS matched,
                   coalesce(array_agg(name ORDER BY weight DESC, name) FILTER (WHERE NOT known), '{}') AS missing
            FROM weighted GROUP BY posting_id),
        spoken AS (
            SELECT l.posting_id, l.language, l.level, l.importance,
                   coalesce(f.languages ->> l.language >= coalesce(l.level, 'A1'), false) AS met
            FROM posting_language l CROSS JOIN profile f WHERE f.id = 1),
        language_gaps AS (
            SELECT posting_id, array_agg('language:' || language || coalesce(' ' || level, '') ORDER BY language) AS gaps
            FROM spoken s
            WHERE NOT met AND (importance = 'required' OR (importance = 'alternative' AND NOT EXISTS (
                SELECT 1 FROM spoken o WHERE o.posting_id = s.posting_id AND o.importance = 'alternative' AND o.met)))
            GROUP BY posting_id),
        rated AS (
            SELECT p.id AS posting_id, coalesce(k.skills, 0) AS skills, coalesce(k.coverage, 0) AS coverage,
                   coalesce(k.required_coverage, k.coverage, 0) AS required_coverage,
                   coalesce(k.matched, '{}') AS matched, coalesce(k.missing, '{}') AS missing,
                   least(1, greatest(0, (1 - (p.embedding <=> f.embedding) - 0.2) / 0.5)) AS similarity,
                   coalesce(g.gaps, '{}')
                   || CASE WHEN p.years_min > coalesce(f.years_experience, 0) + 1
                           THEN ARRAY['experience:' || p.years_min] ELSE '{}' END
                   || CASE WHEN array_position(ARRAY['vocational', 'bachelor', 'master', 'phd'], p.education)
                           > coalesce(array_position(ARRAY['vocational', 'bachelor', 'master', 'phd'], f.education), 0)
                           THEN ARRAY['education:' || p.education] ELSE '{}' END AS gaps
            FROM silver_posting p CROSS JOIN profile f
            LEFT JOIN skills k ON k.posting_id = p.id
            LEFT JOIN language_gaps g ON g.posting_id = p.id
            WHERE f.id = 1 AND p.extracted_version IS NOT NULL)
        SELECT posting_id, skills, coverage, required_coverage, matched, missing, similarity, gaps,
               round((100 * (0.7 * coverage + 0.3 * coalesce(similarity, 0)))::numeric)::int AS score,
               CASE WHEN skills < 3 THEN 'unclear'
                    WHEN required_coverage >= 0.6 AND cardinality(gaps) = 0 THEN 'qualified'
                    WHEN required_coverage >= 0.4 AND cardinality(gaps) <= 1 THEN 'stretch'
                    ELSE 'not_yet' END AS qualification
        FROM rated""",
}


def upgrade():
    for name, query in VIEWS.items():
        op.execute(f'CREATE VIEW {name} AS {query}')


def downgrade():
    for name in reversed(VIEWS):
        op.execute(f'DROP VIEW {name}')
