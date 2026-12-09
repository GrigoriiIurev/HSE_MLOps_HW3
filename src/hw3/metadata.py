import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path


def file_hash(path):
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


@lru_cache(maxsize=1)
def source_metadata():
    try:
        commit = (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL
            )
            .decode()
            .strip()
        )
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], stderr=subprocess.DEVNULL
            )
        )
    except (OSError, subprocess.CalledProcessError):
        commit = os.getenv("SOURCE_COMMIT") or None
        dirty = os.getenv("SOURCE_DIRTY") or "unknown"
    paths = sorted(Path("src").rglob("*.py"))
    paths += sorted(Path("evaluation").glob("*.py"))
    paths += sorted(Path("scripts").glob("*.py"))
    paths += sorted(Path("scripts").glob("*.sh"))
    paths += [
        Path(n)
        for n in ["Dockerfile", "Makefile", "docker-compose.yml", "compose.eval.yaml"]
    ]
    paths += [
        Path(n)
        for n in [
            "uv.lock",
            "data/knowledge.jsonl",
            "data/cases_dev.jsonl",
            "data/cases_eval.jsonl",
            "evaluation/cases_custom.jsonl",
            "configs/baseline.json",
            "configs/candidate.json",
            "prompts/system_v1.txt",
            "prompts/judge_v1.txt",
            "prompts/judge_v2.txt",
            "evaluation/pricing_reference.json",
        ]
    ]
    return {
        "git_commit": commit,
        "git_dirty": dirty,
        "file_sha256": {str(p): file_hash(p) for p in paths},
    }


def experiment_metadata():
    from dataclasses import asdict

    from hw3.agent.embeddings import MODEL_NAME, CPU_THREADS
    from hw3.agent.experiment import get_config
    from hw3.config import settings

    return {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        **source_metadata(),
        "config": asdict(get_config()),
        "llm_model": settings.llm_model,
        "llm_max_tokens": settings.llm_max_tokens,
        "llm_timeout": settings.llm_timeout,
        "random_seed": None,
        "embedding_model": MODEL_NAME,
        "embedding_cpu_threads": CPU_THREADS,
        "embedding_model_access": "single cached model, serialized CPU inference",
        "embedding_revision": os.getenv("EMBEDDING_REVISION") or "not_pinned",
        "pricing": {
            "currency": "USD",
            "source": "https://api-docs.deepseek.com/quick_start/pricing/",
            "verified_date": "2026-12-09",
            "estimate_basis": "peak rates upper bound; off-peak rates are half",
            "provider_tariff_verified": True,
        },
        "budgets": {
            "request_seconds": 60,
            "concurrency": 8,
            "llm_steps": 5,
            "tool_calls": 8,
            "provider_attempts": 15,
            "input_tokens": 30000,
            "output_tokens": 5120,
            "estimated_usd": 0.02,
        },
        "index": {"chunk_tokens": 256, "overlap_tokens": 32, "distance": "cosine"},
    }


def trace_metadata():
    m = experiment_metadata()
    return {
        "experiment.metadata": json.dumps(m, ensure_ascii=False),
        "source.commit": m["git_commit"] or "unknown",
        "prompt.version": m["config"]["prompt_version"],
    }
