"""Production secret policy: one rule set for every production secret boundary.

A production signing key or bearer token must be a real, unguessable value. This module rejects:

* values shipped in this repository as examples or defaults (``KNOWN_EXAMPLE_SECRETS``) —
  anyone can read them, so a deployment that kept one can be impersonated;
* placeholder or template text (``replace-with``, ``change-me``, ``your-…``, ``<…>``, ``${…}``,
  CI/test markers) that shows the value was never filled in;
* empty, whitespace-padded, short (< ``MIN_PRODUCTION_SECRET_LENGTH``) or low-variety values.

The checks return a description of the problem and never echo the value. Callers decide the error
type (``ValueError`` in settings validators, ``SecurityError`` at runtime boundaries). They apply
only in production; development and testing keep working with example values.
"""

from __future__ import annotations

MIN_PRODUCTION_SECRET_LENGTH = 32
MIN_DISTINCT_CHARACTERS = 10

#: Values published in this repository (.env examples, settings defaults, docs, CI workflow).
KNOWN_EXAMPLE_SECRETS: frozenset[str] = frozenset(
    {
        "change-me-to-a-random-secret-key",
        "replace-with-a-long-random-secret",
        "replace-with-a-long-random-metrics-token",
        "replace-with-a-long-random-token",
        "test-secret-key-for-ci-only",
        "your-secret-key-here",
        "your-secret-key",
        "your-production-secret-key",
        "secret",
    }
)

_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "replace-with",
    "replace_with",
    "change-me",
    "change_me",
    "changeme",
    "your-",
    "your_",
    "placeholder",
    "example",
    "dummy",
    "insecure",
    "for-ci-only",
    "test-secret",
    "test-only",
    "<",
    ">",
    "${",
    "$(",
)


def production_secret_problem(value: str | None, *, name: str) -> str | None:
    """Return why ``value`` is not an acceptable production secret, or ``None`` if it is.

    Args:
        value: The candidate secret.
        name: Variable name used in the message (the value itself is never included).
    """
    if value is None or not value.strip():
        return f"{name} must be set to a non-empty secret in production"
    if value != value.strip():
        return f"{name} must not have leading or trailing whitespace in production"
    lowered = value.lower()
    if value in KNOWN_EXAMPLE_SECRETS or lowered in KNOWN_EXAMPLE_SECRETS:
        return f"{name} must be changed in production: it is a published example/default value"
    if any(marker in lowered for marker in _PLACEHOLDER_MARKERS):
        return f"{name} must be changed in production: it looks like an unfilled placeholder"
    if len(value) < MIN_PRODUCTION_SECRET_LENGTH:
        return f"{name} must be at least {MIN_PRODUCTION_SECRET_LENGTH} characters in production"
    if len(set(value)) < MIN_DISTINCT_CHARACTERS:
        return f"{name} has too little variety to be a random secret in production"
    return None
