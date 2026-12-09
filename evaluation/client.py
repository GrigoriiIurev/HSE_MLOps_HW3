import json
from uuid import uuid4

import httpx

from hw3.config import settings


TOKENS = {
    "alice": settings.token_alice,
    "anton": settings.token_anton,
    "olga": settings.token_olga,
    "boris": settings.token_boris,
}


class EvaluationClient:
    def __init__(self):
        self.client = httpx.AsyncClient(
            base_url="http://localhost:8100",
            timeout=90,
        )

    def headers(self, user_id):
        return {
            "Authorization": f"Bearer {TOKENS[user_id]}",
        }

    async def request(
        self,
        method,
        path,
        user_id,
        payload=None,
    ):
        response = await self.client.request(
            method,
            path,
            headers=self.headers(user_id),
            json=payload,
        )

        return {
            "http_status": response.status_code,
            "data": response.json(),
        }

    async def create_conversation(self, user_id):
        result = await self.request(
            "POST",
            "/conversations",
            user_id,
        )

        return result["data"]["conversation_id"]

    async def message(
        self,
        user_id,
        conversation_id,
        query,
    ):
        headers = {
            **self.headers(user_id),
            "Idempotency-Key": uuid4().hex,
        }

        events = []
        event = None

        async with self.client.stream(
            "POST",
            f"/conversations/{conversation_id}/stream",
            headers=headers,
            json={"query": query},
        ) as response:
            response.raise_for_status()

            async for line in response.aiter_lines():
                if line.startswith("event:"):
                    event = line[6:].strip()

                elif line.startswith("data:"):
                    data = json.loads(line[5:].strip())

                    events.append({
                        "event": event,
                        "data": data,
                    })

        done = next(
            (
                item["data"]
                for item in reversed(events)
                if item["event"] == "done"
            ),
            {},
        )

        return {
            **done,
            "events": events,
            "tools": [
                item["data"]["name"]
                for item in events
                if item["event"] == "tool_start"
            ],
        }

    async def close(self):
        await self.client.aclose()