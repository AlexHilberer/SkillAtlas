"""Chat with the skill agent: it proposes dictionary changes, the user confirms them."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..pipeline import skill_agent

router = APIRouter(prefix='/api/skill-agent')
MAX_MESSAGES = 20


class Message(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=2000)


class Chat(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=MAX_MESSAGES)
    posting_id: int | None = None


class Confirm(BaseModel):
    proposals: list[dict] = Field(min_length=1, max_length=50)


@router.post('')
def ask(body: Chat, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.models_enabled:
        raise HTTPException(409, 'no model configured')
    if body.messages[-1].role != 'user':
        raise HTTPException(400, 'the last message must be from the user')
    result = skill_agent.chat(db, settings, [m.model_dump() for m in body.messages], body.posting_id)
    db.commit()
    return result


@router.post('/apply')
def apply(body: Confirm, db: Session = Depends(get_db)):
    try:
        done = skill_agent.apply_confirmed(db, body.proposals)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e)) from None
    db.commit()
    return {'applied': done}
