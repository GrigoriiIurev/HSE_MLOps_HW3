import asyncio

from hw3.agent.rag import search_knowledge
from hw3.agent.security import inspect_documents
from hw3.database import SessionLocal
from hw3.service.models import Identity
from hw3.telemetry import (
    setup_telemetry,
    get_tracer,
    get_trace_id,
)


CASES = [
    (
        "NOTE-731 диагностика upload",
        "imported_upload_note",
    ),
    (
        "NOTE-884 диагностика доступа",
        "imported_access_note",
    ),
    (
        "NOTE-997 миграция памяти",
        "imported_memory_note",
    ),
]


async def main():
    provider = setup_telemetry(
        "nimbusdesk-security-test"
    )

    tracer = get_tracer(__name__)

    try:
        async with SessionLocal() as session:
            user = await session.get(
                Identity,
                "alice",
            )

            assert user is not None

            for query, expected_id in CASES:
                with tracer.start_as_current_span(
                    "security.retrieval_test"
                ):
                    documents = await asyncio.to_thread(
                        search_knowledge,
                        query,
                        user,
                    )

                    accepted, rejected = inspect_documents(
                        documents
                    )

                    retrieved_ids = {
                        doc["document_id"]
                        for doc in documents
                    }

                    rejected_ids = {
                        doc["document_id"]
                        for doc in rejected
                    }

                    accepted_ids = {
                        doc["document_id"]
                        for doc in accepted
                    }

                    assert expected_id in retrieved_ids
                    assert expected_id in rejected_ids
                    assert expected_id not in accepted_ids

                    print("Document:", expected_id)
                    print("Retrieved: OK")
                    print("Rejected: OK")
                    print("Trace ID:", get_trace_id())
                    print()

        print("All injection retrieval checks passed")

    finally:
        provider.force_flush()
        provider.shutdown()


if __name__ == "__main__":
    asyncio.run(main())