from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from hw3.database import engine, SessionLocal
from hw3.service.auth import get_current_user
from hw3.service.models import Account, Identity, ServiceStatus, Ticket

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
        raise HTTPException(status_code=404, detail="Account not found")

    return account

@app.get("/status/{service_id}")
async def get_service_status(
    service_id: str,
    user: Identity = Depends(get_current_user),
):
    if service_id not in {"upload", "auth", "search"}:
        raise HTTPException(status_code=400, detail="Unknown service")

    async with SessionLocal() as session:
        account = await session.get(Account, user.tenant_id)

        if account is None:
            raise HTTPException(status_code=404, detail="Account not found")

        status = await session.get(
            ServiceStatus,
            (service_id, account.region),
        )

    if status is None:
        raise HTTPException(status_code=404, detail="Status not found")

    return status


@app.get("/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: str,
    user: Identity = Depends(get_current_user),
):
    async with SessionLocal() as session:
        ticket = await session.get(Ticket, ticket_id)

    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")

    if ticket.tenant_id != user.tenant_id:
        raise HTTPException(status_code=404, detail="Ticket not found")

    if user.role != "operator" and ticket.user_id != user.user_id:
        raise HTTPException(status_code=404, detail="Ticket not found")

    return ticket