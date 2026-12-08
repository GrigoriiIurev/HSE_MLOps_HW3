import json
from uuid import uuid4

from hw3.agent.index_knowledge import index_knowledge
from hw3.agent.rag import search_knowledge
from hw3.agent.vector_store import client
from hw3.service.models import Identity


def test_document_update(tmp_path):
    collection = f"test_knowledge_{uuid4().hex}"
    path = tmp_path / "knowledge.jsonl"

    user = Identity(
        user_id="alice",
        tenant_id="aurora",
        role="user",
    )

    document = {
        "document_id": "test_upload_policy",
        "version": 1,
        "title": "Тестовый лимит загрузки",
        "text": "Максимальный размер файла — 500 МиБ.",
        "scope": "public",
        "tenant_id": None,
        "status": "current",
    }

    try:
        path.write_text(
            json.dumps(document, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        index_knowledge(path, collection)

        results = search_knowledge(
            "Максимальный размер файла",
            user,
            collection_name=collection,
        )

        assert len(results) == 1
        assert results[0]["version"] == 1
        assert "500" in results[0]["text"]

        old_document = {
            **document,
            "status": "obsolete",
        }

        new_document = {
            **document,
            "version": 2,
            "text": "Максимальный размер файла — 2000 МиБ.",
        }

        path.write_text(
            "\n".join(
                json.dumps(doc, ensure_ascii=False)
                for doc in [old_document, new_document]
            ) + "\n",
            encoding="utf-8",
        )

        index_knowledge(path, collection)

        results = search_knowledge(
            "Максимальный размер файла",
            user,
            collection_name=collection,
        )

        assert len(results) == 1
        assert results[0]["version"] == 2
        assert "2000" in results[0]["text"]

        assert client.count(collection, exact=True).count == 2

        index_knowledge(path, collection)

        assert client.count(collection, exact=True).count == 2

    finally:
        if client.collection_exists(collection):
            client.delete_collection(collection)