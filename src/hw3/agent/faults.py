import os
from pathlib import Path

import httpx

from hw3.config import settings


FAULT_DIR = Path("results/faults")


def faults_enabled():
    return (
        os.getenv("EVAL_FAULTS") == "1"
        and settings.qdrant_url == "http://localhost:6335"
        and settings.service_url == "http://localhost:8101"
        and settings.database_url
        == "postgresql+asyncpg://nimbus:nimbus_eval@localhost:5433/nimbusdesk_eval"
    )


class LostResponseTransport(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request):
        response = await super().handle_async_request(
            request
        )

        confirmation_id = request.headers.get(
            "Idempotency-Key", ""
        )

        if (
            request.method == "POST"
            and request.url.path == "/tickets"
            and response.status_code == 200
            and len(confirmation_id) == 32
            and all(
                char in "0123456789abcdef"
                for char in confirmation_id
            )
        ):
            marker = FAULT_DIR / f"{confirmation_id}.once"

            try:
                marker.unlink()

            except FileNotFoundError:
                return response

            await response.aread()
            await response.aclose()

            raise httpx.ReadError(
                "Simulated response loss after commit",
                request=request,
            )

        return response


def fault_transport():
    if faults_enabled():
        return {
            "transport": LostResponseTransport(),
        }

    return {}


class RateLimitTransport(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request):
        marker = FAULT_DIR / "llm_429.once"

        if request.url.path.endswith("/chat/completions"):
            try:
                marker.unlink()

            except FileNotFoundError:
                pass

            else:
                from hw3.telemetry import add_event

                add_event("fault.llm_429", {
                    "http.status_code": 429,
                })

                return httpx.Response(
                    status_code=429,
                    request=request,
                    json={
                        "error": {
                            "message": "Simulated rate limit",
                            "type": "rate_limit_error",
                            "code": "rate_limit",
                        }
                    },
                )

        return await super().handle_async_request(request)


def llm_fault_client():
    if faults_enabled():
        return {
            "http_client": httpx.AsyncClient(
                transport=RateLimitTransport(),
                timeout=settings.llm_timeout,
            ),
        }

    return {}