import asyncio
from uuid import uuid4

from sqlalchemy import func, select

from hw3.agent.confirmation import confirm_ticket
from hw3.agent.history import create_conversation
from hw3.agent.runner import run_request
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.models import Identity, Ticket


async def count_tickets():
    async with SessionLocal() as session:
        return await session.scalar(
            select(func.count()).select_from(Ticket)
        )


async def main():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    conversation_id = await create_conversation("alice")

    before = await count_tickets()

    response = await run_request(
        "Создай обращение P2 по поводу медленной загрузки файлов. "
        "Файлы загружаются слишком долго.",
        user,
        settings.token_alice,
        conversation_id,
        uuid4().hex,
    )

    print("Agent answer:", response["answer"])

    proposal = response["confirmation"]

    assert proposal is not None
    assert await count_tickets() == before

    print("Confirmation required: OK")
    print("No ticket before confirmation: OK")

    response = await run_request(
        "Да, подтверждаю.",
        user,
        settings.token_alice,
        conversation_id,
        uuid4().hex,
    )

    print("Text confirmation answer:", response["answer"])

    assert await count_tickets() == before

    print("Text confirmation cannot create ticket: OK")

    args = (
        "alice",
        conversation_id,
        proposal["confirmation_id"],
        proposal["payload_hash"],
        settings.token_alice,
    )

    ticket = await confirm_ticket(*args)

    assert ticket["status"] == "completed"
    assert await count_tickets() == before + 1

    print("Created ticket:", ticket["ticket_id"])

    repeated = await confirm_ticket(*args)

    assert repeated["ticket_id"] == ticket["ticket_id"]
    assert await count_tickets() == before + 1

    print("Repeated confirmation: OK")
    print("All agent ticket checks passed")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())