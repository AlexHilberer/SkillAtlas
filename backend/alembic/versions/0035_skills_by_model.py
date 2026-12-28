"""The model reads the skills of every ad; its names are kept as written and resolved by the dictionary."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = '0035'
down_revision = '0034'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('silver_posting', sa.Column('skills_model', JSONB(), nullable=True))


def downgrade():
    op.drop_column('silver_posting', 'skills_model')
