"""HTTP authentication and route authorization for Q-Guardian API.

Authorization: routes declare ``require_permission("resource:action")``.
``AUTHZ_MODE=report`` (default) logs would-be role denials and lets them
through; ``enforce`` returns 403. Two checks are enforced in both modes:
API-key management (``apikey:manage``) and an API key's own scopes.
``validate_route_permissions`` stops startup if an API route declares no
permission.

Authentication is a FastAPI dependency that accepts either:
- ``Authorization: Bearer <JWT>`` (access tokens issued by JWTService), or
- the configured API key header (default ``X-API-Key``) validated by
  APIKeyService.

Unauthenticated or invalid requests raise AuthenticationError, which is
converted to a structured 401 response by the global exception handlers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated

import structlog
from fastapi import Depends
from fastapi.routing import APIRoute, APIWebSocketRoute, iter_route_contexts
from starlette.concurrency import run_in_threadpool

# Runtime import is required: FastAPI resolves dependency annotations
# through typing.get_type_hints, which cannot see TYPE_CHECKING-only names.
from starlette.requests import Request  # noqa: TC002

from q_guardian.config.settings import get_settings
from q_guardian.core.constants import API_V1_PREFIX
from q_guardian.exceptions.base import AuthenticationError, AuthorizationError
from q_guardian.security.auth import (
    AuthorizationService,
    JWTService,
    get_api_key_service,
    get_authorization_service,
    get_jwt_service,
    get_token_blocklist,
    verify_unrevoked_token,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from fastapi import FastAPI
    from fastapi.dependencies.models import Dependant

logger = structlog.get_logger("security.http_auth")

BEARER_SCHEME = "bearer"

#: Every permission a route may require. ``apikey:manage`` is held by ``admin``
#: alone, through the wildcard.
PERMISSIONS = frozenset(
    permission
    for permissions in AuthorizationService.DEFAULT_ROLE_PERMISSIONS.values()
    for permission in permissions
    if permission != "*"
) | {"apikey:manage"}

#: Never relaxed by report mode: these routes mint credentials, so letting a
#: would-be denial through would let any caller make themselves an admin.
_ALWAYS_ENFORCED = frozenset({"apikey:manage"})

_PUBLIC_ROUTES = frozenset(
    {
        ("GET", "/"),
        ("GET", "/metrics"),
        ("GET", f"{API_V1_PREFIX}/health"),
        ("GET", f"{API_V1_PREFIX}/health/"),
        ("GET", f"{API_V1_PREFIX}/health/ready"),
        ("POST", f"{API_V1_PREFIX}/auth/login"),
        ("POST", f"{API_V1_PREFIX}/auth/refresh"),
        ("POST", f"{API_V1_PREFIX}/auth/register"),
    }
)
#: Any authenticated caller: they authenticate but need no permission.
_AUTHENTICATED_ONLY_ROUTES = frozenset({("POST", f"{API_V1_PREFIX}/auth/logout")})


@dataclass(frozen=True)
class Principal:
    """Authenticated identity attached to a request."""

    auth_type: str
    subject: str
    roles: list[str] = field(default_factory=list)
    jti: str = ""
    #: API-key scopes; ``None`` means the roles are not narrowed.
    scopes: list[str] | None = None


def _unauthorized(reason: str) -> AuthenticationError:
    """Build a 401 error with a stable machine-readable reason."""
    return AuthenticationError(
        message="Authentication required",
        details={"reason": reason},
    )


async def authenticate_bearer(token: str) -> Principal:
    """Resolve a Bearer JWT to a principal (access tokens only).

    Args:
        token: The raw bearer token string.

    Returns:
        The authenticated principal.

    Raises:
        AuthenticationError: If the token is invalid, expired, revoked, or
            not an access token.
        DatabaseError: If revocation status cannot be verified.
    """
    try:
        payload = await verify_unrevoked_token(
            token,
            JWTService.ACCESS_TOKEN_TYPE,
            get_jwt_service(),
            get_token_blocklist(),
        )
    except AuthenticationError as exc:
        reason = str(exc.details.get("reason", "token_invalid"))
        raise _unauthorized(reason) from exc
    roles = [str(r) for r in payload.get("roles", [])]
    return Principal(
        auth_type="jwt",
        subject=str(payload.get("sub", "")),
        roles=roles,
        jti=str(payload.get("jti", "")),
    )


def authenticate_api_key(raw_key: str) -> Principal:
    """Resolve an API key to a principal.

    Args:
        raw_key: The raw key material from the API key header.

    Returns:
        The authenticated principal.

    Raises:
        AuthenticationError: If the key is unknown, revoked, or expired.
    """
    record = get_api_key_service().authenticate_api_key(raw_key)
    if record is None:
        raise _unauthorized("invalid_api_key")
    return Principal(
        auth_type="api_key",
        subject=record.owner,
        roles=list(record.roles),
        # A copy: the principal must not alias the stored record's list.
        scopes=list(record.scopes) if record.scopes is not None else None,
    )


async def get_current_principal(request: Request) -> Principal:
    """FastAPI dependency enforcing authentication on every request.

    Accepts credentials in this order of precedence:

    1. ``Authorization: Bearer <token>`` — verified as a JWT access token.
    2. The configured API key header (``X-API-Key`` by default).

    Args:
        request: The incoming HTTP request.

    Returns:
        The authenticated principal for downstream handlers.

    Raises:
        AuthenticationError: When no valid credentials are presented.
    """
    authorization = request.headers.get("authorization")
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != BEARER_SCHEME or not token.strip():
            raise _unauthorized("malformed_authorization_header")
        return await authenticate_bearer(token.strip())

    api_key = request.headers.get(get_settings().security.api_key_header)
    if api_key:
        # The key store uses the synchronous driver: keep it off the event loop.
        return await run_in_threadpool(authenticate_api_key, api_key.strip())

    logger.info("authentication_missing")
    raise _unauthorized("missing_credentials")


def require_permission(
    permission: str, *, always_enforce: bool = False
) -> Callable[..., Awaitable[None]]:
    """Build the dependency that declares and checks a route's permission.

    Args:
        permission: A ``resource:action`` string from ``PERMISSIONS``.
        always_enforce: Enforce this permission even in ``report`` mode. Use
            for security-critical administration routes where a report-only
            rollout would expose the control itself.

    Returns:
        The dependency. In ``enforce`` mode a denial raises. In ``report``
        mode a role denial is only logged, except when ``always_enforce`` is
        set, the permission is in ``_ALWAYS_ENFORCED``, or it lies outside an
        API key's scopes.

    Raises:
        ValueError: If the permission is unknown (caught at import time).
    """
    if permission not in PERMISSIONS:
        msg = f"unknown permission: {permission!r}"
        raise ValueError(msg)

    async def check_route_permission(
        request: Request,
        principal: Annotated[Principal, Depends(get_current_principal)],
    ) -> None:
        if get_authorization_service().is_allowed(
            principal.roles, permission, scopes=principal.scopes
        ):
            return
        mode = get_settings().security.authz_mode
        # Scopes are an explicit restriction chosen by whoever issued the key,
        # not part of the role rollout that report mode exists for: a
        # permission outside the key's scopes is always denied.
        out_of_scope = principal.scopes is not None and permission not in principal.scopes
        denied = (
            mode != "report" or always_enforce or permission in _ALWAYS_ENFORCED or out_of_scope
        )
        # An included router's route.path lacks the prefixes; FastAPI keeps
        # the full template on its effective route context.
        effective = request.scope.get("fastapi", {}).get("effective_route_context")
        logger.warning(
            "authz_decision",
            principal_id=f"{principal.auth_type}:{principal.subject}",
            permission=permission,
            route=getattr(effective or request.scope.get("route"), "path", ""),
            outcome="denied" if denied else "would_deny",
            reason="outside_key_scope" if out_of_scope else "missing_permission",
            mode=mode,
        )
        if denied:
            raise AuthorizationError(details={"permission": permission})

    check_route_permission.permission = permission  # type: ignore[attr-defined]
    check_route_permission.always_enforce = always_enforce  # type: ignore[attr-defined]
    return check_route_permission


def _declares_permission(dependant: Dependant) -> bool:
    return any(
        hasattr(dependency.call, "permission") or _declares_permission(dependency)
        for dependency in dependant.dependencies
    )


def validate_route_permissions(app: FastAPI) -> None:
    """Fail startup if an API route or websocket has no declared permission.

    Args:
        app: The application with all its routes registered.

    Raises:
        RuntimeError: Naming every undeclared ``METHOD path``.
    """
    undeclared: list[str] = []
    # ponytail: only FastAPI routes are inventoried. Plain Starlette routes
    # (the docs pages) and mounts (/ui, any sub-app) are not; extend this
    # before mounting anything that serves data.
    for context in iter_route_contexts(app.routes):
        if not isinstance(context.original_route, APIRoute | APIWebSocketRoute):
            continue
        for method in sorted(context.methods or {"WEBSOCKET"}):
            key = (method, context.path)
            if key in _PUBLIC_ROUTES or key in _AUTHENTICATED_ONLY_ROUTES:
                continue
            if not _declares_permission(context.dependant):
                undeclared.append(f"{method} {context.path}")
    if undeclared:
        msg = "Routes without a declared permission: " + ", ".join(undeclared)
        raise RuntimeError(msg)
