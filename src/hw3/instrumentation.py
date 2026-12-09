from opentelemetry.instrumentation.fastapi import (
    FastAPIInstrumentor,
)
from opentelemetry.instrumentation.httpx import (
    HTTPXClientInstrumentor,
)

from hw3.telemetry import setup_telemetry


def instrument_app(app, service_name):
    provider = setup_telemetry(service_name)

    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=provider,
        excluded_urls="health,docs,openapi.json",
    )

    HTTPXClientInstrumentor().instrument(
        tracer_provider=provider,
    )

    return provider