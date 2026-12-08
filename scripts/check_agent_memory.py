import asyncio
from uuid import uuid4

from hw3.agent.history import create_conversation
from hw3.agent.memory import (
    delete_memory,
    save_memory,
    update_memory,
)
from hw3.agent.runner import run_request
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.service.models import Identity


async def main():
    async with SessionLocal() as session:
        alice = await session.get(Identity, "alice")
        boris = await session.get(Identity, "boris")

    fact = await save_memory(
        "alice",
        "Мой предпочтительный формат отчётов — CSV.",
    )

    memory_id = fact["memory_id"]

    async def ask(user, token):
        conversation_id = await create_conversation(
            user.user_id
        )

        response = await run_request(
            "Какой формат отчётов я предпочитаю?",
            user,
            token,
            conversation_id,
            uuid4().hex,
        )

        print("User:", user.user_id)
        print("Answer:", response["answer"])
        print("Memory facts:", response.get("memory_facts"))
        print("Status:", response["status"])
        print("-" * 60)

    try:
        await ask(alice, settings.token_alice)

        await ask(boris, settings.token_boris)

        await update_memory(
            "alice",
            memory_id,
            "Мой предпочтительный формат отчётов — PDF.",
        )

        await ask(alice, settings.token_alice)

        await delete_memory("alice", memory_id)

        await ask(alice, settings.token_alice)

    finally:
        try:
            await delete_memory("alice", memory_id)
        except PermissionError:
            pass

        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())