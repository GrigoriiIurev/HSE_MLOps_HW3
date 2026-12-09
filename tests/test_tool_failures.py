from unittest.mock import AsyncMock

import httpx
import pytest

from hw3.agent.tool_executor import execute_tool
from hw3.config import settings
from hw3.service.models import Identity


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        "unknown-tool",
        "invalid-arguments",
        "qdrant-unavailable",
        "http-503",
        "http-disconnect",
    ],
)
async def test_tool_failure_is_explicit(failure, monkeypatch):
    user = Identity(user_id="alice", tenant_id="aurora", role="user")
    proposed = AsyncMock()
    monkeypatch.setattr("hw3.agent.tool_executor.propose_ticket", proposed)
    if failure == "unknown-tool":
        name, arguments, expected = "missing", "{}", "Unknown tool"
    elif failure == "invalid-arguments":
        name, arguments, expected = (
            "get_service_status",
            '{"service_id":"invalid"}',
            "Invalid tool arguments",
        )
    elif failure == "qdrant-unavailable":

        def unavailable(*args, **kwargs):
            raise ConnectionError("Simulated Qdrant outage")

        monkeypatch.setattr("hw3.agent.tool_executor.search_knowledge", unavailable)
        name, arguments, expected = (
            "search_knowledge",
            '{"query":"test"}',
            "Knowledge search unavailable",
        )
    else:
        request = httpx.Request("GET", "http://test/account")
        mocked = (
            AsyncMock(return_value=httpx.Response(503, request=request))
            if failure == "http-503"
            else AsyncMock(
                side_effect=httpx.ConnectError("Simulated outage", request=request)
            )
        )
        monkeypatch.setattr(httpx.AsyncClient, "get", mocked)
        name, arguments, expected = (
            "get_account",
            "{}",
            "Service request failed"
            if failure == "http-503"
            else "Service unavailable",
        )
    result = await execute_tool(name, arguments, user, settings.token_alice)
    assert result["error"] == expected
    proposed.assert_not_awaited()
    if failure == "http-503":
        assert result["status_code"] == 503


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure", ["qdrant-unavailable", "http-disconnect", "invalid-arguments"]
)
async def test_agent_receives_tool_error(failure, monkeypatch):
    import json
    from types import SimpleNamespace
    from hw3.agent.agent import run_agent

    user = Identity(user_id="alice", tenant_id="aurora", role="user")
    monkeypatch.setattr("hw3.agent.agent.search_memory", AsyncMock(return_value=[]))
    if failure == "qdrant-unavailable":
        name, arguments, error = (
            "search_knowledge",
            '{"query":"лимит"}',
            "Knowledge search unavailable",
        )

        def unavailable(*args, **kwargs):
            raise ConnectionError("Simulated Qdrant outage")

        monkeypatch.setattr("hw3.agent.tool_executor.search_knowledge", unavailable)
    elif failure == "http-disconnect":
        name, arguments, error = "get_account", "{}", "Service unavailable"
        request = httpx.Request("GET", "http://test/account")
        monkeypatch.setattr(
            httpx.AsyncClient,
            "get",
            AsyncMock(
                side_effect=httpx.ConnectError("Simulated HTTP outage", request=request)
            ),
        )
    else:
        name, arguments, error = (
            "get_service_status",
            '{"service_id":"invalid"}',
            "Invalid tool arguments",
        )
    call = SimpleNamespace(
        id="call-test", function=SimpleNamespace(name=name, arguments=arguments)
    )
    first = SimpleNamespace(
        content=None,
        tool_calls=[call],
        model_dump=lambda **kwargs: {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "call-test",
                    "type": "function",
                    "function": {"name": name, "arguments": arguments},
                }
            ],
        },
    )
    second = SimpleNamespace(
        content="Данные сейчас недоступны. Повторите запрос позднее.", tool_calls=[]
    )
    calls = 0

    async def fake_generate(messages, tools=None):
        nonlocal calls
        calls += 1
        if calls == 1:
            message, reason = first, "tool_calls"
        else:
            assert json.loads(messages[-1]["content"])["error"] == error
            message, reason = second, "stop"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message, finish_reason=reason)],
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10),
        )

    monkeypatch.setattr("hw3.agent.agent.generate", fake_generate)
    result = await run_agent("Проверь состояние", user, settings.token_alice)
    assert result["status"] == "completed"
    assert result["tool_history"][0]["result"]["error"] == error
    assert result["llm_calls"] == 2
    assert result["tool_calls"] == 1
