"""Final Phase 2 blockers: D RBAC bypasses, corrupt-backup collision, quantum label/probability."""

from __future__ import annotations

import pytest

from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.core.registry import PolicyRegistry
from q_guardian.policy.data import AdvancedPolicyDefinition as P
from q_guardian.policy.data import AdvancedRule as R
from q_guardian.policy.data import Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator as Op
from q_guardian.policy.exceptions import RBACError
from q_guardian.quantum.fusion.adapters import ClassicalModelProvider, QuantumModelProvider


def pol(name: str = "p") -> P:
    c = Condition(field="x", operator=Op.EQ, value=1)
    return P(name=name, rules=[R(name="r", action="deny", condition=c)])


@pytest.fixture
def eng() -> AdvancedPolicyEngine:
    cfg = PolicyEngineConfig(
        auto_detect_conflicts=False,
        enable_rbac=True,
        initial_roles={"ed": "editor", "adm": "admin"},
    )
    e = AdvancedPolicyEngine(cfg)
    e.init_rbac()
    return e


# ---- FIX 1: RBAC bypasses ------------------------------------------------------------
def test_rollback_save_clear_events_require_actor_and_permission(eng: AdvancedPolicyEngine) -> None:
    p = pol()
    eng.register_policy(p, actor="ed")
    eng.update_policy(p, actor="ed")
    v = eng.get_versions(p.policy_id, actor="ed")[0].version
    for call in (
        lambda: eng.rollback(p.policy_id, v),
        lambda: eng.save(),
        lambda: eng.clear_events(),
    ):
        with pytest.raises(RBACError):
            call()
    with pytest.raises(RBACError):
        eng.rollback(p.policy_id, v, actor="nobody")  # viewer
    with pytest.raises(RBACError):
        eng.clear_events(actor="ed")  # editor lacks POLICY_ADMIN
    assert eng.get_events()  # not cleared by the failed attempts
    eng.rollback(p.policy_id, v, actor="ed")
    eng.save(actor="ed")
    eng.clear_events(actor="adm")
    assert eng.get_events() == []


def test_registry_property_is_a_read_only_authorized_view(eng: AdvancedPolicyEngine) -> None:
    p = pol()
    eng.register_policy(p, actor="ed")
    reg = eng.registry
    for mutator in ("register", "update", "unregister", "activate", "deactivate", "clear", "save"):
        assert not hasattr(reg, mutator)
    assert not hasattr(reg, "_policies") and not isinstance(reg, PolicyRegistry)
    with pytest.raises(RBACError):
        reg.get(p.policy_id)  # no actor
    with pytest.raises(RBACError):
        reg.count()
    got = reg.get(p.policy_id, actor="ed")
    got.rules.clear()
    got.default_action = "allow"
    assert len(eng.get_policy(p.policy_id, actor="ed").rules) == 1  # deep copy
    assert reg.count(actor="ed") == 1


def test_registry_view_works_unchanged_when_rbac_disabled() -> None:
    e = AdvancedPolicyEngine(PolicyEngineConfig(auto_detect_conflicts=False))
    e.register_policy(pol())
    assert e.registry.count() == 1


# ---- FIX 2: corrupt backups never overwritten ---------------------------------------
def test_repeated_corrupt_loads_keep_every_backup(tmp_path) -> None:
    path = tmp_path / "store.json"
    for i in range(3):
        path.write_text(f"{{bad {i}")
        PolicyRegistry(str(path))
    backups = sorted(tmp_path.glob("store.json.corrupt.*"))
    assert len(backups) == 3 and {b.read_text() for b in backups} == {"{bad 0", "{bad 1", "{bad 2"}


def test_same_timestamp_collision_is_handled(tmp_path, monkeypatch) -> None:
    import q_guardian.policy.core.registry as r

    class Fixed:
        @staticmethod
        def now(tz=None):
            import datetime

            return datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)

    monkeypatch.setattr(r, "datetime", Fixed)
    path = tmp_path / "store.json"
    for i in range(3):
        path.write_text(f"{{bad {i}")
        PolicyRegistry(str(path))
    assert len(list(tmp_path.glob("store.json.corrupt.*"))) == 3


# ---- FIX 3: label agrees with probability -------------------------------------------
class _M:
    def __init__(self, conf: float) -> None:
        self.conf = conf
        self.name = "m"

    async def predict(self, fv):  # classical
        return {"predicted_class": "injection", "confidence": self.conf}

    async def predict_quantum(self, fv):
        return {"predicted_class": "injection", "confidence": self.conf}


@pytest.mark.parametrize(
    ("conf", "label"),
    [(0.0, "benign"), (0.2, "benign"), (0.5, "threat"), (0.8, "threat"), (1.0, "threat")],
)
@pytest.mark.parametrize("quantum", [False, True])
async def test_label_matches_threat_probability(conf: float, label: str, quantum: bool) -> None:
    cls = QuantumModelProvider if quantum else ClassicalModelProvider
    p = await cls(_M(conf)).predict("x", {"feature_vector": [0.1]})
    assert p.predicted_label == label
    assert p.probabilities["threat"] == pytest.approx(conf)
    assert p.risk_score == pytest.approx(conf)
    assert p.confidence == pytest.approx(conf if label == "threat" else 1 - conf)
    assert (p.probabilities["threat"] >= 0.5) == (p.predicted_label == "threat")


async def test_qf10_unknown_still_invalid() -> None:
    class U(_M):
        async def predict_quantum(self, fv):
            return {"predicted_class": "unknown", "confidence": 0.9}

    p = await QuantumModelProvider(U(0.9)).predict("x", {"feature_vector": [0.1]})
    assert p.is_valid is False
