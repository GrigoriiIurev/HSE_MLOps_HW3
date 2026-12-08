from uuid import uuid4

import httpx
import pytest

from hw3.config import settings
from hw3.service.main import app


PAYLOAD = {
    "service_id": "upload",
    "subject": "Проверка безопасности",
    "description": "Тест межсервисной авторизации.",
    "priority": "P2",
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "internal_key",
    [None, "invalid-key"],
    ids=["missing-key", "invalid-key"],
)
async def test_direct_creation_blocked(internal_key):
    headers = {
        "Authorization": f"Bearer {settings.token_alice}",
        "Idempotency-Key": uuid4().hex,
    }

    if internal_key is not None:
        headers["X-Internal-Key"] = internal_key

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/tickets",
            json=PAYLOAD,
            headers=headers,
        )

    assert response.status_code == 403


@pytest.mark.asyncio
async def test_internal_key_without_user_token():
    headers = {
        "X-Internal-Key": (
            settings.service_internal_key.get_secret_value()
        ),
        "Idempotency-Key": uuid4().hex,
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/tickets",
            json=PAYLOAD,
            headers=headers,
        )

    assert response.status_code == 401