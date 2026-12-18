"""Certifications named in jobs, found by rules and by the LLM."""
import sqlalchemy as sa
from alembic import op

revision = '0026'
down_revision = '0025'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'certification',
        sa.Column('id', sa.Integer(), primary_key=True), sa.Column('name', sa.Text(), nullable=False, unique=True),
        sa.Column('vendor', sa.Text()), sa.Column('origin', sa.Text(), nullable=False))
    op.create_table(
        'posting_certification',
        sa.Column('posting_id', sa.Integer(), sa.ForeignKey('silver_posting.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('certification_id', sa.Integer(), sa.ForeignKey('certification.id', ondelete='CASCADE'), primary_key=True, index=True),
        sa.Column('source', sa.Text(), nullable=False))
    op.add_column('silver_posting', sa.Column('certifications_version', sa.Text()))
    op.add_column('silver_posting', sa.Column('certifications_asked', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column('silver_posting', 'certifications_asked')
    op.drop_column('silver_posting', 'certifications_version')
    op.drop_table('posting_certification')
    op.drop_table('certification')
