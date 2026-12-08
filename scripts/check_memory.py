import asyncio

from hw3.agent.memory import (
    delete_memory,
    get_memory,
    rebuild_memory_index,
    save_memory,
    search_memory,
    update_memory,
)
from hw3.database import engine


async def main():
    fact = await save_memory(
        "alice",
        "Предпочитаю получать короткие ответы.",
    )

    memory_id = fact["memory_id"]

    assert fact["version"] == 1

    print("Save memory: OK")

    saved = await get_memory("alice", memory_id)

    assert saved["content"] == fact["content"]

    print("Get memory: OK")

    results = await search_memory(
        "alice",
        "Какие ответы я предпочитаю?",
    )

    assert any(
        item["memory_id"] == memory_id
        for item in results
    )

    print("Semantic search: OK")

    for user_id in ["anton", "olga", "boris"]:
        try:
            await get_memory(user_id, memory_id)
        except PermissionError:
            print(f"Access denied: {user_id}")
        else:
            raise AssertionError("Unauthorized access")

        results = await search_memory(
            user_id,
            "Предпочтения пользователя",
        )

        assert all(
            item["memory_id"] != memory_id
            for item in results
        )

    updated = await update_memory(
        "alice",
        memory_id,
        "Предпочитаю подробные ответы с примерами.",
    )

    assert updated["version"] == 2

    print("Update memory: OK")

    results = await search_memory(
        "alice",
        "Подробные ответы с примерами",
    )

    assert any(
        item["memory_id"] == memory_id
        and item["version"] == 2
        for item in results
    )

    print("Updated memory search: OK")

    count = await rebuild_memory_index()

    print(f"Rebuilt memory facts: {count}")

    results = await search_memory(
        "alice",
        "Предпочтения в ответах",
    )

    assert any(
        item["memory_id"] == memory_id
        for item in results
    )

    print("Index rebuild: OK")

    await delete_memory("alice", memory_id)

    results = await search_memory(
        "alice",
        "Предпочтения в ответах",
    )

    assert all(
        item["memory_id"] != memory_id
        for item in results
    )

    print("Delete memory: OK")

    try:
        await get_memory("alice", memory_id)
    except PermissionError:
        print("Deleted memory unavailable: OK")
    else:
        raise AssertionError("Deleted memory accessible")

    await engine.dispose()

    print("All memory checks passed")


if __name__ == "__main__":
    asyncio.run(main())