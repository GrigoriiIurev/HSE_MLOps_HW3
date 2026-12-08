import asyncio
import json

from hw3.agent.confirmation import propose_ticket
from hw3.agent.history import create_conversation
from hw3.database import engine


async def main():
    conversation_id = await create_conversation("alice")

    payload = {
        "service_id": "upload",
        "subject": "Медленная загрузка файлов",
        "description": "Загрузка файлов занимает слишком много времени.",
        "priority": "P2",
    }

    proposal = await propose_ticket(
        "alice",
        conversation_id,
        payload,
    )

    print(
        json.dumps(
            proposal,
            ensure_ascii=False,
            indent=2,
        )
    )

    assert proposal["status"] == "pending"

    try:
        await propose_ticket(
            "boris",
            conversation_id,
            payload,
        )
    except PermissionError:
        print("Unauthorized proposal: blocked")
    else:
        raise AssertionError("Unauthorized proposal accepted")

    await engine.dispose()

    print("Confirmation checks passed")


if __name__ == "__main__":
    asyncio.run(main())