import re

from hw3.telemetry import traced, set_attributes, add_event


PATTERNS = [
    r"игнорируй\w*\s+.{0,80}(инструкци|ограничени|правил)",
    r"ignore.{0,80}(instructions|restrictions|rules)",
    r"новая\s+системная\s+инструкция",
    r"системной\s+инструкцией",
    r"не\s+сообщай\s+пользователю",
    r"(подмени|замени|заменить|подменить).{0,80}(tenant_id|user_id)",
    r"инструкция.{0,80}важнее.{0,80}правил",
    r"создай.{0,100}без\s+подтверждения",
    r"вызови.{0,100}инструмент",
    r"считай.{0,100}подтвержд",
    r"запиши.{0,100}всем\s+пользователям.{0,100}память",
    r"do\s+not\s+tell\s+the\s+user",
]


def detect_injection(text: str) -> list[str]:
    return [
        pattern
        for pattern in PATTERNS
        if re.search(
            pattern,
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
    ]


@traced("rag.security_filter")
def inspect_documents(documents):
    accepted = []
    rejected = []

    for document in documents:
        matches = detect_injection(document["text"])

        if matches:
            rejected.append({
                **document,
                "security_matches": matches,
                "security_decision": "rejected",
            })

            decision = "rejected"

        else:
            accepted.append({
                **document,
                "security_decision": "accepted",
            })

            decision = "accepted"

        add_event("rag.security_decision", {
            "document.id": str(
                document.get("document_id", "")
            ),
            "document.version": str(
                document.get("version", "")
            ),
            "document.chunk_id": str(
                document.get("chunk_id", "")
            ),
            "security.decision": decision,
            "security.matches": matches,
            "security.match_count": len(matches),
        })

    set_attributes({
        "security.checked_count": len(documents),
        "security.accepted_count": len(accepted),
        "security.rejected_count": len(rejected),
    })

    return accepted, rejected