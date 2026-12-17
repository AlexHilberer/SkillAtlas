"""Queue of LinkedIn postings whose page still has to be read."""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'bronze_detail_queue',
        sa.Column('bronze_id', sa.Integer, sa.ForeignKey('bronze_posting.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('status', sa.Text, server_default='pending', nullable=False, index=True),
        sa.Column('attempts', sa.Integer, server_default='0', nullable=False),
        sa.Column('last_error', sa.Text),
        sa.Column('queued_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('done_at', sa.DateTime(timezone=True)))


def downgrade():
    op.drop_table('bronze_detail_queue')
