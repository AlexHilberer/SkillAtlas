"""The model decides the job type per job from title, company and the start of the text; asked jobs are marked."""
import sqlalchemy as sa
from alembic import op

revision = '0034'
down_revision = '0033'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('silver_posting', sa.Column('job_type_model', sa.Text(), nullable=True))
    op.add_column('silver_posting', sa.Column('job_type_asked', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column('silver_posting', 'job_type_asked')
    op.drop_column('silver_posting', 'job_type_model')
