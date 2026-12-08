"""Question answering over papers + saved conversation history."""

import json
import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import accessible_profile_ids, ensure_profile_access, get_current_user
from app.models import Conversation, Message, User
from app.rag.pipeline import answer_question
from app.schemas import AskIn, AskOut, ConversationOut, MessageOut, Source

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/chat", tags=["chat"])


def _own_conversation(conv_id: int, user: User, db: Session) -> Conversation:
    conv = db.get(Conversation, conv_id)
    if not conv or conv.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.post("/ask", response_model=AskOut)
def ask(body: AskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.profile_id is not None:
        ensure_profile_access(user, body.profile_id, db)
        profile_ids = [body.profile_id]
    else:
        profile_ids = accessible_profile_ids(user, db)
    if not profile_ids:
        raise HTTPException(403, "You are not assigned to any profile yet. Ask an admin to grant access.")

    if body.conversation_id:
        conv = _own_conversation(body.conversation_id, user, db)
    else:
        conv = Conversation(user_id=user.id, profile_id=body.profile_id, title=body.question[:80])
        db.add(conv)
        db.flush()

    history = [{"role": m.role, "content": m.content} for m in conv.messages]

    try:
        answer, hits = answer_question(body.question, profile_ids, body.document_ids, history, body.top_k)
    except httpx.HTTPError as e:
        log.exception("LLM call failed")
        db.rollback()
        raise HTTPException(502, f"Language model request failed: {e}") from e

    sources = [
        Source(document_id=h.document_id, title=h.title, page=h.page, snippet=h.text[:400], score=h.score) for h in hits
    ]
    db.add(Message(conversation_id=conv.id, role="user", content=body.question))
    db.add(
        Message(
            conversation_id=conv.id,
            role="assistant",
            content=answer,
            sources_json=json.dumps([s.model_dump() for s in sources]),
        )
    )
    db.commit()
    return AskOut(answer=answer, sources=sources, conversation_id=conv.id)


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.created_at.desc()).all()


@router.get("/conversations/{conv_id}", response_model=list[MessageOut])
def get_conversation(conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = _own_conversation(conv_id, user, db)
    return [
        MessageOut(
            role=m.role,
            content=m.content,
            sources=[Source(**s) for s in json.loads(m.sources_json or "[]")],
            created_at=m.created_at,
        )
        for m in conv.messages
    ]


@router.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own_conversation(conv_id, user, db))
    db.commit()
