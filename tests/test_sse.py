import asyncio
import json
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select

from hw3.agent.history import create_conversation, get_history
from hw3.agent.main import app
from hw3.agent.models import AgentRequest
from hw3.agent.sse import event_stream
from hw3.config import settings
from hw3.database import SessionLocal
from hw3.service.models import Identity


@pytest_asyncio.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest_asyncio.fixture
async def user():
    async with SessionLocal() as session:
        return await session.get(Identity, "alice")


def headers(key=None):
    return {
        "Authorization": f"Bearer {settings.token_alice}",
        "Idempotency-Key": key or uuid4().hex,
    }


def parse_events(text):
    events = []

    for block in text.strip().split("\n\n"):
        lines = block.splitlines()

        if len(lines) == 2:
            events.append({
                "event": lines[0].removeprefix("event: "),
                "data": json.loads(
                    lines[1].removeprefix("data: ")
                ),
            })

    return events


async def fake_agent(*args, emit=None):
    await emit(
        "tool_start",
        {"name": "get_account"},
    )

    await emit(
        "tool_end",
        {
            "name": "get_account",
            "success": True,
        },
    )

    await emit(
        "delta",
        {"content": "Ваш тариф"},
    )

    await emit(
        "delta",
        {"content": " — Team."},
    )

    return {
        "status": "completed",
        "answer": "Ваш тариф — Team.",
        "llm_calls": 2,
        "tool_calls": 1,
        "input_tokens": 100,
        "output_tokens": 10,
    }


@pytest.mark.asyncio
async def test_stream_events(client, monkeypatch):
    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        fake_agent,
    )

    conversation = await create_conversation("alice")

    response = await client.post(
        f"/conversations/{conversation}/stream",
        json={"query": "Какой тариф?"},
        headers=headers(),
    )

    assert response.status_code == 200

    assert response.headers["content-type"].startswith(
        "text/event-stream"
    )

    events = parse_events(response.text)

    assert [event["event"] for event in events] == [
        "start",
        "tool_start",
        "tool_end",
        "delta",
        "delta",
        "done",
    ]

    answer = "".join(
        event["data"]["content"]
        for event in events
        if event["event"] == "delta"
    )

    done = events[-1]["data"]

    assert answer == "Ваш тариф — Team."
    assert done["answer"] == answer
    assert done["status"] == "completed"
    assert done["ttft"] is not None
    assert 0 <= done["ttft"] <= done["latency"]

    history = await get_history(
        conversation,
        "alice",
    )

    assert len(history) == 2


@pytest.mark.asyncio
async def test_stream_idempotency(client, monkeypatch):
    calls = 0

    async def counted_agent(*args, emit=None):
        nonlocal calls
        calls += 1

        return await fake_agent(
            *args,
            emit=emit,
        )

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        counted_agent,
    )

    conversation = await create_conversation("alice")
    request_headers = headers()

    url = f"/conversations/{conversation}/stream"

    first = await client.post(
        url,
        json={"query": "Какой тариф?"},
        headers=request_headers,
    )

    second = await client.post(
        url,
        json={"query": "Какой тариф?"},
        headers=request_headers,
    )

    first_done = parse_events(first.text)[-1]["data"]
    second_done = parse_events(second.text)[-1]["data"]

    assert first_done["status"] == "completed"
    assert second_done["status"] == "completed"
    assert second_done["cached"]
    assert calls == 1

    assert (
        first_done["request_id"]
        == second_done["request_id"]
    )


@pytest.mark.asyncio
async def test_stream_unauthorized(client):
    conversation = await create_conversation("alice")

    response = await client.post(
        f"/conversations/{conversation}/stream",
        json={"query": "Какой тариф?"},
        headers={"Idempotency-Key": uuid4().hex},
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_stream_access(client):
    conversation = await create_conversation("alice")

    response = await client.post(
        f"/conversations/{conversation}/stream",
        json={"query": "Какой тариф?"},
        headers={
            "Authorization": f"Bearer {settings.token_boris}",
            "Idempotency-Key": uuid4().hex,
        },
    )

    events = parse_events(response.text)

    assert events[-1]["data"]["status"] == "rejected"

    assert not any(
        event["event"] == "delta"
        for event in events
    )


@pytest.mark.asyncio
async def test_stream_failure(client, monkeypatch):
    async def failed_agent(*args, emit=None):
        await emit(
            "delta",
            {"content": "Незавершённый ответ"},
        )

        raise RuntimeError("Simulated failure")

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        failed_agent,
    )

    conversation = await create_conversation("alice")

    response = await client.post(
        f"/conversations/{conversation}/stream",
        json={"query": "Какой тариф?"},
        headers=headers(),
    )

    events = parse_events(response.text)

    assert events[-1]["data"]["status"] == "failed"

    assert any(
        event["event"] == "error"
        for event in events
    )

    assert await get_history(conversation, "alice") == []


@pytest.mark.asyncio
async def test_stream_cancellation(user, monkeypatch):
    cancelled = asyncio.Event()

    async def slow_agent(*args, emit=None):
        try:
            await emit(
                "delta",
                {"content": "Незавершённый ответ"},
            )

            await asyncio.sleep(60)

        finally:
            cancelled.set()

    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        slow_agent,
    )

    conversation = await create_conversation("alice")
    key = uuid4().hex

    stream = event_stream(
        "Какой тариф?",
        user,
        settings.token_alice,
        conversation,
        key,
    )

    try:
        first = await asyncio.wait_for(
            anext(stream),
            timeout=5,
        )

        assert "event: start" in first

        second = await asyncio.wait_for(
            anext(stream),
            timeout=5,
        )

        assert "event: delta" in second

    finally:
        await asyncio.wait_for(
            stream.aclose(),
            timeout=5,
        )

    assert cancelled.is_set()

    async with SessionLocal() as session:
        request = await session.scalar(
            select(AgentRequest).where(
                AgentRequest.conversation_id == conversation,
                AgentRequest.idempotency_key == key,
            )
        )

    assert request.status == "cancelled"

    assert await get_history(conversation, "alice") == []