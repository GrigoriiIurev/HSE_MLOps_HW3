from sqlalchemy import ForeignKey, ForeignKeyConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    tenant_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    plan: Mapped[str]
    region: Mapped[str]
    storage_used_gib: Mapped[int]
    storage_limit_gib: Mapped[int]


class Identity(Base):
    __tablename__ = "identities"

    user_id: Mapped[str] = mapped_column(primary_key=True)
    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.tenant_id")
    )
    role: Mapped[str]


class ServiceStatus(Base):
    __tablename__ = "service_statuses"

    service_id: Mapped[str] = mapped_column(primary_key=True)
    region: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str]
    incident_id: Mapped[str | None]
    description: Mapped[str]


class Ticket(Base):
    __tablename__ = "tickets"

    ticket_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("identities.user_id")
    )
    tenant_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.tenant_id")
    )
    service_id: Mapped[str]
    subject: Mapped[str]
    description: Mapped[str]
    priority: Mapped[str]
    status: Mapped[str]


class TicketIdempotency(Base):
    __tablename__ = "ticket_idempotency"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("identities.user_id"),
        primary_key=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        primary_key=True,
    )

    request_hash: Mapped[str]

    ticket_id: Mapped[str] = mapped_column(
        ForeignKey("tickets.ticket_id")
    )