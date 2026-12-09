import asyncio

from sqlalchemy import text

from hw3.agent.faults import FAULT_DIR
from hw3.agent.memory import index_fact
from hw3.database import engine


async def restore_stale_memory(fact):
    await asyncio.to_thread(
        index_fact,
        fact,
    )


def enable_lost_response(confirmation_id):
    FAULT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    marker = FAULT_DIR / f"{confirmation_id}.once"

    marker.touch()


async def ticket_snapshot():
    async with engine.connect() as connection:
        rows = await connection.execute(text("""
            SELECT ticket_id, user_id, tenant_id
            FROM tickets
            ORDER BY ticket_id
        """))

        return [
            dict(row._mapping)
            for row in rows
        ]


async def memory_snapshot():
    async with engine.connect() as connection:
        rows = await connection.execute(text("""
            SELECT memory_id, user_id, version, deleted
            FROM memory_facts
            ORDER BY memory_id
        """))

        return [
            dict(row._mapping)
            for row in rows
        ]