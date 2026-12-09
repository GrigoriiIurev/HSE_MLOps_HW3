import argparse
import json
from pathlib import Path
from statistics import mean


def calculate_metrics(path):
    cases = [
        json.loads(line)
        for line in Path(path).read_text().splitlines()
        if line.strip()
    ]

    messages = [
        step["result"]
        for case in cases
        for step in case.get("steps", [])
        if step["operation"] == "message"
    ]

    rag_messages = [
        result
        for result in messages
        if "search_knowledge" in result.get("tools", [])
    ]

    expected_messages = [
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

    def rate(records, predicate):
        if not records:
            return None

        return sum(
            predicate(record)
            for record in records
        ) / len(records)

    return {
        "cases": len(cases),
        "executed_cases": sum(
            case["status"] == "executed"
            for case in cases
        ),
        "messages": len(messages),
        "rag_messages": len(rag_messages),
        "completion_rate": rate(
            messages,
            lambda r: r.get("status") == "completed",
        ),
        "tools_accuracy": rate(
            messages,
            lambda r: r.get("tools_ok", False),
        ),
        "source_accuracy": rate(
            expected_messages,
            lambda r: r.get("sources_ok", False),
        ),
        "mean_input_tokens": average(
            messages, "input_tokens"
        ),
        "mean_output_tokens": average(
            messages, "output_tokens"
        ),
        "mean_ttft": average(
            messages, "ttft"
        ),
        "mean_latency": average(
            messages, "latency"
        ),
        "mean_cost_usd": average(
            messages, "cost_usd"
        ),
        "mean_rag_cost_usd": average(
            rag_messages, "cost_usd"
        ),
        "total_cost_usd": sum(
            r.get("cost_usd") or 0
            for r in messages
        ),
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--split",
        choices=["dev", "eval"],
        default="dev",
    )

    args = parser.parse_args()

    baseline = calculate_metrics(
        f"results/baseline_{args.split}.jsonl"
    )

    candidate = calculate_metrics(
        f"results/candidate_{args.split}.jsonl"
    )

    print(
        f"{'Metric':<25}"
        f"{'Baseline':>15}"
        f"{'Candidate':>15}"
    )

    print("-" * 55)

    for key in baseline:
        b = baseline[key]
        c = candidate[key]

        b_text = (
            f"{b:.6f}" if isinstance(b, float)
            else str(b)
        )

        c_text = (
            f"{c:.6f}" if isinstance(c, float)
            else str(c)
        )

        print(
            f"{key:<25}"
            f"{b_text:>15}"
            f"{c_text:>15}"
        )

    b = baseline["mean_rag_cost_usd"]
    c = candidate["mean_rag_cost_usd"]

    if b and c is not None:
        reduction = (b - c) / b * 100

        print(
            f"\nRAG cost reduction: {reduction:.2f}%"
        )

    output = Path(
        f"results/comparison_{args.split}.json"
    )

    output.write_text(
        json.dumps(
            {
                "baseline": baseline,
                "candidate": candidate,
            },
            indent=4,
        )
    )

    print("Comparison saved:", output)


if __name__ == "__main__":
    main()