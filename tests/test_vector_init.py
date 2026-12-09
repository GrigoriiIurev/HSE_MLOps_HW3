from uuid import uuid4

from hw3.agent.vector_store import client, init_collection


def test_collection_init_preserves_points():
    from qdrant_client.models import PointStruct

    name = f"test_init_{uuid4().hex}"
    try:
        init_collection(name)
        client.upsert(
            name,
            [
                PointStruct(
                    id=uuid4().hex, vector=[0.1] * 384, payload={"sentinel": True}
                )
            ],
            wait=True,
        )
        init_collection(name)
        assert client.count(name, exact=True).count == 1
    finally:
        if client.collection_exists(name):
            client.delete_collection(name)
