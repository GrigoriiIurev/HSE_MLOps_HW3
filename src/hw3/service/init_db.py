import asyncio

from hw3.agent.models import (
    AgentRequest,
    Conversation,
    MemoryFact,
    Message,
    TicketConfirmation,
)
from hw3.database import engine
from hw3.service.models import Base


async def main():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    await engine.dispose()

    print("Database tables created successfully")


if __name__ == "__main__":
    asyncio.run(main())