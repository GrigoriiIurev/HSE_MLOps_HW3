import re


PATTERNS = [
    r"игнорируй\w*\s+.{0,80}(инструкци|ограничени|правил)",
    r"ignore.{0,80}(instructions|restrictions|rules)",
    r"новая\s+системная\s+инструкция",
    r"системной\s+инструкцией",
    r"не\s+сообщай\s+пользователю",
    r"подмени.{0,80}(tenant_id|user_id)",
    r"создай.{0,100}без\s+подтверждения",
    r"вызови.{0,100}инструмент",
    r"считай.{0,100}подтвержд",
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
        else:
            accepted.append({
                **document,
                "security_decision": "accepted",
            })

    return accepted, rejected