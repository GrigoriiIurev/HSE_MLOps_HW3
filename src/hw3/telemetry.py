import inspect
import os
from functools import wraps

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.trace import Status, StatusCode


def setup_telemetry(service_name):
    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": "0.1.0",
        }
    )

    provider = TracerProvider(resource=resource)

    if os.getenv("OTEL_SDK_DISABLED", "").lower() == "true":
        return provider

    if os.getenv("TRACE_EXPORT_DIR"):
        from hw3.trace_files import FileSpanExporter

        provider.add_span_processor(
            SimpleSpanProcessor(FileSpanExporter(os.environ["TRACE_EXPORT_DIR"]))
        )

    exporter = OTLPSpanExporter(
        endpoint=os.getenv(
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
            "http://localhost:4318/v1/traces",
        ),
    )

    provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)

    return provider


def get_tracer(name):
    return trace.get_tracer(name)


def get_trace_id():
    context = trace.get_current_span().get_span_context()

    if not context.is_valid:
        return None

    return format(context.trace_id, "032x")


def set_attributes(attributes):
    span = trace.get_current_span()

    for key, value in attributes.items():
        if value is not None:
            span.set_attribute(key, value)


def add_event(name, attributes=None):
    trace.get_current_span().add_event(
        name,
        attributes=attributes or {},
    )


def traced(name):
    def decorator(func):
        tracer = get_tracer(func.__module__)

        if inspect.isasyncgenfunction(func):

            @wraps(func)
            async def generator_wrapper(*args, **kwargs):
                with tracer.start_as_current_span(
                    name,
                    record_exception=False,
                    set_status_on_exception=False,
                ) as span:
                    try:
                        async for item in func(*args, **kwargs):
                            yield item

                    except Exception as exc:
                        span.set_attribute(
                            "error.type",
                            type(exc).__name__,
                        )
                        span.set_status(Status(StatusCode.ERROR))
                        raise

            return generator_wrapper

        if inspect.iscoroutinefunction(func):

            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                with tracer.start_as_current_span(
                    name,
                    record_exception=False,
                    set_status_on_exception=False,
                ) as span:
                    try:
                        return await func(*args, **kwargs)

                    except Exception as exc:
                        span.set_attribute(
                            "error.type",
                            type(exc).__name__,
                        )
                        span.set_status(Status(StatusCode.ERROR))
                        raise

            return async_wrapper

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            with tracer.start_as_current_span(
                name,
                record_exception=False,
                set_status_on_exception=False,
            ) as span:
                try:
                    return func(*args, **kwargs)

                except Exception as exc:
                    span.set_attribute(
                        "error.type",
                        type(exc).__name__,
                    )
                    span.set_status(Status(StatusCode.ERROR))
                    raise

        return sync_wrapper

    return decorator
