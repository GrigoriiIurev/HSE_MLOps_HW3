import asyncio

import pytest
import pytest_asyncio

from hw3.agent.memory import (
    delete_memory,
    get_memory,
    index_fact,
    save_memory,
    search_memory,
    update_memory,
)
from hw3.agent.vector_store import MEMORY_COLLECTION, client


@pytest_asyncio.fixture
async def fact():
    record = await save_memory(
        "alice",
        "Предпочитаю получать отчёты в формате CSV.",
    )

    yield record

    try:
        await delete_memory("alice", record["memory_id"])
    except PermissionError:
        pass

    await asyncio.to_thread(
        client.delete,
        collection_name=MEMORY_COLLECTION,
        points_selector=[record["memory_id"]],
        wait=True,
    )


@pytest.mark.asyncio
async def test_save_and_get(fact):
    result = await get_memory("alice", fact["memory_id"])

    assert result["content"] == fact["content"]
    assert result["version"] == 1


@pytest.mark.asyncio
async def test_semantic_search(fact):
    results = await search_memory(
        "alice",
        "В каком формате я предпочитаю отчёты?",
    )

    assert any(
        item["memory_id"] == fact["memory_id"]
        for item in results
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("user_id", ["anton", "olga", "boris"])
async def test_memory_access(fact, user_id):
    memory_id = fact["memory_id"]

    with pytest.raises(PermissionError):
        await get_memory(user_id, memory_id)

    with pytest.raises(PermissionError):
        await update_memory(user_id, memory_id, "Другой факт")

    with pytest.raises(PermissionError):
        await delete_memory(user_id, memory_id)

    results = await search_memory(
        user_id,
        "Предпочтительный формат отчётов",
    )

    assert all(
        item["memory_id"] != memory_id
        for item in results
    )


@pytest.mark.asyncio
async def test_stale_memory_version(fact):
    memory_id = fact["memory_id"]

    updated = await update_memory(
        "alice",
        memory_id,
        "Предпочитаю отчёты в формате PDF.",
    )

    assert updated["version"] == 2

    await asyncio.to_thread(index_fact, fact)

    results = await search_memory(
        "alice",
        "Отчёты в формате CSV",
    )

    assert all(
        item["memory_id"] != memory_id
        for item in results
    )

    actual = await get_memory("alice", memory_id)

    assert actual["version"] == 2
    assert "PDF" in actual["content"]


@pytest.mark.asyncio
async def test_deleted_memory_in_index(fact):
    memory_id = fact["memory_id"]

    await delete_memory("alice", memory_id)

    await asyncio.to_thread(index_fact, fact)

    results = await search_memory(
        "alice",
        "Отчёты в формате CSV",
    )

    assert all(
        item["memory_id"] != memory_id
        for item in results
    )

    with pytest.raises(PermissionError):
        await get_memory("alice", memory_id)