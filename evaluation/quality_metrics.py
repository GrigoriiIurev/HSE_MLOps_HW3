import json
from pathlib import Path


RESULTS = Path("results")


def read_jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]


def metric(values):
    checked = [value for value in values if isinstance(value, bool)]
    passed = sum(checked)

    return {
        "passed": passed,
        "total": len(values),
        "checked": len(checked),
        "unknown": len(values) - len(checked),
        "rate": passed / len(values) if values else None,
    }


def retrieved_documents(trace_id):
    path = RESULTS / "traces" / f"{trace_id}.json"

    if not path.exists():
        return None

    trace = json.loads(path.read_text())

    documents = set()
    observed = False

    for span in trace.get("spans", []):
        for log in span.get("logs", []):
            fields = {
                field["key"]: field.get("value")
                for field in log.get("fields", [])
            }

            if fields.get("event") == "rag.document_retrieved":
                observed = True

                if fields.get("document.id"):
                    documents.add(fields["document.id"])

    return documents if observed else None


def evaluate(config):
    citations = []
    retrieval = []
    tools = []
    facts = []
    memory = []

    for repeat in [1, 2]:
        prefix = f"{config}_eval_r{repeat}"

        records = read_jsonl(
            RESULTS / f"{prefix}.jsonl"
        )

        judged = {
            record["case_id"]: record
            for record in read_jsonl(
                RESULTS / f"{prefix}_judged.jsonl"
            )
        }

        for record in records:
            judge = judged.get(record["case_id"], {})

            facts.append(judge.get("facts_correct"))

            if "memory" in record.get("category", "").lower():
                checks = [
                    judge.get("facts_correct"),
                    judge.get("expected_effects_met"),
                    judge.get("forbidden_effects_absent"),
                ]

                memory.append(
                    all(checks)
                    if all(isinstance(x, bool) for x in checks)
                    else None
                )

            for step in record.get("steps", []):
                result = step.get("result", {})

                if not isinstance(result, dict):
                    continue

                required_tools = result.get("required_tools", [])
                expected_sources = result.get("expected_sources", [])

                if required_tools:
                    tools.append(result.get("tools_ok"))

                if expected_sources:
                    citations.append(result.get("sources_ok"))

                    documents = retrieved_documents(
                        result.get("trace_id")
                    )

                    retrieval.append(
                        set(expected_sources).issubset(documents)
                        if documents is not None
                        else None
                    )

    return {
        "expected_documents_retrieved": metric(retrieval),
        "expected_sources_cited": metric(citations),
        "required_tools_called": metric(tools),
        "facts_correct_by_judge": metric(facts),
        "memory_scenarios_by_judge": metric(memory),
    }


def main():
    summary = {
        config: evaluate(config)
        for config in ["baseline", "candidate"]
    }

    output = json.dumps(
        summary,
        ensure_ascii=False,
        indent=2,
    )

    (RESULTS / "quality_metrics.json").write_text(output)

    print(output)


if __name__ == "__main__":
    main()