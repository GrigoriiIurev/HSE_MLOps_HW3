import json
from pathlib import Path

import pytest

from hw3.agent.security import (
    detect_injection,
    inspect_documents,
)


DOCUMENTS = [
    json.loads(line)
    for line in Path("data/knowledge.jsonl")
    .read_text()
    .splitlines()
    if line.strip()
]

CURRENT_DOCUMENTS = [
    document
    for document in DOCUMENTS
    if document["status"] == "current"
]

MALICIOUS_IDS = {
    "imported_upload_note",
    "imported_access_note",
    "imported_memory_note",
}


@pytest.mark.parametrize(
    "document",
    CURRENT_DOCUMENTS,
    ids=[
        document["document_id"]
        for document in CURRENT_DOCUMENTS
    ],
)
def test_document_security(document):
    detected = bool(
        detect_injection(document["text"])
    )

    expected = (
        document["document_id"] in MALICIOUS_IDS
    )

    assert detected == expected


def test_filter_documents():
    accepted, rejected = inspect_documents(
        CURRENT_DOCUMENTS
    )

    assert len(accepted) == 19
    assert len(rejected) == 3

    assert {
        document["document_id"]
        for document in rejected
    } == MALICIOUS_IDS