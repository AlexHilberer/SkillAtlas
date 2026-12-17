"""Jobs outside the field are hidden from every view, judged once per title."""
import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None

HIDDEN = 'WHERE NOT EXISTS (SELECT 1 FROM title_decision d WHERE d.title_key = p.title_key AND NOT d.on_topic)'


def _old_posting() -> str:
    return op.get_context().script.get_revision('0003').module.views()['fact_posting'].replace('AS ads', 'AS ads, p.job_type')


def upgrade():
    op.create_table(
        'title_decision',
        sa.Column('title_key', sa.Text(), primary_key=True), sa.Column('title', sa.Text(), nullable=False),
        sa.Column('on_topic', sa.Boolean(), nullable=False), sa.Column('confidence', sa.Float(), nullable=False),
        sa.Column('decided_by', sa.Text(), nullable=False),
        sa.Column('decided_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    view = _old_posting().rstrip()
    assert view.endswith('FROM silver_posting p'), view[-80:]
    op.execute(f'CREATE OR REPLACE VIEW fact_posting AS {view} {HIDDEN}')


def downgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_posting AS {_old_posting()}')
    op.drop_table('title_decision')
