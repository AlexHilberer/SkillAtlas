"""Each place chooses the job boards that search it, like each search term."""
import sqlalchemy as sa
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('search_location', sa.Column('sites', sa.ARRAY(sa.Text), server_default=sa.text("'{linkedin,indeed,glassdoor}'"), nullable=False))


def downgrade():
    op.drop_column('search_location', 'sites')
