"""Tests run as the restricted role against skillatlas_test, each parallel process against its own copy. JobSpy and Foundry are always faked."""
import os

import pytest

os.environ['DATABASE_URL'] = os.environ.get(
    'TEST_DATABASE_URL', 'postgresql+psycopg://skillatlas:skillatlas@localhost:5442/skillatlas_test?options=-csynchronous_commit%3Doff')
os.environ['SEARCH_PAUSE_SECONDS'] = '0'
os.environ['LINKEDIN_DETAIL_PAUSE_SECONDS'] = '0'
os.environ['LINKEDIN_BLOCK_WAIT_SECONDS'] = '0'
os.environ['PROCESSING_INTERVAL_SECONDS'] = '3600'  # a run processes once, at its end
os.environ['MODEL_ENDPOINT'] = 'https://foundry.invalid'
os.environ['MODEL_API_KEY'] = 'test-key'
os.environ['TEXT_RETENTION_DAYS'] = '30'
os.environ['LOAD_LEARNED_SKILLS'] = 'false'
for key in ('OIDC_ISSUER', 'OIDC_CLIENT_ID', 'OIDC_CLIENT_SECRET', 'OIDC_REDIRECT_URI', 'SESSION_SECRET', 'OIDC_ALLOWED_EMAILS'):
    os.environ[key] = ''


WORKER = os.environ.get('PYTEST_XDIST_WORKER')
if WORKER:
    os.environ['DATABASE_URL'] = os.environ['DATABASE_URL'].replace('/skillatlas_test', f'/skillatlas_test_{WORKER}')


@pytest.fixture(scope='session')
def own_database():
    """Copies the empty test database for this process. Only the administrator may create databases."""
    if not WORKER:
        return
    import psycopg
    admin = os.environ.get('TEST_ADMIN_URL', 'postgresql://postgres:skillatlas@localhost:5442/postgres')
    with psycopg.connect(admin, autocommit=True) as c:
        if not c.execute('SELECT 1 FROM pg_database WHERE datname = %s', [f'skillatlas_test_{WORKER}']).fetchone():
            c.execute(f'CREATE DATABASE skillatlas_test_{WORKER} TEMPLATE skillatlas_test')


@pytest.fixture(scope='session')
def migrated(own_database):
    from alembic import command
    from alembic.config import Config

    from app.config import REPO_ROOT
    cfg = Config(str(REPO_ROOT / 'backend' / 'alembic.ini'))
    command.downgrade(cfg, 'base')
    command.upgrade(cfg, 'head')


@pytest.fixture(scope='session')
def seeded(migrated):
    """The dictionary as COPY data, because loading it takes seconds. Returns a function that resets the database to it."""
    from sqlalchemy import text

    from app import taxonomy
    from app.db import Base, engine, session_scope
    tables = [t.name for t in Base.metadata.sorted_tables]
    empty = text(f'TRUNCATE {", ".join(tables)} RESTART IDENTITY CASCADE')
    with engine().begin() as c:
        c.execute(empty)
    with session_scope() as s:
        taxonomy.sync(s)
    with engine().begin() as c:
        cursor = c.connection.cursor()
        copies = {}
        for table in tables:
            with cursor.copy(f'COPY {table} TO STDOUT') as copy:
                copies[table] = b''.join(copy)
        sequences = c.execute(text("SELECT sequencename, last_value FROM pg_sequences WHERE schemaname = current_schema() AND last_value IS NOT NULL")).all()

    def reset():
        with engine().begin() as c:
            c.execute(empty)
            cursor = c.connection.cursor()
            for table, data in copies.items():
                if data:
                    with cursor.copy(f'COPY {table} FROM STDIN') as copy:
                        copy.write(data)
            for name, value in sequences:
                c.execute(text('SELECT setval(CAST(:name AS regclass), :value)'), {'name': name, 'value': value})
    return reset


@pytest.fixture
def db(seeded):
    from app.db import SessionLocal
    seeded()
    s = SessionLocal()
    yield s
    s.close()
