import asyncio
from time import perf_counter

from hw3.agent.agent import run_agent
from hw3.agent.budget import (
    BudgetExceeded,
    RequestBudget,
    current_budget,
    MAX_CONCURRENT_REQUESTS,
)
from hw3.agent.confirmation import validate_user_token
from hw3.agent.confirmation_guard import (
    get_pending_confirmation,
    is_text_confirmation,
)
from hw3.agent.requests import finish_request, start_request
from hw3.service.models import Identity


REQUEST_TIMEOUT = 60

request_semaphore = asyncio.Semaphore(
    MAX_CONCURRENT_REQUESTS
)


async def run_request(
    query: str,
    user: Identity,
    token: str,
    conversation_id: str,
    idempotency_key: str,
    emit=None,
):
    started = perf_counter()
    ttft = None

    validate_user_token(user.user_id, token)

    async def publish(event, data):
        nonlocal ttft

        if event == "delta" and data.get("content"):
            if ttft is None:
                ttft = perf_counter() - started

        if emit is not None:
            await emit(event, data)

    request, created = await start_request(
        conversation_id,
        user.user_id,
        idempotency_key,
        query,
    )

    if not created:
        return {
            "request_id": request.request_id,
            "conversation_id": conversation_id,
            "status": request.status,
            "answer": request.answer,
            "error": request.error,
            "cached": True,
            "llm_calls": 0,
            "tool_calls": 0,
            "provider_attempts": 0,
            "ttft": None,
            "latency": perf_counter() - started,
        }

    budget = RequestBudget()
    budget_context = current_budget.set(budget)

    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            await publish(
                "start",
                {
                    "request_id": request.request_id,
                    "conversation_id": conversation_id,
                },
            )

            async with request_semaphore:
                pending = None

                if is_text_confirmation(query):
                    pending = await get_pending_confirmation(
                        user.user_id,
                        conversation_id,
                    )

                if pending is not None:
                    answer = (
                        "Текстовое подтверждение не создаёт обращение. "
                        "Используйте отдельную операцию подтверждения. "
                        "Предыдущее предложение остаётся действительным."
                    )

                    response = {
                        "status": "completed",
                        "answer": answer,
                        "confirmation": pending,
                        "llm_calls": 0,
                        "tool_calls": 0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                    }

                    await publish(
                        "message",
                        {"content": answer},
                    )

                elif emit is None:
                    response = await run_agent(
                        query,
                        user,
                        token,
                        conversation_id,
                    )

                else:
                    response = await run_agent(
                        query,
                        user,
                        token,
                        conversation_id,
                        emit=publish,
                    )

    except BudgetExceeded as exc:
        response = {
            "status": "incomplete",
            "answer": None,
            "error": str(exc),
        }

    except TimeoutError:
        response = {
            "status": "failed",
            "answer": None,
            "error": "Request timeout",
        }

    except asyncio.CancelledError:
        await finish_request(
            request.request_id,
            user.user_id,
            query,
            "cancelled",
            error="Request cancelled",
        )

        raise

    except Exception:
        response = {
            "status": "failed",
            "answer": None,
            "error": "Agent execution failed",
        }

    finally:
        current_budget.reset(budget_context)

    status = response["status"]

    if status == "limit_exceeded":
        status = "incomplete"

    await finish_request(
        request.request_id,
        user.user_id,
        query,
        status,
        answer=response.get("answer"),
        error=response.get("error"),
    )

    return {
        **response,
        **budget.summary(),
        "status": status,
        "request_id": request.request_id,
        "conversation_id": conversation_id,
        "cached": False,
        "ttft": ttft,
        "latency": perf_counter() - started,
    }