"""SAP Business Technology Platform counts as SAP, like SAP HANA."""
import sqlalchemy as sa
from alembic import op

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None

DROP, KEEP = 'SAP Business Technology Platform', 'SAP'
RANK = "CASE {}.importance WHEN 'required' THEN 3 WHEN 'preferred' THEN 2 ELSE 1 END"


def upgrade():
    run = lambda sql: op.get_bind().execute(sa.text(sql), {'drop': DROP, 'keep': KEEP})
    ids = '(SELECT id FROM skill WHERE name = :drop) AS drop_id, (SELECT id FROM skill WHERE name = :keep) AS keep_id'
    run(f"""
        WITH s AS (SELECT {ids}) UPDATE posting_skill k SET importance = d.importance FROM posting_skill d, s
        WHERE d.skill_id = s.drop_id AND k.skill_id = s.keep_id AND k.posting_id = d.posting_id AND {RANK.format('d')} > {RANK.format('k')}""")
    run(f"""
        WITH s AS (SELECT {ids}) UPDATE posting_skill p SET skill_id = s.keep_id FROM s WHERE p.skill_id = s.drop_id AND s.keep_id IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM posting_skill k WHERE k.posting_id = p.posting_id AND k.skill_id = s.keep_id)""")
    run(f"""WITH s AS (SELECT {ids}) INSERT INTO profile_skill (skill_id) SELECT s.keep_id FROM profile_skill u, s
            WHERE u.skill_id = s.drop_id AND s.keep_id IS NOT NULL ON CONFLICT DO NOTHING""")
    run(f'WITH s AS (SELECT {ids}) UPDATE skill_alias a SET skill_id = s.keep_id FROM s WHERE a.skill_id = s.drop_id AND s.keep_id IS NOT NULL')
    run('UPDATE skill_decision SET target = :keep WHERE target = :drop')
    run('DELETE FROM skill WHERE name = :drop AND EXISTS (SELECT 1 FROM skill WHERE name = :keep)')


def downgrade():
    # The merged mentions can't be told apart again.
    pass
