"""Search around Koblenz and Landau too. A new database gets them from the seed instead."""
import sqlalchemy as sa
from alembic import op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None

PLACES = [('Koblenz', 'Koblenz, Rhineland-Palatinate, Germany', 'Koblenz'),
          ('Landau', 'Landau in der Pfalz, Rhineland-Palatinate, Germany', 'Landau in der Pfalz')]


def upgrade():
    for name, linkedin, indeed in PLACES:
        op.get_bind().execute(sa.text("""
            INSERT INTO search_location (name, linkedin_location, indeed_country, indeed_location, radius_km)
            SELECT :name, :linkedin, 'germany', :indeed, 40 WHERE EXISTS (SELECT 1 FROM search_location)
            ON CONFLICT (name) DO NOTHING"""), {'name': name, 'linkedin': linkedin, 'indeed': indeed})


def downgrade():
    pass  # They may have found jobs by now, and the user can switch them off in the settings.
