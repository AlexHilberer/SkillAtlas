"""Tests run as the restricted role against skillatlas_test. JobSpy and Foundry are always faked."""
import os

import pytest

os.environ['DATABASE_URL'] = os.environ.get(
    'TEST_DATABASE_URL', 'postgresql+psycopg://skillatlas:skillatlas@localhost:5442/skillatlas_test')
os.environ['SEARCH_PAUSE_SECONDS'] = '0'
os.environ['LINKEDIN_DETAIL_PAUSE_SECONDS'] = '0'
os.environ['MODEL_ENDPOINT'] = 'https://foundry.invalid'
os.environ['MODEL_API_KEY'] = 'test-key'
os.environ['TEXT_RETENTION_DAYS'] = '30'
for key in ('OIDC_ISSUER', 'OIDC_CLIENT_ID', 'OIDC_CLIENT_SECRET', 'OIDC_REDIRECT_URI', 'SESSION_SECRET', 'OIDC_ALLOWED_EMAILS'):
    os.environ[key] = ''


@pytest.fixture(scope='session')
def migrated():
    from alembic import command
    from alembic.config import Config

    from app.config import REPO_ROOT
    cfg = Config(str(REPO_ROOT / 'backend' / 'alembic.ini'))
    command.downgrade(cfg, 'base')
    command.upgrade(cfg, 'head')


@pytest.fixture
def db(migrated):
    from sqlalchemy import text

    from app import taxonomy
    from app.db import Base, SessionLocal, engine
    with engine().begin() as c:
        c.execute(text(f'TRUNCATE {", ".join(Base.metadata.tables)} RESTART IDENTITY CASCADE'))
    s = SessionLocal()
    taxonomy.sync(s)
    s.commit()
    yield s
    s.close()
