import json
import os
from pathlib import Path

from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult


def field(key, value):
    kind = (
        "bool"
        if isinstance(value, bool)
        else "int64"
        if isinstance(value, int)
        else "float64"
        if isinstance(value, float)
        else "string"
    )
    if not isinstance(value, (str, int, float, bool)):
        value = json.dumps(value, ensure_ascii=False)
    return {"key": key, "type": kind, "value": value}


class FileSpanExporter(SpanExporter):
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def export(self, spans):
        for span in spans:
            context = span.get_span_context()
            trace_id = format(context.trace_id, "032x")
            service = span.resource.attributes.get("service.name", "unknown")
            record = {
                "traceID": trace_id,
                "spanID": format(context.span_id, "016x"),
                "operationName": span.name,
                "references": [
                    {
                        "refType": "CHILD_OF",
                        "traceID": trace_id,
                        "spanID": format(span.parent.span_id, "016x"),
                    }
                ]
                if span.parent
                else [],
                "startTime": span.start_time // 1000,
                "duration": (span.end_time - span.start_time) // 1000,
                "tags": [field(k, v) for k, v in span.attributes.items()]
                + [field("otel.status_code", span.status.status_code.name)],
                "logs": [
                    {
                        "timestamp": event.timestamp // 1000,
                        "fields": [field("event", event.name)]
                        + [field(k, v) for k, v in event.attributes.items()],
                    }
                    for event in span.events
                ],
                "processID": service,
                "_process": {
                    "serviceName": service,
                    "tags": [field(k, v) for k, v in span.resource.attributes.items()],
                },
            }
            descriptor = os.open(
                self.directory / f"{trace_id}.jsonl",
                os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                0o600,
            )
            try:
                data = (json.dumps(record, ensure_ascii=False) + "\n").encode()
                while data:
                    data = data[os.write(descriptor, data) :]
            finally:
                os.close(descriptor)
        return SpanExportResult.SUCCESS


def read_trace(path):
    spans = [
        json.loads(line)
        for line in Path(path).read_text().splitlines(keepends=True)
        if line.endswith("\n") and line.strip()
    ]
    processes = {}
    for span in spans:
        processes[span["processID"]] = span.pop("_process")
    return {
        "traceID": spans[0]["traceID"] if spans else Path(path).stem,
        "spans": spans,
        "processes": processes,
        "warnings": None,
    }
