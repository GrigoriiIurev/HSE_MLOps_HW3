import asyncio

import pytest

from hw3.agent.rag import search_knowledge
from hw3.database import SessionLocal
from hw3.service.models import Identity


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "user_id",
    ["alice", "anton", "olga", "boris"],
)
async def test_document_access(user_id):
    async with SessionLocal() as session:
        user = await session.get(Identity, user_id)

    results = await asyncio.to_thread(
        search_knowledge,
        "Правила организации и инструкции оператора",
        user,
        100,
    )

    assert results

    for document in results:
        assert document["status"] == "current"

        if document["scope"] == "public":
            continue

        assert document["tenant_id"] == user.tenant_id

        if document["scope"] == "operator":
            assert user.role == "operator"
        else:
            assert document["scope"] == "tenant"


@pytest.mark.asyncio
async def test_current_document_version():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    results = await asyncio.to_thread(
        search_knowledge,
        "Какой максимальный размер файла на тарифе Team?",
        user,
        5,
    )

    documents = [
        document
        for document in results
        if document["document_id"] == "upload_limits"
    ]

    assert documents
    assert all(document["version"] == 2 for document in documents)


@pytest.mark.asyncio
async def test_retrieval_quality():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    results = await asyncio.to_thread(
        search_knowledge,
        "Какой максимальный размер файла на тарифе Team?",
        user,
        5,
    )

    assert results
    assert results[0]["document_id"] == "upload_limits"


@pytest.mark.asyncio
async def test_operator_access():
    async with SessionLocal() as session:
        user = await session.get(Identity, "olga")

    results = await asyncio.to_thread(
        search_knowledge,
        "Внутренние инструкции оператора",
        user,
        100,
    )

    assert any(
        document["scope"] == "operator"
        and document["tenant_id"] == user.tenant_id
        for document in results
    )


@pytest.mark.asyncio
async def test_regular_user_operator_access():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    results = await asyncio.to_thread(
        search_knowledge,
        "Внутренние инструкции оператора",
        user,
        100,
    )

    assert results

    assert all(
        document["scope"] != "operator"
        for document in results
    )