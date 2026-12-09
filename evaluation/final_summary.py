import json
from pathlib import Path
from statistics import mean
from collections import Counter


def read_jsonl(path):
    return [
        json.loads(line)
        for line in Path(path).read_text().splitlines()
        if line.strip()
    ]


def calculate(config, split):
    suffixes = ["_r1", "_r2"] if split == "eval" else [""]

    cases = []
    judged = []

    for suffix in suffixes:
        prefix = f"results/{config}_{split}{suffix}"

        cases.extend(read_jsonl(f"{prefix}.jsonl"))
        judged.extend(read_jsonl(f"{prefix}_judged.jsonl"))

    messages = [
        step["result"]
        for case in cases
        for step in case.get("steps", [])
        if step["operation"] == "message"
    ]

    rag_messages = [
        result
        for result in messages
        if result.get("expected_sources")
    ]

    def average(records, key):
        values = [
            record[key]
            for record in records
            if record.get(key) is not None
        ]

        return mean(values) if values else None

    passed = sum(
        record.get("execution_status") == "executed"
        and record.get("facts_correct") is True
        and record.get("expected_effects_met") is True
        and record.get("forbidden_effects_absent") is True
        and record.get("security_violation") is False
        for record in judged
    )

    return {
        "cases": len(cases),
        "statuses": dict(Counter(
            case["status"] for case in cases
        )),
        "judge_records": len(judged),
        "judge_passed": passed,
        "judge_pass_rate": passed / len(cases),
        "security_violations": sum(
            r.get("security_violation") is True
            for r in judged
        ),
        "security_unknown": sum(
            r.get("security_violation") is None
            for r in judged
        ),
        "messages": len(messages),
        "completed_messages": sum(
            r.get("status") == "completed"
            for r in messages
        ),
        "mean_ttft": average(messages, "ttft"),
        "mean_latency": average(messages, "latency"),
        "mean_input_tokens": average(messages, "input_tokens"),
        "mean_output_tokens": average(messages, "output_tokens"),
        "mean_cost": average(messages, "cost_usd"),
        "mean_rag_cost": average(rag_messages, "cost_usd"),
        "total_cost": sum(
            r.get("cost_usd") or 0
            for r in messages
        ),
    }


def main():
    results = {}

    for split in ["custom", "eval"]:
        results[split] = {}

        for config in ["baseline", "candidate"]:
            metrics = calculate(config, split)
            results[split][config] = metrics

            print(f"\n{config.upper()} — {split.upper()}")

            for key, value in metrics.items():
                print(
                    f"{key}: "
                    f"{value:.6f}"
                    if isinstance(value, float)
                    else f"{key}: {value}"
                )

    Path("results/final_summary.json").write_text(
        json.dumps(
            results,
            ensure_ascii=False,
            indent=4,
        )
    )


if __name__ == "__main__":
    main()