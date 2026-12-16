"""Star schema: no roles, skill categories, coordinates, retired jobs."""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def _old_views() -> dict:
    return op.get_context().script.get_revision('0002').module.VIEWS


def _fit() -> str:
    return _old_views()['gold_job_fit']


def views() -> dict[str, str]:
    return {
        'dim_date': """
            SELECT d::date AS date, date_trunc('week', d)::date AS week, date_trunc('month', d)::date AS month,
                   extract(isodow FROM d)::int AS weekday
            FROM generate_series((SELECT least(min(coalesce(date_posted, first_seen::date)), current_date - 89) FROM silver_posting),
                                 current_date, interval '1 day') d""",
        'dim_company': _old_views()['gold_company'],
        'dim_skill': 'SELECT id, name, kind, category, origin, created_at FROM skill WHERE active',
        'dim_city': 'SELECT id, name, region, country, lat, lon FROM city',
        'fact_posting': """
            SELECT p.id, coalesce(p.date_posted, p.first_seen::date) AS posted_on, p.company_id, p.title, p.seniority,
                   p.years_min, p.years_max, p.education, p.employment_type, p.workload, p.working_model,
                   p.salary_min, p.salary_max, p.salary_source, p.language, p.first_seen, p.last_seen,
                   CASE WHEN p.retired_at IS NOT NULL THEN 'retired'
                        WHEN p.last_seen <= now() - interval '30 days' THEN 'offline' ELSE 'open' END AS status,
                   p.extracted_version IS NOT NULL AS has_signals,
                   (SELECT count(*) FROM silver_posting_source s WHERE s.posting_id = p.id) AS ads
            FROM silver_posting p""",
        'fact_fit': _fit(),
        'bridge_posting_skill': """
            SELECT ps.posting_id, ps.skill_id, ps.importance FROM posting_skill ps JOIN skill s ON s.id = ps.skill_id AND s.active""",
        'bridge_posting_city': 'SELECT posting_id, city_id FROM posting_city'}


def upgrade():
    for name in reversed(_old_views()):
        op.execute(f'DROP VIEW {name}')
    op.drop_column('silver_posting', 'role_id')
    op.drop_column('silver_posting', 'role_source')
    op.drop_table('role')
    op.add_column('silver_posting', sa.Column('retired_at', sa.DateTime(timezone=True)))
    op.add_column('skill', sa.Column('category', sa.Text()))
    op.add_column('skill_decision', sa.Column('category', sa.Text()))
    op.add_column('city', sa.Column('lat', sa.Float()))
    op.add_column('city', sa.Column('lon', sa.Float()))
    op.execute('''UPDATE term_week t SET postings = s.total FROM (
                      SELECT term, week, min(role_id) AS role_id, sum(postings) AS total FROM term_week GROUP BY term, week) s
                  WHERE t.term = s.term AND t.week = s.week AND t.role_id = s.role_id''')
    op.execute('''DELETE FROM term_week t USING term_week o
                  WHERE o.term = t.term AND o.week = t.week AND o.role_id < t.role_id''')
    op.drop_column('term_week', 'role_id')
    op.create_primary_key('term_week_pkey', 'term_week', ['term', 'week'])
    for name, query in views().items():
        op.execute(f'CREATE VIEW {name} AS {query}')


def downgrade():
    for name in reversed(views()):
        op.execute(f'DROP VIEW {name}')
    op.drop_constraint('term_week_pkey', 'term_week')
    op.add_column('term_week', sa.Column('role_id', sa.Integer(), server_default='0', nullable=False))
    op.alter_column('term_week', 'role_id', server_default=None)
    op.create_primary_key('term_week_pkey', 'term_week', ['term', 'role_id', 'week'])
    for table, column in (('city', 'lon'), ('city', 'lat'), ('skill_decision', 'category'), ('skill', 'category'),
                          ('silver_posting', 'retired_at')):
        op.drop_column(table, column)
    op.create_table('role', sa.Column('id', sa.Integer(), primary_key=True), sa.Column('name', sa.Text(), unique=True, nullable=False),
                    sa.Column('title_patterns', sa.ARRAY(sa.Text()), server_default='{}', nullable=False),
                    sa.Column('embedding', Vector(512)))
    op.add_column('silver_posting', sa.Column('role_id', sa.Integer(), sa.ForeignKey('role.id', ondelete='SET NULL')))
    op.add_column('silver_posting', sa.Column('role_source', sa.Text()))
    op.create_index('ix_silver_posting_role_id', 'silver_posting', ['role_id'])
    for name, query in _old_views().items():
        op.execute(f'CREATE VIEW {name} AS {query}')
