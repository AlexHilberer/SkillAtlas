"""A search is a term at a place: bronze_posting_search records the place too, so the filter can group terms by place."""
import sqlalchemy as sa
from alembic import op

revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('DROP VIEW bridge_posting_search')
    op.execute('DROP VIEW dim_search')
    op.add_column('bronze_posting_search', sa.Column('search_location_id', sa.Integer,
                                                     sa.ForeignKey('search_location.id', ondelete='CASCADE'), nullable=True))
    # Each board searches one term at one place at a time, so the search that started last before an ad was stored found it.
    op.execute("""
        UPDATE bronze_posting_search f SET search_location_id = (
            SELECT r.search_location_id FROM bronze_posting b JOIN run_search r ON r.site = b.site AND r.search_role_id = f.search_role_id
            WHERE b.id = f.bronze_id AND r.started_at <= b.first_seen AND b.first_seen - r.started_at < interval '10 minutes'
            ORDER BY r.started_at DESC LIMIT 1)""")
    op.execute('DELETE FROM bronze_posting_search WHERE search_location_id IS NULL')
    op.alter_column('bronze_posting_search', 'search_location_id', nullable=False)
    op.drop_constraint('bronze_posting_search_pkey', 'bronze_posting_search')
    op.create_primary_key('bronze_posting_search_pkey', 'bronze_posting_search', ['bronze_id', 'search_role_id', 'search_location_id'])
    op.execute("""CREATE VIEW dim_search AS
        SELECT r.id AS role_id, l.id AS location_id, r.term, l.name AS place, r.enabled AND l.enabled AS enabled
        FROM search_role r CROSS JOIN search_location l""")
    op.execute("""CREATE VIEW bridge_posting_search AS
        SELECT DISTINCT s.posting_id, f.search_role_id AS role_id, f.search_location_id AS location_id
        FROM silver_posting_source s JOIN bronze_posting_search f ON f.bronze_id = s.bronze_id""")


def downgrade():
    op.execute('DROP VIEW bridge_posting_search')
    op.execute('DROP VIEW dim_search')
    op.drop_constraint('bronze_posting_search_pkey', 'bronze_posting_search')
    op.execute("""DELETE FROM bronze_posting_search a USING bronze_posting_search b WHERE a.bronze_id = b.bronze_id
                  AND a.search_role_id = b.search_role_id AND a.search_location_id > b.search_location_id""")
    op.drop_column('bronze_posting_search', 'search_location_id')
    op.create_primary_key('bronze_posting_search_pkey', 'bronze_posting_search', ['bronze_id', 'search_role_id'])
    op.execute('CREATE VIEW dim_search AS SELECT id, term, enabled FROM search_role')
    op.execute("""CREATE VIEW bridge_posting_search AS
        SELECT DISTINCT s.posting_id, f.search_role_id AS search_id
        FROM silver_posting_source s JOIN bronze_posting_search f ON f.bronze_id = s.bronze_id""")
