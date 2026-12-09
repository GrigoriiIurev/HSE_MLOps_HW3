import json
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from evaluation import load


@pytest.mark.asyncio
@pytest.mark.parametrize("config", ["baseline", "candidate"])
async def test_load_configuration(config, tmp_path, monkeypatch):
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path))
    monkeypatch.setenv("AGENT_CONFIG", config)
    monkeypatch.setattr(
        sys,
        "argv",
        ["load", "--config", config, "--concurrency", "4", "--requests", "30"],
    )
    runtime = SimpleNamespace(start=AsyncMock(), stop=AsyncMock())
    client = SimpleNamespace(
        request=AsyncMock(return_value={"http_status": 200, "data": {"name": config}}),
        close=AsyncMock(),
    )
    monkeypatch.setattr(load, "EvaluationRuntime", lambda: runtime)
    monkeypatch.setattr(load, "EvaluationClient", lambda: client)
    monkeypatch.setattr(load, "reset_state", AsyncMock())

    async def batch(client, concurrency, count):
        return (
            [
                {
                    "status": "completed",
                    "client_latency": 1.0,
                    "ttft": 0.5,
                    "llm_calls": 0,
                    "provider_attempts": 0,
                    "cost_usd": 0.0,
                }
                for _ in range(count)
            ],
            2.0,
        )

    monkeypatch.setattr(load, "run_batch", batch)
    await load.main()
    output = tmp_path / f"load_{config}_c4.json"
    result = json.loads(output.read_text())
    assert result["config"]["name"] == config
    assert len(result["warmup"]) == 4
    assert len(result["requests"]) == 30
    assert result["experiment_metadata"]["config"]["name"] == config
    with pytest.raises(FileExistsError):
        await load.main()
    assert json.loads(output.read_text()) == result


@pytest.mark.asyncio
async def test_failed_warmup_is_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path))
    monkeypatch.setenv("AGENT_CONFIG", "candidate")
    monkeypatch.setattr(
        sys,
        "argv",
        ["load", "--config", "candidate", "--concurrency", "8", "--requests", "30"],
    )
    runtime = SimpleNamespace(start=AsyncMock(), stop=AsyncMock())
    client = SimpleNamespace(
        request=AsyncMock(
            return_value={"http_status": 200, "data": {"name": "candidate"}}
        ),
        close=AsyncMock(),
    )
    monkeypatch.setattr(load, "EvaluationRuntime", lambda: runtime)
    monkeypatch.setattr(load, "EvaluationClient", lambda: client)
    monkeypatch.setattr(load, "reset_state", AsyncMock())
    failed = [{"status": "failed", "error": "ReadTimeout"} for _ in range(8)]
    monkeypatch.setattr(load, "run_batch", AsyncMock(return_value=(failed, 90.0)))
    with pytest.raises(RuntimeError, match="Warmup failed"):
        await load.main()
    output = json.loads((tmp_path / "load_candidate_c8_warmup_failed.json").read_text())
    assert output["warmup"] == failed
    assert output["measured_requests_started"] is False
    assert not (tmp_path / "load_candidate_c8.json").exists()
