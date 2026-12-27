"""Turns bronze rows into one silver posting per real job."""
import re
from datetime import date, datetime, timedelta, timezone

from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from ..models import (BronzePosting, City, Company, CompanyAlias, DuplicateCandidate, Posting, PostingCity,
                      PostingDismissal, PostingSource)
from ..postings import adopt_ad, is_newer_ad, merge_postings
from ..taxonomy import find_place, industry_from_name, load
from . import signals
from .clean import PERMUTATIONS, UNKNOWN_CITY, clean_text, company_key, detect_languages, minhash, parse_location, title_key
from .detail_queue import GIVE_UP_AFTER_DAYS
from .vectors import cosine

COMMIT_EVERY = 50

UNKNOWN_VALUE = re.compile('unbekannt|unknown', re.I)  # Glassdoor's way to say that it has no value
SAME_TEXT = 0.8
MAYBE_SAME_TEXT = 0.5
CLEAR_DUPLICATE_TEXT = 0.9
SAME_TITLE = 85
SAME_MEANING = 0.95
TRANSLATION_MEANING = 0.7
SAME_TITLE_TRANSLATION = 0.85


def similarity(a: list[int] | None, b: list[int] | None) -> float:
    return sum(x == y for x, y in zip(a, b)) / PERMUTATIONS if a and b else 0.0


def build_silver(db) -> dict:
    """Processes new and re-sighted bronze rows. Rows still waiting for their text are left for later."""
    give_up = datetime.now(timezone.utc) - timedelta(days=GIVE_UP_AFTER_DAYS)
    counts = {'new_jobs': 0, 'duplicates': 0, 'germany_wide': 0}
    rows = db.scalars(select(BronzePosting).where(BronzePosting.processed.is_(False), BronzePosting.payload.is_not(None))
                      .order_by(BronzePosting.id)).all()
    _note_languages(db)
    for done, bronze in enumerate(rows, 1):
        if done % COMMIT_EVERY == 0:
            db.commit()  # short transactions keep the scrape lanes from waiting for the row locks
        if not bronze.payload.get('description') and bronze.first_seen > give_up:
            continue
        source = db.get(PostingSource, bronze.id)
        if not source and _germany_wide(bronze.payload):
            bronze.processed = True
            counts['germany_wide'] += 1
            continue
        if source:
            _refresh(db, db.get(Posting, source.posting_id), bronze)
        else:
            counts['duplicates' if _attach(db, bronze) else 'new_jobs'] += 1
        bronze.processed = True
        db.flush()
    return counts


def _germany_wide(payload: dict) -> bool:
    """An ad located only as "Germany" says nothing about where the job is."""
    place = parse_location(payload.get('location'))
    return bool(place) and place['name'] == UNKNOWN_CITY and place['country'] == 'Germany'


def _note_languages(db) -> None:
    rows = select(BronzePosting).where(BronzePosting.languages.is_(None), BronzePosting.payload['description'].astext != '')
    # populate_existing: a lane may have stored the text after this session loaded the row without it
    for bronze in db.scalars(rows.order_by(BronzePosting.id).execution_options(populate_existing=True)):
        bronze.languages = detect_languages(clean_text(bronze.payload['description']))
    db.flush()


