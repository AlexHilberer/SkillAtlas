from datetime import datetime, timedelta, timezone

from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app.config import REPO_ROOT
from app.models import BronzePosting, PostingSearch, Run, RunSearch, SearchLocation, SearchRole
from app.pipeline.scrape import store
from tests.test_scrape import row


def test_existing_ads_get_the_term_and_place_that_were_running(db):
    start = datetime.now(timezone.utc) - timedelta(hours=1)
    run, location = Run(), db.scalar(select(SearchLocation))
    db.add(run)
    db.flush()
    first, second = db.scalars(select(SearchRole).order_by(SearchRole.id).limit(2))
    for minute, role in ((0, first), (2, second)):
        db.add(RunSearch(run_id=run.id, search_role_id=role.id, search_location_id=location.id, site='indeed', status='ok',
                         hours_old=1, started_at=start + timedelta(minutes=minute)))
    for n in range(4):
        store(db, 'indeed', row(n=n))
    for ad, minute in zip(db.scalars(select(BronzePosting).order_by(BronzePosting.id)), (1, 3, -5, 50)):
        ad.first_seen = start + timedelta(minutes=minute)
    expected = {1: first.id, 2: second.id}
    db.commit()
    config = Config(str(REPO_ROOT / 'backend' / 'alembic.ini'))
    command.downgrade(config, '0003')
    command.upgrade(config, 'head')
    found = db.execute(select(PostingSearch.bronze_id, PostingSearch.search_role_id, PostingSearch.search_location_id)).all()
    assert {ad: role for ad, role, _ in found} == expected and {place for *_, place in found} == {location.id}
    assert db.execute(text('SELECT count(*) FROM dim_search')).scalar() == 18 * 3, 'every term at every place'


def test_only_saarland_luxembourg_and_trier_are_searched(db):
    config = Config(str(REPO_ROOT / 'backend' / 'alembic.ini'))
    command.downgrade(config, '0022')
    assert {'Kaiserslautern', 'Koblenz', 'Landau'} <= set(db.scalars(select(SearchLocation.name)))
    command.upgrade(config, 'head')
    db.expire_all()
    assert set(db.scalars(select(SearchLocation.name))) == {'Saarland', 'Luxembourg', 'Trier'}
