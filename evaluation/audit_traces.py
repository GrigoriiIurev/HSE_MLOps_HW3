import asyncio
import json
from pathlib import Path
from collections import Counter

import httpx


RESULTS = Path("results")
TRACES = RESULTS / "traces"

FILES = [
    f"{config}_{split}.jsonl"
    for config in ["baseline", "candidate"]
    for split in ["custom", "eval_r1", "eval_r2"]
]


async def fetch_trace(client, trace_id):
    cached = TRACES / f"{trace_id}.json"

    if cached.exists():
        return json.loads(cached.read_text())

    for _ in range(3):
        response = await client.get(
            f"/api/traces/{trace_id}"
        )

        if response.status_code == 200:
            data = response.json().get("data", [])

            if data:
                return data[0]

        await asyncio.sleep(1)

    return None


def extract_evidence(trace):
    events = []

    for span in trace.get("spans", []):
        for log in span.get("logs", []):
            fields = {
                field["key"]: field["value"]
                for field in log.get("fields", [])
            }

            events.append({
                "operation": span["operationName"],
                **fields,
            })

    return {
        "context_audits": [
            event for event in events
            if event.get("event") == "llm.context.audit"
        ],
        "retrieval_events": [
            event for event in events
            if "document.id" in event
        ],
        "retry_events": [
            event for event in events
            if event.get("event") == "llm.retry"
        ],
        "fault_events": [
            event for event in events
            if str(event.get("event", "")).startswith("fault.")
        ],
    }


async def main():
    TRACES.mkdir(parents=True, exist_ok=True)

    requests = []

    for filename in FILES:
        path = RESULTS / filename

        for line in path.read_text().splitlines():
            case = json.loads(line)

            for step in case.get("steps", []):
                if step["operation"] != "message":
                    continue

                result = step["result"]

                requests.append({
                    "file": filename,
                    "case_id": case["case_id"],
                    "user_id": step["user_id"],
                    "trace_id": result.get("trace_id"),
                })

    semaphore = asyncio.Semaphore(8)

    async with httpx.AsyncClient(
        base_url="http://localhost:16686",
        timeout=15,
    ) as client:

        async def collect(request):
            trace_id = request["trace_id"]

            if not trace_id:
                return {
                    **request,
                    "status": "missing_trace_id",
                }

            async with semaphore:
                try:
                    trace = await fetch_trace(
                        client, trace_id
                    )

                    if trace is None:
                        return {
                            **request,
                            "status": "trace_not_found",
                        }

                    path = TRACES / f"{trace_id}.json"

                    path.write_text(
                        json.dumps(
                            trace,
                            ensure_ascii=False,
                        )
                    )

                    return {
                        **request,
                        "status": "collected",
                        **extract_evidence(trace),
                    }

                except Exception as exc:
                    return {
                        **request,
                        "status": "collection_error",
                        "error": type(exc).__name__,
                    }

        records = await asyncio.gather(
            *(collect(request) for request in requests)
        )

    output = RESULTS / "trace_audit.jsonl"

    output.write_text(
        "".join(
            json.dumps(record, ensure_ascii=False) + "\n"
            for record in records
        )
    )

    print("Requests:", len(requests))
    print("Trace statuses:", dict(Counter(
        record["status"] for record in records
    )))

    print("Context audits:", sum(
        bool(record.get("context_audits"))
        for record in records
    ))

    print("Retrieval evidence:", sum(
        bool(record.get("retrieval_events"))
        for record in records
    ))

    print("Saved:", output)


if __name__ == "__main__":
    asyncio.run(main())