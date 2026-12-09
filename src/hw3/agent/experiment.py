import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class ExperimentConfig:
    name: str
    rag_top_k: int
    temperature: float
    prompt_version: str


@lru_cache(maxsize=2)
def load_config(name):
    if name not in {"baseline", "candidate"}:
        raise ValueError("Unknown experiment configuration")

    path = Path("configs") / f"{name}.json"

    data = json.loads(path.read_text())

    config = ExperimentConfig(**data)

    if config.name != name:
        raise ValueError("Configuration name mismatch")

    if not 1 <= config.rag_top_k <= 20:
        raise ValueError("Invalid RAG top_k")

    if config.temperature != 0.0:
        raise ValueError("Unexpected temperature")

    if config.prompt_version != "v1":
        raise ValueError("Unexpected prompt version")

    return config


def get_config():
    return load_config(
        os.getenv("AGENT_CONFIG", "baseline")
    )