"""The model's level verdict is kept next to the rule levels and wins over them; asked jobs are marked."""
import sqlalchemy as sa
from alembic import op

revision = '0033'
down_revision = '0032'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('silver_posting', sa.Column('seniority_model', sa.Text(), nullable=True))
    op.add_column('silver_posting', sa.Column('level_asked', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.execute("UPDATE silver_posting SET level_asked = true WHERE seniority_source IN ('llm', 'suggested')")
    op.execute("UPDATE silver_posting SET seniority_model = seniority WHERE seniority_source = 'llm' AND seniority IS NOT NULL")


def downgrade():
    op.drop_column('silver_posting', 'level_asked')
    op.drop_column('silver_posting', 'seniority_model')
