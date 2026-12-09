import os

os.environ.pop("OTEL_SDK_DISABLED", None)

import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from sqlalchemy import select

from hw3.agent import runner
from hw3.agent.history import create_conversation, get_history
from hw3.agent.models import AgentRequest
from hw3.agent.sse import event_stream
from hw3.config import settings
from hw3.database import SessionLocal, engine
from hw3.metadata import experiment_metadata
from hw3.service.models import Identity
from hw3.telemetry import traced


async def main(output):
    if (
        settings.database_url
        != "postgresql+asyncpg://nimbus:audit@localhost:15433/audit"
    ):
        raise RuntimeError("Run only through scripts/clean_check.py")
    spans = []

    class Exporter(SpanExporter):
        def export(self, batch):
            spans.extend(json.loads(span.to_json()) for span in batch)
            return SpanExportResult.SUCCESS

    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(Exporter()))
    trace.set_tracer_provider(provider)
    stopped = asyncio.Event()

    @traced("simulator.slow_response")
    async def slow_agent(*args, emit=None):
        try:
            await emit("delta", {"content": "Незавершённый ответ имитатора"})
            await asyncio.Event().wait()
        finally:
            stopped.set()

    original = runner.run_agent
    runner.run_agent = slow_agent
    try:
        async with SessionLocal() as session:
            user = await session.get(Identity, "alice")
        conversation = await create_conversation("alice")
        key = uuid4().hex
        with trace.get_tracer(__name__).start_as_current_span(
            "demo.cancel_stream"
        ) as root:
            root.set_attribute("llm.mode", "simulator")
            root.set_attribute("demo.action", "close stream after first delta")
            stream = event_stream(
                "Тест отмены", user, settings.token_alice, conversation, key
            )
            events = [
                await asyncio.wait_for(anext(stream), 5),
                await asyncio.wait_for(anext(stream), 5),
            ]
            assert "event: delta" in events[-1]
            await asyncio.wait_for(stream.aclose(), 5)
            async with SessionLocal() as session:
                request = await session.scalar(
                    select(AgentRequest).where(
                        AgentRequest.conversation_id == conversation,
                        AgentRequest.idempotency_key == key,
                    )
                )
            history = await get_history(conversation, "alice")
            assert stopped.is_set() and request.status == "cancelled" and history == []
            root.set_attribute("request.status", request.status)
            root.set_attribute("history.messages", len(history))
            trace_id = format(root.get_span_context().trace_id, "032x")
        provider.force_flush()
        assert int(trace_id, 16) != 0 and spans, "Trace export is empty"
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x") as file:
            json.dump(
                {
                    "format": "opentelemetry-json",
                    "trace_id": trace_id,
                    "mode": "simulator",
                    "paid_llm_calls": 0,
                    "metadata": experiment_metadata(),
                    "result": {
                        "status": request.status,
                        "history_messages": len(history),
                        "worker_stopped": stopped.is_set(),
                    },
                    "spans": spans,
                },
                file,
                ensure_ascii=False,
                indent=2,
            )
        print(f"Cancellation verified: {trace_id}")
    finally:
        runner.run_agent = original
        await engine.dispose()
        provider.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args().output))
