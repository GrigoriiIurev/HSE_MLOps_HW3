from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from hw3.agent.embeddings import EMBEDDING_DIM
from hw3.config import settings


KNOWLEDGE_COLLECTION = "knowledge"
MEMORY_COLLECTION = "memory"

client = QdrantClient(
    url=settings.qdrant_url,
    timeout=10,
)


def init_collection(collection_name=KNOWLEDGE_COLLECTION):
    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(
                size=EMBEDDING_DIM,
                distance=Distance.COSINE,
            ),
        )