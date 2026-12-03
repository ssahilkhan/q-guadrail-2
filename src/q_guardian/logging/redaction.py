"""structlog processor and stdlib filter that redact sensitive log values.

Three independent rules, applied recursively to dicts, lists, tuples and sets:

* a value under a sensitive *key* (``password``, ``api_key``, ``Authorization``,
  ``nested["token"]`` ...) is replaced, whatever the value is;
* a pydantic ``SecretStr``/``SecretBytes`` is replaced, whatever its key;
* credential-shaped text (JWTs, bearer tokens, ``qg_`` API keys, URL userinfo
  and ``password=...`` fragments) is redacted inside free-text values.

Keys are matched word by word, not by substring, so ``secret_name``, ``token_count``
or ``max_tokens`` stay readable (the secret manager's audit events need
``secret_name``) while ``api_key``, ``apiKey``, ``x-api-key`` and ``Authorization``
do not.

Fail closed and never raise: if redaction itself fails, the whole event is
replaced by a fixed marker. The failure is not described, because its text could
quote the very value being protected.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from itertools import pairwise
from typing import TYPE_CHECKING, Any, cast

from pydantic import SecretBytes, SecretStr

if TYPE_CHECKING:
    from structlog.types import EventDict, WrappedLogger

REDACTED = "[REDACTED]"
_TRUNCATED = "[TRUNCATED]"
_MAX_DEPTH = 8

#: A key containing one of these words is sensitive.
_SENSITIVE_WORDS = frozenset(
    {
        "password",
        "passwd",
        "passphrase",
        "secret",
        "secrets",
        "token",
        "apikey",
        "authorization",
        "credential",
        "credentials",
        "cookie",
        "bearer",
    }
)
#: ``<sensitive word> + <one of these>`` is metadata about it, not the secret.
_SAFE_LAST_WORDS = frozenset(
    {"name", "names", "count", "counts", "length", "len", "size", "type", "ttl", "expires"}
)
_WORD_SPLIT = re.compile(r"[^0-9a-z]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

_REDACTIONS = (
    (re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"), REDACTED),  # JWT
    (re.compile(r"(?i)\bbearer\s+[\w.~+/=-]+"), REDACTED),
    (re.compile(r"\bqg_[A-Za-z0-9_-]{8,}"), REDACTED),  # API key
    (
        re.compile(
            r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)"
            r"\b\s*[=:]\s*[^\s,;&\"']+"
        ),
        REDACTED,
    ),
    (re.compile(r"(://)[^\s/@]+:[^\s/@]+@"), rf"\1{REDACTED}@"),  # URL userinfo
)


def redact_text(text: str) -> str:
    """Strip credential-shaped values from free text."""
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def _is_sensitive_key(key: object) -> bool:
    words = [w for w in _WORD_SPLIT.split(_CAMEL.sub("_", str(key)).lower()) if w]
    if not words or words[-1] in _SAFE_LAST_WORDS:
        return False
    if any(w in _SENSITIVE_WORDS for w in words):
        return True
    pairs = list(pairwise(words))
    return ("api", "key") in pairs or ("private", "key") in pairs or ("access", "key") in pairs


def _redact(value: Any, depth: int) -> Any:
    if isinstance(value, (SecretStr, SecretBytes)):
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if depth >= _MAX_DEPTH:
        return _TRUNCATED if isinstance(value, (Mapping, list, tuple, set, frozenset)) else value
    if isinstance(value, Mapping):
        return {
            k: REDACTED if _is_sensitive_key(k) else _redact(v, depth + 1) for k, v in value.items()
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [_redact(v, depth + 1) for v in value]
        return items if isinstance(value, list) else type(value)(items)
    return value


def redact_value(value: Any) -> Any:
    """Return a redacted copy of an arbitrary value."""
    return _redact(value, 0)


def redact_sensitive(_logger: object, _method: str, event_dict: Any) -> Any:
    """structlog processor: return a redacted copy of ``event_dict``; never raise."""
    try:
        return {
            k: REDACTED if _is_sensitive_key(k) else _redact(v, 0) for k, v in event_dict.items()
        }
    except Exception:  # redaction failed: drop the content, say nothing about why
        return {"event": "log_redaction_failed"}


def redact_event_dict(
    logger: WrappedLogger,
    method_name: str,
    event_dict: EventDict,
) -> EventDict:
    """Structlog processor alias with a descriptive name."""
    return cast("EventDict", redact_sensitive(logger, method_name, event_dict))


class RedactingFilter(logging.Filter):
    """Redact standard-library log messages before handlers format them."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _redact(record.msg, 0)
        if record.args:
            record.args = _redact(record.args, 0)
        return True
