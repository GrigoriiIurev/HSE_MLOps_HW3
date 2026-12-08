import asyncio

import httpx
from pydantic import ValidationError

from hw3.agent.confirmation import (
    propose_ticket,
    validate_user_token,
)
from hw3.agent.rag import search_knowledge
from hw3.agent.schemas import TOOL_SCHEMAS
from hw3.agent.security import inspect_documents
from hw3.config import settings
from hw3.service.models import Identity


async def execute_tool(
    name: str,
    arguments: str,
    user: Identity,
    token: str,
    conversation_id: str | None = None,
):
    validate_user_token(user.user_id, token)

    schema = TOOL_SCHEMAS.get(name)

    if schema is None:
        return {"error": "Unknown tool"}

    try:
        args = schema.model_validate_json(arguments)
    except ValidationError:
        return {"error": "Invalid tool arguments"}

    if name == "create_ticket":
        if conversation_id is None:
            return {"error": "Conversation required"}

        proposal = await propose_ticket(
            user.user_id,
            conversation_id,
            args.model_dump(mode="json"),
        )

        return {
            "status": "confirmation_required",
            "proposal": proposal,
        }

    if name == "search_knowledge":
        try:
            documents = await asyncio.to_thread(
                search_knowledge,
                args.query,
                user,
            )

            accepted, rejected = inspect_documents(documents)

            return {
                "documents": accepted,
                "rejected_count": len(rejected),
            }

        except Exception:
            return {"error": "Knowledge search unavailable"}

    if name == "get_account":
        path = "/account"

    elif name == "get_service_status":
        path = f"/status/{args.service_id}"

    elif name == "get_ticket":
        path = f"/tickets/{args.ticket_id}"

    else:
        return {"error": "Unknown tool"}

    try:
        async with httpx.AsyncClient(
            base_url=settings.service_url,
            timeout=10,
            headers={
                "Authorization": f"Bearer {token}",
            },
        ) as client:
            response = await client.get(path)

        if response.status_code != 200:
            return {
                "error": "Service request failed",
                "status_code": response.status_code,
            }

        return response.json()

    except httpx.RequestError:
        return {"error": "Service unavailable"}