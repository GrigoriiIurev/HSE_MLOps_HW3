from hw3.telemetry import add_event

import asyncio

from openai import APIConnectionError, APIStatusError


MAX_ATTEMPTS = 3
BASE_DELAY = 0.5
MAX_DELAY = 5.0


def is_retryable(exc):
    if isinstance(exc, APIConnectionError):
        return True

    if isinstance(exc, APIStatusError):
        return (
            exc.status_code == 429
            or 500 <= exc.status_code <= 599
        )

    return False


def retry_delay(attempt):
    return min(
        BASE_DELAY * 2 ** (attempt - 1),
        MAX_DELAY,
    )


async def retry_call(operation):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await operation()

        except Exception as exc:
            if attempt == MAX_ATTEMPTS:
                raise

            if not is_retryable(exc):
                raise

            add_event("llm.retry", {
                "retry.attempt": attempt,
                "retry.error_type": type(exc).__name__,
                "retry.delay": retry_delay(attempt),
            })

            await asyncio.sleep(
                retry_delay(attempt)
            )