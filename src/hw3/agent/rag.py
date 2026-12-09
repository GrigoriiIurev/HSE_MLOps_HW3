from qdrant_client.models import FieldCondition, Filter, MatchValue

from hw3.agent.embeddings import embed_query
from hw3.agent.vector_store import KNOWLEDGE_COLLECTION, client
from hw3.service.models import Identity
from hw3.telemetry import traced, set_attributes, add_event


def build_access_filter(user: Identity):
    allowed = [
        FieldCondition(
            key="scope",
            match=MatchValue(value="public"),
        ),
        Filter(
            must=[
                FieldCondition(
                    key="scope",
                    match=MatchValue(value="tenant"),
                ),
                FieldCondition(
                    key="tenant_id",
                    match=MatchValue(value=user.tenant_id),
                ),
            ]
        ),
    ]

    if user.role == "operator":
        allowed.append(
            Filter(
                must=[
                    FieldCondition(
                        key="scope",
                        match=MatchValue(value="operator"),
                    ),
                    FieldCondition(
                        key="tenant_id",
                        match=MatchValue(value=user.tenant_id),
                    ),
                ]
            )
        )

    return Filter(
        must=[
            FieldCondition(
                key="status",
                match=MatchValue(value="current"),
            ),
            Filter(should=allowed),
        ]
    )


@traced("rag.retrieve")
def search_knowledge(
    query: str,
    user: Identity,
    top_k: int = 5,
    collection_name: str = KNOWLEDGE_COLLECTION,
):
    scopes = ["public", "tenant"]

    if user.role == "operator":
        scopes.append("operator")

    set_attributes({
        "rag.collection": collection_name,
        "rag.top_k": top_k,
        "rag.filter.status": "current",
        "rag.filter.scopes": scopes,
        "rag.filter.tenant_id": user.tenant_id,
        "rag.filter.role": user.role,
        "rag.query_length": len(query),
    })

    embedding = embed_query(query)

    results = client.query_points(
        collection_name=collection_name,
        query=embedding,
        query_filter=build_access_filter(user),
        limit=top_k,
        with_payload=True,
    ).points

    documents = [
        {
            **point.payload,
            "score": point.score,
        }
        for point in results
    ]

    set_attributes({
        "rag.retrieved_count": len(documents),
    })

    for rank, document in enumerate(documents, start=1):
        add_event("rag.document_retrieved", {
            "document.id": str(
                document.get("document_id", "")
            ),
            "document.version": str(
                document.get("version", "")
            ),
            "document.chunk_id": str(
                document.get("chunk_id", "")
            ),
            "document.scope": str(
                document.get("scope", "")
            ),
            "document.score": float(document["score"]),
            "document.rank": rank,
        })

    return documents