"""Unsure LLM verdicts on titles and levels wait for review instead of being dropped."""
import sqlalchemy as sa
from alembic import op

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('title_decision', sa.Column('status', sa.Text(), server_default='applied', nullable=False))
    op.add_column('silver_posting', sa.Column('seniority_suggested', sa.Text()))
    # The next run reads all stored texts again, so that the new level cues reach them.
    op.execute('UPDATE dictionary_state SET version = version + 1')


def downgrade():
    op.drop_column('silver_posting', 'seniority_suggested')
    op.drop_column('title_decision', 'status')
