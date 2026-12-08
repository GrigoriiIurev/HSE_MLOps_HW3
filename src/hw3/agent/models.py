from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from hw3.service.models import Base


class Conversation(Base):
    __tablename__ = "conversations"

    conversation_id: Mapped[str] = mapped_column(primary_key=True)

    user_id: Mapped[str] = mapped_column(
        ForeignKey("identities.user_id"),
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class Message(Base):
    __tablename__ = "messages"

    message_id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.conversation_id"),
        index=True,
    )

    role: Mapped[str]
    content: Mapped[str]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class AgentRequest(Base):
    __tablename__ = "agent_requests"

    __table_args__ = (
        Index(
            "uq_agent_request_key",
            "conversation_id",
            "idempotency_key",
            unique=True,
        ),
        Index(
            "uq_agent_running_request",
            "conversation_id",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
    )

    request_id: Mapped[str] = mapped_column(primary_key=True)

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.conversation_id"),
        index=True,
    )

    idempotency_key: Mapped[str]
    request_hash: Mapped[str]
    config_version: Mapped[str]
    status: Mapped[str]

    answer: Mapped[str | None]
    error: Mapped[str | None]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )


class MemoryFact(Base):
    __tablename__ = "memory_facts"

    memory_id: Mapped[str] = mapped_column(primary_key=True)

    user_id: Mapped[str] = mapped_column(
        ForeignKey("identities.user_id"),
        index=True,
    )

    content: Mapped[str]

    version: Mapped[int] = mapped_column(default=1)

    deleted: Mapped[bool] = mapped_column(default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class TicketConfirmation(Base):
    __tablename__ = "ticket_confirmations"

    confirmation_id: Mapped[str] = mapped_column(primary_key=True)

    user_id: Mapped[str] = mapped_column(
        ForeignKey("identities.user_id"),
        index=True,
    )

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.conversation_id"),
        index=True,
    )

    payload: Mapped[str]
    payload_hash: Mapped[str]

    status: Mapped[str]

    ticket_id: Mapped[str | None]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
    )

    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )