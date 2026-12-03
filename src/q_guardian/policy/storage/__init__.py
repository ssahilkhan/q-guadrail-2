"""Policy Storage — JSON file persistence for policies."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import structlog

from q_guardian.policy.data import AdvancedPolicyDefinition

logger = structlog.get_logger(__name__)


class PolicyStorage:
    """JSON file-based persistence for policies."""

    def __init__(self, storage_path: str = "policy_store.json") -> None:
        self._path = Path(storage_path)
        self._policies: dict[str, dict[str, Any]] = {}
        self.load_errors: list[str] = []
        self._load()

    def save(self, policy: AdvancedPolicyDefinition) -> None:
        self._policies[policy.policy_id] = policy.model_dump(mode="json")
        self._persist()

    def save_all(self, policies: list[AdvancedPolicyDefinition]) -> None:
        for p in policies:
            self._policies[p.policy_id] = p.model_dump(mode="json")
        self._persist()

    def load(self, policy_id: str) -> AdvancedPolicyDefinition | None:
        data = self._policies.get(policy_id)
        if data is None:
            return None
        return AdvancedPolicyDefinition.from_persisted(data)

    def load_all(self) -> list[AdvancedPolicyDefinition]:
        out = []
        for pid, d in self._policies.items():
            try:
                out.append(AdvancedPolicyDefinition.from_persisted(d))
            except Exception as e:  # skip the bad entry, keep the rest
                self.load_errors.append(f"{pid}: {type(e).__name__}")
        return out

    def delete(self, policy_id: str) -> bool:
        if policy_id in self._policies:
            del self._policies[policy_id]
            self._persist()
            return True
        return False

    def exists(self, policy_id: str) -> bool:
        return policy_id in self._policies

    def count(self) -> int:
        return len(self._policies)

    def clear(self) -> None:
        self._policies.clear()
        self._persist()

    def _persist(self) -> None:
        tmp = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._policies, f, indent=2, default=str)
            os.replace(tmp, self._path)
        except Exception as e:
            logger.error("storage_persist_error", error=type(e).__name__)
            if tmp:
                Path(tmp).unlink(missing_ok=True)

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("store root must be an object")
            self._policies = {k: v for k, v in data.items() if isinstance(v, dict)}
            self.load_errors += [
                f"{k}: not an object" for k, v in data.items() if not isinstance(v, dict)
            ]
            logger.info("storage_loaded", count=len(self._policies))
        except Exception as e:
            self.load_errors.append(f"<store>: {type(e).__name__}")
            logger.error("storage_load_error", error=type(e).__name__)
            self._policies = {}
