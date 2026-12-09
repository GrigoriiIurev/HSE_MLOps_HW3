import time

from hw3.telemetry import (
    get_trace_id,
    get_tracer,
    setup_telemetry,
)


def main():
    provider = setup_telemetry("nimbusdesk-test")

    tracer = get_tracer(__name__)

    with tracer.start_as_current_span("test.request") as span:
        span.set_attribute("request.status", "completed")

        print("Trace ID:", get_trace_id())

        with tracer.start_as_current_span("test.database"):
            time.sleep(0.1)

        with tracer.start_as_current_span("test.llm") as llm:
            llm.set_attribute("llm.input_tokens", 1000)
            llm.set_attribute("llm.output_tokens", 200)
            llm.set_attribute("llm.cost_usd", 0.00054)

            time.sleep(0.2)

    provider.force_flush()
    provider.shutdown()

    print("Telemetry check completed")


if __name__ == "__main__":
    main()