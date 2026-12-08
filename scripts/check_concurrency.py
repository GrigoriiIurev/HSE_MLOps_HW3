import asyncio
from uuid import uuid4

import httpx

from hw3.config import settings


async def main():
    headers = {
        "Authorization": f"Bearer {settings.token_alice}",
        "Idempotency-Key": f"concurrent-{uuid4().hex}",
    }

    payload = {
        "service_id": "upload",
        "subject": "Concurrency test",
        "description": "Testing concurrent requests",
        "priority": "P2",
    }

    async with httpx.AsyncClient(timeout=30) as client:
        responses = await asyncio.gather(
            *[
                client.post(
                    "http://localhost:8001/tickets",
                    headers=headers,
                    json=payload,
                )
                for _ in range(8)
            ]
        )

    ticket_ids = set()

    for i, response in enumerate(responses, start=1):
        print(f"Request {i}: {response.status_code}")
        response.raise_for_status()

        ticket_id = response.json()["ticket_id"]
        ticket_ids.add(ticket_id)

        print(f"Ticket ID: {ticket_id}")

    print(f"Unique ticket IDs: {len(ticket_ids)}")

    assert len(ticket_ids) == 1

    print("Concurrency test passed")


if __name__ == "__main__":
    asyncio.run(main())