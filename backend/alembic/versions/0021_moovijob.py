"""Moovijob as a job board: every search term uses it, of the places only Luxembourg."""
import sqlalchemy as sa
from alembic import op

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column('search_role', 'sites', server_default=sa.text("'{linkedin,indeed,glassdoor,jobslu,stepstone,moovijob}'"))
    op.execute("UPDATE search_role SET sites = array_append(sites, 'moovijob') WHERE NOT 'moovijob' = ANY(sites)")
    op.execute("UPDATE search_location SET sites = array_append(sites, 'moovijob') WHERE indeed_country = 'luxembourg' AND NOT 'moovijob' = ANY(sites)")


def downgrade():
    for table in ('search_role', 'search_location'):
        op.execute(f"UPDATE {table} SET sites = array_remove(sites, 'moovijob')")
    op.alter_column('search_role', 'sites', server_default=sa.text("'{linkedin,indeed,glassdoor,jobslu,stepstone}'"))
