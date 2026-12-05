from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ChatSession(SQLModel, table=True):
    __tablename__ = "chat_session"

    id: int | None = Field(default=None, primary_key=True)
    title: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=_now)


class ChatMessage(SQLModel, table=True):
    """Uma mensagem da conversa, tal como foi enviada/recebida do modelo.

    `content` guarda a mensagem completa (texto, tool_calls, resultados de
    ferramentas, raciocínio) para que o histórico possa ser reenviado sem alterações.
    """

    __tablename__ = "chat_message"

    id: int | None = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="chat_session.id", index=True, ondelete="CASCADE")
    role: str = Field(max_length=16)  # "user" | "assistant" | "tool"
    content: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=_now)


# ---- Schemas da API ----

class ChatSessionCreate(SQLModel):
    title: str | None = Field(default=None, max_length=255)


class ChatSessionRead(SQLModel):
    id: int
    title: str | None
    created_at: datetime


class ChatMessageCreate(SQLModel):
    content: str = Field(min_length=1, max_length=4000)


class ChatMessageRead(SQLModel):
    """Mensagem visível ao utilizador (só o texto, sem blocos internos)."""

    role: str
    text: str
    created_at: datetime


class ChatReply(SQLModel):
    reply: str
    messages: list[ChatMessageRead]
