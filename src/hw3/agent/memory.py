from hw3.telemetry import traced

import asyncio
from uuid import uuid4

from qdrant_client.models import (
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
)
from sqlalchemy import select

from hw3.agent.embeddings import embed_documents, embed_query
from hw3.agent.models import MemoryFact
from hw3.agent.vector_store import (
    MEMORY_COLLECTION,
    client,
    init_collection,
)
from hw3.database import SessionLocal


def serialize_fact(fact):
    return {
        "memory_id": fact.memory_id,
        "user_id": fact.user_id,
        "content": fact.content,
        "version": fact.version,
        "deleted": fact.deleted,
    }


def validate_content(content):
    content = content.strip()

    if not content or len(content) > 2000:
        raise ValueError("Invalid memory content")

    return content


def index_fact(fact):
    embedding = embed_documents([fact["content"]])[0]

    client.upsert(
        collection_name=MEMORY_COLLECTION,
        points=[
            PointStruct(
                id=fact["memory_id"],
                vector=embedding,
                payload={
                    "user_id": fact["user_id"],
                    "version": fact["version"],
                },
            )
        ],
        wait=True,
    )


@traced("memory.save")
async def save_memory(user_id: str, content: str):
    content = validate_content(content)

    fact = MemoryFact(
        memory_id=uuid4().hex,
        user_id=user_id,
        content=content,
        version=1,
        deleted=False,
    )

    async with SessionLocal() as session:
        async with session.begin():
            session.add(fact)

    result = serialize_fact(fact)

    await asyncio.to_thread(index_fact, result)

    return result


async def get_memory(user_id: str, memory_id: str):
    async with SessionLocal() as session:
        fact = await session.scalar(
            select(MemoryFact).where(
                MemoryFact.memory_id == memory_id,
                MemoryFact.user_id == user_id,
                MemoryFact.deleted.is_(False),
            )
        )

        if fact is None:
            raise PermissionError("Memory not found")

        return serialize_fact(fact)


@traced("memory.update")
async def update_memory(
    user_id: str,
    memory_id: str,
    content: str,
):
    content = validate_content(content)

    async with SessionLocal() as session:
        async with session.begin():
            fact = await session.scalar(
                select(MemoryFact)
                .where(
                    MemoryFact.memory_id == memory_id,
                    MemoryFact.user_id == user_id,
                    MemoryFact.deleted.is_(False),
                )
                .with_for_update()
            )

            if fact is None:
                raise PermissionError("Memory not found")

            fact.content = content
            fact.version += 1

            result = serialize_fact(fact)

    await asyncio.to_thread(index_fact, result)

    return result


@traced("memory.delete")
async def delete_memory(user_id: str, memory_id: str):
    async with SessionLocal() as session:
        async with session.begin():
            fact = await session.scalar(
                select(MemoryFact)
                .where(
                    MemoryFact.memory_id == memory_id,
                    MemoryFact.user_id == user_id,
                    MemoryFact.deleted.is_(False),
                )
                .with_for_update()
            )

            if fact is None:
                raise PermissionError("Memory not found")

            fact.deleted = True
            fact.version += 1

    await asyncio.to_thread(
        client.delete,
        collection_name=MEMORY_COLLECTION,
        points_selector=[memory_id],
        wait=True,
    )


def find_candidates(user_id, query, top_k):
    embedding = embed_query(query)

    return client.query_points(
        collection_name=MEMORY_COLLECTION,
        query=embedding,
        query_filter=Filter(
            must=[
                FieldCondition(
                    key="user_id",
                    match=MatchValue(value=user_id),
                ),
            ]
        ),
        limit=top_k * 3,
        with_payload=True,
    ).points


@traced("memory.search")
async def search_memory(
    user_id: str,
    query: str,
    top_k: int = 3,
):
    if not 1 <= top_k <= 20:
        raise ValueError("Invalid top_k")

    candidates = await asyncio.to_thread(
        find_candidates,
        user_id,
        query,
        top_k,
    )

    results = []

    async with SessionLocal() as session:
        for point in candidates:
            memory_id = str(point.id).replace("-", "")

            fact = await session.scalar(
                select(MemoryFact).where(
                    MemoryFact.memory_id == memory_id,
                    MemoryFact.user_id == user_id,
                    MemoryFact.deleted.is_(False),
                )
            )

            if fact is None:
                continue

            if fact.version != point.payload.get("version"):
                continue

            results.append({
                **serialize_fact(fact),
                "score": point.score,
            })

            if len(results) >= top_k:
                break

    return results


def rebuild_collection(facts):
    if client.collection_exists(MEMORY_COLLECTION):
        client.delete_collection(MEMORY_COLLECTION)

    init_collection(MEMORY_COLLECTION)

    for fact in facts:
        index_fact(fact)


async def rebuild_memory_index():
    async with SessionLocal() as session:
        stmt = select(MemoryFact).where(
            MemoryFact.deleted.is_(False)
        )

        facts = (await session.scalars(stmt)).all()

        records = [
            serialize_fact(fact)
            for fact in facts
        ]

    await asyncio.to_thread(
        rebuild_collection,
        records,
    )

    return len(records)