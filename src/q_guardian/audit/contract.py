"""Unified audit event contract for Q-Guardian.

Defines the canonical audit event schema used across all phases for
forensic correlation of auth → authz → policy → response decisions.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime

from pydantic import BaseModel, Field


class Actor(BaseModel):
    """Authenticated identity attached to an audit event."""

    type: str = ""  # jwt, api_key, system, anonymous
    subject: str = ""
    roles: list[str] = Field(default_factory=list)
    scopes: list[str] | None = None
    jti: str = ""


class Resource(BaseModel):
    """Target resource of an audit event."""

    type: str = ""  # api_endpoint, scan, policy, quantum_backend, token
    identifier: str = ""
    action: str = ""


class Decision(BaseModel):
    """Decision outcome of an audit event."""

    outcome: str = ""  # allowed, denied, would_deny, error
    reason: str = ""
    policy_id: str = ""
    matched_rules: list[str] = Field(default_factory=list)
    default_action: str = ""


class Context(BaseModel):
    """Request context for an audit event."""

    request_id: str = ""
    client_ip: str = ""
    user_agent: str = ""
    authz_mode: str = ""


class FailureDetails(BaseModel):
    """Error details when outcome is error."""

    error_type: str = ""
    message: str = ""
    retryable: bool = False


class Integrity(BaseModel):
    """Audit integrity fields."""

    schema_version: str = "1.0"
    hash: str = ""


class AuditEvent(BaseModel):
    """Unified audit event for cross-phase correlation."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str = ""
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    source_module: str = ""
    event_type: str = ""
    actor: Actor = Field(default_factory=Actor)
    resource: Resource = Field(default_factory=Resource)
    decision: Decision = Field(default_factory=Decision)
    context: Context = Field(default_factory=Context)
    failure_details: FailureDetails | None = None
    integrity: Integrity = Field(default_factory=Integrity)

    def compute_hash(self) -> str:
        """Compute SHA256 hash of all fields except integrity."""
        data = self.model_dump(exclude={"integrity"})
        return (
            "sha256:"
            + hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
        )

    def with_integrity(self) -> AuditEvent:
        """Return a copy with integrity hash populated."""
        return self.model_copy(update={"integrity": Integrity(hash=self.compute_hash())})


# Event type taxonomy
class EventType:
    # Authentication (Phase 2)
    AUTH_ATTEMPT = "auth_attempt"
    TOKEN_ISSUED = "token_issued"
    TOKEN_REFRESHED = "token_refreshed"
    TOKEN_REVOKED = "token_revoked"
    LOGIN = "login"
    LOGOUT = "logout"

    # Authorization (Phase 2)
    AUTHZ_DECISION = "authz_decision"
    AUTHZ_REPORT = "authz_report"

    # Token blocklist (Phase 2)
    TOKEN_BLOCKED_CHECK = "token_blocked_check"
    TOKEN_REVOKED_CHECK = "token_revoked_check"

    # Policy (Phase 3)
    POLICY_EVALUATED = "policy_evaluated"
    POLICY_SIMULATION = "policy_simulation"

    # Scan/Analysis (Phase 3)
    SCAN_INITIATED = "scan_initiated"
    SCAN_COMPLETED = "scan_completed"
    SCAN_FAILED = "scan_failed"

    # Response (Phase 3)
    RESPONSE_DISPATCHED = "response_dispatched"
    RESPONSE_DELIVERED = "response_delivered"
    RESPONSE_FAILED = "response_failed"

    # API key lifecycle (administrator actions; the event never contains the key itself)
    API_KEY_CREATED = "api_key_created"
    API_KEY_REVOKED = "api_key_revoked"
    API_KEY_ROTATED = "api_key_rotated"
    API_KEY_ACTION_REFUSED = "api_key_action_refused"

    # Quantum (Phase 4)
    BACKEND_SELECTED = "backend_selected"
    BACKEND_FALLBACK = "backend_fallback"
    BACKEND_UNAVAILABLE = "backend_unavailable"


# Outcome values
class Outcome:
    ALLOWED = "allowed"
    DENIED = "denied"
    WOULD_DENY = "would_deny"
    ERROR = "error"
    STARTED = "started"
    COMPLETED = "completed"
    FAILED = "failed"
    PENDING = "pending"
    DELIVERED = "delivered"
    TIMEOUT = "timeout"
    CREDENTIAL_UNAVAILABLE = "credential_unavailable"
