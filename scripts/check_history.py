import asyncio

from hw3.agent.history import (
    create_conversation,
    get_history,
    save_exchange,
)
from hw3.database import engine


async def main():
    conversation_id = await create_conversation("alice")

    print("Conversation ID:", conversation_id)

    await save_exchange(
        conversation_id,
        "alice",
        "Какой тариф у моей организации?",
        "Ваша организация использует тариф Team.",
    )

    await save_exchange(
        conversation_id,
        "alice",
        "Какой максимальный размер файла?",
        "1024 МиБ.",
    )

    history = await get_history(conversation_id, "alice")

    for message in history:
        print(f"{message['role']}: {message['content']}")

    assert len(history) == 4

    for user_id in ["anton", "olga", "boris"]:
        try:
            await get_history(conversation_id, user_id)
        except PermissionError:
            print(f"Access denied: {user_id}")
        else:
            raise AssertionError("Unauthorized access")

    await engine.dispose()

    print("History test passed")


if __name__ == "__main__":
    asyncio.run(main())