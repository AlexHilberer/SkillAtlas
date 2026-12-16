"""Job type from the title, and one level for leads and executives."""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def _fact_posting() -> str:
    return op.get_context().script.get_revision('0003').module.views()['fact_posting']


def upgrade():
    op.add_column('silver_posting', sa.Column('job_type', sa.Text()))
    op.execute("UPDATE silver_posting SET seniority = 'lead' WHERE seniority = 'executive'")
    # A replaced view can only get new columns at the end.
    op.execute(f"CREATE OR REPLACE VIEW fact_posting AS {_fact_posting().replace('AS ads', 'AS ads, p.job_type')}")


def downgrade():
    bodies = dict(op.get_bind().execute(sa.text("""
        SELECT viewname, definition FROM pg_views WHERE schemaname = current_schema() AND definition LIKE '%fact_posting%'""")).all())
    for name in bodies:
        op.execute(f'DROP VIEW {name}')
    op.execute('DROP VIEW fact_posting')
    op.execute(f'CREATE VIEW fact_posting AS {_fact_posting()}')
    for name, body in bodies.items():
        op.execute(f'CREATE VIEW {name} AS {body}')
    op.drop_column('silver_posting', 'job_type')
