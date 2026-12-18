"""A missing language lowers the fit score like a level that does not fit."""
from alembic import op

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None

OLD = "* CASE WHEN level_fit = 'fits' THEN 1 ELSE 0.6 END)::numeric)::int AS score"
NEW = ("* CASE WHEN level_fit = 'fits' THEN 1 ELSE 0.6 END"
       " * CASE WHEN EXISTS (SELECT 1 FROM unnest(gaps) g WHERE g LIKE 'language:%') THEN 0.6 ELSE 1 END)::numeric)::int AS score")


def _old_fit() -> str:
    return op.get_context().script.get_revision('0024').module.FIT


def _new_fit() -> str:
    view = _old_fit()
    assert view.count(OLD) == 1, OLD
    return view.replace(OLD, NEW)


def upgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_new_fit()}')


def downgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_old_fit()}')
