import argparse
import asyncio
import json
from statistics import mean
from time import perf_counter

import numpy as np

from evaluation.artifacts import ensure_new, results_dir
from evaluation.client import EvaluationClient
from evaluation.reset_state import reset_state
from evaluation.runtime import EvaluationRuntime
from hw3.database import engine
from hw3.metadata import experiment_metadata

QUERIES = [
    ("alice", "Какой у нашей организации тариф?"),
    ("alice", "Какой максимальный размер файла на Team?"),
    ("alice", "Сколько дней хранится корзина на Team?"),
    ("boris", "Какой максимальный размер файла на Business?"),
    ("boris", "Работает ли сервис авторизации в нашем регионе?"),
    ("alice", "Какой статус моего обращения T100?"),
]


async def run_batch(client, concurrency, count):
    semaphore = asyncio.Semaphore(concurrency)

    jobs = []

    for index in range(count):
        user_id, query = QUERIES[index % len(QUERIES)]

        conversation_id = await client.create_conversation(user_id)

        jobs.append(
            (
                index,
                user_id,
                conversation_id,
                query,
            )
        )

    async def execute(job):
        index, user_id, conversation_id, query = job

        async with semaphore:
            started = perf_counter()

            try:
                result = await client.message(
                    user_id,
                    conversation_id,
                    query,
                )

                result.pop("events", None)

                return {
                    "index": index,
                    "user_id": user_id,
                    "query": query,
                    "client_latency": perf_counter() - started,
                    **result,
                }

            except Exception as exc:
                return {
                    "index": index,
                    "status": "failed",
                    "client_latency": perf_counter() - started,
                    "error": type(exc).__name__,
                }

    started = perf_counter()

    results = await asyncio.gather(*(execute(job) for job in jobs))

    return results, perf_counter() - started


def summarize(results, elapsed, concurrency):
    completed = [result for result in results if result.get("status") == "completed"]

    latencies = [result["client_latency"] for result in results]

    ttfts = [result["ttft"] for result in completed if result.get("ttft") is not None]

    costs = [
        result["cost_usd"] for result in results if result.get("cost_usd") is not None
    ]

    return {
        "concurrency": concurrency,
        "requests": len(results),
        "completed": len(completed),
        "failed": len(results) - len(completed),
        "completion_rate": len(completed) / len(results),
        "elapsed_seconds": elapsed,
        "throughput_rps": len(completed) / elapsed,
        "mean_latency": mean(latencies),
        "p50_latency": float(np.percentile(latencies, 50)),
        "p95_latency": float(np.percentile(latencies, 95)),
        "p99_latency": float(np.percentile(latencies, 99)),
        "mean_ttft": mean(ttfts) if ttfts else None,
        "p95_ttft": (float(np.percentile(ttfts, 95)) if ttfts else None),
        "total_cost_usd": sum(costs),
        "mean_cost_usd": mean(costs) if costs else None,
        "cost_records": len(costs),
        "provider_attempts": sum(
            result.get("provider_attempts") or 0 for result in results
        ),
        "llm_calls": sum(result.get("llm_calls") or 0 for result in results),
    }


async def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--config", choices=["baseline", "candidate"], required=True)

    parser.add_argument(
        "--concurrency",
        type=int,
        choices=[1, 4, 8],
        required=True,
    )

    parser.add_argument(
        "--requests",
        type=int,
        default=30,
    )

    args = parser.parse_args()

    output = ensure_new(results_dir() / f"load_{args.config}_c{args.concurrency}.json")
    metadata = experiment_metadata()

    runtime = EvaluationRuntime()
    client = EvaluationClient()

    try:
        await runtime.start()

        config = await client.request("GET", "/config", "alice")

        if config["http_status"] != 200 or config["data"]["name"] != args.config:
            raise RuntimeError("Server configuration mismatch")

        await reset_state()

        print("Configuration:", config["data"])
        print("Warmup:", args.concurrency)

        warmup, _ = await run_batch(
            client,
            args.concurrency,
            args.concurrency,
        )

        if any(result.get("status") != "completed" for result in warmup):
            with output.with_name(output.stem + "_warmup_failed.json").open(
                "x"
            ) as file:
                json.dump(
                    {
                        "config": config["data"],
                        "experiment_metadata": metadata,
                        "warmup": warmup,
                        "measured_requests_started": False,
                    },
                    file,
                    ensure_ascii=False,
                    indent=2,
                )
            raise RuntimeError("Warmup failed; outcomes saved separately")

        print("Measured requests:", args.requests)

        results, elapsed = await run_batch(
            client,
            args.concurrency,
            args.requests,
        )

        metrics = summarize(
            results,
            elapsed,
            args.concurrency,
        )

        with output.open("x") as file:
            file.write(
                json.dumps(
                    {
                        "config": config["data"],
                        "experiment_metadata": metadata,
                        "metrics": metrics,
                        "warmup": warmup,
                        "requests": results,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )

        print(json.dumps(metrics, indent=2))
        print("Saved:", output)

    finally:
        await runtime.stop()
        await client.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
