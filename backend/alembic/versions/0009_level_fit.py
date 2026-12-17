"""Experience against the level of a job, and research as its own industry."""
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

OLD_INDUSTRY, NEW_INDUSTRY = 'Research & Education', 'Research & Academia'
# Years a level asks for when the ad names none.
NEEDED = "coalesce(p.years_min, CASE WHEN f.years_experience IS NOT NULL THEN CASE p.seniority WHEN 'mid' THEN 2 WHEN 'senior' THEN 5 WHEN 'lead' THEN 8 END END)"
UNDER = f"{NEEDED} > coalesce(f.years_experience, 0) + 1"
OVER = "(p.seniority = 'intern' AND f.years_experience >= 1) OR f.years_experience > p.years_max + 2"


def _old_fit() -> str:
    return op.get_context().script.get_revision('0003').module.views()['fact_fit']


def _new_fit() -> str:
    view = _old_fit()
    for old, new in (
            ("""|| CASE WHEN p.years_min > coalesce(f.years_experience, 0) + 1
                           THEN ARRAY['experience:' || p.years_min] ELSE '{}' END""",
             f"""|| CASE WHEN {UNDER} THEN ARRAY['experience:' || {NEEDED}] ELSE '{{}}' END"""),
            ("THEN ARRAY['education:' || p.education] ELSE '{}' END AS gaps",
             f"""THEN ARRAY['education:' || p.education] ELSE '{{}}' END AS gaps,
                   CASE WHEN {UNDER} THEN 'under' WHEN {OVER} THEN 'over' ELSE 'fits' END AS level_fit"""),
            ("round((100 * (0.7 * coverage + 0.3 * coalesce(similarity, 0)))::numeric)::int AS score",
             "round((100 * (0.7 * coverage + 0.3 * coalesce(similarity, 0)) * CASE WHEN level_fit = 'fits' THEN 1 ELSE 0.6 END)::numeric)::int AS score"),
            ("ELSE 'not_yet' END AS qualification\n", "ELSE 'not_yet' END AS qualification, level_fit\n")):
        assert view.count(old) == 1, old
        view = view.replace(old, new)
    return view


def _rename(old: str, new: str) -> None:
    for table in ('silver_company', 'company_override'):
        op.execute(f"UPDATE {table} SET industry = '{new}' WHERE industry = '{old}'")


def upgrade():
    op.execute(f'CREATE OR REPLACE VIEW fact_fit AS {_new_fit()}')
    _rename(OLD_INDUSTRY, NEW_INDUSTRY)


def downgrade():
    _rename(NEW_INDUSTRY, OLD_INDUSTRY)
    op.execute('DROP VIEW fact_fit')
    op.execute(f'CREATE VIEW fact_fit AS {_old_fit()}')
