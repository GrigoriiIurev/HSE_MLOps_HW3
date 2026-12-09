import httpx
import pytest
from sqlalchemy import select

from hw3.agent.confirmation import confirm_ticket, propose_ticket
from hw3.agent.history import create_conversation
from hw3.agent.models import TicketConfirmation
from hw3.config import settings
from hw3.database import SessionLocal
from hw3.service.main import app
from hw3.service.models import Ticket, TicketIdempotency

PAYLOAD = {
    "service_id": "upload",
    "subject": "Recovery",
    "description": "Recover committed write",
    "priority": "P2",
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error_type",
    [httpx.ReadError, httpx.ReadTimeout],
    ids=["lost-response", "timeout-after-commit"],
)
async def test_write_retry_after_commit(error_type, monkeypatch):
    class LostResponse(httpx.ASGITransport):
        async def handle_async_request(self, request):
            response = await super().handle_async_request(request)
            assert response.status_code == 200
            await response.aread()
            await response.aclose()
            raise error_type("Simulated failure after commit", request=request)

    conversation = await create_conversation("alice")
    proposal = await propose_ticket("alice", conversation, PAYLOAD)
    args = (
        "alice",
        conversation,
        proposal["confirmation_id"],
        proposal["payload_hash"],
        settings.token_alice,
    )
    monkeypatch.setattr(
        "hw3.agent.confirmation.fault_transport",
        lambda: {"transport": LostResponse(app=app)},
    )
    with pytest.raises(error_type):
        await confirm_ticket(*args)

    async with SessionLocal() as session:
        confirmation = await session.get(
            TicketConfirmation, proposal["confirmation_id"]
        )
        committed = await session.get(
            TicketIdempotency, ("alice", proposal["confirmation_id"])
        )
        assert confirmation.status == "confirmed"
        assert committed is not None
        original_ticket_id = committed.ticket_id

    monkeypatch.setattr(
        "hw3.agent.confirmation.fault_transport",
        lambda: {"transport": httpx.ASGITransport(app=app)},
    )
    result = await confirm_ticket(*args)
    cached = await confirm_ticket(*args)
    assert result["ticket_id"] == original_ticket_id == cached["ticket_id"]
    assert cached["cached"] is True
    async with SessionLocal() as session:
        tickets = (
            await session.scalars(
                select(Ticket).where(Ticket.ticket_id == original_ticket_id)
            )
        ).all()
        assert len(tickets) == 1

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/tickets",
            json={**PAYLOAD, "priority": "P1"},
            headers={
                "Authorization": f"Bearer {settings.token_alice}",
                "X-Internal-Key": settings.service_internal_key.get_secret_value(),
                "Idempotency-Key": proposal["confirmation_id"],
            },
        )
    assert response.status_code == 409
