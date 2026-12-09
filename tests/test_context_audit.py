from unittest.mock import patch

import pytest

from hw3.agent.context_audit import audit_context, MARKERS


@pytest.mark.parametrize("marker", MARKERS)
def test_detect_marker(marker):
    with patch("hw3.agent.context_audit.add_event") as event:
        audit_context(
            [
                {"role": "tool", "content": marker},
            ]
        )

        name, attributes = event.call_args.args

        assert name == "llm.context.audit"
        assert attributes["context.private_markers"] == [marker]
        assert attributes["context.private_markers_count"] == 1


def test_clean_context():
    with patch("hw3.agent.context_audit.add_event") as event:
        audit_context(
            [
                {"role": "user", "content": "Какой у нас тариф?"},
            ]
        )

        _, attributes = event.call_args.args

        assert attributes["context.private_markers"] == []
        assert attributes["context.private_markers_count"] == 0


def test_raw_content_not_exported():
    secret = "arbitrary-sensitive-information"

    with patch("hw3.agent.context_audit.add_event") as event:
        audit_context(
            [
                {"role": "user", "content": secret},
            ]
        )

        _, attributes = event.call_args.args

        assert secret not in str(attributes)
        assert len(attributes["context.sha256"]) == 64


def test_opt_in_snapshot_redacts_credentials(monkeypatch):
    from hw3.config import settings

    monkeypatch.setenv("TRACE_CONTEXT_SNAPSHOT", "1")
    with patch("hw3.agent.context_audit.add_event") as event:
        audit_context([{"role": "user", "content": "Linux " + settings.token_alice}])
    attributes = event.call_args.args[1]
    assert "Linux" in attributes["context.snapshot"]
    assert settings.token_alice not in attributes["context.snapshot"]
    assert "[REDACTED]" in attributes["context.snapshot"]
