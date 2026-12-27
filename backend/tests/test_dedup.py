from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.models import (BronzePosting, City, DuplicateCandidate, Posting, PostingCity, PostingDismissal, PostingLanguage,
                        PostingSource)
from app.pipeline.dedup import build_silver, merge_same_title, resolve_with_embeddings
from app.pipeline.extract import extract
from app.pipeline.scrape import store
from app.postings import merge_postings, split_source
from tests.fixtures.postings import ENGLISH, GERMAN, payload


def jobs(db, *rows):
    for site, row in rows:
        store(db, site, row)
        build_silver(db)
        db.commit()
    return db.scalar(select(func.count()).select_from(Posting))


LINKEDIN = {'site': 'linkedin', 'company': 'Muster Daten', 'title': 'Data Engineer (all genders)',
            'location': 'Saarbrücken, Saarland, Germany', 'description': GERMAN.replace('####', '').replace('* ', '- ')}


def test_same_job_on_both_platforms_counts_once(db):
    assert jobs(db, ('indeed', payload()), ('linkedin', payload(2, **LINKEDIN))) == 1
    assert db.scalar(select(func.count()).select_from(PostingSource)) == 2


def test_an_ad_located_only_as_germany_is_not_stored(db):
    assert jobs(db, ('glassdoor', payload(7, location='Germany')), ('indeed', payload(8, location='Luxembourg'))) == 1
    assert db.scalar(select(City.country)) == 'Luxembourg'
    assert db.scalar(select(BronzePosting.processed).where(BronzePosting.source_id == 'indeed-7')) is True


def test_repost_after_the_text_was_deleted_counts_once(db):
    jobs(db, ('indeed', payload()))
    posting = db.scalar(select(Posting))
    posting.text, db.scalar(select(BronzePosting)).payload = None, None
    db.commit()
    assert jobs(db, ('indeed', payload(99))) == 1
    db.refresh(posting)
    assert posting.text, 'the text of a reposted job is available again'


def test_different_jobs_of_one_company_stay_separate(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, title='Data Analyst (m/w/d)')),
                ('indeed', payload(3, title='Senior Data Engineer')), ('indeed', payload(4, title='Junior Data Engineer')),
                ('indeed', payload(5, description=ENGLISH))) >= 4


def test_second_city_is_added_to_the_same_job(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, location='Luxembourg, L0L, Luxembourg'))) == 1
    names = db.scalars(select(City.name).join(PostingCity)).all()
    assert sorted(names) == ['Luxembourg', 'Saarbrücken']


def test_linkedin_posting_waits_for_its_description(db):
    assert jobs(db, ('linkedin', payload(2, site='linkedin', description=None))) == 0
    assert jobs(db, ('linkedin', payload(2, site='linkedin'))) == 1


def grey_zone_pair(db):
    changed = GERMAN.replace('* Modellierung nach Data Vault 2.0', '* ' + ' '.join(f'Wort{i}' for i in range(45)))
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, description=changed))) == 2
    assert db.scalar(select(DuplicateCandidate)).status == 'pending'


@pytest.mark.parametrize(('second', 'left'), [([1.0, 0.1], 1), ([0.0, 1.0], 2)])
def test_grey_zone_is_decided_by_meaning(db, second, left):
    grey_zone_pair(db)
    for posting, vector in zip(db.scalars(select(Posting).order_by(Posting.id)), ([1.0, 0.0], second)):
        posting.embedding = vector + [0.0] * 510
    db.flush()
    resolve_with_embeddings(db)
    assert db.scalar(select(func.count()).select_from(Posting)) == left
    assert db.scalar(select(func.count()).select_from(PostingSource)) == 2


def test_same_text_under_another_company_name_becomes_a_candidate(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, company='Tochter AG'))) == 2
    assert db.scalar(select(func.count()).select_from(DuplicateCandidate)) == 1


def test_split_creates_a_separate_job_that_stays_separate(db):
    jobs(db, ('indeed', payload()), ('linkedin', payload(2, **LINKEDIN)))
    extract(db)
    assert split_source(db, db.scalar(select(BronzePosting.id).where(BronzePosting.site == 'linkedin')))
    db.commit()
    assert jobs(db, ('linkedin', payload(2, **LINKEDIN))) == 2


def test_second_run_adds_nothing(db):
    jobs(db, ('indeed', payload()))
    before = db.scalar(select(Posting)).last_seen
    assert jobs(db, ('indeed', payload())) == 1
    db.expire_all()
    assert before < db.scalar(select(Posting)).last_seen <= datetime.now(timezone.utc)


def test_translated_ad_with_the_same_title_is_merged(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, description=ENGLISH))) == 2
    extract(db)
    for posting in db.scalars(select(Posting)):
        posting.embedding = [1.0] + [0.0] * 511
    db.flush()
    resolve_with_embeddings(db)
    assert db.scalar(select(func.count()).select_from(Posting)) == 1
    spoken = {row.language: (row.level, row.importance) for row in db.scalars(select(PostingLanguage))}
    assert spoken['de'][1] == spoken['en'][1] == 'required' and spoken['en'][0] == 'B2', 'the job is advertised in both languages'


