from hw3.agent.faults import llm_fault_client
from hw3.telemetry import traced, set_attributes, add_event

import asyncio

from hw3.agent.experiment import get_config

from openai import AsyncOpenAI

from hw3.agent.pricing import calculate_cost
from hw3.agent.budget import current_budget
from hw3.agent.retry import (
    MAX_ATTEMPTS,
    is_retryable,
    retry_call,
    retry_delay,
)
from hw3.config import settings


def get_llm_client():
    if settings.deepseek_api_key is None:
        raise RuntimeError("DeepSeek API key is missing")

    return AsyncOpenAI(
        **llm_fault_client(),
        api_key=settings.deepseek_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout,
        max_retries=0,
    )


def generation_params(messages, tools):
    set_attributes(
        {
            "llm.model": settings.llm_model,
            "llm.temperature": get_config().temperature,
        }
    )

    from hw3.metadata import trace_metadata

    set_attributes(trace_metadata())
    add_event("llm.provider_attempt")

    max_tokens = settings.llm_max_tokens

    budget = current_budget.get()

    if budget is not None:
        budget.check_before_call(messages, tools)
        budget.add_attempt()
        set_attributes({"llm.provider_attempt": budget.provider_attempts})

        max_tokens = min(
            max_tokens,
            budget.remaining_output_tokens(),
        )

    return {
        "model": settings.llm_model,
        "messages": messages,
        "tools": tools,
        "temperature": get_config().temperature,
        "max_tokens": max_tokens,
        "extra_body": {
            "thinking": {"type": "disabled"},
        },
    }


def record_usage(usage):
    budget = current_budget.get()

    if budget is None or usage is None:
        return

    cache_hit = getattr(
        usage,
        "prompt_cache_hit_tokens",
        None,
    )

    if cache_hit is None:
        details = getattr(
            usage,
            "prompt_tokens_details",
            None,
        )

        cache_hit = (
            getattr(
                details,
                "cached_tokens",
                0,
            )
            or 0
        )

    cache_hit = min(
        usage.prompt_tokens,
        max(0, cache_hit),
    )

    set_attributes(
        {
            "llm.input_tokens": usage.prompt_tokens,
            "llm.output_tokens": usage.completion_tokens,
            "llm.cache_hit_tokens": cache_hit,
            "llm.cache_miss_tokens": usage.prompt_tokens - cache_hit,
            "llm.cost_usd": calculate_cost(
                cache_hit, usage.prompt_tokens - cache_hit, usage.completion_tokens
            ),
        }
    )

    budget.add_usage(
        usage.prompt_tokens,
        usage.completion_tokens,
        cache_hit,
    )


@traced("llm.generate")
async def generate(messages, tools=None):
    async def operation():
        params = generation_params(messages, tools)

        async with get_llm_client() as client:
            response = await client.chat.completions.create(**params)

            record_usage(response.usage)

            return response

    return await retry_call(operation)


async def generate_stream(messages, tools=None):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        emitted = False

        try:
            params = generation_params(messages, tools)

            async with get_llm_client() as client:
                stream = await client.chat.completions.create(
                    **params,
                    stream=True,
                    stream_options={
                        "include_usage": True,
                    },
                )

                async with stream:
                    async for chunk in stream:
                        record_usage(chunk.usage)

                        emitted = True

                        yield chunk

            return

        except Exception as exc:
            if emitted:
                raise

            if attempt == MAX_ATTEMPTS:
                raise

            if not is_retryable(exc):
                raise

            add_event(
                "llm.retry",
                {
                    "retry.attempt": attempt,
                    "retry.error_type": type(exc).__name__,
                    "retry.delay": retry_delay(attempt),
                },
            )

            await asyncio.sleep(retry_delay(attempt))
