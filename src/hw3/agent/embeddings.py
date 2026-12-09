import os
from functools import lru_cache
from threading import RLock

import torch
from sentence_transformers import SentenceTransformer


MODEL_NAME = "intfloat/multilingual-e5-small"
EMBEDDING_DIM = 384
CPU_THREADS = 1
_model_lock = RLock()


@lru_cache(maxsize=1)
def _load_model():
    torch.set_num_threads(CPU_THREADS)
    return SentenceTransformer(
        MODEL_NAME, device="cpu", revision=os.getenv("EMBEDDING_REVISION") or None
    )


def get_model():
    with _model_lock:
        return _load_model()


def embed_documents(texts: list[str]) -> list[list[float]]:
    with _model_lock:
        embeddings = get_model().encode(
            [f"passage: {text}" for text in texts], normalize_embeddings=True
        )
        return embeddings.tolist()


def embed_query(text: str) -> list[float]:
    with _model_lock:
        embedding = get_model().encode(f"query: {text}", normalize_embeddings=True)
        return embedding.tolist()
