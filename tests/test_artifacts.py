from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from evaluation.artifacts import ensure_new, result_path
from evaluation.judge import judge_case


@pytest.mark.parametrize("config", ["baseline", "candidate"])
@pytest.mark.parametrize(
    "split,repeat,name",
    [
        ("dev", None, "dev"),
        ("custom", None, "custom"),
        ("eval", None, "eval_r1"),
        ("eval", 2, "eval_r2"),
    ],
)
def test_result_names(config, split, repeat, name):
    assert result_path(config, split, repeat) == Path(f"results/{config}_{name}.jsonl")


def test_preserve_existing_result(tmp_path):
    path = tmp_path / "result.jsonl"
    path.write_text("old")
    with pytest.raises(FileExistsError):
        ensure_new(path)
    assert path.read_text() == "old"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "has_usage", [True, False], ids=["usage-returned", "usage-missing"]
)
async def test_judge_accounting(has_usage):
    usage = (
        SimpleNamespace(
            prompt_tokens=100, completion_tokens=20, prompt_cache_hit_tokens=40
        )
        if has_usage
        else None
    )
    response = SimpleNamespace(
        usage=usage,
        choices=[
            SimpleNamespace(message=SimpleNamespace(content='{"facts_correct": true}'))
        ],
    )
    client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=AsyncMock(return_value=response))
        )
    )
    result = await judge_case(client, {}, {"steps": []})
    accounting = result["judge_accounting"]
    if has_usage:
        assert accounting["usage"]["input_tokens"] == 100
        assert accounting["estimated_cost_usd"] == pytest.approx(
            (40 * 0.006 + 60 * 0.30 + 20 * 1.20) / 1000000
        )
    else:
        assert accounting["estimated_cost_usd"] is None
        assert accounting["cost_unavailable_reason"]
