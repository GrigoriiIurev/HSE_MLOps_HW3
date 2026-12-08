import asyncio

from hw3.agent.rag import search_knowledge
from hw3.database import SessionLocal, engine
from hw3.service.models import Identity


async def main():
    async with SessionLocal() as session:
        user = await session.get(Identity, "alice")

    query = "Какой максимальный размер файла на тарифе Team?"

    results = await asyncio.to_thread(
        search_knowledge,
        query,
        user,
    )

    print(f"Query: {query}")
    print(f"User: {user.user_id}")
    print()

    for result in results:
        print(f"Document: {result['document_id']}")
        print(f"Version: {result['version']}")
        print(f"Score: {result['score']:.4f}")
        print(f"Scope: {result['scope']}")
        print(f"Status: {result['status']}")
        print(f"Text: {result['text']}")
        print("-" * 60)

        assert result["status"] == "current"

    assert any(
        result["document_id"] == "upload_limits"
        for result in results
    )

    print("RAG search test passed")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())