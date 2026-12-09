from sqlalchemy import text

from hw3.config import settings
from hw3.database import engine
from hw3.agent.vector_store import client, MEMORY_COLLECTION


async def reset_state():
    if (
        settings.database_url
        != "postgresql+asyncpg://nimbus:nimbus_eval@localhost:5433/nimbusdesk_eval"
        or settings.qdrant_url != "http://localhost:6335"
    ):
        raise RuntimeError("Reset is allowed only in evaluation environment")

    async with engine.begin() as connection:
        await connection.execute(text("""
            TRUNCATE TABLE
                ticket_confirmations,
                agent_requests,
                messages,
                conversations,
                memory_facts,
                ticket_idempotency
            RESTART IDENTITY
        """))

        await connection.execute(text("""
            DELETE FROM tickets
            WHERE ticket_id NOT IN ('T100', 'T101', 'T200')
        """))

    if client.collection_exists(MEMORY_COLLECTION):
        client.delete_collection(MEMORY_COLLECTION)

    from hw3.agent.vector_store import init_collection

    init_collection(MEMORY_COLLECTION)