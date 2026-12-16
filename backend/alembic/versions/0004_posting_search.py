"""Remember which search terms found an ad."""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bronze_posting_search',
        sa.Column('bronze_id', sa.Integer, sa.ForeignKey('bronze_posting.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('search_role_id', sa.Integer, sa.ForeignKey('search_role.id', ondelete='CASCADE'), primary_key=True, index=True))
    # Searches run one after the other, so the last one started before an ad was stored is the one that found it.
    op.execute("""
        INSERT INTO bronze_posting_search (bronze_id, search_role_id)
        SELECT b.id, s.search_role_id FROM bronze_posting b CROSS JOIN LATERAL (
            SELECT search_role_id, started_at FROM run_search WHERE site = b.site AND started_at <= b.first_seen
            ORDER BY started_at DESC LIMIT 1) s
        WHERE b.first_seen - s.started_at < interval '10 minutes'""")
    op.execute('CREATE VIEW dim_search AS SELECT id, term, enabled FROM search_role')
    op.execute("""CREATE VIEW bridge_posting_search AS
        SELECT DISTINCT s.posting_id, f.search_role_id AS search_id
        FROM silver_posting_source s JOIN bronze_posting_search f ON f.bronze_id = s.bronze_id""")


def downgrade():
    op.execute('DROP VIEW bridge_posting_search')
    op.execute('DROP VIEW dim_search')
    op.drop_table('bronze_posting_search')
