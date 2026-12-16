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
            SELECT ps.posting_id, s.name, u.skill_id IS NOT NULL AS known,
                   CASE ps.importance WHEN 'required' THEN 3 WHEN 'preferred' THEN 1 ELSE 2 END AS weight
            FROM posting_skill ps
            JOIN skill s ON s.id = ps.skill_id AND s.active AND s.kind <> 'soft'
            LEFT JOIN profile_skill u ON u.skill_id = ps.skill_id),
        coverage AS (
            SELECT posting_id,
                   sum(weight) FILTER (WHERE known)::float / sum(weight) AS coverage,
                   coalesce(array_agg(name ORDER BY weight DESC, name) FILTER (WHERE known), '{}') AS matched,
                   coalesce(array_agg(name ORDER BY weight DESC, name) FILTER (WHERE NOT known), '{}') AS missing
            FROM weighted GROUP BY posting_id),
        similarity AS (
            SELECT p.id AS posting_id,
                   least(1, greatest(0, (1 - (p.embedding <=> f.embedding) - 0.2) / 0.5)) AS similarity
            FROM silver_posting p CROSS JOIN profile f
            WHERE f.id = 1 AND p.embedding IS NOT NULL AND f.embedding IS NOT NULL)
        SELECT c.posting_id, coalesce(c.coverage, 0) AS coverage, s.similarity, c.matched, c.missing,
               round((100 * (0.7 * coalesce(c.coverage, 0) + 0.3 * coalesce(s.similarity, 0)))::numeric)::int AS score
        FROM coverage c LEFT JOIN similarity s ON s.posting_id = c.posting_id""",
}


def upgrade():
    for name, query in VIEWS.items():
        op.execute(f'CREATE VIEW {name} AS {query}')


def downgrade():
    for name in reversed(VIEWS):
        op.execute(f'DROP VIEW {name}')
