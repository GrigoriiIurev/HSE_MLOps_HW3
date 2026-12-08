from pathlib import Path

from qdrant_client.models import Distance, PointStruct, VectorParams

from hw3.agent.documents import build_chunks, load_documents
from hw3.agent.embeddings import EMBEDDING_DIM, embed_documents
from hw3.agent.vector_store import KNOWLEDGE_COLLECTION, client


def index_knowledge(
    path=Path("data/knowledge.jsonl"),
    collection_name=KNOWLEDGE_COLLECTION,
):
    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(
                size=EMBEDDING_DIM,
                distance=Distance.COSINE,
            ),
        )

    documents = load_documents(path)
    chunks = build_chunks(documents)

    texts = [
        f'{chunk["title"]}\n{chunk["text"]}'
        for chunk in chunks
    ]

    embeddings = embed_documents(texts)

    points = [
        PointStruct(
            id=chunk["chunk_id"],
            vector=embedding,
            payload=chunk,
        )
        for chunk, embedding in zip(chunks, embeddings)
    ]

    if points:
        client.upsert(
            collection_name=collection_name,
            points=points,
            wait=True,
        )

    current_ids = {chunk["chunk_id"] for chunk in chunks}

    obsolete_ids = []
    offset = None

    while True:
        records, offset = client.scroll(
            collection_name=collection_name,
            limit=100,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )

        obsolete_ids.extend(
            record.id
            for record in records
            if str(record.id) not in current_ids
        )

        if offset is None:
            break

    if obsolete_ids:
        client.delete(
            collection_name=collection_name,
            points_selector=obsolete_ids,
            wait=True,
        )

    return {
        "processed": len(chunks),
        "deleted": len(obsolete_ids),
        "total": client.count(
            collection_name=collection_name,
            exact=True,
        ).count,
    }


def main():
    result = index_knowledge()

    print(f"Processed chunks: {result['processed']}")
    print(f"Deleted chunks: {result['deleted']}")
    print(f"Points in Qdrant: {result['total']}")


if __name__ == "__main__":
    main()