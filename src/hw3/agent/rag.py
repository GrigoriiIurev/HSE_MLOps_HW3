from qdrant_client.models import FieldCondition, Filter, MatchValue

from hw3.agent.embeddings import embed_query
from hw3.agent.vector_store import KNOWLEDGE_COLLECTION, client
from hw3.service.models import Identity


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


def search_knowledge(
    query: str,
    user: Identity,
    top_k: int = 5,
    collection_name: str = KNOWLEDGE_COLLECTION,
):
    embedding = embed_query(query)

    results = client.query_points(
        collection_name=collection_name,
        query=embedding,
        query_filter=build_access_filter(user),
        limit=top_k,
        with_payload=True,
    ).points

    return [
        {
            **point.payload,
            "score": point.score,
        }
        for point in results
    ]