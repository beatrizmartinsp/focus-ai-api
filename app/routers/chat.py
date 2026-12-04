from fastapi import APIRouter, HTTPException
from sqlmodel import select

from app.db import SessionDep
from app.models.chat import (
    ChatMessage,
    ChatMessageCreate,
    ChatMessageRead,
    ChatReply,
    ChatSession,
    ChatSessionCreate,
    ChatSessionRead,
)
from app.services.assistant import run_turn, text_of

router = APIRouter(prefix="/chat", tags=["chat"])


def _get_session_or_404(session_id: int, db) -> ChatSession:
    chat = db.get(ChatSession, session_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Sessão não encontrada")
    return chat


def _load_messages(session_id: int, db) -> list[ChatMessage]:
    return db.exec(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.id)
    ).all()


def _visible(messages: list[ChatMessage]) -> list[ChatMessageRead]:
    """Só o que o utilizador vê: texto do utilizador e do assistente (sem ferramentas)."""
    out = []
    for m in messages:
        text = text_of(m.content)
        if text:
            out.append(ChatMessageRead(role=m.role, text=text, created_at=m.created_at))
    return out


@router.post("/sessions", response_model=ChatSessionRead, status_code=201)
def create_session(data: ChatSessionCreate, db: SessionDep):
    chat = ChatSession(title=data.title)
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return chat


@router.get("/sessions", response_model=list[ChatSessionRead])
def list_sessions(db: SessionDep):
    return db.exec(select(ChatSession).order_by(ChatSession.created_at.desc())).all()


@router.get("/sessions/{session_id}/messages", response_model=list[ChatMessageRead])
def get_messages(session_id: int, db: SessionDep):
    _get_session_or_404(session_id, db)
    return _visible(_load_messages(session_id, db))


@router.post("/sessions/{session_id}/messages", response_model=ChatReply)
async def send_message(session_id: int, data: ChatMessageCreate, db: SessionDep):
    chat = _get_session_or_404(session_id, db)
    stored = _load_messages(session_id, db)
    history = [m.content for m in stored]

    new_messages = await run_turn(history, data.content, db)

    # Guarda o turno inteiro de uma vez (só se correu bem).
    saved = [ChatMessage(session_id=session_id, role=m["role"], content=m) for m in new_messages]
    db.add_all(saved)
    if not chat.title:
        chat.title = data.content[:80]
        db.add(chat)
    db.commit()
    for m in saved:
        db.refresh(m)

    return ChatReply(reply=text_of(new_messages[-1]), messages=_visible(saved))


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, db: SessionDep):
    chat = _get_session_or_404(session_id, db)
    for m in _load_messages(session_id, db):
        db.delete(m)
    db.delete(chat)
    db.commit()
