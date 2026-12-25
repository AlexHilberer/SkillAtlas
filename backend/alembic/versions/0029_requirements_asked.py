"""A job with few skills is read once by the LLM, which names the requirements the rules do not know."""
import sqlalchemy as sa
from alembic import op

revision = '0029'
down_revision = '0028'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('silver_posting', sa.Column('requirements_asked', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column('silver_posting', 'requirements_asked')
