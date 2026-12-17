"""A missing language allows stretch only with more than 90 % of the required skills, and the ad language counts as B2."""
from alembic import op

revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None

OLD = "WHEN required_coverage >= 0.4 AND cardinality(gaps) <= 1 THEN 'stretch'"
NEW = ("WHEN CASE WHEN EXISTS (SELECT 1 FROM unnest(gaps) g WHERE g LIKE 'language:%') THEN required_coverage > 0.9 "
       "ELSE required_coverage >= 0.4 END AND cardinality(gaps) <= 1 THEN 'stretch'")


def _old_fit() -> str:
    return op.get_context().script.get_revision('0012').module._new_fit()


def _new_fit() -> str:
    view = _old_fit()
    assert view.count(OLD) == 1, OLD
    return view.replace(OLD, NEW)


def upgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_new_fit()}')
    # Every text is read again, so languages raised to C1 only by the ad's language drop to B2.
    op.execute('UPDATE dictionary_state SET version = version + 1')


def downgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_old_fit()}')
