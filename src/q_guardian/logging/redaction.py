"""structlog processor that redacts sensitive values before a log line is rendered.

Two independent rules, applied recursively to dicts, lists, tuples and sets:

* a value under a sensitive *key* (``password``, ``api_key``, ``Authorization``,
  ``nested["token"]`` ...) is replaced, whatever the value is;
* a pydantic ``SecretStr``/``SecretBytes`` is replaced, whatever its key.

Keys are matched word by word, not by substring, so ``secret_name``, ``token_count``
or ``max_tokens`` stay readable (the secret manager's audit events need
``secret_name``) while ``api_key``, ``apiKey``, ``x-api-key`` and ``Authorization``
do not.

Fail closed and never raise: if redaction itself fails, the whole event is
replaced by a fixed marker. The failure is not described, because its text could
quote the very value being protected.

Limits (not detected): a secret embedded in free text (an f-string message, an
exception message or traceback, a URL), and values under non-sensitive keys
that merely look secret. Pass secrets as ``SecretStr`` and keep them out of
messages.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from itertools import pairwise
from typing import Any

from pydantic import SecretBytes, SecretStr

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


def redact_sensitive(_logger: object, _method: str, event_dict: Any) -> Any:
    """structlog processor: return a redacted copy of ``event_dict``; never raise."""
    try:
        return {
            k: REDACTED if _is_sensitive_key(k) else _redact(v, 0) for k, v in event_dict.items()
        }
    except Exception:  # redaction failed: drop the content, say nothing about why
        return {"event": "log_redaction_failed"}
