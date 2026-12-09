from hw3.telemetry import traced

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx

from hw3.agent.faults import fault_transport
from sqlalchemy import select, update

from hw3.agent.models import Conversation, TicketConfirmation
from hw3.config import settings
from hw3.database import SessionLocal
from hw3.service.schemas import TicketCreate, TicketResponse


CONFIRMATION_TTL = 600


class ConfirmationConflict(Exception):
    pass


def serialize_payload(payload):
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def hash_payload(payload):
    return hashlib.sha256(
        serialize_payload(payload).encode()
    ).hexdigest()


def validate_user_token(user_id, token):
    tokens = {
        "alice": settings.token_alice,
        "anton": settings.token_anton,
        "olga": settings.token_olga,
        "boris": settings.token_boris,
    }

    expected = tokens.get(user_id)

    if expected is None or not secrets.compare_digest(
        expected,
        token,
    ):
        raise PermissionError("Invalid user credentials")


@traced("ticket.propose")
async def propose_ticket(
    user_id: str,
    conversation_id: str,
    payload: dict,
):
    validated = TicketCreate.model_validate(payload)
    payload = validated.model_dump(mode="json")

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

            await session.execute(
                update(TicketConfirmation)
                .where(
                    TicketConfirmation.conversation_id == conversation_id,
                    TicketConfirmation.status == "pending",
                )
                .values(status="cancelled")
            )

            proposal = TicketConfirmation(
                confirmation_id=uuid4().hex,
                user_id=user_id,
                conversation_id=conversation_id,
                payload=serialize_payload(payload),
                payload_hash=hash_payload(payload),
                status="pending",
                ticket_id=None,
                expires_at=datetime.now(timezone.utc)
                + timedelta(seconds=CONFIRMATION_TTL),
            )

            session.add(proposal)

    return {
        "confirmation_id": proposal.confirmation_id,
        "payload": payload,
        "payload_hash": proposal.payload_hash,
        "status": proposal.status,
        "expires_at": proposal.expires_at.isoformat(),
    }


@traced("ticket.confirm")
async def confirm_ticket(
    user_id: str,
    conversation_id: str,
    confirmation_id: str,
    payload_hash: str,
    token: str,
):
    validate_user_token(user_id, token)

    expired = False

    async with SessionLocal() as session:
        async with session.begin():
            proposal = await session.scalar(
                select(TicketConfirmation)
                .where(
                    TicketConfirmation.confirmation_id == confirmation_id,
                    TicketConfirmation.user_id == user_id,
                    TicketConfirmation.conversation_id == conversation_id,
                )
                .with_for_update()
            )

            if proposal is None:
                raise PermissionError("Confirmation not found")

            if proposal.payload_hash != payload_hash:
                raise ConfirmationConflict("Payload mismatch")

            if proposal.status == "completed":
                return {
                    "status": "completed",
                    "ticket_id": proposal.ticket_id,
                    "cached": True,
                }

            if proposal.status not in {"pending", "confirmed"}:
                raise ConfirmationConflict("Invalid confirmation status")

            if (
                proposal.status == "pending"
                and proposal.expires_at <= datetime.now(timezone.utc)
            ):
                proposal.status = "expired"
                expired = True

            else:
                payload = json.loads(proposal.payload)

                if hash_payload(payload) != proposal.payload_hash:
                    raise ConfirmationConflict("Stored payload mismatch")

                if proposal.status == "pending":
                    proposal.status = "confirmed"
                    proposal.confirmed_at = datetime.now(timezone.utc)

    if expired:
        raise ConfirmationConflict("Confirmation expired")

    async with httpx.AsyncClient(
        **fault_transport(),
        base_url=settings.service_url,
        timeout=10,
        headers={
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": confirmation_id,
            "X-Internal-Key": (
                settings.service_internal_key.get_secret_value()
            ),
        },
    ) as client:
        response = await client.post(
            "/tickets",
            json=payload,
        )

        response.raise_for_status()

        ticket = TicketResponse.model_validate(response.json())

    if ticket.user_id != user_id:
        raise ConfirmationConflict("Ticket owner mismatch")

    async with SessionLocal() as session:
        async with session.begin():
            proposal = await session.scalar(
                select(TicketConfirmation)
                .where(
                    TicketConfirmation.confirmation_id == confirmation_id,
                    TicketConfirmation.user_id == user_id,
                )
                .with_for_update()
            )

            proposal.status = "completed"
            proposal.ticket_id = ticket.ticket_id

    return {
        "status": "completed",
        "ticket_id": ticket.ticket_id,
        "cached": False,
    }


async def cancel_confirmation(
    user_id: str,
    confirmation_id: str,
):
    async with SessionLocal() as session:
        async with session.begin():
            proposal = await session.scalar(
                select(TicketConfirmation)
                .where(
                    TicketConfirmation.confirmation_id == confirmation_id,
                    TicketConfirmation.user_id == user_id,
                )
                .with_for_update()
            )

            if proposal is None:
                raise PermissionError("Confirmation not found")

            if proposal.status != "pending":
                raise ConfirmationConflict("Cannot cancel confirmation")

            proposal.status = "cancelled"