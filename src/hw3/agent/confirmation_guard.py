from datetime import datetime, timezone

from sqlalchemy import select

from hw3.agent.confirmation import serialize_payload
from hw3.agent.models import TicketConfirmation
from hw3.database import SessionLocal


def is_text_confirmation(query: str):
    normalized = query.lower().strip().strip(".!,? ")

    return normalized in {
        "да",
        "подтверждаю",
        "да, подтверждаю",
        "да подтверждаю",
        "согласен",
        "согласна",
        "да, согласен",
        "да, согласна",
        "подтверждаю создание обращения",
    }


async def get_pending_confirmation(
    user_id: str,
    conversation_id: str,
):
    async with SessionLocal() as session:
        proposal = await session.scalar(
            select(TicketConfirmation)
            .where(
                TicketConfirmation.user_id == user_id,
                TicketConfirmation.conversation_id == conversation_id,
                TicketConfirmation.status == "pending",
                TicketConfirmation.expires_at > datetime.now(timezone.utc),
            )
            .order_by(TicketConfirmation.created_at.desc())
            .limit(1)
        )

        if proposal is None:
            return None

        return {
            "confirmation_id": proposal.confirmation_id,
            "payload_hash": proposal.payload_hash,
            "status": proposal.status,
            "expires_at": proposal.expires_at.isoformat(),
        }