def _attach(db, bronze: BronzePosting) -> bool:
    """Links the row to an open job (True) or creates one (False). A repost of a closed job is a new job."""
    payload = bronze.payload
    text = clean_text(payload['description']) if payload.get('description') else None
    company = _company(db, payload)
    city = _city(db, payload.get('location'))
    key = title_key(payload['title'], [city.name] if city else [])
    signature = minhash(text) if text else None
    level = signals.seniority(payload['title'])
    maybe: list[tuple[int, float]] = []
    for other in db.scalars(select(Posting).where(Posting.company_id == company.id, Posting.is_open())) if company else []:
        if level and (other_level := signals.seniority(other.title)) and other_level != level:
            continue
        same_city = city is not None and db.get(PostingCity, (other.id, city.id)) is not None
        score = similarity(signature, other.minhash)
        if signature and other.minhash:
            rule = 'text' if score >= SAME_TEXT and fuzz.token_sort_ratio(key, other.title_key) >= SAME_TITLE else None
        else:
            rule = 'title_city' if key == other.title_key and same_city else None
        if rule is None and _same_offer(db, key, _known_places(db, [city.id] if city else []), signature, other, score,
                                        bool(set(bronze.languages or []) & _ad_languages(db, other))):
            rule = 'title_company'
        if rule:
            db.add(PostingSource(bronze_id=bronze.id, posting_id=other.id, match_rule=rule, score=score))
            if is_newer_ad(other, payload):
                adopt_ad(other, payload)
            _refresh(db, other, bronze)
            return True
        if score >= MAYBE_SAME_TEXT and same_city and fuzz.token_sort_ratio(key, other.title_key) >= SAME_TITLE:
            maybe.append((other.id, score))

    maybe += _same_text_at_other_companies(db, company, city, key, signature)

    salary = signals.salary_from_source(payload)
    posting = Posting(
        title=payload['title'].strip(), title_key=key, company_id=company.id if company else None,
        seniority=(level := signals.seniority(payload['title'], payload.get('job_level'))), seniority_source='title' if level else None,
        job_type=signals.job_type(payload['title']),
        workload=signals.workload(payload['title'], text or '', payload.get('job_type')),
        working_model='remote' if payload.get('is_remote') else None,
        salary_min=salary[0] if salary else None, salary_max=salary[1] if salary else None,
        salary_source=('estimated' if payload.get('salary_source') in ('description', 'estimated') else 'source') if salary else None,
        minhash=signature, text=text, first_seen=bronze.first_seen, last_seen=bronze.last_seen,
        date_posted=date.fromisoformat(payload['date_posted']) if payload.get('date_posted') else None)
    db.add(posting)
    db.flush()
    db.add(PostingSource(bronze_id=bronze.id, posting_id=posting.id, match_rule='new', score=None))
    if company and db.scalar(select(PostingDismissal.posting_id).join(Posting, Posting.id == PostingDismissal.posting_id)
                             .where(Posting.company_id == company.id, Posting.title_key == key).limit(1)):
        db.add(PostingDismissal(posting_id=posting.id))  # the same job again, after the first was closed
    if city:
        db.add(PostingCity(posting_id=posting.id, city_id=city.id))
    db.add_all(DuplicateCandidate(posting_a=other_id, posting_b=posting.id, text_similarity=score)
               for other_id, score in maybe)
    return False


def _known_places(db, city_ids) -> set[int]:
    """The towns among these that name a place, without the placeholder for a bare country."""
    return set(db.scalars(select(City.id).where(City.id.in_(list(city_ids)), City.name != UNKNOWN_CITY))) if city_ids else set()


def _ad_languages(db, posting: Posting) -> set[str]:
    """The languages its ads are written in, known before the job itself was read."""
    found = db.scalars(select(BronzePosting.languages).join(PostingSource, PostingSource.bronze_id == BronzePosting.id)
                       .where(PostingSource.posting_id == posting.id))
    return {language for languages in found for language in languages or []} | ({posting.language} if posting.language else set())


def _same_offer(db, key: str, places: set[int], signature, other: Posting, score: float, same_language: bool) -> bool:
    """Same company and title is one job. Another language waits for the check by meaning, a likely pair in one town for the
    candidates, and two different towns need similar texts."""
    if key != other.title_key:
        return False
    if not (signature and other.minhash):
        return True
    if not same_language:
        return False
    theirs = _known_places(db, db.scalars(select(PostingCity.city_id).where(PostingCity.posting_id == other.id)))
    if places and theirs and places & theirs:
        return score < MAYBE_SAME_TEXT
    return not places or not theirs or score >= MAYBE_SAME_TEXT


