import argparse
import asyncio
import json
from pathlib import Path

from hw3.agent.llm import get_llm_client
from hw3.config import settings


PROMPT = Path("prompts/judge_v1.txt").read_text()


def prepare_case(case, result):
    steps = []

    for step in result.get("steps", []):
        data = step["result"].copy()
        data.pop("events", None)

        steps.append({
            "operation": step["operation"],
            "user_id": step["user_id"],
            "result": data,
        })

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

    return json.loads(
        response.choices[0].message.content
    )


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

    suffix = (
        f"_r{args.repeat}"
        if args.repeat is not None
        else ""
    )

    cases = {
        case["case_id"]: case
        for case in (
            json.loads(line)
            for line in Path(
                (
                    "evaluation/cases_custom.jsonl"
                    if args.split == "custom"
                    else f"data/cases_{args.split}.jsonl"
                )
            ).read_text().splitlines()
            if line.strip()
        )
    }

    results = [
        json.loads(line)
        for line in Path(
            f"results/{args.config}_{args.split}{suffix}.jsonl"
        ).read_text().splitlines()
        if line.strip()
    ]

    output = Path(
        f"results/{args.config}_{args.split}{suffix}_judged.jsonl"
    )

    async with get_llm_client() as client:
        with output.open("w") as file:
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
                    **evaluation,
                }

                file.write(
                    json.dumps(
                        record,
                        ensure_ascii=False,
                    ) + "\n"
                )

                file.flush()

                print(case_id, evaluation)

    print("Results saved:", output)


if __name__ == "__main__":
    asyncio.run(main())