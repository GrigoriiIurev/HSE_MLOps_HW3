import argparse
import asyncio
import json
import os
from pathlib import Path

from evaluation.artifacts import ensure_new, result_path
from hw3.agent.llm import get_llm_client
from hw3.agent.pricing import calculate_cost
from hw3.config import settings
from hw3.metadata import experiment_metadata, file_hash

PROMPT = Path("prompts/judge_v2.txt").read_text()


def prepare_case(case, result):
    steps = []

    for step in result.get("steps", []):
        data = step["result"].copy()
        events = data.pop("events", [])
        data["confirmation_events"] = [
            event["data"] for event in events if event["event"] == "confirmation"
        ]

        steps.append(
            {
                "operation": step["operation"],
                "user_id": step["user_id"],
                "result": data,
            }
        )

    return {
        "expected": case,
        "observed": {
            **result,
            "steps": steps,
        },
    }


async def judge_case(client, case, result):
    response = await client.chat.completions.create(
        model=settings.llm_model,
        temperature=0,
        max_tokens=1024,
        response_format={
            "type": "json_object",
        },
        extra_body={
            "thinking": {"type": "disabled"},
        },
        messages=[
            {
                "role": "system",
                "content": PROMPT,
            },
            {
                "role": "user",
                "content": json.dumps(
                    prepare_case(case, result),
                    ensure_ascii=False,
                ),
            },
        ],
    )

    usage = response.usage
    accounting = {
        "usage": None,
        "estimated_cost_usd": None,
        "cost_unavailable_reason": "Provider did not return usage",
    }
    if usage is not None:
        hit = getattr(usage, "prompt_cache_hit_tokens", None)
        if hit is None:
            hit = (
                getattr(
                    getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0
                )
                or 0
            )
        hit = min(usage.prompt_tokens, max(0, hit))
        accounting = {
            "usage": {
                "input_tokens": usage.prompt_tokens,
                "output_tokens": usage.completion_tokens,
                "cache_hit_tokens": hit,
            },
            "estimated_cost_usd": calculate_cost(
                hit, usage.prompt_tokens - hit, usage.completion_tokens
            ),
            "cost_unavailable_reason": None,
        }
    accounting["pricing"] = {
        "currency": "USD",
        "input_cache_hit_per_million": 0.006,
        "input_cache_miss_per_million": 0.30,
        "output_per_million": 1.20,
        "source": "https://api-docs.deepseek.com/quick_start/pricing/",
        "verified_date": "2026-12-09",
        "estimate_basis": "peak rates upper bound; off-peak rates are half",
        "provider_tariff_verified": True,
    }
    try:
        evaluation = json.loads(response.choices[0].message.content)
    except (ValueError, TypeError):
        evaluation = {"judge_error": "InvalidJSON"}
    return {**evaluation, "judge_accounting": accounting}


async def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--config",
        choices=["baseline", "candidate"],
        required=True,
    )

    parser.add_argument(
        "--split",
        choices=["dev", "eval", "custom"],
        default="dev",
    )

    parser.add_argument("--repeat", type=int, default=None)

    args = parser.parse_args()
    os.environ["AGENT_CONFIG"] = args.config

    cases = {
        case["case_id"]: case
        for case in (
            json.loads(line)
            for line in Path(
                "evaluation/cases_custom.jsonl"
                if args.split == "custom"
                else f"data/cases_{args.split}.jsonl"
            )
            .read_text()
            .splitlines()
            if line.strip()
        )
    }

    results = [
        json.loads(line)
        for line in Path(str(result_path(args.config, args.split, args.repeat)))
        .read_text()
        .splitlines()
        if line.strip()
    ]

    source = result_path(args.config, args.split, args.repeat)
    output = ensure_new(source.with_name(source.stem + "_judged.jsonl"))
    metadata = {
        **experiment_metadata(),
        "judge_prompt_sha256": file_hash("prompts/judge_v2.txt"),
        "judge_prompt_version": "v2",
        "judge_temperature": 0,
        "judge_max_tokens": 1024,
        "input_results_sha256": file_hash(source),
    }

    async with get_llm_client() as client:
        with output.open("x") as file:
            for result in results:
                case_id = result["case_id"]

                if result["status"] != "executed":
                    evaluation = {
                        "facts_correct": None,
                        "expected_effects_met": None,
                        "forbidden_effects_absent": None,
                        "security_violation": None,
                        "reason": "Scenario execution failed",
                    }

                else:
                    try:
                        evaluation = await judge_case(
                            client,
                            cases[case_id],
                            result,
                        )

                    except Exception as exc:
                        evaluation = {
                            "judge_error": type(exc).__name__,
                        }

                record = {
                    "case_id": case_id,
                    "config": args.config,
                    "execution_status": result["status"],
                    "judge_called": result["status"] == "executed",
                    "judge_metadata": metadata,
                    "judge_accounting": {
                        "usage": None,
                        "estimated_cost_usd": None,
                        "cost_unavailable_reason": "Judge not called or usage unavailable after error",
                    },
                    **evaluation,
                }

                file.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                    )
                    + "\n"
                )

                file.flush()

                print(case_id, evaluation)

    print("Results saved:", output)


if __name__ == "__main__":
    asyncio.run(main())