def merge_same_title(db) -> dict:
    """Jobs of one company with the same title that were stored apart, for example because the boards named another town."""
    merged = 0
    groups = db.execute(select(Posting.company_id, Posting.title_key).where(Posting.is_open(), Posting.company_id.is_not(None))
                        .group_by(Posting.company_id, Posting.title_key).having(func.count() > 1)).all()
    for company_id, key in groups:
        jobs = db.scalars(select(Posting).where(Posting.is_open(), Posting.company_id == company_id, Posting.title_key == key)
                          .order_by(Posting.id)).all()
        keep = jobs[0]
        for other in jobs[1:]:
            if any(pair is not None and pair.status == 'different'
                   for pair in (db.get(DuplicateCandidate, (keep.id, other.id)), db.get(DuplicateCandidate, (other.id, keep.id)))):
                continue
            places = _known_places(db, db.scalars(select(PostingCity.city_id).where(PostingCity.posting_id == keep.id)))
            if _same_offer(db, key, places, keep.minhash, other, similarity(keep.minhash, other.minhash),
                           bool(_ad_languages(db, keep) & _ad_languages(db, other))):
                merge_postings(db, keep=db.get(Posting, keep.id), drop=db.get(Posting, other.id), rule='title_company',
                               score=similarity(keep.minhash, other.minhash))
                merged += 1
        db.flush()
    return {'merged_by_title': merged + _merge_reposts_at_other_companies(db)}


def _merge_reposts_at_other_companies(db) -> int:
    """The same title and an almost equal text under another company name (a subsidiary or an agency) is the same job."""
    merged = 0
    for pair in db.scalars(select(DuplicateCandidate).where(DuplicateCandidate.status == 'pending',
                                                            DuplicateCandidate.text_similarity >= CLEAR_DUPLICATE_TEXT)).all():
        first, second = db.get(Posting, pair.posting_a), db.get(Posting, pair.posting_b)
        if first and second and first.title_key == second.title_key and first.retired_at is None and second.retired_at is None:
            keep, drop = sorted((first, second), key=lambda posting: posting.id)
            merge_postings(db, keep=keep, drop=drop, rule='title_company', score=pair.text_similarity)
            merged += 1
        db.flush()
    return merged


def _same_text_at_other_companies(db, company, city, key: str, signature) -> list[tuple[int, float]]:
    """One job advertised by a parent and a subsidiary, or by an agency."""
    if not (company and city and signature):
        return []
    others = db.scalars(select(Posting).join(PostingCity).where(
        Posting.is_open(), Posting.title_key == key, Posting.company_id != company.id, PostingCity.city_id == city.id))
    scores = [(p.id, similarity(signature, p.minhash)) for p in others]
    return [(posting_id, score) for posting_id, score in scores if score >= SAME_TEXT]


def _refresh(db, posting: Posting, bronze: BronzePosting) -> None:
    """A new sighting: newer date, possibly another city, and the text again if it was already deleted."""
    if posting.date_posted and bronze.payload.get('date_posted') and bronze.payload['date_posted'] > posting.date_posted.isoformat():
        adopt_ad(posting, bronze.payload)  # reposted with a later date
    posting.last_seen = max(posting.last_seen, bronze.last_seen)
    posting.first_seen = min(posting.first_seen, bronze.first_seen)
    if posting.text is None and bronze.payload.get('description'):
        posting.text = clean_text(bronze.payload['description'])
        posting.minhash = posting.minhash or minhash(posting.text)
        posting.extracted_version = None
    city = _city(db, bronze.payload.get('location'))
    if city:
        db.execute(insert(PostingCity).values(posting_id=posting.id, city_id=city.id).on_conflict_do_nothing())


