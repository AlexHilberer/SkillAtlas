"""Reference labels for the evaluation."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0031'
down_revision = '0030'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'evaluation_label', sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('subject', sa.Text(), nullable=False), sa.Column('subject_key', sa.Text(), nullable=False),
        sa.Column('task', sa.Text(), nullable=False), sa.Column('label', postgresql.JSONB()),
        sa.Column('split', sa.Text(), nullable=False),
        sa.Column('labelset_version', sa.Integer(), server_default='1', nullable=False),
        sa.Column('labelled_by', sa.Text(), nullable=False),
        sa.Column('labelled_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('subject', 'subject_key', 'task'))


def downgrade():
    op.drop_table('evaluation_label')
