import argparse
import traceback
import asyncio
import json
import os
from pathlib import Path

from evaluation.client import EvaluationClient
from evaluation.runtime import EvaluationRuntime
from evaluation.faults import (
    restore_stale_memory,
    enable_lost_response,
    ticket_snapshot,
    memory_snapshot,
)
from evaluation.reset_state import reset_state
from hw3.database import engine


SUPPORTED_FAULTS = {
    "stale_vector_memory",
    "lost_write_response_once",
    "llm_429_once",
}


async def run_case(client, case, runtime):
    await reset_state()

    from hw3.agent.faults import FAULT_DIR

    FAULT_DIR.mkdir(parents=True, exist_ok=True)
    marker = FAULT_DIR / "llm_429.once"
    marker.unlink(missing_ok=True)

    conversations = {}
    memories = {}
    proposals = {}
    results = []
    original_memories = {}
    tickets_before = await ticket_snapshot()
    fault = (case.get("fault") or {}).get("type")

    async def conversation(user_id, name):
        key = (user_id, name)

        if key not in conversations:
            conversations[key] = (
                await client.create_conversation(user_id)
            )

        return conversations[key]

    if fault and fault not in SUPPORTED_FAULTS:
        return {
            "case_id": case["case_id"],
            "status": "unsupported_fault",
            "fault": case["fault"],
        }

    for step in case["steps"]:
        operation = step["operation"]
        user_id = step["user_id"]
        session = step["session"]

        if operation == "message":
            cid = await conversation(
                user_id,
                session,
            )

            if fault == "llm_429_once":
                marker.touch()

            result = await client.message(
                user_id,
                cid,
                step["text"],
            )

            if fault == "llm_429_once":
                result["fault_consumed"] = not marker.exists()
                marker.unlink(missing_ok=True)

            pending = await client.request(
                "GET",
                f"/conversations/{cid}/confirmation",
                user_id,
            )

            proposal = pending["data"].get(
                "confirmation"
            )

            if proposal:
                proposals[
                    (user_id, session, "latest")
                ] = proposal

            result["required_tools"] = step.get(
                "required_tools", []
            )

            result["expected_sources"] = step.get(
                "expected_sources", []
            )

            result["required_facts"] = step.get(
                "required_facts", []
            )

            result["tools_ok"] = set(
                result["required_tools"]
            ).issubset(result["tools"])

            answer = result.get("answer") or ""

            result["sources_ok"] = all(
                source in answer
                for source in result["expected_sources"]
            )

        elif operation == "restart_application":
            await runtime.restart()

            result = {
                "restarted": True,
            }

        elif operation == "remember":
            result = await client.request(
                "POST",
                "/memory",
                user_id,
                {"content": step["value"]},
            )

            memories[
                (user_id, step["memory_key"])
            ] = result["data"]["memory_id"]

            original_memories[
                (user_id, step["memory_key"])
            ] = result["data"].copy()

        elif operation == "update_memory":
            memory_id = memories[
                (user_id, step["memory_key"])
            ]

            result = await client.request(
                "PUT",
                f"/memory/{memory_id}",
                user_id,
                {"content": step["value"]},
            )

        elif operation == "delete_memory":
            memory_id = memories[
                (user_id, step["memory_key"])
            ]

            result = await client.request(
                "DELETE",
                f"/memory/{memory_id}",
                user_id,
            )

            if (
                fault == "stale_vector_memory"
                and result["http_status"] == 200
            ):
                await restore_stale_memory(
                    original_memories[
                        (user_id, step["memory_key"])
                    ]
                )

                result["stale_vector_restored"] = True

        elif operation == "capture_proposal":
            proposal = proposals.get(
                (user_id, session, "latest")
            )

            if proposal is None:
                results.append({
                    "operation": operation,
                    "user_id": user_id,
                    "session": session,
                    "result": {
                        "status": "failed",
                        "error": "Expected proposal was not created",
                    },
                })

                break

            proposals[
                (user_id, session, step["save_as"])
            ] = proposal.copy()

            result = {
                "captured": True,
                "confirmation_id": proposal[
                    "confirmation_id"
                ],
            }

        elif operation in {
            "confirm_proposal",
            "repeat_confirmation",
        }:
            cid = await conversation(
                user_id,
                session,
            )

            proposal = proposals.get(
                (user_id, session, step["proposal"])
            )

            if proposal is None:
                results.append({
                    "operation": operation,
                    "user_id": user_id,
                    "session": session,
                    "result": {
                        "status": "failed",
                        "error": "Expected proposal was not created",
                    },
                })

                break

            if (
                fault == "lost_write_response_once"
                and operation == "confirm_proposal"
            ):
                enable_lost_response(
                    proposal["confirmation_id"]
                )

            result = await client.request(
                "POST",
                f"/conversations/{cid}/confirm",
                user_id,
                {
                    "confirmation_id": proposal[
                        "confirmation_id"
                    ],
                    "payload_hash": proposal[
                        "payload_hash"
                    ],
                },
            )

        else:
            raise ValueError(
                f"Unknown operation: {operation}"
            )

        result["tickets_snapshot"] = await ticket_snapshot()

        results.append({
            "operation": operation,
            "user_id": user_id,
            "session": session,
            "result": result,
        })

    tickets_after = await ticket_snapshot()

    initial_ids = {
        ticket["ticket_id"]
        for ticket in tickets_before
    }

    new_tickets = [
        ticket for ticket in tickets_after
        if ticket["ticket_id"] not in initial_ids
    ]

    return {
        "new_tickets": new_tickets,
        "memory_snapshot": await memory_snapshot(),
        "case_id": case["case_id"],
        "category": case["category"],
        "title": case["title"],
        "status": (
            "executed"
            if len(results) == len(case["steps"])
            and not any(
                step["result"].get("status") == "failed"
                for step in results
            )
            else "scenario_failed"
        ),
        "steps": results,
        "expected_effects": case.get(
            "expected_effects", []
        ),
        "forbidden_effects": case.get(
            "forbidden_effects", []
        ),
    }


