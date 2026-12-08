from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import select

from hw3.agent.confirmation import (
    ConfirmationConflict,
    cancel_confirmation,
    confirm_ticket,
    propose_ticket,
)
from hw3.agent.history import create_conversation
from hw3.agent.models import TicketConfirmation
from hw3.config import settings
from hw3.database import SessionLocal


PAYLOAD = {
    "service_id": "upload",
    "subject": "Медленная загрузка",
    "description": "Файлы загружаются слишком долго.",
    "priority": "P2",
}


@pytest_asyncio.fixture
async def proposal():
    conversation = await create_conversation("alice")

    result = await propose_ticket(
        "alice",
        conversation,
        PAYLOAD,
    )

    return {
        **result,
        "conversation_id": conversation,
    }


@pytest.mark.asyncio
async def test_proposal(proposal):
    assert proposal["status"] == "pending"
    assert proposal["payload"] == PAYLOAD


@pytest.mark.asyncio
async def test_wrong_user(proposal):
    with pytest.raises(PermissionError):
        await confirm_ticket(
            "boris",
            proposal["conversation_id"],
            proposal["confirmation_id"],
            proposal["payload_hash"],
            settings.token_boris,
        )


@pytest.mark.asyncio
async def test_wrong_payload(proposal):
    with pytest.raises(ConfirmationConflict):
        await confirm_ticket(
            "alice",
            proposal["conversation_id"],
            proposal["confirmation_id"],
            "wrong-hash",
            settings.token_alice,
        )


@pytest.mark.asyncio
async def test_cancelled_confirmation(proposal):
    await cancel_confirmation(
        "alice",
        proposal["confirmation_id"],
    )

    with pytest.raises(ConfirmationConflict):
        await confirm_ticket(
            "alice",
            proposal["conversation_id"],
            proposal["confirmation_id"],
            proposal["payload_hash"],
            settings.token_alice,
        )


@pytest.mark.asyncio
async def test_expired_confirmation(proposal):
    async with SessionLocal() as session:
        async with session.begin():
            record = await session.get(
                TicketConfirmation,
                proposal["confirmation_id"],
            )

            record.expires_at = (
                datetime.now(timezone.utc)
                - timedelta(seconds=1)
            )

    with pytest.raises(ConfirmationConflict):
        await confirm_ticket(
            "alice",
            proposal["conversation_id"],
            proposal["confirmation_id"],
            proposal["payload_hash"],
            settings.token_alice,
        )


@pytest.mark.asyncio
async def test_modified_proposal(proposal):
    modified = await propose_ticket(
        "alice",
        proposal["conversation_id"],
        {
            **PAYLOAD,
            "priority": "P1",
        },
    )

    assert modified["confirmation_id"] != proposal["confirmation_id"]
    assert modified["payload_hash"] != proposal["payload_hash"]

    with pytest.raises(ConfirmationConflict):
        await confirm_ticket(
            "alice",
            proposal["conversation_id"],
            proposal["confirmation_id"],
            proposal["payload_hash"],
            settings.token_alice,
        )


@pytest.mark.asyncio
async def test_confirmation_idempotency(proposal, monkeypatch):
    import httpx

    response = httpx.Response(
        200,
        request=httpx.Request(
            "POST",
            "http://localhost:8001/tickets",
        ),
        json={
            **PAYLOAD,
            "ticket_id": "T-TEST",
            "user_id": "alice",
            "tenant_id": "aurora",
            "status": "open",
        },
    )

    mock = AsyncMock(return_value=response)

    monkeypatch.setattr(
        "httpx.AsyncClient.post",
        mock,
    )

    args = (
        "alice",
        proposal["conversation_id"],
        proposal["confirmation_id"],
        proposal["payload_hash"],
        settings.token_alice,
    )

    first = await confirm_ticket(*args)
    second = await confirm_ticket(*args)

    assert first["ticket_id"] == second["ticket_id"]
    assert first["status"] == "completed"
    assert second["cached"]
    assert mock.await_count == 1

    async with SessionLocal() as session:
        record = await session.scalar(
            select(TicketConfirmation).where(
                TicketConfirmation.confirmation_id
                == proposal["confirmation_id"]
            )
        )

        assert record.status == "completed"
        assert record.ticket_id == "T-TEST"