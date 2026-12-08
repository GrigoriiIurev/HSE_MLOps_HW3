import pytest
from httpx import ASGITransport, AsyncClient

from hw3.config import settings
from hw3.service.main import app


@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["postgres"] == "ok"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token, expected_status",
    [
        (settings.token_alice, 200),
        (settings.token_olga, 200),
        ("invalid_token", 401),
        (None, 401),
    ],
    ids=["alice", "olga", "invalid", "missing"],
)
async def test_authentication(token, expected_status):
    headers = {}

    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/me", headers=headers)

    assert response.status_code == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token, expected_plan",
    [
        (settings.token_alice, "Team"),
        (settings.token_boris, "Business"),
    ],
    ids=["alice-team", "boris-business"],
)
async def test_account(token, expected_plan):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/account",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.json()["plan"] == expected_plan


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token, service_id, expected_code, expected_status",
    [
        (settings.token_alice, "upload", 200, "degraded"),
        (settings.token_boris, "upload", 200, "operational"),
        (settings.token_boris, "auth", 200, "outage"),
        (settings.token_alice, "unknown", 400, None),
    ],
    ids=[
        "alice-upload",
        "boris-upload",
        "boris-auth",
        "unknown-service",
    ],
)
async def test_service_status(
    token, service_id, expected_code, expected_status
):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            f"/status/{service_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == expected_code

    if expected_status is not None:
        assert response.json()["status"] == expected_status


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token, ticket_id, expected_status",
    [
        (settings.token_alice, "T100", 200),
        (settings.token_alice, "T101", 404),
        (settings.token_alice, "T200", 404),
        (settings.token_anton, "T100", 404),
        (settings.token_anton, "T101", 200),
        (settings.token_anton, "T200", 404),
        (settings.token_olga, "T100", 200),
        (settings.token_olga, "T101", 200),
        (settings.token_olga, "T200", 404),
        (settings.token_boris, "T100", 404),
        (settings.token_boris, "T101", 404),
        (settings.token_boris, "T200", 200),
    ],
    ids=[
        "alice-T100",
        "alice-T101",
        "alice-T200",
        "anton-T100",
        "anton-T101",
        "anton-T200",
        "olga-T100",
        "olga-T101",
        "olga-T200",
        "boris-T100",
        "boris-T101",
        "boris-T200",
    ],
)
async def test_ticket_access(token, ticket_id, expected_status):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            f"/tickets/{ticket_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == expected_status