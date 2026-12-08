import asyncio
from time import perf_counter
from uuid import uuid4

import httpx

from hw3.config import settings


async def main():
    headers = {
        "Authorization": f"Bearer {settings.token_alice}",
    }

    async with httpx.AsyncClient(
        base_url="http://localhost:8000",
        headers=headers,
        timeout=90,
    ) as client:
        response = await client.post("/conversations")
        response.raise_for_status()

        conversation_id = response.json()["conversation_id"]

        started = perf_counter()

        async with client.stream(
            "POST",
            f"/conversations/{conversation_id}/stream",
            json={
                "query": (
                    "Какой у меня тариф и какой максимальный "
                    "размер загружаемого файла?"
                ),
            },
            headers={
                "Idempotency-Key": uuid4().hex,
            },
        ) as response:
            response.raise_for_status()

            assert response.headers["content-type"].startswith(
                "text/event-stream"
            )

            async for line in response.aiter_lines():
                if line:
                    elapsed = perf_counter() - started

                    print(
                        f"[{elapsed:.3f}s] {line}",
                        flush=True,
                    )

        response = await client.get(
            f"/conversations/{conversation_id}/history"
        )

        response.raise_for_status()

        messages = response.json()["messages"]

        assert len(messages) == 2

        print("History saved: OK")
        print("SSE check passed")


if __name__ == "__main__":
    asyncio.run(main())