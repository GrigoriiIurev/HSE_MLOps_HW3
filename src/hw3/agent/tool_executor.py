import asyncio
import json

from hw3.agent.experiment import get_config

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
from hw3.telemetry import traced, set_attributes


@traced("tool.execute")
async def execute_tool(
    name: str,
    arguments: str,
    user: Identity,
    token: str,
    conversation_id: str | None = None,
):
    validate_user_token(user.user_id, token)

    set_attributes(
        {
            "tool.name": name if name in TOOL_SCHEMAS else "unknown",
            "tool.arguments_length": len(arguments),
        }
    )

    def success(result):
        set_attributes(
            {
                "tool.success": True,
                "tool.result": json.dumps(result, ensure_ascii=False),
            }
        )

        return result

    def failure(message, status_code=None):
        set_attributes(
            {
                "tool.success": False,
                "tool.error": message,
                "tool.status_code": status_code,
            }
        )

        result = {"error": message}

        if status_code is not None:
            result["status_code"] = status_code

        return result

    schema = TOOL_SCHEMAS.get(name)

    if schema is None:
        return failure("Unknown tool")

    try:
        args = schema.model_validate_json(arguments)

    except ValidationError:
        return failure("Invalid tool arguments")

    set_attributes(
        {
            "tool.arguments_valid": True,
            "tool.arguments": json.dumps(
                args.model_dump(mode="json"), ensure_ascii=False
            ),
        }
    )

    if name == "create_ticket":
        if conversation_id is None:
            return failure("Conversation required")

        proposal = await propose_ticket(
            user.user_id,
            conversation_id,
            args.model_dump(mode="json"),
        )

        set_attributes(
            {
                "ticket.confirmation_required": True,
                "ticket.confirmation_id": (proposal["confirmation_id"]),
            }
        )

        return success(
            {
                "status": "confirmation_required",
                "proposal": proposal,
            }
        )

    if name == "search_knowledge":
        try:
            documents = await asyncio.to_thread(
                search_knowledge,
                args.query,
                user,
                top_k=get_config().rag_top_k,
            )

            accepted, rejected = inspect_documents(documents)

            set_attributes(
                {
                    "rag.retrieved_count": len(documents),
                    "rag.accepted_count": len(accepted),
                    "rag.rejected_count": len(rejected),
                }
            )

            return success(
                {
                    "documents": accepted,
                    "rejected_count": len(rejected),
                }
            )

        except Exception:
            return failure("Knowledge search unavailable")

    if name == "get_account":
        path = "/account"

    elif name == "get_service_status":
        path = f"/status/{args.service_id}"

    elif name == "get_ticket":
        path = f"/tickets/{args.ticket_id}"

    else:
        return failure("Unknown tool")

    try:
        async with httpx.AsyncClient(
            base_url=settings.service_url,
            timeout=10,
            headers={
                "Authorization": f"Bearer {token}",
            },
        ) as client:
            response = await client.get(path)

        set_attributes(
            {
                "tool.http_status": response.status_code,
            }
        )

        if response.status_code != 200:
            return failure(
                "Service request failed",
                response.status_code,
            )

        return success(response.json())

    except httpx.RequestError:
        return failure("Service unavailable")