def _company(db, payload: dict) -> Company | None:
    name = (payload.get('company') or '').strip()
    if not name:
        return None
    key = company_key(name)
    alias = db.get(CompanyAlias, key)
    if alias:
        company = db.get(Company, alias.company_id)
    else:
        company = Company(name=name)
        db.add(company)
        db.flush()
        db.add(CompanyAlias(key=key, company_id=company.id))
    for field, source in (('size', 'company_num_employees'), ('revenue', 'company_revenue'), ('address', 'company_addresses'),
                          ('website', 'company_url_direct'), ('description', 'company_description')):
        if payload.get(source) and not UNKNOWN_VALUE.match(str(payload[source])):
            setattr(company, field, str(payload[source]))
    if named := industry_from_name(company.name):
        company.industry, company.industry_source = named, 'name'
    elif payload.get('company_industry') and not UNKNOWN_VALUE.match(payload['company_industry']) and company.industry_source not in ('source', 'llm'):
        company.industry_raw = payload['company_industry']
        industry = map_industry(payload['company_industry'])
        if industry:
            company.industry, company.industry_source = industry, 'source'
    db.flush()
    return company


def map_industry(raw: str) -> str | None:
    """Earliest keyword in the job board's own text decides, since boards list the main industry first."""
    raw = raw.lower()
    hits = [(raw.find(keyword), order, name) for order, (name, keywords) in enumerate(load('industries').items())
            for keyword in keywords if keyword in raw]
    return min(hits)[2] if hits else None


def _city(db, location: str | None) -> City | None:
    parsed = parse_location(location)
    if parsed is None:
        return None
    city = db.scalar(select(City).where(City.name == parsed['name'], City.country == parsed['country']))
    if city is None:
        lat, lon = find_place(parsed['name'], parsed['country'])
        city = City(**parsed, lat=lat, lon=lon)
        db.add(city)
        db.flush()
    elif parsed['region'] and not city.region:
        city.region = parsed['region']
    return city


def resolve_with_embeddings(db) -> dict:
    """Decides grey-zone pairs by meaning and proposes likely translations for review."""
    merged = 0
    _propose_translations(db)
    open_jobs = select(Posting.id).where(Posting.is_open())
    keys = db.execute(select(DuplicateCandidate.posting_a, DuplicateCandidate.posting_b)
                      .where(DuplicateCandidate.status == 'pending', DuplicateCandidate.cosine.is_(None),
                             DuplicateCandidate.posting_a.in_(open_jobs), DuplicateCandidate.posting_b.in_(open_jobs))).all()
    for key in keys:
        pair = db.get(DuplicateCandidate, tuple(key))  # a merge deletes the pairs of the job it drops
        if pair is None:
            continue
        a, b = db.get(Posting, pair.posting_a), db.get(Posting, pair.posting_b)
        if a is None or b is None or a.embedding is None or b.embedding is None:
            continue
        pair.cosine = cosine(a.embedding, b.embedding)
        translated, same_title = a.language != b.language, a.title_key == b.title_key
        if translated and not same_title:
            continue  # separate jobs of one company are often this similar, so a person decides
        if pair.cosine >= (SAME_TITLE_TRANSLATION if translated else SAME_MEANING):
            merge_postings(db, keep=a, drop=b, rule='embedding', score=pair.cosine)
            merged += 1
    db.flush()
    return {'merged_by_embedding': merged}


def _propose_translations(db) -> None:
    """Same company and city, different language, similar meaning."""
    recent = datetime.now(timezone.utc) - timedelta(days=2)
    for new in db.scalars(select(Posting).where(Posting.first_seen >= recent, Posting.embedding.is_not(None))).all():
        others = db.scalars(select(Posting).where(
            Posting.company_id == new.company_id, Posting.id < new.id, Posting.language != new.language,
            Posting.embedding.is_not(None), Posting.is_open(),
            Posting.id.in_(select(PostingCity.posting_id).where(
                PostingCity.city_id.in_(select(PostingCity.city_id).where(PostingCity.posting_id == new.id))))))
        for other in others:
            if cosine(new.embedding, other.embedding) >= TRANSLATION_MEANING:
                db.execute(insert(DuplicateCandidate).values(
                    posting_a=other.id, posting_b=new.id, text_similarity=similarity(new.minhash, other.minhash))
                    .on_conflict_do_nothing())
    db.flush()
