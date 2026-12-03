"""Redaction and idempotent logging setup tests for Phase 6."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from q_guardian.logging.config import _remove_managed_handlers, setup_logging
from q_guardian.logging.redaction import (
    RedactingFilter,
    redact_event_dict,
    redact_text,
    redact_value,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_redact_text_strips_common_credentials() -> None:
    text = (
        "Authorization: Bearer abc.def.ghi password=hunter2 "
        "mongodb://svc:secret@db:27017 qg_abcdefgh12345678"
    )
    redacted = redact_text(text)

    assert "hunter2" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "svc:secret@" not in redacted
    assert "qg_abcdefgh12345678" not in redacted
    assert "[REDACTED]" in redacted


def test_redact_text_strips_jwt() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyIn0.signature"
    assert jwt not in redact_text(f"token={jwt}")


def test_redact_value_recurses_and_redacts_sensitive_keys() -> None:
    value = {
        "password": "hunter2",
        "nested": {"api_key": "qg_abcdefgh12345678", "safe": "hello"},
        "items": ["Bearer abc.def.ghi"],
        "count": 3,
    }

    redacted = redact_value(value)

    assert redacted["password"] == "[REDACTED]"
    assert redacted["nested"]["api_key"] == "[REDACTED]"
    assert redacted["nested"]["safe"] == "hello"
    assert "abc.def.ghi" not in redacted["items"][0]
    assert redacted["count"] == 3


def test_redact_event_dict_redacts_structured_event() -> None:
    event = {
        "event": "login",
        "token": "abc.def.ghi",
        "detail": "password=hunter2",
    }

    redacted = redact_event_dict(None, "info", event)  # type: ignore[arg-type]

    assert redacted["token"] == "[REDACTED]"
    assert "hunter2" not in redacted["detail"]


def test_redacting_filter_cleans_log_record_message() -> None:
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="api_key=qg_abcdefgh12345678",
        args=(),
        exc_info=None,
    )

    assert RedactingFilter().filter(record) is True
    assert "qg_abcdefgh12345678" not in record.getMessage()


def test_setup_logging_replaces_its_own_handlers(tmp_path: Path) -> None:
    try:
        setup_logging(log_dir=str(tmp_path), log_format="json")
        setup_logging(log_dir=str(tmp_path), log_format="json")
        managed = [
            handler
            for handler in logging.root.handlers
            if getattr(handler, "_q_guardian_handler", False)
        ]
        assert len(managed) == 2
    finally:
        _remove_managed_handlers()
