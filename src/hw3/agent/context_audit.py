import json
import hashlib
import os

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

    markers = [marker for marker in MARKERS if marker in content]

    attributes = {
        "context.messages": len(messages),
        "context.characters": len(content),
        "context.sha256": hashlib.sha256(content.encode()).hexdigest(),
        "context.private_markers": markers,
        "context.private_markers_count": len(markers),
    }
    if os.getenv("TRACE_CONTEXT_SNAPSHOT") == "1":
        from hw3.config import settings

        snapshot = content
        credentials = [
            settings.token_alice,
            settings.token_anton,
            settings.token_olga,
            settings.token_boris,
            settings.service_internal_key.get_secret_value(),
        ]
        if settings.deepseek_api_key is not None:
            credentials.append(settings.deepseek_api_key.get_secret_value())
        for credential in credentials:
            if credential:
                snapshot = snapshot.replace(credential, "[REDACTED]")
        attributes["context.snapshot"] = snapshot
    add_event("llm.context.audit", attributes)
