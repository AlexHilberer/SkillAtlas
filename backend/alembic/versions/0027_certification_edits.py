"""Certifications corrected by hand: a provider set by hand, merged into another, or hidden as no certification."""
import sqlalchemy as sa
from alembic import op

revision = '0027'
down_revision = '0026'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('certification', sa.Column('vendor_manual', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('certification', sa.Column('merged_into', sa.Integer(), sa.ForeignKey('certification.id', ondelete='SET NULL')))
    op.add_column('certification', sa.Column('hidden', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column('certification', 'hidden')
    op.drop_column('certification', 'merged_into')
    op.drop_column('certification', 'vendor_manual')
