from hw3.telemetry import traced

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select

from hw3.agent.models import AgentRequest, Conversation, Message
from hw3.database import SessionLocal


class RequestConflict(Exception):
    pass


def hash_request(query: str, config_version: str):
    payload = json.dumps(
        {
            "query": query,
            "config_version": config_version,
        },
        sort_keys=True,
        ensure_ascii=False,
    )

    return hashlib.sha256(payload.encode()).hexdigest()


@traced("db.start_request")
async def start_request(
    conversation_id: str,
    user_id: str,
    idempotency_key: str,
    query: str,
    config_version: str = "baseline",
):
    request_hash = hash_request(query, config_version)

    async with SessionLocal() as session:
        async with session.begin():
            conversation = await session.scalar(
                select(Conversation)
                .where(
                    Conversation.conversation_id == conversation_id,
                    Conversation.user_id == user_id,
                )
                .with_for_update()
            )

            if conversation is None:
                raise PermissionError("Conversation not found")

            existing = await session.scalar(
                select(AgentRequest).where(
                    AgentRequest.conversation_id == conversation_id,
                    AgentRequest.idempotency_key == idempotency_key,
                )
            )

            if existing is not None:
                if existing.request_hash != request_hash:
                    raise RequestConflict("Different request payload")

                if existing.status == "running":
                    raise RequestConflict("Request already running")

                return existing, False

            running = await session.scalar(
                select(AgentRequest).where(
                    AgentRequest.conversation_id == conversation_id,
                    AgentRequest.status == "running",
                )
            )

            if running is not None:
                raise RequestConflict("Conversation is busy")

            request = AgentRequest(
                request_id=uuid4().hex,
                conversation_id=conversation_id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                config_version=config_version,
                status="running",
                answer=None,
                error=None,
            )

            session.add(request)

        return request, True


@traced("db.finish_request")
async def finish_request(
    request_id: str,
    user_id: str,
    query: str,
    status: str,
    answer: str | None = None,
    error: str | None = None,
):
    if status not in {"completed", "failed", "cancelled", "incomplete"}:
        raise ValueError("Invalid request status")

    if status == "completed" and not answer:
        raise ValueError("Completed request requires an answer")

    async with SessionLocal() as session:
        async with session.begin():
            request = await session.scalar(
                select(AgentRequest)
                .join(Conversation)
                .where(
                    AgentRequest.request_id == request_id,
                    Conversation.user_id == user_id,
                )
                .with_for_update(of=AgentRequest)
            )

            if request is None:
                raise PermissionError("Request not found")

            if request.status != "running":
                raise RequestConflict("Request already finished")

            request.status = status
            request.answer = answer
            request.error = error
            request.finished_at = datetime.now(timezone.utc)

            if status == "completed":
                session.add_all([
                    Message(
                        conversation_id=request.conversation_id,
                        role="user",
                        content=query,
                    ),
                    Message(
                        conversation_id=request.conversation_id,
                        role="assistant",
                        content=answer,
                    ),
                ])