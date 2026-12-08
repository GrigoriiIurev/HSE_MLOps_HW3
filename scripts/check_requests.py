import asyncio

from hw3.agent.history import create_conversation, get_history
from hw3.agent.requests import (
    RequestConflict,
    finish_request,
    start_request,
)
from hw3.database import engine


async def main():
    conversation_id = await create_conversation("alice")

    query = "Какой у меня тариф?"
    key = "request-1"

    request, created = await start_request(
        conversation_id,
        "alice",
        key,
        query,
    )

    assert created
    assert request.status == "running"

    print("New request: OK")

    try:
        await start_request(
            conversation_id,
            "alice",
            "request-2",
            "Другой вопрос",
        )
    except RequestConflict:
        print("Busy conversation: OK")
    else:
        raise AssertionError("Concurrent request accepted")

    await finish_request(
        request.request_id,
        "alice",
        query,
        "completed",
        answer="Ваш тариф — Team.",
    )

    repeated, created = await start_request(
        conversation_id,
        "alice",
        key,
        query,
    )

    assert not created
    assert repeated.request_id == request.request_id
    assert repeated.answer == "Ваш тариф — Team."

    print("Idempotency: OK")

    try:
        await start_request(
            conversation_id,
            "alice",
            key,
            "Изменённый запрос",
        )
    except RequestConflict:
        print("Payload conflict: OK")
    else:
        raise AssertionError("Modified payload accepted")

    history = await get_history(
        conversation_id,
        "alice",
    )

    assert len(history) == 2

    print("No duplicate messages: OK")

    request, created = await start_request(
        conversation_id,
        "alice",
        "request-3",
        "Новый вопрос",
    )

    await finish_request(
        request.request_id,
        "alice",
        "Новый вопрос",
        "failed",
        error="Simulated LLM failure",
    )

    history = await get_history(
        conversation_id,
        "alice",
    )

    assert len(history) == 2

    print("Failed request handling: OK")

    await engine.dispose()

    print("All request checks passed")


if __name__ == "__main__":
    asyncio.run(main())