"""StepStone as a job board: every search term uses it, of the places the German ones."""
import sqlalchemy as sa
from alembic import op

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column('search_role', 'sites', server_default=sa.text("'{linkedin,indeed,glassdoor,jobslu,stepstone}'"))
    op.execute("UPDATE search_role SET sites = array_append(sites, 'stepstone') WHERE NOT 'stepstone' = ANY(sites)")
    op.execute("UPDATE search_location SET sites = array_append(sites, 'stepstone') WHERE indeed_country = 'germany' AND NOT 'stepstone' = ANY(sites)")


def downgrade():
    for table in ('search_role', 'search_location'):
        op.execute(f"UPDATE {table} SET sites = array_remove(sites, 'stepstone')")
    op.alter_column('search_role', 'sites', server_default=sa.text("'{linkedin,indeed,glassdoor,jobslu}'"))
