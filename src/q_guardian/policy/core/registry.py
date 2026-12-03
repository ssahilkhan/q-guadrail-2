"""Policy Registry — manages advanced policy definitions with persistence."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import structlog

from q_guardian.policy.data import AdvancedPolicyDefinition
from q_guardian.policy.enums import PolicyStatus
from q_guardian.policy.exceptions import PolicyNotFoundError

logger = structlog.get_logger(__name__)


class PolicyRegistry:
    """In-memory registry with optional file persistence for advanced policies."""

    def __init__(self, storage_path: str | None = None, auto_save: bool = True) -> None:
        self._policies: dict[str, AdvancedPolicyDefinition] = {}
        self._storage_path = storage_path
        self._auto_save = auto_save
        # Entries that could not be loaded: "<key>: <ErrorType>" (never the stored content).
        self.load_errors: list[str] = []
        if storage_path:
            self._load_from_file()

    def register(self, policy: AdvancedPolicyDefinition) -> None:
        if policy.policy_id in self._policies:
            raise ValueError(f"Policy already registered: {policy.name} ({policy.policy_id})")
        self._policies[policy.policy_id] = policy
        logger.info("policy_registered", policy_id=policy.policy_id, name=policy.name)
        self._persist()

    def unregister(self, policy_id: str) -> bool:
        if policy_id not in self._policies:
            return False
        del self._policies[policy_id]
        logger.info("policy_unregistered", policy_id=policy_id)
        self._persist()
        return True

    def get(self, policy_id: str) -> AdvancedPolicyDefinition:
        if policy_id not in self._policies:
            raise PolicyNotFoundError(f"Policy not found: {policy_id}")
        return self._policies[policy_id]

    def get_by_name(self, name: str) -> AdvancedPolicyDefinition | None:
        for p in self._policies.values():
            if p.name == name:
                return p
        return None

    def has(self, policy_id: str) -> bool:
        return policy_id in self._policies

    def list_policies(self) -> list[AdvancedPolicyDefinition]:
        return list(self._policies.values())

    def list_by_status(self, status: PolicyStatus) -> list[AdvancedPolicyDefinition]:
        return [p for p in self._policies.values() if p.status == status]

    def list_active(self) -> list[AdvancedPolicyDefinition]:
        return self.list_by_status(PolicyStatus.ACTIVE)

    def update(self, policy: AdvancedPolicyDefinition) -> None:
        policy.updated_at = datetime.now(UTC)
        self._policies[policy.policy_id] = policy
        logger.info("policy_updated", policy_id=policy.policy_id, name=policy.name)
        self._persist()

    def activate(self, policy_id: str) -> None:
        policy = self.get(policy_id)
        policy.status = PolicyStatus.ACTIVE
        policy.updated_at = datetime.now(UTC)
        logger.info("policy_activated", policy_id=policy_id)
        self._persist()

    def deactivate(self, policy_id: str) -> None:
        policy = self.get(policy_id)
        policy.status = PolicyStatus.SUSPENDED
        policy.updated_at = datetime.now(UTC)
        logger.info("policy_deactivated", policy_id=policy_id)
        self._persist()

    def count(self) -> int:
        return len(self._policies)

    def clear(self) -> None:
        self._policies.clear()
        self._persist()

    def save(self) -> None:
        """Write the registry to disk now (used when auto_save is off)."""
        self._write()

    def _persist(self) -> None:
        if self._auto_save:
            self._write()

    def _write(self) -> None:
        if not self._storage_path:
            return
        tmp = None
        try:
            data = {pid: p.model_dump(mode="json") for pid, p in self._policies.items()}
            path = Path(self._storage_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            # Write-then-replace so a crash never leaves a truncated store.
            fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, default=str)
            os.replace(tmp, path)
        except Exception as e:
            logger.error("policy_persist_error", error=type(e).__name__)
            if tmp:
                Path(tmp).unlink(missing_ok=True)

    def _load_from_file(self) -> None:
        if not self._storage_path:
            return
        path = Path(self._storage_path)
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("store root must be an object")
        except Exception as e:
            self.load_errors.append(f"<store>: {type(e).__name__}")
            data = {}
        for pid, pdata in data.items():
            try:
                policy = AdvancedPolicyDefinition.from_persisted(pdata)
                if policy.policy_id != pid:
                    raise ValueError("key does not match policy_id")
                self._policies[pid] = policy
            except Exception as e:  # one bad entry must not drop the others
                self.load_errors.append(f"{pid}: {type(e).__name__}")
        if self.load_errors:
            logger.error("policy_load_errors", count=len(self.load_errors), errors=self.load_errors)
            # Keep the original: the next save would otherwise overwrite the only copy.
            # Never overwrite earlier evidence: timestamped, collision-safe name.
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
            n = 0
            while True:
                dest = path.with_name(f"{path.name}.corrupt.{stamp}" + (f".{n}" if n else ""))
                if not dest.exists():
                    break
                n += 1
            shutil.copy2(path, dest)
        logger.info("policies_loaded", count=len(self._policies))
