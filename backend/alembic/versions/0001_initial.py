"""Initial tables."""
from typing import Sequence, Union

from alembic import op
import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('bronze_posting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('site', sa.Text(), nullable=False),
    sa.Column('source_id', sa.Text(), nullable=False),
    sa.Column('url', sa.Text(), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('payload_hash', sa.Text(), nullable=False),
    sa.Column('processed', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('first_seen', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('site', 'source_id')
    )
    op.create_table('city',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('region', sa.Text(), nullable=True),
    sa.Column('country', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name', 'country')
    )
    op.create_table('dictionary_state',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('seed_hash', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('profile',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('summary', sa.Text(), server_default='', nullable=False),
    sa.Column('years_experience', sa.Float(), nullable=True),
    sa.Column('seniority', sa.Text(), nullable=True),
    sa.Column('education', sa.Text(), nullable=True),
    sa.Column('languages', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=512), nullable=True),
    sa.Column('embedding_stale', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('responsibility',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=512), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.create_table('role',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('title_patterns', sa.ARRAY(sa.Text()), server_default='{}', nullable=False),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=512), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.create_table('run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Text(), server_default='running', nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('counts', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('llm_tokens', sa.Integer(), server_default='0', nullable=False),
    sa.Column('embedding_tokens', sa.Integer(), server_default='0', nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('search_location',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('linkedin_location', sa.Text(), nullable=False),
    sa.Column('indeed_country', sa.Text(), nullable=False),
    sa.Column('indeed_location', sa.Text(), nullable=True),
    sa.Column('radius_km', sa.Integer(), server_default='40', nullable=False),
    sa.Column('enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.create_table('search_role',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('term', sa.Text(), nullable=False),
    sa.Column('enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('term')
    )
    op.create_table('silver_company',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('industry', sa.Text(), nullable=True),
    sa.Column('industry_source', sa.Text(), nullable=True),
    sa.Column('industry_raw', sa.Text(), nullable=True),
    sa.Column('size', sa.Text(), nullable=True),
    sa.Column('revenue', sa.Text(), nullable=True),
    sa.Column('website', sa.Text(), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('skill',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('origin', sa.Text(), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('name')
    )
    op.create_table('skill_decision',
    sa.Column('term', sa.Text(), nullable=False),
    sa.Column('display', sa.Text(), nullable=False),
    sa.Column('verdict', sa.Text(), nullable=False),
    sa.Column('target', sa.Text(), nullable=True),
    sa.Column('kind', sa.Text(), nullable=True),
    sa.Column('confidence', sa.Float(), nullable=False),
    sa.Column('postings', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('decided_by', sa.Text(), nullable=False),
    sa.Column('decided_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('term')
    )
    op.create_table('term_week',
    sa.Column('term', sa.Text(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('week', sa.Date(), nullable=False),
    sa.Column('postings', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('term', 'role_id', 'week')
    )
    op.create_table('company_alias',
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['silver_company.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_index(op.f('ix_company_alias_company_id'), 'company_alias', ['company_id'], unique=False)
    op.create_table('company_override',
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=True),
    sa.Column('industry', sa.Text(), nullable=True),
    sa.Column('size', sa.Text(), nullable=True),
    sa.Column('website', sa.Text(), nullable=True),
    sa.Column('address', sa.Text(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['company_id'], ['silver_company.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('company_id')
    )
    op.create_table('profile_skill',
    sa.Column('skill_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['skill_id'], ['skill.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('skill_id')
    )
    op.create_table('run_search',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('search_role_id', sa.Integer(), nullable=False),
    sa.Column('search_location_id', sa.Integer(), nullable=False),
    sa.Column('site', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('hours_old', sa.Integer(), nullable=False),
    sa.Column('rows', sa.Integer(), server_default='0', nullable=False),
    sa.Column('new_rows', sa.Integer(), server_default='0', nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['run_id'], ['run.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['search_location_id'], ['search_location.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['search_role_id'], ['search_role.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_run_search_last', 'run_search', ['search_role_id', 'search_location_id', 'site', 'started_at'], unique=False)
    op.create_table('silver_posting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('title_key', sa.Text(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=True),
    sa.Column('role_id', sa.Integer(), nullable=True),
    sa.Column('role_source', sa.Text(), nullable=True),
    sa.Column('seniority', sa.Text(), nullable=True),
    sa.Column('years_min', sa.Integer(), nullable=True),
    sa.Column('years_max', sa.Integer(), nullable=True),
    sa.Column('education', sa.Text(), nullable=True),
    sa.Column('employment_type', sa.Text(), nullable=True),
    sa.Column('workload', sa.Text(), nullable=True),
    sa.Column('working_model', sa.Text(), nullable=True),
    sa.Column('salary_min', sa.Integer(), nullable=True),
    sa.Column('salary_max', sa.Integer(), nullable=True),
    sa.Column('salary_source', sa.Text(), nullable=True),
    sa.Column('language', sa.Text(), nullable=True),
    sa.Column('minhash', sa.ARRAY(sa.BigInteger()), nullable=True),
    sa.Column('embedding', pgvector.sqlalchemy.vector.VECTOR(dim=512), nullable=True),
    sa.Column('date_posted', sa.Date(), nullable=True),
    sa.Column('first_seen', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen', sa.DateTime(timezone=True), nullable=False),
    sa.Column('text', sa.Text(), nullable=True),
    sa.Column('extracted_version', sa.Integer(), nullable=True),
    sa.Column('terms_counted', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['silver_company.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['role_id'], ['role.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_silver_posting_company_id'), 'silver_posting', ['company_id'], unique=False)
    op.create_index('ix_silver_posting_first_seen', 'silver_posting', ['first_seen'], unique=False)
    op.create_index(op.f('ix_silver_posting_role_id'), 'silver_posting', ['role_id'], unique=False)
    op.create_table('skill_alias',
    sa.Column('key', sa.Text(), nullable=False),
    sa.Column('alias', sa.Text(), nullable=False),
    sa.Column('ambiguous', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('skill_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['skill_id'], ['skill.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('key')
    )
    op.create_index(op.f('ix_skill_alias_skill_id'), 'skill_alias', ['skill_id'], unique=False)
    op.create_table('duplicate_candidate',
    sa.Column('posting_a', sa.Integer(), nullable=False),
    sa.Column('posting_b', sa.Integer(), nullable=False),
    sa.Column('text_similarity', sa.Float(), nullable=False),
    sa.Column('cosine', sa.Float(), nullable=True),
    sa.Column('status', sa.Text(), server_default='pending', nullable=False),
    sa.ForeignKeyConstraint(['posting_a'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['posting_b'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('posting_a', 'posting_b')
    )
    op.create_table('posting_city',
    sa.Column('posting_id', sa.Integer(), nullable=False),
    sa.Column('city_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['city_id'], ['city.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['posting_id'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('posting_id', 'city_id')
    )
    op.create_index(op.f('ix_posting_city_city_id'), 'posting_city', ['city_id'], unique=False)
    op.create_table('posting_language',
    sa.Column('posting_id', sa.Integer(), nullable=False),
    sa.Column('language', sa.Text(), nullable=False),
    sa.Column('level', sa.Text(), nullable=True),
    sa.Column('importance', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['posting_id'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('posting_id', 'language')
    )
    op.create_table('posting_responsibility',
    sa.Column('posting_id', sa.Integer(), nullable=False),
    sa.Column('responsibility_id', sa.Integer(), nullable=False),
    sa.Column('score', sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(['posting_id'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['responsibility_id'], ['responsibility.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('posting_id', 'responsibility_id')
    )
    op.create_index(op.f('ix_posting_responsibility_responsibility_id'), 'posting_responsibility', ['responsibility_id'], unique=False)
    op.create_table('posting_skill',
    sa.Column('posting_id', sa.Integer(), nullable=False),
    sa.Column('skill_id', sa.Integer(), nullable=False),
    sa.Column('importance', sa.Text(), nullable=False),
    sa.Column('dictionary_version', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['posting_id'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['skill_id'], ['skill.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('posting_id', 'skill_id')
    )
    op.create_index(op.f('ix_posting_skill_skill_id'), 'posting_skill', ['skill_id'], unique=False)
    op.create_table('silver_posting_source',
    sa.Column('bronze_id', sa.Integer(), nullable=False),
    sa.Column('posting_id', sa.Integer(), nullable=False),
    sa.Column('match_rule', sa.Text(), nullable=False),
    sa.Column('score', sa.Float(), nullable=True),
    sa.ForeignKeyConstraint(['bronze_id'], ['bronze_posting.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['posting_id'], ['silver_posting.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('bronze_id')
    )
    op.create_index(op.f('ix_silver_posting_source_posting_id'), 'silver_posting_source', ['posting_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_silver_posting_source_posting_id'), table_name='silver_posting_source')
    op.drop_table('silver_posting_source')
    op.drop_index(op.f('ix_posting_skill_skill_id'), table_name='posting_skill')
    op.drop_table('posting_skill')
    op.drop_index(op.f('ix_posting_responsibility_responsibility_id'), table_name='posting_responsibility')
    op.drop_table('posting_responsibility')
    op.drop_table('posting_language')
    op.drop_index(op.f('ix_posting_city_city_id'), table_name='posting_city')
    op.drop_table('posting_city')
    op.drop_table('duplicate_candidate')
    op.drop_index(op.f('ix_skill_alias_skill_id'), table_name='skill_alias')
    op.drop_table('skill_alias')
    op.drop_index(op.f('ix_silver_posting_role_id'), table_name='silver_posting')
    op.drop_index('ix_silver_posting_first_seen', table_name='silver_posting')
    op.drop_index(op.f('ix_silver_posting_company_id'), table_name='silver_posting')
    op.drop_table('silver_posting')
    op.drop_index('ix_run_search_last', table_name='run_search')
    op.drop_table('run_search')
    op.drop_table('profile_skill')
    op.drop_table('company_override')
    op.drop_index(op.f('ix_company_alias_company_id'), table_name='company_alias')
    op.drop_table('company_alias')
    op.drop_table('term_week')
    op.drop_table('skill_decision')
    op.drop_table('skill')
    op.drop_table('silver_company')
    op.drop_table('search_role')
    op.drop_table('search_location')
    op.drop_table('run')
    op.drop_table('role')
    op.drop_table('responsibility')
    op.drop_table('profile')
    op.drop_table('dictionary_state')
    op.drop_table('city')
    op.drop_table('bronze_posting')
