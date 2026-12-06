"""Centralized exception handling framework for Q-Guardian.

Provides a hierarchy of application-specific exceptions. The FastAPI
exception handlers are imported lazily so that the core ``q_guardian``
framework can be imported and used in environments that do not install
FastAPI (see the ``[api]`` extra). Importing the handlers eagerly here
would make FastAPI a hard runtime dependency of the whole framework.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.exceptions.base import (
    ApplicationError,
    DatabaseError,
    DetectionUnavailableError,
    ExternalServiceError,
    SecurityError,
    ValidationError,
)

if TYPE_CHECKING:
    from q_guardian.exceptions.handlers import (
        application_exception_handler,
        register_exception_handlers,
        validation_exception_handler,
    )

__all__ = [
    "ApplicationError",
    "DatabaseError",
    "DetectionUnavailableError",
    "ExternalServiceError",
    "SecurityError",
    "ValidationError",
    "application_exception_handler",
    "register_exception_handlers",
    "validation_exception_handler",
]

_LAZY_HANDLERS = frozenset(
    {
        "application_exception_handler",
        "register_exception_handlers",
        "validation_exception_handler",
    }
)


def __getattr__(name: str) -> Any:
    """Lazily import FastAPI exception handlers on first access.

    This keeps ``from q_guardian.exceptions import register_exception_handlers``
    working for the application while avoiding an eager FastAPI import that
    would break lightweight, framework-only installs.
    """
    if name in _LAZY_HANDLERS:
        from q_guardian.exceptions import handlers

        return getattr(handlers, name)
    msg = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(msg)
