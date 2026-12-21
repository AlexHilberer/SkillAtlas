"""Jobs marked as uninteresting, kept apart from the job so that the mark follows merges and reposts."""
import sqlalchemy as sa
from alembic import op

revision = '0028'
down_revision = '0027'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'posting_dismissal',
        sa.Column('posting_id', sa.Integer(), sa.ForeignKey('silver_posting.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('dismissed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))


def downgrade():
    op.drop_table('posting_dismissal')
