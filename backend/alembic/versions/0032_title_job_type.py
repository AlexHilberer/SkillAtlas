"""The job type the model gave a title."""
import sqlalchemy as sa
from alembic import op

revision = '0032'
down_revision = '0031'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('title_decision', sa.Column('job_type', sa.Text(), nullable=True))


def downgrade():
    op.drop_column('title_decision', 'job_type')