def test_a_merge_that_removes_the_pairs_of_a_dropped_job_does_not_stop_the_pass(db):
    other_german = 'Sie betreuen Kunden im Außendienst, planen Termine und schreiben Angebote. ' * 12
    other_english = 'You look after customers in the field, plan appointments and write offers for them. ' * 12
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, description=ENGLISH)),
                ('indeed', payload(3, title='Sales Engineer (m/w/d)', description=other_german)),
                ('indeed', payload(4, title='Sales Engineer (m/w/d)', description=other_english))) == 4
    extract(db)
    for posting in db.scalars(select(Posting)):
        posting.embedding = [1.0] + [0.0] * 511
    db.flush()
    assert resolve_with_embeddings(db)['merged_by_embedding'] == 2
    assert db.scalar(select(func.count()).select_from(Posting)) == 2, 'the pairs of a dropped ad are gone with it'


def test_the_language_is_noted_for_a_text_that_arrived_after_the_row_was_loaded(db):
    from app.db import SessionLocal
    from app.pipeline.dedup import _note_languages
    store(db, 'jobslu', payload(1, id='jl-1', description=None))
    db.commit()
    bronze = db.scalar(select(BronzePosting))
    assert 'description' not in (bronze.payload or {}) or not bronze.payload['description']
    with SessionLocal() as lane:  # the detail lane reads the page meanwhile
        lane.get(BronzePosting, bronze.id).payload = {**bronze.payload, 'description': GERMAN}
        lane.commit()
    _note_languages(db)
    assert bronze.languages == ['de']


def test_translated_ad_with_another_title_waits_for_review(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, title='Data Scientist', description=ENGLISH))) == 2
    extract(db)
    for posting in db.scalars(select(Posting)):
        posting.embedding = [1.0] + [0.0] * 511
    db.flush()
    resolve_with_embeddings(db)
    assert db.scalar(select(func.count()).select_from(Posting)) == 2
    assert db.scalar(select(DuplicateCandidate)).status == 'pending'


@pytest.mark.parametrize('closed', [{'retired_at': datetime.now(timezone.utc)},
                                    {'last_seen': datetime.now(timezone.utc) - timedelta(days=31)}])
def test_repost_of_a_closed_job_is_a_new_job(db, closed):
    jobs(db, ('indeed', payload()))
    for key, value in closed.items():
        setattr(db.scalar(select(Posting)), key, value)
    db.commit()
    assert jobs(db, ('indeed', payload(2))) == 2


def test_retired_job_is_not_merged_by_meaning(db):
    grey_zone_pair(db)
    for posting in db.scalars(select(Posting)):
        posting.embedding = [1.0] + [0.0] * 511
    db.scalar(select(Posting).order_by(Posting.id)).retired_at = datetime.now(timezone.utc)
    db.flush()
    resolve_with_embeddings(db)
    assert db.scalar(select(func.count()).select_from(Posting)) == 2


def test_split_gives_both_jobs_the_dates_of_their_own_ads(db):
    jobs(db, ('indeed', payload()), ('linkedin', payload(2, **LINKEDIN)))
    ads = {b.site: b for b in db.scalars(select(BronzePosting))}
    old = datetime(2020, 1, 1, tzinfo=timezone.utc)
    ads['indeed'].first_seen = ads['indeed'].last_seen = old
    db.flush()
    split_source(db, ads['linkedin'].id)
    db.flush()
    kept = db.get(Posting, db.get(PostingSource, ads['indeed'].id).posting_id)
    assert kept.last_seen == old and db.get(Posting, db.get(PostingSource, ads['linkedin'].id).posting_id).last_seen > old


@pytest.mark.parametrize('raw_is_gone', [False, True])
def test_splitting_off_the_ad_that_supplied_the_text_takes_its_language_along(db, raw_is_gone):
    jobs(db, ('indeed', payload(1, description=ENGLISH)), ('indeed', payload(2)))
    english, german = db.scalars(select(BronzePosting).order_by(BronzePosting.id))
    extract(db)
    keep, drop = db.scalars(select(Posting).order_by(Posting.id))
    merge_postings(db, keep=keep, drop=drop, rule='manual')
    if raw_is_gone:
        german.payload = None
    assert split_source(db, english.id)
    db.commit()
    extract(db)
    spoken = lambda ad: {row.language for row in db.scalars(select(PostingLanguage).where(  # noqa: E731
        PostingLanguage.posting_id == db.get(PostingSource, ad.id).posting_id, PostingLanguage.level >= 'B2', PostingLanguage.importance == 'required'))}
    assert 'de' in spoken(german), 'the German text itself asks for English, so only the English job loses German'
    assert 'en' in spoken(english) and 'de' not in spoken(english)


def reworded():
    return GERMAN.replace('* Modellierung nach Data Vault 2.0', '* ' + ' '.join(f'Wort{i}' for i in range(45)))


def test_same_title_at_the_same_company_is_one_job_even_in_another_town(db):
    assert jobs(db, ('indeed', payload()),
                ('linkedin', payload(2, site='linkedin', location='Luxembourg, L0L, Luxembourg', description=reworded()))) == 1
    assert db.scalar(select(PostingSource.match_rule).where(PostingSource.match_rule != 'new')) == 'title_company'


