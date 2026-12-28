"""Sends one job through the processing again: rules, then the model if it is configured. Values set by hand stay."""
from sqlalchemy import delete

from .models import Posting, PostingCertification, PostingResponsibility, TitleDecision
from .pipeline import signals
from .pipeline.certify import ask_certifications, certify
from .pipeline.embed import embed_new
from .pipeline.extract import extract
from .pipeline.judge import Tokens, _judge_job_types, _judge_levels, _judge_skills, _judge_titles, _settle_obvious_titles

KEPT_LEVELS, MODEL_LEVELS = ('title', 'manual'), ('llm', 'suggested')


def regrade(db, settings, posting_id: int) -> dict:
    """Without a model, what the model decided stays, because nothing could replace it."""
    with_model = settings.models_enabled
    posting = db.get(Posting, posting_id)
    title_keys = [posting.title_key]  # extract detaches the posting
    posting.extracted_version = posting.certifications_version = None
    if posting.seniority_source not in KEPT_LEVELS + (() if with_model else MODEL_LEVELS):
        posting.seniority = signals.seniority(posting.title)
        posting.seniority_source, posting.seniority_suggested = 'title' if posting.seniority else None, None
    posting.job_type = posting.job_type_model if posting.job_type_model and not with_model else signals.job_type(posting.title)
    # The verdict belongs to the title, so it is decided again for every job with this title.
    db.execute(delete(TitleDecision).where(TitleDecision.title_key == posting.title_key,
                                           TitleDecision.decided_by.in_(('rule', 'llm') if with_model else ('rule',))))
    if with_model:
        posting.embedding, posting.certifications_asked, posting.requirements_asked = None, False, False
        posting.seniority_model, posting.level_asked = None, False
        posting.job_type_model, posting.job_type_asked, posting.skills_model = None, False, None
        db.execute(delete(PostingCertification).where(PostingCertification.posting_id == posting_id, PostingCertification.source == 'llm'))
        db.execute(delete(PostingResponsibility).where(PostingResponsibility.posting_id == posting_id))
    db.flush()
    ids = [posting_id]
    extract(db, ids)
    certify(db, ids)
    _settle_obvious_titles(db, title_keys)
    db.commit()  # no row stays locked while the model answers
    tokens = 0
    if with_model:
        _, tokens = embed_new(db, settings, ids)
        usage, counts = Tokens(), {'titles_off_topic': 0, 'titles_to_review': 0, 'levels_inferred': 0, 'levels_to_review': 0}
        _judge_titles(db, settings, usage, counts, title_keys)
        _judge_job_types(db, settings, usage, ids)
        _judge_levels(db, settings, usage, counts, ids)
        _judge_skills(db, settings, usage, ids)
        ask_certifications(db, settings, usage, ids)
        tokens += usage.spent
    db.flush()
    return {'model': with_model, 'tokens': tokens}
