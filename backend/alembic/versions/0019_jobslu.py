"""jobs.lu as a fourth job board: every search term uses it, of the places only Luxembourg."""
import sqlalchemy as sa
from alembic import op

revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column('search_role', 'sites', server_default=sa.text("'{linkedin,indeed,glassdoor,jobslu}'"))
    op.execute("UPDATE search_role SET sites = array_append(sites, 'jobslu') WHERE NOT 'jobslu' = ANY(sites)")
    op.execute("UPDATE search_location SET sites = array_append(sites, 'jobslu') WHERE indeed_country = 'luxembourg' AND NOT 'jobslu' = ANY(sites)")


def downgrade():
    for table in ('search_role', 'search_location'):
        op.execute(f"UPDATE {table} SET sites = array_remove(sites, 'jobslu')")
    op.alter_column('search_role', 'sites', server_default=sa.text("'{linkedin,indeed,glassdoor}'"))
