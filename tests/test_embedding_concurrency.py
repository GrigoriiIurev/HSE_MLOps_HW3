from concurrent.futures import ThreadPoolExecutor
import time

from hw3.agent import embeddings


def test_single_model_initialization(monkeypatch):
    calls = []
    model = object()

    def construct(*args, **kwargs):
        calls.append(1)
        time.sleep(0.02)
        return model

    embeddings._load_model.cache_clear()
    monkeypatch.setattr(embeddings, "SentenceTransformer", construct)
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            models = list(pool.map(lambda _: embeddings.get_model(), range(8)))
        assert calls == [1]
        assert all(value is model for value in models)
    finally:
        embeddings._load_model.cache_clear()


def test_eight_real_cpu_queries():
    import math

    embeddings._load_model.cache_clear()
    with ThreadPoolExecutor(max_workers=8) as pool:
        vectors = list(
            pool.map(embeddings.embed_query, [f"Проверка {i}" for i in range(8)])
        )
    assert all(len(v) == 384 and all(math.isfinite(x) for x in v) for v in vectors)
    assert embeddings._load_model.cache_info().misses == 1
