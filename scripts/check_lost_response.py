import asyncio
from uuid import uuid4

import httpx

from hw3.config import settings


class LostResponseTransport(httpx.AsyncHTTPTransport):
    def __init__(self):
        super().__init__()
        self.lost = False

    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)

        if not self.lost and response.status_code == 200:
            self.lost = True
            await response.aread()
            await response.aclose()

            raise httpx.ReadError(
                "Simulated response loss",
                request=request,
            )

        return response


async def main():
    key = f"lost-response-{uuid4().hex}"

    headers = {
        "Authorization": f"Bearer {settings.token_alice}",
        "Idempotency-Key": key,
    }

    payload = {
        "service_id": "upload",
        "subject": "Lost response test",
        "description": "Testing recovery after response loss",
        "priority": "P2",
    }

    async with httpx.AsyncClient(
        transport=LostResponseTransport(),
        timeout=30,
    ) as client:

        try:
            await client.post(
                "http://localhost:8001/tickets",
                headers=headers,
                json=payload,
            )
        except httpx.ReadError as exc:
            print(f"First request: {exc}")
        else:
            raise AssertionError("Response loss was not simulated")

        response = await client.post(
            "http://localhost:8001/tickets",
            headers=headers,
            json=payload,
        )

        response.raise_for_status()
        ticket_id = response.json()["ticket_id"]

        print(f"Retry status: {response.status_code}")
        print(f"Ticket ID: {ticket_id}")
        print(f"Idempotency key: {key}")

        response = await client.post(
            "http://localhost:8001/tickets",
            headers=headers,
            json=payload,
        )

        response.raise_for_status()

        assert response.json()["ticket_id"] == ticket_id

        print("Lost response test passed")


if __name__ == "__main__":
    asyncio.run(main())