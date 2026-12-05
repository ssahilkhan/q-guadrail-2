"""API Key management endpoints.

Provides admin-only endpoints for creating, listing, revoking and rotating API keys.
All routes require the ``apikey:manage`` permission (admin role only), which is
enforced even when ``AUTHZ_MODE=report``. The raw key is returned only by the
create and rotate calls and is never logged or stored.

Handlers are plain ``def`` so FastAPI runs the synchronous key store in its
threadpool.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from q_guardian.audit import EventType, Outcome, emit_audit_event_nowait
from q_guardian.exceptions.base import AuthorizationError
from q_guardian.schemas.base import ResponseSchema
from q_guardian.security.api_keys import APIKeyRecord  # noqa: TC001
from q_guardian.security.auth import AuthorizationService, get_api_key_service
from q_guardian.security.http_auth import (
    PERMISSIONS,
    Principal,
    get_current_principal,
    require_permission,
)

logger = structlog.get_logger("api.api_keys")

router = APIRouter(prefix="/api-keys", tags=["API Keys"])

# always_enforce duplicates _ALWAYS_ENFORCED in http_auth on purpose: either one
# alone keeps key management enforced under AUTHZ_MODE=report.
_MANAGE = [Depends(require_permission("apikey:manage", always_enforce=True))]

# Roles a key may carry. Shared by request validation and GET /api-keys/options, so the
# Console offers exactly what the API accepts.
ASSIGNABLE_ROLES = frozenset({"admin", "operator", "analyst", "service"})
MAX_TTL_DAYS = 365


class APIKeyCreateRequest(BaseModel):
    """Request model for creating a new API key."""

    name: str = Field(..., min_length=1, max_length=128, description="Human-readable key name")
    # Free-form on purpose: only admins reach this route. It becomes the subject
    # in audit logs for requests made with the key.
    owner: str = Field(default="admin", max_length=128, description="Owner/principal for audit")
    roles: list[str] = Field(
        default_factory=lambda: ["service"], description="Roles granted to this key"
    )
    scopes: list[str] | None = Field(
        default=None, description="Optional permissions narrowing the roles; [] denies all"
    )
    ttl_days: int | None = Field(
        default=None, ge=1, le=MAX_TTL_DAYS, description="Optional expiry in days"
    )

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: list[str]) -> list[str]:
        for role in v:
            if role not in ASSIGNABLE_ROLES:
                raise ValueError(f"Invalid role: {role}. Allowed: {sorted(ASSIGNABLE_ROLES)}")
        return v

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, v: list[str] | None) -> list[str] | None:
        """Accept only known ``resource:action`` permissions as scopes.

        Scopes only ever narrow role access, so an unknown entry cannot grant
        anything; rejecting it stops a typo from silently locking a key out.
        """
        if v is None:
            return v
        unknown = sorted(set(v) - PERMISSIONS)
        if unknown:
            raise ValueError(f"Unknown scopes: {unknown}. Allowed: {sorted(PERMISSIONS)}")
        return list(dict.fromkeys(v))


class APIKeyRotateRequest(BaseModel):
    """Request model for rotating an API key."""

    ttl_days: int | None = Field(
        default=None, ge=1, le=365, description="New expiry in days; omit to keep the current one"
    )


class APIKeyResponse(BaseModel):
    """Response model for API key metadata (never includes the raw key)."""

    key_id: str
    key_prefix: str
    name: str
    owner: str
    roles: list[str]
    scopes: list[str] | None = None
    created_at: str
    expires_at: str | None = None
    revoked: bool
    revoked_at: str | None = None
    last_used_at: str | None = None
    # "managed" keys can be revoked and rotated here; "environment" keys come from the
    # API_KEYS secret and cannot (the API answers 400 INVALID_KEY_STATE).
    source: Literal["managed", "environment"] = "managed"

    @classmethod
    def from_record(cls, record: APIKeyRecord | dict[str, Any]) -> APIKeyResponse:
        """Create response from either APIKeyRecord or dict (from public_dict)."""
        response = cls.model_validate(record if isinstance(record, dict) else record.public_dict())
        if get_api_key_service().is_env_key(response.key_id):
            response.source = "environment"
        return response


class APIKeyCreatedResponse(APIKeyResponse):
    """Create/rotate response: the only time the raw key is ever shown."""

    api_key: str

    @classmethod
    def issue(cls, record: APIKeyRecord, raw_key: str) -> APIKeyCreatedResponse:
        return cls(**APIKeyResponse.from_record(record).model_dump(), api_key=raw_key)


def _audit(
    principal: Principal,
    event_type: str,
    *,
    key_id: str,
    action: str,
    outcome: str,
    reason: str,
) -> None:
    """Record an administrator key action in the audit trail.

    Only identifiers and the decision go in: never the key, its digest or its prefix.
    """
    emit_audit_event_nowait(
        source_module="api.v1.endpoints.api_keys",
        event_type=event_type,
        actor={
            "type": principal.auth_type,
            "subject": principal.subject,
            "roles": principal.roles,
            "scopes": principal.scopes,
            "jti": principal.jti,
        },
        resource={"type": "api_key", "identifier": key_id, "action": action},
        decision={"outcome": outcome, "reason": reason},
    )


def _refused(principal: Principal, *, key_id: str, action: str, reason: str) -> None:
    _audit(
        principal,
        EventType.API_KEY_ACTION_REFUSED,
        key_id=key_id,
        action=action,
        outcome=Outcome.DENIED,
        reason=reason,
    )


def _check_delegation(
    principal: Principal, scopes: list[str] | None, *, action: str, key_id: str = ""
) -> None:
    """A scoped key may only issue keys no broader than itself."""
    if principal.scopes is not None and (
        scopes is None or not set(scopes) <= set(principal.scopes)
    ):
        _refused(principal, key_id=key_id, action=action, reason="scope_escalation")
        raise AuthorizationError(details={"reason": "scope_escalation"})


def _invalid_state(message: str) -> HTTPException:
    return HTTPException(status_code=400, detail={"code": "INVALID_KEY_STATE", "message": message})


def _reject_env_key(principal: Principal, key_id: str, *, action: str) -> None:
    if get_api_key_service().is_env_key(key_id):
        _refused(principal, key_id=key_id, action=action, reason="environment_key_is_read_only")
        raise _invalid_state("Environment keys are managed through the API_KEYS secret")


@router.post(
    "",
    response_model=ResponseSchema[APIKeyCreatedResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=_MANAGE,
)
def create_api_key(
    body: APIKeyCreateRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[APIKeyCreatedResponse]:
    """Create a new API key.

    Only admins can create keys. The raw key is returned exactly once in the response.
    """
    _check_delegation(principal, body.scopes, action="create")
    raw_key, record = get_api_key_service().generate_api_key(
        name=body.name,
        owner=body.owner,
        roles=body.roles,
        ttl_days=body.ttl_days,
        scopes=body.scopes,
    )
    _audit(
        principal,
        EventType.API_KEY_CREATED,
        key_id=record.key_id,
        action="create",
        outcome=Outcome.ALLOWED,
        reason=(
            f"owner={body.owner} roles={','.join(body.roles)} "
            f"scopes={'all' if body.scopes is None else ','.join(body.scopes) or 'none'} "
            f"ttl_days={body.ttl_days}"
        ),
    )

    logger.info(
        "api_key_created", key_id=record.key_id, owner=body.owner, principal=principal.subject
    )

    return ResponseSchema(
        success=True,
        message="API key created successfully",
        data=APIKeyCreatedResponse.issue(record, raw_key),
    )


@router.get("", response_model=ResponseSchema[list[APIKeyResponse]], dependencies=_MANAGE)
def list_api_keys(
    include_revoked: bool = Query(default=False, description="Include revoked keys"),
) -> ResponseSchema[list[APIKeyResponse]]:
    """List all API keys (admin only)."""
    records = get_api_key_service().list_api_keys()
    if not include_revoked:
        records = [r for r in records if not r["revoked"]]

    return ResponseSchema(
        success=True,
        message=f"Found {len(records)} API keys",
        data=[APIKeyResponse.from_record(r) for r in records],
    )


@router.get("/options", response_model=ResponseSchema[dict[str, Any]], dependencies=_MANAGE)
def api_key_options() -> ResponseSchema[dict[str, Any]]:
    """What a new key may be given: the assignable roles, scope permissions and maximum expiry.

    Declared before ``/{key_id}`` so ``options`` is never read as a key id.
    """
    return ResponseSchema(
        success=True,
        message="API key options",
        data={
            "roles": sorted(ASSIGNABLE_ROLES),
            "permissions": sorted(PERMISSIONS),
            # What each role allows, so "everything the role allows" is not a blind choice.
            # ``*`` is the admin wildcard.
            "role_permissions": {
                role: sorted(AuthorizationService.DEFAULT_ROLE_PERMISSIONS[role])
                for role in sorted(ASSIGNABLE_ROLES)
            },
            "max_ttl_days": MAX_TTL_DAYS,
        },
    )


@router.get("/{key_id}", response_model=ResponseSchema[APIKeyResponse], dependencies=_MANAGE)
def get_api_key(key_id: str) -> ResponseSchema[APIKeyResponse]:
    """Get a specific API key by ID (admin only)."""
    record = get_api_key_service().get_api_key_by_id(key_id)
    if record is None:
        raise HTTPException(status_code=404, detail="API key not found")

    return ResponseSchema(
        success=True,
        message="API key retrieved",
        data=APIKeyResponse.from_record(record),
    )


@router.post(
    "/{key_id}/revoke", response_model=ResponseSchema[dict[str, Any]], dependencies=_MANAGE
)
def revoke_api_key(
    key_id: str,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[dict[str, Any]]:
    """Revoke an API key by ID."""
    _reject_env_key(principal, key_id, action="revoke")
    if not get_api_key_service().revoke_api_key(key_id):
        _refused(principal, key_id=key_id, action="revoke", reason="not_found_or_already_revoked")
        raise HTTPException(status_code=404, detail="API key not found or already revoked")
    _audit(
        principal,
        EventType.API_KEY_REVOKED,
        key_id=key_id,
        action="revoke",
        outcome=Outcome.ALLOWED,
        reason="revoked",
    )

    logger.info("api_key_revoked", key_id=key_id, principal=principal.subject)

    return ResponseSchema(
        success=True,
        message="API key revoked",
        data={"key_id": key_id, "revoked": True},
    )


@router.post(
    "/{key_id}/rotate",
    response_model=ResponseSchema[APIKeyCreatedResponse],
    dependencies=_MANAGE,
)
def rotate_api_key(
    key_id: str,
    body: APIKeyRotateRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[APIKeyCreatedResponse]:
    """Replace a key with a new one carrying the same roles, scopes and expiry."""
    service = get_api_key_service()
    record = service.get_api_key_by_id(key_id)
    if record is None:
        raise HTTPException(status_code=404, detail="API key not found")
    _reject_env_key(principal, key_id, action="rotate")
    if record.revoked:
        _refused(principal, key_id=key_id, action="rotate", reason="key_is_revoked")
        raise _invalid_state("Cannot rotate a revoked key")
    if body.ttl_days is None and record.expires_at and record.expires_at <= datetime.now(UTC):
        _refused(principal, key_id=key_id, action="rotate", reason="key_is_expired")
        raise _invalid_state("Cannot rotate an expired key without ttl_days")
    _check_delegation(principal, record.scopes, action="rotate", key_id=key_id)

    # Create first, so a failed write leaves the old key working. Then revoke
    # the old key atomically: if a concurrent request revoked or rotated it
    # first, the replacement is discarded before its raw value is disclosed,
    # so a dead credential is never replaced and two concurrent rotations can
    # never both leave a live key.
    raw_key, new_record = service.generate_api_key(
        name=record.name,
        owner=record.owner,
        roles=list(record.roles),
        ttl_days=body.ttl_days,
        scopes=record.scopes,
        expires_at=record.expires_at,
    )
    if not service.revoke_api_key(key_id):
        service.discard_unissued_api_key(new_record.key_id)
        _refused(principal, key_id=key_id, action="rotate", reason="revoked_concurrently")
        raise HTTPException(
            status_code=409,
            detail={
                "code": "INVALID_KEY_STATE",
                "message": "API key was revoked concurrently; not rotated",
            },
        )

    _audit(
        principal,
        EventType.API_KEY_ROTATED,
        key_id=key_id,
        action="rotate",
        outcome=Outcome.ALLOWED,
        reason=f"replaced_by={new_record.key_id}",
    )

    logger.info(
        "api_key_rotated",
        old_key_id=key_id,
        new_key_id=new_record.key_id,
        principal=principal.subject,
    )

    return ResponseSchema(
        success=True,
        message="API key rotated successfully",
        data=APIKeyCreatedResponse.issue(new_record, raw_key),
    )
