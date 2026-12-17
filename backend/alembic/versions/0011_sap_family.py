"""SAP HANA counts as SAP, and ERP and CRM are kinds of systems, not platforms."""
import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

RANK = "CASE {}.importance WHEN 'required' THEN 3 WHEN 'preferred' THEN 2 ELSE 1 END"


def upgrade():
    run = lambda sql: op.get_bind().execute(sa.text(sql))
    ids = "(SELECT id FROM skill WHERE name = 'SAP HANA') AS drop_id, (SELECT id FROM skill WHERE name = 'SAP') AS keep_id"
    run(f"""
        WITH s AS (SELECT {ids}), hana AS (SELECT p.* FROM posting_skill p, s WHERE p.skill_id = s.drop_id)
        UPDATE posting_skill k SET importance = h.importance FROM hana h, s
        WHERE k.skill_id = s.keep_id AND k.posting_id = h.posting_id
          AND {RANK.format('h')} > {RANK.format('k')}""")
    run(f"""
        WITH s AS (SELECT {ids})
        UPDATE posting_skill p SET skill_id = s.keep_id FROM s WHERE p.skill_id = s.drop_id AND s.keep_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM posting_skill k WHERE k.posting_id = p.posting_id AND k.skill_id = s.keep_id)""")
    run(f"""
        WITH s AS (SELECT {ids})
        INSERT INTO profile_skill (skill_id) SELECT s.keep_id FROM profile_skill u, s
        WHERE u.skill_id = s.drop_id AND s.keep_id IS NOT NULL ON CONFLICT DO NOTHING""")
    run(f"WITH s AS (SELECT {ids}) UPDATE skill_alias a SET skill_id = s.keep_id FROM s WHERE a.skill_id = s.drop_id AND s.keep_id IS NOT NULL")
    run("UPDATE skill_decision SET target = 'SAP' WHERE target = 'SAP HANA'")
    run("DELETE FROM skill WHERE name = 'SAP HANA' AND EXISTS (SELECT 1 FROM skill WHERE name = 'SAP')")
    run("UPDATE skill SET category = 'other' WHERE name IN ('ERP', 'CRM') AND category = 'platform'")
    run("UPDATE skill_decision SET category = 'other' WHERE target IN ('ERP', 'CRM') AND category = 'platform'")


def downgrade():
    # The merged mentions can't be told apart again, so the dictionary keeps them as SAP.
    pass
