import json
from pathlib import Path
from statistics import mean

import numpy as np

from evaluation.artifacts import results_dir
from evaluation.release_summary import fields, read_lines


def measure(result, directory):
    trace_id = result.get("trace_id")
    path = Path(directory) / "traces" / f"{trace_id}.json"
    if not path.exists():
        return {"trace_id": trace_id, "complete": False, "ttft": None}
    trace = json.loads(path.read_text())
    servers = [
        s
        for s in trace["spans"]
        if s["operationName"] == "POST /conversations/{conversation_id}/stream"
    ]
    roots = [s for s in trace["spans"] if s["operationName"] == "agent.request"]
    if not servers or not roots:
        return {"trace_id": trace_id, "complete": False, "ttft": None}
    server = servers[0]
    body = sorted(
        [
            s
            for s in trace["spans"]
            if s["operationName"].endswith("http send")
            and s["processID"] == server["processID"]
            and fields(s["tags"]).get("asgi.event.type") == "http.response.body"
        ],
        key=lambda s: s["startTime"],
    )
    llms = [
        s
        for s in trace["spans"]
        if s["operationName"] in {"llm.stream", "llm.generate"}
    ]
    first = None
    if "events" in result:
        events = result["events"]
        assert len(body) >= len(events), (trace_id, len(body), len(events))
        after_reset = max(
            (i + 1 for i, e in enumerate(events) if e["event"] == "reset"), default=0
        )
        for index, event in enumerate(events):
            if index < after_reset:
                continue
            if event["event"] in {"delta", "message"} and event["data"].get("content"):
                first = body[index]["startTime"]
                break
    else:
        candidates = [
            s["startTime"]
            for s in body
            if any(
                m["startTime"] <= s["startTime"] <= m["startTime"] + m["duration"]
                for m in llms
                if fields(m["tags"]).get("llm.finish_reason") != "tool_calls"
            )
        ]
        if candidates:
            first = min(candidates)
    ttft = (first - server["startTime"]) / 1000000 if first is not None else None
    latency = server["duration"] / 1000000
    assert ttft is None or 0 <= ttft <= latency
    llm_seconds = sum(s["duration"] for s in llms) / 1000000
    rag_seconds = (
        sum(
            s["duration"]
            for s in trace["spans"]
            if s["operationName"] == "rag.retrieve"
        )
        / 1000000
    )
    tool_seconds = (
        sum(
            s["duration"]
            for s in trace["spans"]
            if s["operationName"] == "tool.execute"
        )
        / 1000000
    )
    observed_llm_ttft = [
        fields(s["tags"])["llm.ttft"] for s in llms if "llm.ttft" in fields(s["tags"])
    ]
    return {
        "trace_id": trace_id,
        "complete": True,
        "ttft": ttft,
        "server_latency": latency,
        "server_ttft_reported_by_runner": result.get("ttft"),
        "llm_observed_seconds": llm_seconds,
        "app_and_transfer_seconds": max(0, latency - llm_seconds),
        "rag_seconds": rag_seconds,
        "tool_seconds": tool_seconds,
        "llm_first_chunk_seconds": observed_llm_ttft,
    }


def summarize(rows):
    def avg(key):
        values = [r[key] for r in rows if r.get(key) is not None]
        return mean(values) if values else None

    return {
        "requests": len(rows),
        "complete": sum(r["complete"] for r in rows),
        "mean_ttft": avg("ttft"),
        "mean_server_latency": avg("server_latency"),
        "mean_llm_observed_seconds": avg("llm_observed_seconds"),
        "mean_app_and_transfer_seconds": avg("app_and_transfer_seconds"),
        "mean_rag_seconds": avg("rag_seconds"),
        "mean_tool_seconds": avg("tool_seconds"),
    }


def main():
    directory = results_dir()
    output = {
        "boundaries": {
            "user_ttft": "HTTP server span reception to first non-empty text SSE body; service events and discarded text before reset excluded",
            "eval_latency": "HTTP server span duration",
            "load_latency": "Client duration from load JSON; excludes warmup",
            "llm_ttft": "First provider stream chunk with choices; this may precede text and is not used as user TTFT",
            "llm_duration": "Observed LLM client span including network, retries and stream relay; not pure model compute",
            "failed_ttft": "null if no non-empty text was delivered",
        },
        "eval": {},
        "load": {},
    }
    for config in ["baseline", "candidate"]:
        rows = []
        for repeat in [1, 2]:
            for record in read_lines(directory / f"{config}_eval_r{repeat}.jsonl"):
                for step in record.get("steps", []):
                    if step["operation"] == "message":
                        rows.append(
                            {
                                "case_id": record["case_id"],
                                "repeat": repeat,
                                **measure(step["result"], directory),
                            }
                        )
        output["eval"][config] = {"summary": summarize(rows), "requests": rows}
    for path in directory.glob("load_*_c*.json"):
        raw = json.loads(path.read_text())
        rows = [measure(r, directory) for r in raw["requests"]]
        ttfts = [r["ttft"] for r in rows if r["ttft"] is not None]
        output["load"][path.stem] = {
            "summary": summarize(rows),
            "p50_ttft": float(np.percentile(ttfts, 50)) if ttfts else None,
            "p95_ttft": float(np.percentile(ttfts, 95)) if ttfts else None,
            "requests": rows,
        }
    with (directory / "measurements.json").open("x") as file:
        json.dump(output, file, ensure_ascii=False, indent=2)
    print(
        json.dumps(
            {
                "eval": {c: x["summary"] for c, x in output["eval"].items()},
                "load": {
                    c: {k: v for k, v in x.items() if k != "requests"}
                    for c, x in output["load"].items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
