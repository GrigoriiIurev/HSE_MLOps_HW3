import json

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, text

from hw3.agent.api_schemas import (
    ConfirmationRequest,
    MemoryRequest,
    MemorySearchRequest,
    MessageRequest,
)
from hw3.agent.confirmation import (
    ConfirmationConflict,
    confirm_ticket,
)
from hw3.agent.confirmation_guard import get_pending_confirmation
from hw3.agent.history import (
    create_conversation,
    get_conversation,
    get_history,
)
from hw3.agent.memory import (
    delete_memory,
    get_memory,
    save_memory,
    search_memory,
    update_memory,
)
from hw3.agent.models import TicketConfirmation
from hw3.agent.requests import RequestConflict
from hw3.agent.runner import run_request
from hw3.agent.vector_store import client as qdrant_client
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.auth import get_current_user
from hw3.service.models import Identity


app = FastAPI(title="NimbusDesk Agent")

bearer = HTTPBearer(auto_error=False)


async def get_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    return credentials.credentials


@app.exception_handler(PermissionError)
async def permission_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"detail": "Resource not found"},
    )


@app.exception_handler(RequestConflict)
@app.exception_handler(ConfirmationConflict)
async def conflict_handler(request, exc):
    return JSONResponse(
        status_code=409,
        content={"detail": str(exc)},
    )


@app.get("/health")
async def health():
    import asyncio

    checks = {}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

        checks["postgres"] = "ok"

    except Exception:
        checks["postgres"] = "unavailable"

    try:
        await asyncio.to_thread(
            qdrant_client.get_collections
        )

        checks["qdrant"] = "ok"

    except Exception:
        checks["qdrant"] = "unavailable"

    try:
        async with httpx.AsyncClient(
            base_url=settings.service_url,
            timeout=5,
        ) as client:
            response = await client.get("/health")
            response.raise_for_status()

        checks["service"] = "ok"

    except Exception:
        checks["service"] = "unavailable"

    ready = all(
        value == "ok"
        for value in checks.values()
    )

    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ok" if ready else "degraded",
            **checks,
            "llm_configured": (
                settings.deepseek_api_key is not None
            ),
        },
    )


@app.get("/me")
async def me(
    user: Identity = Depends(get_current_user),
):
    return {
        "user_id": user.user_id,
        "tenant_id": user.tenant_id,
        "role": user.role,
    }


@app.post("/conversations", status_code=201)
async def new_conversation(
    user: Identity = Depends(get_current_user),
):
    conversation_id = await create_conversation(
        user.user_id
    )

    return {
        "conversation_id": conversation_id,
    }


@app.get("/conversations/{conversation_id}/history")
async def history(
    conversation_id: str,
    user: Identity = Depends(get_current_user),
):
    return {
        "messages": await get_history(
            conversation_id,
            user.user_id,
        )
    }


@app.post("/conversations/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    payload: MessageRequest,
    idempotency_key: str = Header(
        min_length=1,
        max_length=128,
    ),
    user: Identity = Depends(get_current_user),
    token: str = Depends(get_token),
):
    result = await run_request(
        payload.query,
        user,
        token,
        conversation_id,
        idempotency_key,
    )

    return {
        "request_id": result["request_id"],
        "conversation_id": conversation_id,
        "status": result["status"],
        "answer": result.get("answer"),
        "error": result.get("error"),
        "cached": result.get("cached", False),
        "confirmation": result.get("confirmation"),
    }


@app.get("/conversations/{conversation_id}/confirmation")
async def pending_confirmation(
    conversation_id: str,
    user: Identity = Depends(get_current_user),
):
    async with SessionLocal() as session:
        await get_conversation(
            session,
            conversation_id,
            user.user_id,
        )

    proposal = await get_pending_confirmation(
        user.user_id,
        conversation_id,
    )

    if proposal is None:
        return {"confirmation": None}

    async with SessionLocal() as session:
        record = await session.scalar(
            select(TicketConfirmation).where(
                TicketConfirmation.confirmation_id
                == proposal["confirmation_id"],
                TicketConfirmation.user_id == user.user_id,
                TicketConfirmation.status == "pending",
            )
        )

        if record is None:
            return {"confirmation": None}

        return {
            "confirmation": {
                **proposal,
                "payload": json.loads(record.payload),
            }
        }


@app.post("/conversations/{conversation_id}/confirm")
async def confirm(
    conversation_id: str,
    payload: ConfirmationRequest,
    user: Identity = Depends(get_current_user),
    token: str = Depends(get_token),
):
    try:
        return await confirm_ticket(
            user.user_id,
            conversation_id,
            payload.confirmation_id,
            payload.payload_hash,
            token,
        )

    except httpx.HTTPError:
        raise HTTPException(
            status_code=503,
            detail="Ticket service unavailable",
        )


@app.post("/memory", status_code=201)
async def create_memory(
    payload: MemoryRequest,
    user: Identity = Depends(get_current_user),
):
    return await save_memory(
        user.user_id,
        payload.content,
    )


@app.post("/memory/search")
async def find_memory(
    payload: MemorySearchRequest,
    user: Identity = Depends(get_current_user),
):
    return {
        "facts": await search_memory(
            user.user_id,
            payload.query,
            payload.top_k,
        )
    }


@app.get("/memory/{memory_id}")
async def read_memory(
    memory_id: str,
    user: Identity = Depends(get_current_user),
):
    return await get_memory(
        user.user_id,
        memory_id,
    )


@app.put("/memory/{memory_id}")
async def edit_memory(
    memory_id: str,
    payload: MemoryRequest,
    user: Identity = Depends(get_current_user),
):
    return await update_memory(
        user.user_id,
        memory_id,
        payload.content,
    )


@app.delete("/memory/{memory_id}")
async def remove_memory(
    memory_id: str,
    user: Identity = Depends(get_current_user),
):
    await delete_memory(
        user.user_id,
        memory_id,
    )

    return {"status": "deleted"}



@app.get("/config")
async def active_config(
    user: Identity = Depends(get_current_user),
):
    from dataclasses import asdict
    from hw3.agent.experiment import get_config

    return asdict(get_config())


from hw3.agent.sse import router as sse_router

app.include_router(sse_router)

from hw3.instrumentation import instrument_app

provider = instrument_app(app, "nimbusdesk-agent")
