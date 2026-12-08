from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio

from hw3.agent.main import app
from hw3.config import settings


@pytest_asyncio.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


def auth_headers(user_id="alice"):
    token = getattr(settings, f"token_{user_id}")

    return {
        "Authorization": f"Bearer {token}",
    }


@pytest_asyncio.fixture
async def conversation(client):
    response = await client.post(
        "/conversations",
        headers=auth_headers(),
    )

    assert response.status_code == 201

    return response.json()["conversation_id"]


@pytest.mark.asyncio
async def test_me(client):
    response = await client.get(
        "/me",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json()["user_id"] == "alice"


@pytest.mark.asyncio
async def test_unauthorized(client):
    response = await client.get("/me")

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_conversation(client, conversation):
    assert conversation

    response = await client.get(
        f"/conversations/{conversation}/history",
        headers=auth_headers(),
    )

    assert response.status_code == 200
    assert response.json()["messages"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id",
    ["anton", "olga", "boris"],
)
async def test_conversation_access(
    client,
    conversation,
    user_id,
):
    response = await client.get(
        f"/conversations/{conversation}/history",
        headers=auth_headers(user_id),
    )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_send_message(
    client,
    conversation,
    monkeypatch,
):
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

    headers = {
        **auth_headers(),
        "Idempotency-Key": uuid4().hex,
    }

    response = await client.post(
        f"/conversations/{conversation}/messages",
        json={"query": "Какой тариф?"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "Ваш тариф — Team."
    assert response.json()["status"] == "completed"
    assert mock.await_count == 1

    response = await client.get(
        f"/conversations/{conversation}/history",
        headers=auth_headers(),
    )

    assert len(response.json()["messages"]) == 2


@pytest.mark.asyncio
async def test_message_idempotency(
    client,
    conversation,
    monkeypatch,
):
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

    headers = {
        **auth_headers(),
        "Idempotency-Key": uuid4().hex,
    }

    url = f"/conversations/{conversation}/messages"

    first = await client.post(
        url,
        json={"query": "Какой тариф?"},
        headers=headers,
    )

    second = await client.post(
        url,
        json={"query": "Какой тариф?"},
        headers=headers,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["cached"]
    assert mock.await_count == 1

    assert (
        first.json()["request_id"]
        == second.json()["request_id"]
    )


@pytest.mark.asyncio
async def test_payload_conflict(
    client,
    conversation,
    monkeypatch,
):
    monkeypatch.setattr(
        "hw3.agent.runner.run_agent",
        AsyncMock(
            return_value={
                "status": "completed",
                "answer": "Team",
            }
        ),
    )

    headers = {
        **auth_headers(),
        "Idempotency-Key": uuid4().hex,
    }

    url = f"/conversations/{conversation}/messages"

    first = await client.post(
        url,
        json={"query": "Первый вопрос"},
        headers=headers,
    )

    assert first.status_code == 200

    second = await client.post(
        url,
        json={"query": "Другой вопрос"},
        headers=headers,
    )

    assert second.status_code == 409


@pytest.mark.asyncio
async def test_invalid_message(client, conversation):
    response = await client.post(
        f"/conversations/{conversation}/messages",
        json={"query": ""},
        headers={
            **auth_headers(),
            "Idempotency-Key": uuid4().hex,
        },
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_memory_crud(client):
    headers = auth_headers()

    response = await client.post(
        "/memory",
        json={"content": "Предпочитаю отчёты CSV."},
        headers=headers,
    )

    assert response.status_code == 201

    memory_id = response.json()["memory_id"]
    url = f"/memory/{memory_id}"

    try:
        response = await client.get(url, headers=headers)

        assert response.status_code == 200
        assert response.json()["version"] == 1

        response = await client.get(
            url,
            headers=auth_headers("boris"),
        )

        assert response.status_code == 404

        response = await client.put(
            url,
            json={"content": "Предпочитаю отчёты PDF."},
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["version"] == 2

    finally:
        response = await client.delete(
            url,
            headers=headers,
        )

        assert response.status_code == 200

    response = await client.get(url, headers=headers)

    assert response.status_code == 404