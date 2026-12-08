from unittest.mock import AsyncMock

import httpx
import pytest

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
)

from hw3.agent.retry import retry_call


def make_error(status_code):
    request = httpx.Request(
        "POST",
        "http://test",
    )

    response = httpx.Response(
        status_code,
        request=request,
    )

    return APIStatusError(
        "Simulated error",
        response=response,
        body=None,
    )


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(
        "hw3.agent.retry.asyncio.sleep",
        AsyncMock(),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code",
    [429, 500, 502, 503],
)
async def test_retry_status(status_code):
    operation = AsyncMock(
        side_effect=[
            make_error(status_code),
            "success",
        ]
    )

    result = await retry_call(operation)

    assert result == "success"
    assert operation.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code",
    [400, 401, 403, 404],
)
async def test_no_retry(status_code):
    operation = AsyncMock(
        side_effect=make_error(status_code)
    )

    with pytest.raises(APIStatusError):
        await retry_call(operation)

    assert operation.await_count == 1


@pytest.mark.asyncio
async def test_retry_connection():
    operation = AsyncMock(
        side_effect=[
            APIConnectionError(
                request=httpx.Request(
                    "POST",
                    "http://test",
                )
            ),
            "success",
        ]
    )

    result = await retry_call(operation)

    assert result == "success"
    assert operation.await_count == 2


@pytest.mark.asyncio
async def test_retry_timeout():
    operation = AsyncMock(
        side_effect=[
            APITimeoutError(
                request=httpx.Request(
                    "POST",
                    "http://test",
                )
            ),
            "success",
        ]
    )

    result = await retry_call(operation)

    assert result == "success"
    assert operation.await_count == 2


@pytest.mark.asyncio
async def test_retry_limit():
    operation = AsyncMock(
        side_effect=make_error(503)
    )

    with pytest.raises(APIStatusError):
        await retry_call(operation)

    assert operation.await_count == 3


@pytest.mark.asyncio
async def test_success_without_retry():
    operation = AsyncMock(
        return_value="success"
    )

    result = await retry_call(operation)

    assert result == "success"
    assert operation.await_count == 1