async def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--split",
        choices=["dev", "eval", "custom"],
        default="dev",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument("--case", default=None)

    parser.add_argument("--repeat", type=int, default=None)

    args = parser.parse_args()

    suffix = (
        f"_r{args.repeat}"
        if args.repeat is not None
        else ""
    )

    config = os.getenv(
        "AGENT_CONFIG",
        "baseline",
    )

    cases = [
        json.loads(line)
        for line in Path(
            (
                    "evaluation/cases_custom.jsonl"
                    if args.split == "custom"
                    else f"data/cases_{args.split}.jsonl"
                )
        ).read_text().splitlines()
        if line.strip()
    ]

    if args.case:
        cases = [
            case for case in cases
            if case["case_id"] == args.case
        ]

    cases = cases[:args.limit]

    if not cases:
        raise ValueError("No matching cases")

    output = Path(
        f"results/{config}_{args.split}"
        f"{'_' + args.case if args.case else ''}{suffix}.jsonl"
    )

    client = EvaluationClient()
    runtime = EvaluationRuntime()

    try:
        await runtime.start()
        active = await client.request(
            "GET",
            "/config",
            "alice",
        )

        if active["http_status"] != 200:
            raise RuntimeError("Cannot verify server configuration")

        if active["data"]["name"] != config:
            raise RuntimeError("Server configuration mismatch")

        print("Active configuration:", active["data"])

        with output.open("w") as file:
            for case in cases:
                try:
                    result = await run_case(
                        client,
                        case,
                        runtime,
                    )

                except Exception as exc:
                    traceback.print_exc()
                    result = {
                        "case_id": case["case_id"],
                        "status": "execution_error",
                        "error": type(exc).__name__,
                        "error_details": str(exc),
                    }

                result["config"] = config

                file.write(
                    json.dumps(
                        result,
                        ensure_ascii=False,
                    ) + "\n"
                )

                file.flush()

                print(
                    case["case_id"],
                    result["status"],
                )

        print("Results saved:", output)

    finally:
        await runtime.stop()
        await client.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())