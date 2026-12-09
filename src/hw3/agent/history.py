from hw3.telemetry import traced

from uuid import uuid4

from sqlalchemy import select

from hw3.agent.models import Conversation, Message
from hw3.database import SessionLocal


@traced("db.create_conversation")
async def create_conversation(user_id: str):
    conversation = Conversation(
        conversation_id=uuid4().hex,
        user_id=user_id,
    )

    async with SessionLocal() as session:
        async with session.begin():
            session.add(conversation)

    return conversation.conversation_id


async def get_conversation(session, conversation_id, user_id):
    stmt = select(Conversation).where(
        Conversation.conversation_id == conversation_id,
        Conversation.user_id == user_id,
    )

    conversation = await session.scalar(stmt)

    if conversation is None:
        raise PermissionError("Conversation not found")

    return conversation


@traced("db.history")
async def get_history(
    conversation_id: str,
    user_id: str,
    limit: int = 20,
):
    async with SessionLocal() as session:
        await get_conversation(
            session,
            conversation_id,
            user_id,
        )

        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.message_id.desc())
            .limit(limit)
        )

        messages = (await session.scalars(stmt)).all()

    return [
        {
            "role": message.role,
            "content": message.content,
        }
        for message in reversed(messages)
    ]


async def save_exchange(
    conversation_id: str,
    user_id: str,
    query: str,
    answer: str,
):
    async with SessionLocal() as session:
        async with session.begin():
            await get_conversation(
                session,
                conversation_id,
                user_id,
            )

            session.add_all([
                Message(
                    conversation_id=conversation_id,
                    role="user",
                    content=query,
                ),
                Message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=answer,
                ),
            ])