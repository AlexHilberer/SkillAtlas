"""Search only Saarland, Luxembourg and Trier again. Jobs already found there stay."""
import sqlalchemy as sa
from alembic import op

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None

PLACES = [('Kaiserslautern', 'Kaiserslautern, Rhineland-Palatinate, Germany', 'Kaiserslautern'),
          ('Koblenz', 'Koblenz, Rhineland-Palatinate, Germany', 'Koblenz'),
          ('Landau', 'Landau in der Pfalz, Rhineland-Palatinate, Germany', 'Landau in der Pfalz')]


def upgrade():
    op.get_bind().execute(sa.text('DELETE FROM search_location WHERE name = ANY(:names)'), {'names': [p[0] for p in PLACES]})


def downgrade():
    for name, linkedin, indeed in PLACES:
        op.get_bind().execute(sa.text("""
            INSERT INTO search_location (name, linkedin_location, indeed_country, indeed_location, radius_km, sites)
            VALUES (:name, :linkedin, 'germany', :indeed, 40, ARRAY['linkedin', 'indeed', 'glassdoor', 'stepstone'])
            ON CONFLICT (name) DO NOTHING"""), {'name': name, 'linkedin': linkedin, 'indeed': indeed})
