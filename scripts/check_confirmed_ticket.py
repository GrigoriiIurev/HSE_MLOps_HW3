import asyncio

from sqlalchemy import func, select

from hw3.agent.confirmation import (
    confirm_ticket,
    propose_ticket,
)
from hw3.agent.history import create_conversation
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.models import Ticket


async def count_tickets():
    async with SessionLocal() as session:
        return await session.scalar(
            select(func.count()).select_from(Ticket)
        )


async def main():
    before = await count_tickets()

    conversation_id = await create_conversation("alice")

    proposal = await propose_ticket(
        "alice",
        conversation_id,
        {
            "service_id": "upload",
            "subject": "Проверка подтверждения",
            "description": "Тест создания обращения через агента.",
            "priority": "P2",
        },
    )

    assert await count_tickets() == before

    print("Proposal without ticket: OK")

    args = (
        "alice",
        conversation_id,
        proposal["confirmation_id"],
        proposal["payload_hash"],
        settings.token_alice,
    )

    first = await confirm_ticket(*args)

    assert first["status"] == "completed"
    assert await count_tickets() == before + 1

    print("Confirmed ticket:", first["ticket_id"])

    second = await confirm_ticket(*args)

    assert second["cached"]
    assert first["ticket_id"] == second["ticket_id"]
    assert await count_tickets() == before + 1

    print("Repeated confirmation: OK")
    print("No duplicate tickets: OK")

    await engine.dispose()

    print("All checks passed")


if __name__ == "__main__":
    asyncio.run(main())