import asyncio
import json

from contextlib import suppress

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from hw3.agent.api_schemas import MessageRequest
from hw3.agent.requests import RequestConflict
from hw3.agent.runner import run_request
from hw3.service.auth import get_current_user
from hw3.service.models import Identity


router = APIRouter()

bearer = HTTPBearer(auto_error=False)


async def get_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    return credentials.credentials


def encode_event(event, data):
    payload = json.dumps(
        data,
        ensure_ascii=False,
    )

    return f"event: {event}\ndata: {payload}\n\n"


async def event_stream(
    query,
    user,
    token,
    conversation_id,
    idempotency_key,
):
    queue = asyncio.Queue(maxsize=100)

    async def emit(event, data):
        await queue.put((event, data))

    async def worker():
        try:
            result = await run_request(
                query,
                user,
                token,
                conversation_id,
                idempotency_key,
                emit=emit,
            )

            if result.get("cached"):
                await emit(
                    "start",
                    {
                        "request_id": result["request_id"],
                        "conversation_id": conversation_id,
                        "cached": True,
                    },
                )

                if result["status"] == "completed":
                    await emit(
                        "message",
                        {
                            "content": result["answer"],
                            "cached": True,
                        },
                    )

            if result["status"] != "completed":
                await emit(
                    "error",
                    {
                        "message": (
                            result.get("error")
                            or "Request incomplete"
                        ),
                    },
                )

            if (
                result["status"] == "completed"
                and result.get("confirmation")
            ):
                await emit(
                    "confirmation",
                    result["confirmation"],
                )

            await emit(
                "done",
                {
                    "request_id": result["request_id"],
                    "status": result["status"],
                    "cached": result.get("cached", False),
                    "answer": result.get("answer"),
                    "ttft": result.get("ttft"),
                    "latency": result.get("latency"),
                    "input_tokens": result.get("input_tokens"),
                    "output_tokens": result.get("output_tokens"),
                    "cache_hit_tokens": result.get("cache_hit_tokens"),
                    "cache_miss_tokens": result.get("cache_miss_tokens"),
                    "provider_attempts": result.get("provider_attempts"),
                    "cost_usd": result.get("cost_usd"),
                    "trace_id": result.get("trace_id"),
                    "llm_calls": result.get("llm_calls"),
                    "tool_calls": result.get("tool_calls"),
                },
            )

        except (RequestConflict, PermissionError) as exc:
            await emit(
                "error",
                {"message": str(exc)},
            )

            await emit(
                "done",
                {"status": "rejected"},
            )

        except Exception:
            await emit(
                "error",
                {"message": "Streaming failed"},
            )

            await emit(
                "done",
                {"status": "failed"},
            )

    task = asyncio.create_task(worker())

    try:
        while True:
            event, data = await queue.get()

            yield encode_event(event, data)

            if event == "done":
                break

    finally:
        if not task.done():
            task.cancel()

        with suppress(asyncio.CancelledError):
            await task


@router.post(
    "/conversations/{conversation_id}/stream"
)
async def stream_message(
    conversation_id: str,
    payload: MessageRequest,
    idempotency_key: str = Header(
        min_length=1,
        max_length=128,
    ),
    user: Identity = Depends(get_current_user),
    token: str = Depends(get_token),
):
    return StreamingResponse(
        event_stream(
            payload.query,
            user,
            token,
            conversation_id,
            idempotency_key,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )