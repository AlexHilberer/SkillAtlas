"""Deletes the raw payload and, unless it is kept forever, the cleaned text of old jobs."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, null, select, update

from ..models import BronzePosting, Posting, TermWeek

RARE_TERM_WEEKS = 8


def purge(db, settings) -> dict:
    now = datetime.now(timezone.utc)
    raw = db.execute(update(BronzePosting).values(payload=null()).where(
        BronzePosting.payload.is_not(None), BronzePosting.last_seen < now - timedelta(days=settings.raw_retention_days)))
    texts = 0
    if settings.text_retention_days > 0:
        texts = db.execute(update(Posting).values(text=None).where(
            Posting.text.is_not(None), Posting.last_seen < now - timedelta(days=settings.text_retention_days))).rowcount
    rare = select(TermWeek.term).group_by(TermWeek.term).having(
        func.sum(TermWeek.postings) == 1, func.max(TermWeek.week) < (now - timedelta(weeks=RARE_TERM_WEEKS)).date())
    db.execute(delete(TermWeek).where(TermWeek.term.in_(rare)))
    return {'raw_deleted': raw.rowcount, 'texts_deleted': texts}
