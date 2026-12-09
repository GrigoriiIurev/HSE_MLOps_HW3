from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from hw3.trace_files import FileSpanExporter, read_trace


def test_complete_file_export(tmp_path, monkeypatch):
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    provider = TracerProvider(resource=Resource.create({"service.name": "test"}))
    provider.add_span_processor(SimpleSpanProcessor(FileSpanExporter(tmp_path)))
    with provider.get_tracer("test").start_as_current_span("agent.request") as root:
        with provider.get_tracer("test").start_as_current_span("tool.execute") as child:
            child.add_event("evidence", {"value": "complete"})
        trace_id = format(root.get_span_context().trace_id, "032x")
    trace = read_trace(tmp_path / f"{trace_id}.jsonl")
    assert {s["operationName"] for s in trace["spans"]} == {
        "agent.request",
        "tool.execute",
    }
    assert trace["spans"][0]["logs"][0]["fields"][0]["value"] == "evidence"
    assert trace["processes"]["test"]["serviceName"] == "test"
    provider.shutdown()
