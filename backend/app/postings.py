"""Merging and splitting jobs and companies, used by the pipeline and the web app."""
from datetime import date

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert

from .models import (BronzePosting, Company, CompanyAlias, CompanyOverride, DuplicateCandidate, Posting, PostingCity,
                     PostingDismissal, PostingLanguage, PostingSource)
from .pipeline.clean import clean_text, minhash, parse_location, title_key


def is_newer_ad(posting: Posting, payload: dict) -> bool:
    """A job on another board counts as the later version if it was posted on or after the day the job says. Without dates the later sighting wins."""
    posted = payload.get('date_posted')
    if posted is None:
        return posting.date_posted is None
    return posting.date_posted is None or date.fromisoformat(posted) >= posting.date_posted


def adopt_ad(posting: Posting, payload: dict) -> bool:
    """The latest version of an ad gives title, text and date. True if the text changed, so that the job is read again."""
    if not payload.get('description'):
        return False
    changed = clean_text(payload['description']) != posting.text or payload['title'].strip() != posting.title
    if changed:
        _fill_from(posting, payload)
        posting.certifications_version = None
    if payload.get('date_posted'):
        posting.date_posted = date.fromisoformat(payload['date_posted'])
    return changed


def merge_postings(db, keep: Posting, drop: Posting, rule: str, score: float | None = None) -> None:
    db.execute(update(PostingSource).where(PostingSource.posting_id == drop.id)
               .values(posting_id=keep.id, match_rule=rule, score=score))
    cities = select(keep.id, PostingCity.city_id).where(PostingCity.posting_id == drop.id)
    db.execute(insert(PostingCity).from_select(['posting_id', 'city_id'], cities).on_conflict_do_nothing())
    if rule != 'manual' and drop.text and (drop.date_posted or drop.first_seen.date()) > (keep.date_posted or keep.first_seen.date()):
        keep.title, keep.title_key, keep.text, keep.minhash, keep.date_posted = drop.title, drop.title_key, drop.text, drop.minhash, drop.date_posted
        keep.extracted_version, keep.embedding, keep.certifications_version = None, None, None
    if db.get(PostingDismissal, drop.id) is not None and db.get(PostingDismissal, keep.id) is None:
        db.add(PostingDismissal(posting_id=keep.id))
        db.flush()
    keep.first_seen = min(keep.first_seen, drop.first_seen)
    keep.last_seen = max(keep.last_seen, drop.last_seen)
    if keep.text is None and drop.text:
        keep.text, keep.minhash, keep.extracted_version = drop.text, drop.minhash, None
    db.execute(delete(DuplicateCandidate).where((DuplicateCandidate.posting_a == drop.id)
                                                | (DuplicateCandidate.posting_b == drop.id)))
    db.execute(delete(Posting).where(Posting.id == drop.id))
    require_ad_languages(db, keep.id)
    db.expire_all()


def split_source(db, bronze_id: int) -> bool:
    """Detaches one source so that the next run makes it a job of its own. Needs the raw payload."""
    source, bronze = db.get(PostingSource, bronze_id), db.get(BronzePosting, bronze_id)
    if source is None or bronze.payload is None:
        return False
    siblings = db.scalar(select(func.count()).select_from(PostingSource)
                         .where(PostingSource.posting_id == source.posting_id))
    if siblings < 2:
        return False
    copied = [c for c in Posting.__table__.columns.keys() if c != 'id']
    columns = ', '.join(copied)
    new_id = db.scalar(text(f'INSERT INTO silver_posting ({columns}) SELECT {columns} FROM silver_posting '
                            'WHERE id = :id RETURNING id'), {'id': source.posting_id})
    old_id = source.posting_id
    source.posting_id, source.match_rule, source.score = new_id, 'manual', None
    posting = db.get(Posting, new_id)
    _fill_from(posting, bronze.payload)
    posting.first_seen, posting.last_seen = bronze.first_seen, bronze.last_seen
    db.flush()
    rest = select(func.min(BronzePosting.first_seen), func.max(BronzePosting.last_seen)).join(
        PostingSource, PostingSource.bronze_id == BronzePosting.id).where(PostingSource.posting_id == old_id)
    old = db.get(Posting, old_id)
    old.first_seen, old.last_seen = db.execute(rest).one()
    if old.text is None or old.text == posting.text:
        _give_own_text(db, old, bronze)
    old.extracted_version = old.extracted_version and 0  # read again by the next run, without the language of the other ad
    posting.terms_counted, posting.retired_at = True, None
    db.execute(insert(PostingCity).from_select(
        ['posting_id', 'city_id'], select(new_id, PostingCity.city_id).where(PostingCity.posting_id == old_id)))
    db.add(DuplicateCandidate(posting_a=old_id, posting_b=new_id, text_similarity=1, status='different'))
    return True


