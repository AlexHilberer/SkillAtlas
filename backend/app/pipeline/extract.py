"""Reads all signals from the text of jobs that are new or were extracted with an older dictionary."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert

from ..models import DictionaryState, Posting, PostingLanguage, PostingSkill, TermWeek
from ..postings import require_ad_languages
from . import signals
from .clean import detect_language, parse_lines
from .skills import build_matcher, extract_skills, model_skills
from .terms import candidate_terms


def extract(db, ids: list[int] | None = None) -> dict:
    version = db.get(DictionaryState, 1).version
    matcher = build_matcher(db)
    only = Posting.id.in_(ids) if ids is not None else True
    postings = db.scalars(select(Posting).where(Posting.text.is_not(None), only, or_(
        Posting.extracted_version.is_(None), Posting.extracted_version != version))).all()
    weekly: dict[tuple, int] = defaultdict(int)
    for posting in postings:
        lines = parse_lines(posting.text)
        _set_signals(posting, lines)
        db.execute(delete(PostingSkill).where(PostingSkill.posting_id == posting.id))
        skills = extract_skills(lines, matcher)
        if posting.skills_model and (named := model_skills(posting.skills_model, matcher)):
            skills = named
        db.add_all(PostingSkill(posting_id=posting.id, skill_id=skill_id, importance=level, dictionary_version=version)
                   for skill_id, level in skills.items())
        db.execute(delete(PostingLanguage).where(PostingLanguage.posting_id == posting.id))
        db.add_all(PostingLanguage(posting_id=posting.id, language=language, level=level, importance=kind)
                   for language, (level, kind) in signals.languages(lines).items())
        if not posting.terms_counted:
            week = (posting.first_seen - timedelta(days=posting.first_seen.weekday())).date()
            for term in candidate_terms(lines, matcher):
                weekly[term, week] += 1
            posting.terms_counted = True
        posting.extracted_version = version
        db.flush()
        db.expunge(posting)
    for (term, week), count in weekly.items():
        statement = insert(TermWeek).values(term=term, week=week, postings=count)
        db.execute(statement.on_conflict_do_update(
            index_elements=['term', 'week'], set_={'postings': TermWeek.postings + count}))
    db.flush()
    # One job (regrade) touches only its own rows, so it never locks the jobs a processing pass works on.
    for posting_id in ids or [None]:
        require_ad_languages(db, posting_id)
        signals.sync_levels(db, posting_id)
    return {'extracted': len(postings)}


def _set_signals(posting: Posting, lines) -> None:
    text = posting.text
    posting.language = detect_language(text)
    posting.years_min, posting.years_max = signals.years_of_experience(lines)
    if posting.seniority_source not in ('title', 'years', 'manual'):
        if cue := signals.level_from_text(lines):
            posting.seniority, posting.seniority_source, posting.seniority_suggested = cue, 'text', None
        elif posting.seniority_source == 'text':
            posting.seniority = posting.seniority_source = None
    posting.education = signals.education(lines)
    posting.employment_type = signals.employment_type(posting.title, text)
    posting.working_model = signals.working_model(posting.title, text, posting.working_model == 'remote')
    if posting.salary_source in (None, 'text'):
        salary = signals.salary_from_text(text)
        posting.salary_min, posting.salary_max = salary or (None, None)
        posting.salary_source = 'text' if salary else None
