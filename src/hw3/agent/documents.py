import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from hw3.agent.embeddings import get_model


DATA_PATH = Path("data/knowledge.jsonl")

CHUNK_SIZE = 256
CHUNK_OVERLAP = 32


def load_documents(path=DATA_PATH):
    with path.open(encoding="utf-8") as file:
        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def split_text(text):
    tokenizer = get_model().tokenizer

    tokens = tokenizer.encode(
        text,
        add_special_tokens=False,
        truncation=False,
    )

    chunks = []
    step = CHUNK_SIZE - CHUNK_OVERLAP

    for start in range(0, len(tokens), step):
        end = start + CHUNK_SIZE

        chunk = tokenizer.decode(
            tokens[start:end],
            skip_special_tokens=True,
        )

        chunks.append(chunk)

        if end >= len(tokens):
            break

    return chunks


def build_chunks(documents):
    chunks = []

    for document in documents:
        for index, text in enumerate(split_text(document["text"])):
            chunk_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f'{document["document_id"]}:{document["version"]}:{index}',
                )
            )

            chunks.append({
                **document,
                "chunk_id": chunk_id,
                "chunk_index": index,
                "text": text,
            })

    return chunks