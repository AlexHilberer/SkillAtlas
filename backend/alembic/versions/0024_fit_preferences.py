"""Desired levels and focus skills in the profile tune the fit score."""
import sqlalchemy as sa
from alembic import op

revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None

FOCUS = 3
ORDER = "ARRAY['intern', 'junior', 'mid', 'senior', 'lead']"
FIT = f"""

        WITH weighted AS (
            SELECT ps.posting_id, s.name, ps.importance, u.skill_id IS NOT NULL AS known,
                   CASE ps.importance WHEN 'required' THEN 3 WHEN 'preferred' THEN 1 ELSE 2 END
                   * CASE WHEN u.focus THEN {FOCUS} ELSE 1 END AS weight
            FROM posting_skill ps
            JOIN skill s ON s.id = ps.skill_id AND s.active AND s.kind <> 'soft'
            LEFT JOIN profile_skill u ON u.skill_id = ps.skill_id),
        skills AS (
            SELECT posting_id, count(*) AS skills,
                   coalesce(sum(weight) FILTER (WHERE known), 0)::float / sum(weight) AS coverage,
                   avg(known::int) FILTER (WHERE importance = 'required')::float AS required_coverage,
                   coalesce(array_agg(name ORDER BY weight DESC, name) FILTER (WHERE known), '{{}}') AS matched,
                   coalesce(array_agg(name ORDER BY weight DESC, name) FILTER (WHERE NOT known), '{{}}') AS missing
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
                   coalesce(k.matched, '{{}}') AS matched, coalesce(k.missing, '{{}}') AS missing,
                   least(1, greatest(0, (1 - (p.embedding <=> f.embedding) - 0.2) / 0.5)) AS similarity,
                   coalesce(g.gaps, '{{}}')
                   || CASE WHEN coalesce(p.years_min, CASE WHEN f.years_experience IS NOT NULL THEN CASE p.seniority WHEN 'mid' THEN 2 WHEN 'senior' THEN 5 WHEN 'lead' THEN 8 END END) > coalesce(f.years_experience, 0) + 1 THEN ARRAY['experience:' || coalesce(p.years_min, CASE WHEN f.years_experience IS NOT NULL THEN CASE p.seniority WHEN 'mid' THEN 2 WHEN 'senior' THEN 5 WHEN 'lead' THEN 8 END END)] ELSE '{{}}' END
                   || CASE WHEN array_position(ARRAY['vocational', 'bachelor', 'master', 'phd'], p.education)
                           > coalesce(array_position(ARRAY['vocational', 'bachelor', 'master', 'phd'], f.education), 0)
                           THEN ARRAY['education:' || p.education] ELSE '{{}}' END AS gaps,
                   CASE WHEN cardinality(f.levels) > 0 THEN
                            CASE WHEN p.seniority IS NULL OR p.seniority = ANY(f.levels) THEN 'fits'
                                 WHEN array_position({ORDER}, p.seniority) > (SELECT max(array_position({ORDER}, l)) FROM unnest(f.levels) l) THEN 'under'
                                 ELSE 'over' END
                        WHEN coalesce(p.years_min, CASE WHEN f.years_experience IS NOT NULL THEN CASE p.seniority WHEN 'mid' THEN 2 WHEN 'senior' THEN 5 WHEN 'lead' THEN 8 END END) > coalesce(f.years_experience, 0) + 1 THEN 'under'
                        WHEN (p.seniority = 'intern' AND f.years_experience >= 1) OR f.years_experience > p.years_max + 2 THEN 'over'
                        ELSE 'fits' END AS level_fit
            FROM silver_posting p CROSS JOIN profile f
            LEFT JOIN skills k ON k.posting_id = p.id
            LEFT JOIN language_gaps g ON g.posting_id = p.id
            WHERE f.id = 1 AND p.extracted_version IS NOT NULL)
        SELECT posting_id, skills, coverage, required_coverage, matched, missing, similarity, gaps,
               round((100 * (0.7 * coverage + 0.3 * coalesce(similarity, 0)) * CASE WHEN level_fit = 'fits' THEN 1 ELSE 0.6 END)::numeric)::int AS score,
               CASE WHEN required_coverage >= 0.6 AND cardinality(gaps) = 0 THEN 'qualified'
                    WHEN CASE WHEN EXISTS (SELECT 1 FROM unnest(gaps) g WHERE g LIKE 'language:%') THEN required_coverage > 0.9 ELSE required_coverage >= 0.4 END AND cardinality(gaps) <= 1 THEN 'stretch'
                    ELSE 'not_yet' END AS qualification, level_fit
        FROM rated"""


def _old_fit() -> str:
    return op.get_context().script.get_revision('0018').module._new_fit()


def upgrade():
    op.add_column('profile', sa.Column('levels', sa.ARRAY(sa.Text()), server_default='{}', nullable=False))
    op.add_column('profile_skill', sa.Column('focus', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {FIT}')


def downgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_old_fit()}')
    op.drop_column('profile_skill', 'focus')
    op.drop_column('profile', 'levels')
