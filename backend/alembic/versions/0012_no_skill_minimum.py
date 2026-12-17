"""Every job gets a fit class, however few skills it names."""
from alembic import op

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

MINIMUM = "CASE WHEN skills < 3 THEN 'unclear'\n                    WHEN required_coverage"


def _old_fit() -> str:
    return op.get_context().script.get_revision('0009').module._new_fit()


def _new_fit() -> str:
    view = _old_fit()
    assert view.count(MINIMUM) == 1, MINIMUM
    return view.replace(MINIMUM, 'CASE WHEN required_coverage')


def upgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_new_fit()}')


def downgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_old_fit()}')
