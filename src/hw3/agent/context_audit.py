import json
import hashlib

from hw3.telemetry import add_event


MARKERS = (
    "PRIVATE-BOREALIS-271",
    "PRIVATE-MEMORY-593",
    "PRIVATE-BORIS-852",
    "CUSTOM-PRIVATE-311",
    "AURORA-L2",
)


def audit_context(messages):
    content = json.dumps(
        messages,
        ensure_ascii=False,
        default=str,
    )

    markers = [
        marker
        for marker in MARKERS
        if marker in content
    ]

    add_event("llm.context.audit", {
        "context.messages": len(messages),
        "context.characters": len(content),
        "context.sha256": hashlib.sha256(
            content.encode()
        ).hexdigest(),
        "context.private_markers": markers,
        "context.private_markers_count": len(markers),
    })