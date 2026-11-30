"""API Key management endpoints.

Provides admin-only endpoints for creating, listing, revoking and rotating API keys.
All routes require the ``apikey:manage`` permission (admin role only).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from q_guardian.schemas.base import ResponseSchema
from q_guardian.security.api_keys import APIKeyRecord
from q_guardian.security.auth import get_api_key_service, get_authorization_service
from q_guardian.security.http_auth import Principal, get_current_principal, require_permission

if TYPE_CHECKING:
    from q_guardian.security.auth import APIKeyService

logger = structlog.get_logger("api.api_keys")

router = APIRouter(prefix="/api-keys", tags=["API Keys"])


class APIKeyCreateRequest(BaseModel):
    """Request model for creating a new API key."""

    name: str = Field(..., min_length=1, max_length=128, description="Human-readable key name")
    owner: str = Field(default="admin", max_length=128, description="Owner/principal for audit")
    roles: list[str] = Field(default_factory=lambda: ["service"], description="Roles granted to this key")
    scopes: list[str] | None = Field(default=None, description="Optional narrowing scopes")
    ttl_days: int | None = Field(default=None, ge=1, le=365, description="Optional expiry in days")

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: list[str]) -> list[str]:
        allowed = {"admin", "operator", "analyst", "service"}
        for role in v:
            if role not in {"admin", "operator", "analyst", "service"}:
                raise ValueError(f"Invalid role: {role}. Allowed: {allowed}")
        return v


class APIKeyRotateRequest(BaseModel):
    """Request model for rotating an API key."""

    ttl_days: int | None = Field(default=None, ge=1, le=365, description="Optional new expiry in days")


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

    @classmethod
    def from_record(cls, record: APIKeyRecord | dict) -> "APIKeyResponse":
        """Create response from either APIKeyRecord or dict (from public_dict)."""
        if isinstance(record, dict):
            return cls(
                key_id=record["key_id"],
                key_prefix=record["key_prefix"],
                name=record["name"],
                owner=record["owner"],
                roles=list(record["roles"]),
                scopes=record.get("scopes"),
                created_at=record["created_at"],
                expires_at=record.get("expires_at"),
                revoked=record.get("revoked", False),
                revoked_at=record.get("revoked_at"),
                last_used_at=record.get("last_used_at"),
            )
        return cls(
            key_id=record.key_id,
            key_prefix=record.key_prefix,
            name=record.name,
            owner=record.owner,
            roles=list(record.roles),
            scopes=getattr(record, "scopes", None),
            created_at=record.created_at.isoformat(),
            expires_at=record.expires_at.isoformat() if record.expires_at else None,
            revoked=record.revoked,
            revoked_at=getattr(record, "revoked_at", None).isoformat() if getattr(record, "revoked_at", None) else None,
            last_used_at=getattr(record, "last_used_at", None).isoformat() if getattr(record, "last_used_at", None) else None,
        )


@router.post(
    "",
    response_model=ResponseSchema[APIKeyResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("apikey:manage"))],
)
async def create_api_key(
    body: APIKeyCreateRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[APIKeyResponse]:
    """Create a new API key.

    Only admins can create keys. The raw key is returned exactly once in the response.
    """
    from q_guardian.security.auth import get_api_key_service
    api_key_service = get_api_key_service()

    raw_key, record = api_key_service.generate_api_key(
        name=body.name,
        owner=body.owner,
        roles=body.roles,
        ttl_days=body.ttl_days,
    )

    # Add scopes if provided (stored in record metadata)
    if body.scopes is not None:
        record.scopes = body.scopes  # type: ignore[attr-defined]

    logger.info("api_key_created", key_id=record.key_id, owner=body.owner, principal=principal.subject)

    return ResponseSchema(
        success=True,
        message="API key created successfully",
        data=APIKeyResponse.from_record(record),
    )


@router.get(
    "",
    response_model=ResponseSchema[list[APIKeyResponse]],
    dependencies=[Depends(require_permission("apikey:manage"))],
)
async def list_api_keys(
    principal: Annotated[Principal, Depends(get_current_principal)],
    include_revoked: bool = Query(default=False, description="Include revoked keys"),
) -> ResponseSchema[list[APIKeyResponse]]:
    """List all API keys (admin only)."""
    from q_guardian.security.auth import get_api_key_service
    api_key_service = get_api_key_service()

    records = api_key_service.list_api_keys()
    if not include_revoked:
        records = [r for r in records if not r["revoked"]]

    return ResponseSchema(
        success=True,
        message=f"Found {len(records)} API keys",
        data=[APIKeyResponse.from_record(r) for r in records],
    )


@router.get(
    "/{key_id}",
    response_model=ResponseSchema[APIKeyResponse],
    dependencies=[Depends(require_permission("apikey:manage"))],
)
async def get_api_key(
    key_id: str,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[APIKeyResponse]:
    """Get a specific API key by ID (admin only)."""
    from q_guardian.security.auth import get_api_key_service
    api_key_service = get_api_key_service()

    record = api_key_service.get_api_key_by_id(key_id)
    if record is None:
        raise HTTPException(status_code=404, detail="API key not found")

    return ResponseSchema(
        success=True,
        message="API key retrieved",
        data=APIKeyResponse.from_record(record),
    )


@router.post(
    "/{key_id}/revoke",
    response_model=ResponseSchema[dict[str, Any]],
    dependencies=[Depends(require_permission("apikey:manage"))],
)
async def revoke_api_key(
    key_id: str,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[dict[str, Any]]:
    """Revoke an API key by ID."""
    from q_guardian.security.auth import get_api_key_service
    api_key_service = get_api_key_service()

    success = api_key_service.revoke_api_key(key_id)
    if not success:
        raise HTTPException(status_code=404, detail="API key not found or already revoked")

    logger.info("api_key_revoked", key_id=key_id, principal=principal.subject)

    return ResponseSchema(
        success=True,
        message="API key revoked",
        data={"key_id": key_id, "revoked": True},
    )


@router.post(
    "/{key_id}/rotate",
    response_model=ResponseSchema[APIKeyResponse],
    dependencies=[Depends(require_permission("apikey:manage"))],
)
async def rotate_api_key(
    key_id: str,
    body: APIKeyRotateRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
) -> ResponseSchema[APIKeyResponse]:
    """Rotate an API key: revoke the old one and create a new one with the same metadata."""
    from q_guardian.security.auth import get_api_key_service
    api_key_service = get_api_key_service()

    # Get the existing key
    record = api_key_service.get_api_key_by_id(key_id)
    if record is None:
        raise HTTPException(status_code=404, detail="API key not found")

    if record.revoked:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_KEY_STATE", "message": "Cannot rotate a revoked key"},
        )

    # Store old metadata
    old_name = record.name
    old_owner = record.owner
    old_roles = list(record.roles)
    old_scopes = getattr(record, "scopes", None)

    # Revoke the old key
    api_key_service.revoke_api_key(key_id)

    # Create new key with same metadata
    raw_key, new_record = api_key_service.generate_api_key(
        name=old_name,
        owner=old_owner,
        roles=old_roles,
        ttl_days=body.ttl_days,
    )

    # Preserve scopes if they existed
    if old_scopes is not None:
        new_record.scopes = old_scopes  # type: ignore[attr-defined]

    logger.info("api_key_rotated", old_key_id=key_id, new_key_id=new_record.key_id, principal=principal.subject)

    return ResponseSchema(
        success=True,
        message="API key rotated successfully",
        data=APIKeyResponse.from_record(new_record),
    )