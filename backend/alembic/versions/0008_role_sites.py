"""Each search term chooses the job boards that search it."""
import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('search_role', sa.Column('sites', sa.ARRAY(sa.Text), server_default=sa.text("'{linkedin,indeed,glassdoor}'"), nullable=False))


def downgrade():
    op.drop_column('search_role', 'sites')
