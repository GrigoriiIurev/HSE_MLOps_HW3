import hashlib
import json
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from hw3.database import SessionLocal, engine
from hw3.service.auth import get_current_user
from hw3.service.internal_auth import require_internal_key
from hw3.service.models import (
    Account,
    Identity,
    ServiceStatus,
    Ticket,
    TicketIdempotency,
)
from hw3.service.schemas import TicketCreate, TicketResponse


app = FastAPI(title="NimbusDesk Service")


@app.get("/health")
async def health():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable",
        ) from exc

    return {
        "status": "ok",
        "postgres": "ok",
    }


@app.get("/me")
async def me(user: Identity = Depends(get_current_user)):
    return {
        "user_id": user.user_id,
        "tenant_id": user.tenant_id,
        "role": user.role,
    }


@app.get("/account")
async def get_account(user: Identity = Depends(get_current_user)):
    async with SessionLocal() as session:
        account = await session.get(Account, user.tenant_id)

    if account is None:
        raise HTTPException(
            status_code=404,
            detail="Account not found",
        )

    return account


@app.get("/status/{service_id}")
async def get_service_status(
    service_id: str,
    user: Identity = Depends(get_current_user),
):
    if service_id not in {"upload", "auth", "search"}:
        raise HTTPException(
            status_code=400,
            detail="Unknown service",
        )

    async with SessionLocal() as session:
        account = await session.get(Account, user.tenant_id)

        if account is None:
            raise HTTPException(
                status_code=404,
                detail="Account not found",
            )

        status = await session.get(
            ServiceStatus,
            (service_id, account.region),
        )

    if status is None:
        raise HTTPException(
            status_code=404,
            detail="Status not found",
        )

    return status


@app.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: str,
    user: Identity = Depends(get_current_user),
):
    async with SessionLocal() as session:
        ticket = await session.get(Ticket, ticket_id)

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    if ticket.tenant_id != user.tenant_id:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    if user.role != "operator" and ticket.user_id != user.user_id:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    return ticket


@app.post(
    "/tickets",
    response_model=TicketResponse,
    dependencies=[Depends(require_internal_key)],
)
async def create_ticket(
    payload: TicketCreate,
    idempotency_key: str = Header(
        min_length=1,
        max_length=128,
    ),
    user: Identity = Depends(get_current_user),
):
    request_json = json.dumps(
        payload.model_dump(),
        sort_keys=True,
        ensure_ascii=False,
    )

    request_hash = hashlib.sha256(
        request_json.encode("utf-8")
    ).hexdigest()

    async with SessionLocal() as session:
        async with session.begin():
            await session.execute(
                select(Identity)
                .where(Identity.user_id == user.user_id)
                .with_for_update()
            )

            previous = await session.get(
                TicketIdempotency,
                (user.user_id, idempotency_key),
            )

            if previous is not None:
                if previous.request_hash != request_hash:
                    raise HTTPException(
                        status_code=409,
                        detail="Idempotency key conflict",
                    )

                return await session.get(
                    Ticket,
                    previous.ticket_id,
                )

            ticket = Ticket(
                ticket_id=f"T-{uuid4().hex}",
                user_id=user.user_id,
                tenant_id=user.tenant_id,
                status="open",
                **payload.model_dump(),
            )

            session.add(ticket)
            await session.flush()

            record = TicketIdempotency(
                user_id=user.user_id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                ticket_id=ticket.ticket_id,
            )

            session.add(record)

        return ticket

from hw3.instrumentation import instrument_app

provider = instrument_app(app, "nimbusdesk-service")
