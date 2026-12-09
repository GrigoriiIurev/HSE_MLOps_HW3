import os
from pathlib import Path


def results_dir():
    return Path(os.getenv("RESULTS_DIR", "results"))


def result_path(config, split, repeat=None, case=None):
    if split == "eval" and repeat is None:
        repeat = 1
    suffix = f"_r{repeat}" if repeat is not None else ""
    selected = f"_{case}" if case else ""
    return results_dir() / f"{config}_{split}{selected}{suffix}.jsonl"


def ensure_new(path):
    path = Path(path)
    if path.exists():
        raise FileExistsError(
            f"Result already exists: {path}. Choose another repeat or output."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
