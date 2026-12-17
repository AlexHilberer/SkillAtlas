"""Where the level of a job comes from: its title, its minimum years or the LLM."""
import sqlalchemy as sa
from alembic import op

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('silver_posting', sa.Column('seniority_source', sa.Text()))
    # Every level stored so far came from the title or the job board.
    op.execute("UPDATE silver_posting SET seniority_source = 'title' WHERE seniority IS NOT NULL")


def downgrade():
    op.execute("UPDATE silver_posting SET seniority = NULL WHERE seniority_source IN ('years', 'llm')")
    op.drop_column('silver_posting', 'seniority_source')