def test_same_title_with_a_clearly_different_text_in_another_town_stays_separate(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, location='Luxembourg, L0L, Luxembourg', description=ENGLISH))) == 2


def test_same_title_without_a_town_is_one_job_whatever_the_text(db):
    other = 'Sie betreuen Kunden im Außendienst, planen Termine und schreiben Angebote. ' * 12
    assert jobs(db, ('indeed', payload()), ('linkedin', payload(2, site='linkedin', location='Luxembourg', description=other))) == 1


def test_same_title_in_another_language_waits_for_the_check_by_meaning(db):
    assert jobs(db, ('indeed', payload()), ('linkedin', payload(2, site='linkedin', location='Trier, Germany', description=ENGLISH))) == 2


def test_a_similar_but_not_equal_title_is_not_enough(db):
    assert jobs(db, ('indeed', payload(title='Senior Data Engineer (m/w/d)')),
                ('indeed', payload(2, title='Senior Data Engineer - Cloud (m/w/d)', location='Trier, Germany', description=ENGLISH))) == 2


def test_the_later_ad_gives_the_text_and_the_date(db):
    jobs(db, ('indeed', payload(date_posted='2026-01-01')))
    posting = db.scalar(select(Posting))
    posting.extracted_version = 1
    db.commit()
    assert jobs(db, ('linkedin', payload(2, site='linkedin', location='Luxembourg, L0L, Luxembourg', date_posted='2026-01-05', description=reworded()))) == 1
    db.refresh(posting)
    assert 'Wort44' in posting.text and posting.date_posted.isoformat() == '2026-01-05'
    assert posting.extracted_version is None, 'the new text is read again'


def test_an_older_ad_does_not_replace_the_later_one(db):
    jobs(db, ('indeed', payload(date_posted='2026-01-05')))
    assert jobs(db, ('linkedin', payload(2, site='linkedin', location='Luxembourg, L0L, Luxembourg', date_posted='2026-01-01', description=reworded()))) == 1
    posting = db.scalar(select(Posting))
    assert 'Wort44' not in posting.text and posting.date_posted.isoformat() == '2026-01-05'


def test_jobs_stored_apart_are_merged_once_the_town_is_unknown(db):
    other = 'Sie betreuen Kunden im Außendienst, planen Termine und schreiben Angebote. ' * 12
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, location='Luxembourg, L0L, Luxembourg', description=other))) == 2
    extract(db)
    second = db.scalars(select(Posting).order_by(Posting.id)).all()[1]
    db.execute(PostingCity.__table__.delete().where(PostingCity.posting_id == second.id))
    db.commit()
    assert merge_same_title(db) == {'merged_by_title': 1}
    assert db.scalar(select(func.count()).select_from(Posting)) == 1


def test_a_pair_marked_as_different_is_not_merged_again(db):
    other = 'Sie betreuen Kunden im Außendienst, planen Termine und schreiben Angebote. ' * 12
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, location='Luxembourg, L0L, Luxembourg', description=other))) == 2
    extract(db)
    first, second = db.scalars(select(Posting).order_by(Posting.id)).all()
    db.execute(PostingCity.__table__.delete().where(PostingCity.posting_id == second.id))
    db.add(DuplicateCandidate(posting_a=first.id, posting_b=second.id, text_similarity=0.1, status='different'))
    db.commit()
    assert merge_same_title(db) == {'merged_by_title': 0}


def test_a_merge_keeps_the_mark_as_uninteresting(db):
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, location='Luxembourg, L0L, Luxembourg', description=ENGLISH))) == 2
    first, second = db.scalars(select(Posting).order_by(Posting.id)).all()
    db.add(PostingDismissal(posting_id=second.id))
    db.commit()
    merge_postings(db, keep=first, drop=second, rule='manual')
    assert db.scalar(select(func.count()).select_from(PostingDismissal)) == 1


def test_a_repost_of_an_uninteresting_job_is_uninteresting_too(db):
    jobs(db, ('indeed', payload()))
    posting = db.scalar(select(Posting))
    db.add(PostingDismissal(posting_id=posting.id))
    posting.last_seen = datetime.now(timezone.utc) - timedelta(days=40)
    db.commit()
    assert jobs(db, ('indeed', payload(2, description=reworded()))) == 2
    newest = db.scalars(select(Posting).order_by(Posting.id.desc())).first()
    assert db.get(PostingDismissal, newest.id) is not None


def test_a_near_equal_text_under_another_company_name_is_merged_by_the_sweep(db):
    from app.models import DuplicateCandidate
    assert jobs(db, ('indeed', payload()), ('indeed', payload(2, company='Muster Daten GmbH Deutschland'))) == 2
    assert db.scalar(select(func.count()).select_from(DuplicateCandidate)) == 1, 'noticed as a candidate when stored'
    assert merge_same_title(db)['merged_by_title'] == 1
    assert db.scalar(select(func.count()).select_from(Posting)) == 1
    assert db.scalar(select(func.count()).select_from(DuplicateCandidate)) == 0
