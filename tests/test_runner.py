from hw3.config import settings

import asyncio
from unittest.mock import AsyncMock

import pytest

from hw3.agent.history import create_conversation, get_history
from hw3.agent.requests import RequestConflict
from hw3.agent.runner import run_request
from hw3.service.models import Identity


@pytest.fixture
def user():
    return Identity(
        user_id="alice",
        tenant_id="aurora",
        role="user",
    )


@pytest.mark.asyncio
async def test_idempotency(monkeypatch, user):
    mock = AsyncMock(
        return_value={
            "status": "completed",
            "answer": "Ваш тариф — Team.",
        }
    )

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        mock,
    )

    conversation = await create_conversation("alice")

    first = await run_request(
        "Какой тариф?",
        user,
        settings.token_alice,
        conversation,
        "key-1",
    )

    second = await run_request(
        "Какой тариф?",
        user,
        settings.token_alice,
        conversation,
        "key-1",
    )

    assert not first["cached"]
    assert second["cached"]
    assert first["request_id"] == second["request_id"]
    assert first["answer"] == second["answer"]
    assert mock.await_count == 1

    history = await get_history(conversation, "alice")

    assert len(history) == 2


@pytest.mark.asyncio
async def test_payload_conflict(monkeypatch, user):
    mock = AsyncMock(
        return_value={
            "status": "completed",
            "answer": "Team",
        }
    )

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        mock,
    )

    conversation = await create_conversation("alice")

    await run_request(
        "Первый запрос",
        user,
        settings.token_alice,
        conversation,
        "key-1",
    )

    with pytest.raises(RequestConflict):
        await run_request(
            "Другой запрос",
            user,
            settings.token_alice,
            conversation,
            "key-1",
        )

    assert mock.await_count == 1


@pytest.mark.asyncio
async def test_same_conversation(monkeypatch, user):
    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_agent(*args):
        started.set()
        await release.wait()

        return {
            "status": "completed",
            "answer": "Team",
        }

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        fake_agent,
    )

    conversation = await create_conversation("alice")

    first = asyncio.create_task(
        run_request(
            "Первый запрос",
            user,
            settings.token_alice,
            conversation,
            "key-1",
        )
    )

    try:
        await asyncio.wait_for(started.wait(), timeout=5)

        with pytest.raises(RequestConflict):
            await run_request(
                "Второй запрос",
                user,
                settings.token_alice,
                conversation,
                "key-2",
            )

    finally:
        release.set()
        await first


@pytest.mark.asyncio
async def test_parallel_conversations(monkeypatch, user):
    both_started = asyncio.Event()
    count = 0

    async def fake_agent(*args):
        nonlocal count

        count += 1

        if count == 2:
            both_started.set()

        await asyncio.wait_for(
            both_started.wait(),
            timeout=5,
        )

        return {
            "status": "completed",
            "answer": "Team",
        }

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        fake_agent,
    )

    first = await create_conversation("alice")
    second = await create_conversation("alice")

    results = await asyncio.gather(
        run_request(
            "Первый запрос",
            user,
            settings.token_alice,
            first,
            "key-1",
        ),
        run_request(
            "Второй запрос",
            user,
            settings.token_alice,
            second,
            "key-1",
        ),
    )

    assert count == 2
    assert all(
        result["status"] == "completed"
        for result in results
    )


@pytest.mark.asyncio
async def test_failed_request(monkeypatch, user):
    mock = AsyncMock(
        side_effect=RuntimeError("Simulated failure")
    )

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        mock,
    )

    conversation = await create_conversation("alice")

    response = await run_request(
        "Какой тариф?",
        user,
        settings.token_alice,
        conversation,
        "key-1",
    )

    assert response["status"] == "failed"

    history = await get_history(conversation, "alice")

    assert history == []


@pytest.mark.asyncio
async def test_timeout(monkeypatch, user):
    async def fake_agent(*args):
        await asyncio.sleep(10)

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        fake_agent,
    )

    monkeypatch.setattr(
        "hw3.agent.runner.REQUEST_TIMEOUT",
        0.1,
    )

    conversation = await create_conversation("alice")

    response = await run_request(
        "Какой тариф?",
        user,
        settings.token_alice,
        conversation,
        "key-1",
    )

    assert response["status"] == "failed"
    assert response["error"] == "Request timeout"

    history = await get_history(conversation, "alice")

    assert history == []