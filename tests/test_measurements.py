import json

import pytest

from evaluation.measurements import measure


def span(name, start, duration=1, tags=None):
    return {
        "operationName": name,
        "startTime": start,
        "duration": duration,
        "processID": "agent",
        "tags": [{"key": k, "value": v} for k, v in (tags or {}).items()],
    }


@pytest.mark.parametrize(
    "with_events", [True, False], ids=["eval-events", "load-traces"]
)
def test_ttft_excludes_service_and_discarded_text(tmp_path, with_events):
    root = "POST /conversations/{conversation_id}/stream"
    spans = [
        span(root, 0, 300),
        span("agent.request", 5, 290),
        span("llm.stream", 30, 30, {"llm.finish_reason": "tool_calls"}),
        span("llm.stream", 100, 60, {"llm.finish_reason": "stop"}),
    ]
    spans += [
        span(root + " http send", start, tags={"asgi.event.type": "http.response.body"})
        for start in [20, 40, 80, 140, 180, 190]
    ]
    directory = tmp_path / "traces"
    directory.mkdir()
    (directory / "test.json").write_text(json.dumps({"spans": spans}))
    result = {"trace_id": "test", "ttft": 0.00004}
    if with_events:
        result["events"] = [
            {"event": "start", "data": {}},
            {"event": "delta", "data": {"content": "Проверяю"}},
            {"event": "reset", "data": {}},
            {"event": "delta", "data": {"content": "Ответ"}},
            {"event": "done", "data": {}},
        ]
    measured = measure(result, tmp_path)
    assert measured["complete"] is True
    assert measured["ttft"] == pytest.approx(0.00014)
    assert measured["server_latency"] == pytest.approx(0.0003)
