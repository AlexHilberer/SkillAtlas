"""Existing jobs require C1 in the language of their ad."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('bronze_posting', sa.Column('languages', ARRAY(sa.Text)))  # filled by the next run
    op.execute("""
        UPDATE posting_language l SET importance = 'preferred' FROM silver_posting p
        WHERE p.id = l.posting_id AND l.importance = 'alternative' AND l.language <> p.language AND EXISTS (
            SELECT 1 FROM posting_language a WHERE a.posting_id = p.id AND a.language = p.language AND a.importance = 'alternative')""")
    op.execute("""
        INSERT INTO posting_language (posting_id, language, level, importance)
        SELECT id, language, 'C1', 'required' FROM silver_posting WHERE language IS NOT NULL
        ON CONFLICT (posting_id, language) DO UPDATE
        SET level = greatest(posting_language.level, 'C1'), importance = 'required'""")


def downgrade():
    op.drop_column('bronze_posting', 'languages')
