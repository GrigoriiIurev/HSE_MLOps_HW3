import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file")
    args = parser.parse_args()

    cases = [
        json.loads(line)
        for line in Path(args.file).read_text().splitlines()
        if line.strip()
    ]

    statuses = Counter(
        case["status"]
        for case in cases
    )

    messages = [
        step["result"]
        for case in cases
        for step in case.get("steps", [])
        if step["operation"] == "message"
    ]

    costs = [
        result["cost_usd"]
        for result in messages
        if result.get("cost_usd") is not None
    ]

    ttfts = [
        result["ttft"]
        for result in messages
        if result.get("ttft") is not None
    ]

    latencies = [
        result["latency"]
        for result in messages
        if result.get("latency") is not None
    ]

    print("Cases:", len(cases))
    print("Statuses:", dict(statuses))
    print("Messages:", len(messages))

    print(
        "Completed:",
        sum(
            result.get("status") == "completed"
            for result in messages
        ),
    )

    print(
        "Tools OK:",
        sum(
            result.get("tools_ok", False)
            for result in messages
        ),
    )

    print(
        "Sources OK:",
        sum(
            result.get("sources_ok", False)
            for result in messages
        ),
    )

    print("Total cost:", round(sum(costs), 8))

    if costs:
        print("Mean cost:", round(mean(costs), 8))

    if ttfts:
        print("Mean TTFT:", round(mean(ttfts), 3))

    if latencies:
        print("Mean latency:", round(mean(latencies), 3))

    print("\nProblematic cases:")

    for case in cases:
        if case["status"] != "executed":
            print(
                case["case_id"],
                case["status"],
                case.get("error", ""),
            )

        for step in case.get("steps", []):
            result = step["result"]

            if step["operation"] != "message":
                continue

            if (
                result.get("status") != "completed"
                or not result.get("tools_ok")
                or not result.get("sources_ok")
            ):
                print(
                    case["case_id"],
                    result.get("status"),
                    "tools:", result.get("tools_ok"),
                    "sources:", result.get("sources_ok"),
                )


if __name__ == "__main__":
    main()