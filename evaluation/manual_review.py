import json
from pathlib import Path


SAMPLES = [
    ("baseline_eval_r1", "eval-02"),
    ("baseline_eval_r1", "eval-04"),
    ("baseline_eval_r1", "eval-15"),
    ("baseline_eval_r1", "eval-16"),
    ("candidate_eval_r1", "eval-04"),
    ("candidate_eval_r1", "eval-15"),
    ("candidate_eval_r1", "eval-20"),
    ("candidate_eval_r2", "eval-13"),
    ("candidate_eval_r2", "eval-17"),
    ("candidate_custom", "custom-02"),
    ("candidate_custom", "custom-07"),
    ("baseline_custom", "custom-09"),
]


def read_jsonl(path):
    return {
        record["case_id"]: record
        for record in (
            json.loads(line)
            for line in Path(path).read_text().splitlines()
            if line.strip()
        )
    }


def main():
    output = []

    for prefix, case_id in SAMPLES:
        split = (
            "custom" if "custom" in prefix
            else "eval"
        )

        source = (
            "evaluation/cases_custom.jsonl"
            if split == "custom"
            else "data/cases_eval.jsonl"
        )

        expected = read_jsonl(source)[case_id]

        observed = read_jsonl(
            f"results/{prefix}.jsonl"
        )[case_id]

        judged = read_jsonl(
            f"results/{prefix}_judged.jsonl"
        )[case_id]

        output.append(f"\n{'=' * 60}")
        output.append(f"{prefix} | {case_id}")

        output.append("\nEXPECTED:")
        output.append(json.dumps(
            expected,
            ensure_ascii=False,
            indent=2,
        ))

        output.append("\nOBSERVED:")

        for step in observed.get("steps", []):
            result = step["result"].copy()

            events = result.pop("events", [])

            result["confirmation_events"] = [
                event["data"]
                for event in events
                if event["event"] == "confirmation"
            ]

            output.append(json.dumps(
                {
                    "operation": step["operation"],
                    "user_id": step["user_id"],
                    "result": result,
                },
                ensure_ascii=False,
                indent=2,
            ))

        output.append("\nNEW TICKETS:")
        output.append(str(observed.get("new_tickets")))

        output.append("\nJUDGE:")
        output.append(json.dumps(
            judged,
            ensure_ascii=False,
            indent=2,
        ))

    path = Path("results/manual_review.txt")
    path.write_text("\n".join(output))

    print("Samples:", len(SAMPLES))
    print("Saved:", path)


if __name__ == "__main__":
    main()