def _fill_from(posting: Posting, payload: dict) -> None:
    place = parse_location(payload.get('location'))
    posting.title = payload['title'].strip()
    posting.title_key = title_key(payload['title'], [place['name']] if place else [])
    posting.text = clean_text(payload['description']) if payload.get('description') else None
    posting.minhash = minhash(posting.text) if posting.text else None
    posting.extracted_version, posting.embedding = None, None


def _give_own_text(db, posting: Posting, detached: BronzePosting) -> None:
    """The detached ad supplied the text, so another ad of the job takes over."""
    ads = db.scalars(select(BronzePosting).join(PostingSource, PostingSource.bronze_id == BronzePosting.id)
                     .where(PostingSource.posting_id == posting.id).order_by(BronzePosting.id)).all()
    described = next((ad for ad in ads if ad.payload and ad.payload.get('description')), None)
    if described:
        _fill_from(posting, described.payload)
        return
    own = {language for ad in ads for language in ad.languages or []}
    posting.text, posting.language = None, next(iter(sorted(own)), None)
    db.execute(delete(PostingLanguage).where(PostingLanguage.posting_id == posting.id,
                                             PostingLanguage.language.in_(set(detached.languages or []) - own)))


def merge_companies(db, keep: Company, drop: Company) -> None:
    """The aliases move too, so future postings of both names land on the kept company."""
    db.execute(update(CompanyAlias).where(CompanyAlias.company_id == drop.id).values(company_id=keep.id))
    db.execute(update(Posting).where(Posting.company_id == drop.id).values(company_id=keep.id))
    for field in ('industry', 'industry_source', 'industry_raw', 'size', 'revenue', 'website', 'address', 'description'):
        if getattr(keep, field) is None:
            setattr(keep, field, getattr(drop, field))
    if db.get(CompanyOverride, keep.id) is None:
        db.execute(update(CompanyOverride).where(CompanyOverride.company_id == drop.id).values(company_id=keep.id))
    db.execute(delete(Company).where(Company.id == drop.id))
    db.expire_all()


def require_ad_languages(db, posting_id: int | None = None) -> None:
    """Whoever writes an ad in a language expects at least B2 in it. A job advertised in several languages needs each of them."""
    written = f"""
        WITH written AS (
            SELECT id AS posting_id, language FROM silver_posting WHERE language IS NOT NULL
            UNION SELECT s.posting_id, unnest(b.languages) FROM silver_posting_source s JOIN bronze_posting b ON b.id = s.bronze_id)
        {{}} {'AND w.posting_id = :id' if posting_id else ''}"""
    params = {'id': posting_id} if posting_id else {}
    # "German or English" in an English ad: the choice is made, so the others are optional.
    db.execute(text(written.format("""
        UPDATE posting_language l SET importance = 'preferred' FROM written w JOIN posting_language chosen
        ON chosen.posting_id = w.posting_id AND chosen.language = w.language AND chosen.importance = 'alternative'
        WHERE l.posting_id = w.posting_id AND l.importance = 'alternative' AND l.language <> w.language""")), params)
    db.execute(text(written.format("""
        INSERT INTO posting_language (posting_id, language, level, importance)
        SELECT w.posting_id, w.language, 'B2', 'required' FROM written w WHERE true""") + """
        ON CONFLICT (posting_id, language) DO UPDATE
        SET level = greatest(posting_language.level, 'B2'), importance = 'required'"""), params)
