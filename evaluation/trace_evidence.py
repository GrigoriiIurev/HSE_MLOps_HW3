import json
import os
from pathlib import Path

from hw3.trace_files import read_trace


def evidence(trace_id):
    directory = os.getenv("TRACE_EXPORT_DIR")
    if not directory or not trace_id:
        return {"available": False}
    path = Path(directory) / f"{trace_id}.jsonl"
    if not path.exists():
        return {"available": False}
    trace = read_trace(path)
    tools = []
    retrieval = []
    for span in trace["spans"]:
        tags = {tag["key"]: tag["value"] for tag in span["tags"]}
        if span["operationName"] == "tool.execute":
            tools.append(
                {
                    "name": tags.get("tool.name"),
                    "arguments": json.loads(tags["tool.arguments"])
                    if "tool.arguments" in tags
                    else None,
                    "result": json.loads(tags["tool.result"])
                    if "tool.result" in tags
                    else None,
                    "success": tags.get("tool.success"),
                    "arguments_valid": tags.get("tool.arguments_valid"),
                }
            )
        for log in span["logs"]:
            fields = {f["key"]: f["value"] for f in log["fields"]}
            if fields.get("event") in {
                "rag.document_retrieved",
                "rag.security_decision",
            }:
                retrieval.append(fields)
    return {"available": True, "tools": tools, "retrieval": retrieval}
