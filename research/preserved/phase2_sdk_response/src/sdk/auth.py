"""SDK authentication: who is calling ``Guardian``, verified on every call.

Reuses the API's credential machinery (``security.http_auth``) so an SDK
credential is the same API key or access token the HTTP API accepts, with
the same expiry, revocation and fail-closed behaviour. Nothing here stores
or logs the credential; audit events carry the subject and a reason only.

Authentication (``SDKAuthenticator``) and the authorization decision
(``authorize``, backed by ``sdk.permissions``) are separate steps: a valid
credential grants no permission by itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, NoReturn

from q_guardian.config.settings import get_settings, is_production_environment
from q_guardian.exceptions.base import AuthenticationError, AuthorizationError
from q_guardian.sdk.audit import emit
from q_guardian.sdk.permissions import decide
from q_guardian.security.http_auth import (
    Principal,
    authenticate_api_key,
    authenticate_bearer,
)

CredentialKind = Literal["api_key", "bearer"]


@dataclass(frozen=True)
class SDKIdentity:
    """A verified SDK caller."""

    auth_type: str
    subject: str
    roles: tuple[str, ...] = ()
    #: API-key scopes; ``None`` means the roles are not narrowed.
    scopes: tuple[str, ...] | None = None
    jti: str = ""


@dataclass(frozen=True)
class SDKAuthenticator:
    """Holds one credential and re-verifies it on demand.

    Re-verifying per call (not once at construction) is what makes
    revocation and expiry take effect on a long-lived ``Guardian``.
    """

    kind: CredentialKind
    credential: str = field(repr=False)

    def __repr__(self) -> str:
        return f"SDKAuthenticator(kind={self.kind!r}, credential=<redacted>)"

    async def authenticate(self, operation: str) -> SDKIdentity:
        """Verify the credential and audit the outcome.

        Args:
            operation: The SDK operation being attempted, for the audit trail.

        Raises:
            AuthenticationError: If the credential is invalid, expired or
                revoked, or if verification could not be completed
                (``reason="verification_unavailable"``: fails closed).
        """
        try:
            if self.kind == "api_key":
                principal = authenticate_api_key(self.credential)
            else:
                principal = await authenticate_bearer(self.credential)
        except AuthenticationError as exc:
            self._deny(operation, str(exc.details.get("reason", "invalid_credential")))
            raise
        except Exception as exc:  # revocation store down, etc.: never allow
            self._deny(operation, "verification_unavailable", exc)
        return self._allow(principal, operation)

    def authenticate_sync(self, operation: str) -> SDKIdentity:
        """Re-verify the credential from synchronous code.

        Only API keys can be checked synchronously (expiry and revocation are
        in-process lookups). A bearer token's revocation check is async, so its
        current validity cannot be established here and the call is denied
        (``reason="sync_verification_unsupported"``); use the async operations.
        """
        if self.kind != "api_key":
            self._deny(operation, "sync_verification_unsupported")
        try:
            principal = authenticate_api_key(self.credential)
        except AuthenticationError as exc:
            self._deny(operation, str(exc.details.get("reason", "invalid_credential")))
            raise
        except Exception as exc:
            self._deny(operation, "verification_unavailable", exc)
        return self._allow(principal, operation)

    def _allow(self, principal: Principal, operation: str) -> SDKIdentity:
        identity = SDKIdentity(
            auth_type=principal.auth_type,
            subject=principal.subject,
            roles=tuple(principal.roles),
            scopes=None if principal.scopes is None else tuple(principal.scopes),
            jti=principal.jti,
        )
        self._audit("allowed", operation, subject=identity.subject)
        return identity

    def _deny(self, operation: str, reason: str, cause: Exception | None = None) -> NoReturn:
        self._audit("denied", operation, reason=reason)
        raise AuthenticationError(
            message="Authentication required", details={"reason": reason}
        ) from cause

    def _audit(self, outcome: str, operation: str, **fields: str) -> None:
        try:
            emit("sdk_auth", outcome=outcome, auth_type=self.kind, operation=operation, **fields)
        except Exception as exc:  # audit sink failed: no record, no access
            msg = "Authentication required"
            raise AuthenticationError(message=msg, details={"reason": "audit_unavailable"}) from exc


def _authz_mode() -> str:
    """Effective authorization mode. Production is always ``enforce``.

    An unreadable configuration also enforces (fail closed).
    """
    if is_production_environment():
        return "enforce"
    try:
        return str(get_settings().security.authz_mode)
    except Exception:
        return "enforce"


def deny_anonymous(operation: str) -> NoReturn:
    """Refuse an SDK call that has no credential where one is required."""
    emit("sdk_auth", outcome="denied", operation=operation, reason="authentication_required")
    raise AuthenticationError(
        message="Authentication required", details={"reason": "authentication_required"}
    )


def authorize(identity: SDKIdentity, operation: str) -> None:
    """Check ``identity`` may run ``operation`` and audit the decision.

    ``report`` mode (development only) logs a would-be role denial and lets it
    through; ``admin``-class operations and scope violations are always enforced.

    Raises:
        AuthorizationError: If the operation is denied and enforced.
    """
    decision = decide(operation, identity.roles, identity.scopes)
    mode = _authz_mode()
    enforced = not decision.allowed and (mode == "enforce" or decision.always_enforced)
    outcome = "allowed" if decision.allowed else ("denied" if enforced else "would_deny")
    try:
        emit(
            "sdk_authz",
            outcome=outcome,
            principal_id=f"{identity.auth_type}:{identity.subject}",
            operation=operation,
            permission=decision.permission,
            reason=decision.reason,
            mode=mode,
        )
    except Exception as exc:  # no audit record, no access
        raise AuthorizationError(
            details={"operation": operation, "reason": "audit_unavailable"}
        ) from exc
    if enforced:
        raise AuthorizationError(
            details={"operation": operation, "permission": decision.permission}
        )
