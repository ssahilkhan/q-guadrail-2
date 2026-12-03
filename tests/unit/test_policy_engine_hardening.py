"""Modules D3/D4: RBAC enforcement, immutable access, resilient store, config settings, hygiene."""

from __future__ import annotations

import json

import pytest

from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.core.registry import PolicyRegistry
from q_guardian.policy.data import AdvancedPolicyDefinition as P
from q_guardian.policy.data import AdvancedRule as R
from q_guardian.policy.data import CompoundCondition, Condition
from q_guardian.policy.engine import MAX_EVENTS, AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator as Op
from q_guardian.policy.enums import DSLFormat, LogicalOperator
from q_guardian.policy.exceptions import DSLAdapterError, PolicyEngineError, RBACError
from q_guardian.policy.storage import PolicyStorage


def cond(field="x", op=Op.EQ, value=1, neg=False):
    return Condition(field=field, operator=op, value=value, negated=neg)


def pol(name="p", **kw):
    return P(name=name, rules=[R(name="r", action="deny", condition=cond())], **kw)


def engine(**cfg):
    return AdvancedPolicyEngine(PolicyEngineConfig(auto_detect_conflicts=False, **cfg))


# --- D3: RBAC ---------------------------------------------------------------


def rbac_engine():
    e = engine(enable_rbac=True, initial_roles={"ed": "editor", "adm": "admin"})
    e.init_rbac()
    return e


def test_rbac_enabled_but_uninitialised_fails_closed():
    e = engine(enable_rbac=True)
    with pytest.raises(RBACError):
        e.register_policy(pol(), actor="adm")
    assert (
        e.check_permission(
            "adm", __import__("q_guardian.policy.enums").policy.enums.Permission.POLICY_READ
        )
        is False
    )


def test_rbac_requires_actor_and_enforces_permissions():
    e = rbac_engine()
    p = pol()
    with pytest.raises(RBACError):
        e.register_policy(p)  # no actor
    with pytest.raises(RBACError):
        e.register_policy(p, actor="nobody")  # default role: viewer, cannot create
    e.register_policy(p, actor="ed")
    e.activate_policy(p.policy_id, actor="ed")
    assert e.evaluate({"x": 1}, p.policy_id, actor="nobody").action == "deny"  # viewer may evaluate
    with pytest.raises(RBACError):
        e.deactivate_policy(p.policy_id, actor="nobody")
    with pytest.raises(RBACError):
        e.export_to_dsl(p.policy_id, DSLFormat.JSON, actor="ed")  # editor has no export
    assert e.export_to_dsl(p.policy_id, DSLFormat.JSON, actor="adm").success


def test_rbac_disabled_keeps_old_behaviour():
    e = engine()
    p = pol()
    e.register_policy(p)
    assert e.get_policy(p.policy_id).name == "p"


# --- D3: immutability -------------------------------------------------------


def test_get_policy_and_list_return_copies_not_live_state():
    e = engine()
    p = pol()
    e.register_policy(p)
    e.get_policy(p.policy_id).rules.clear()
    e.get_policy(p.policy_id).default_action = "allow"
    e.list_policies()[0].rules.clear()
    live = e.registry.get(p.policy_id)
    assert (
        len(live.rules) == 1 and live.default_action == "deny"
    )  # F-07: live policy keeps default-deny
    assert e.get_policy(p.policy_id) is not live


def test_registered_policy_is_not_aliased_to_the_callers_object():
    e = engine()
    p = pol()
    e.register_policy(p)
    p.rules.clear()
    assert len(e.get_policy(p.policy_id).rules) == 1


def test_status_changes_only_through_activate():
    e = engine()
    p = pol()
    e.register_policy(p)
    cp = e.get_policy(p.policy_id)
    cp.status = type(cp.status).ACTIVE
    assert e.list_active_policies() == []


# --- D3: persisted store ----------------------------------------------------


def test_corrupt_entry_does_not_drop_later_policies_and_is_reported(tmp_path):
    path = tmp_path / "store.json"
    good1, good2 = pol("a"), pol("b")
    data = {
        good1.policy_id: good1.model_dump(mode="json"),
        "bad": {"name": 5, "rules": "oops"},
        good2.policy_id: good2.model_dump(mode="json"),
    }
    path.write_text(json.dumps(data))
    reg = PolicyRegistry(str(path))
    assert {p.name for p in reg.list_policies()} == {"a", "b"}
    assert reg.load_errors == ["bad: ValidationError"] or reg.load_errors[0].startswith("bad:")
    assert (tmp_path / "store.json.corrupt").exists() or list(tmp_path.glob("store.json.corrupt.*"))


def test_garbage_store_is_reported_not_silent_and_backed_up(tmp_path):
    path = tmp_path / "store.json"
    path.write_text("{not json")
    reg = PolicyRegistry(str(path))
    assert reg.count() == 0 and reg.load_errors and "<store>" in reg.load_errors[0]
    assert [b.read_text() for b in tmp_path.glob("store.json.corrupt.*")] == ["{not json"]


def test_store_write_is_atomic_and_leaves_no_temp_files(tmp_path):
    path = tmp_path / "store.json"
    reg = PolicyRegistry(str(path))
    reg.register(pol())
    assert json.loads(path.read_text())  # valid JSON
    assert [f.name for f in tmp_path.iterdir()] == ["store.json"]


def test_policy_storage_skips_a_bad_entry_and_reports(tmp_path):
    path = tmp_path / "s.json"
    good = pol()
    path.write_text(json.dumps({"x": {"name": 1}, good.policy_id: good.model_dump(mode="json")}))
    st = PolicyStorage(str(path))
    assert [p.name for p in st.load_all()] == ["p"]
    assert st.load_errors and st.load_errors[0].startswith("x:")


# --- D4: settings -----------------------------------------------------------


def test_max_rules_per_policy_is_enforced():
    e = engine(max_rules_per_policy=2)
    big = P(name="big", rules=[R(condition=cond()) for _ in range(3)])
    with pytest.raises(PolicyEngineError):
        e.register_policy(big)


def test_max_nested_depth_is_enforced():
    c = cond()
    for _ in range(4):
        c = CompoundCondition(operator=LogicalOperator.NOT, conditions=[c])
    p = P(name="deep", rules=[R(condition=c)])
    with pytest.raises(PolicyEngineError):
        engine(max_nested_depth=3).register_policy(p)
    engine(max_nested_depth=10).register_policy(p)


def test_max_inheritance_depth_reaches_the_composer():
    e = engine(max_inheritance_depth=1)
    e.init_composition()
    child = e.composer.inherit(pol(), "c")
    with pytest.raises(Exception, match="depth"):
        e.composer.inherit(child, "g")


def test_enable_composition_false_disables_it():
    with pytest.raises(PolicyEngineError):
        engine(enable_composition=False).init_composition()


def test_simulation_max_context_size_is_enforced():
    e = engine(simulation_max_context_size=50)
    p = pol()
    e.register_policy(p)
    with pytest.raises(PolicyEngineError):
        e.simulate(p.policy_id, {"x": "a" * 500})
    assert e.simulate(p.policy_id, {"x": 1}).action == "deny"


def test_auto_snapshot_on_update_false_skips_snapshot_but_not_the_update():
    e = engine(auto_snapshot_on_update=False)
    p = pol()
    e.register_policy(p)
    before = len(e.get_versions(p.policy_id))
    e.update_policy(p)
    assert len(e.get_versions(p.policy_id)) == before
    assert e.get_policy(p.policy_id).version != "1.0.0"
    e2 = engine()
    e2.register_policy(p2 := pol())
    n = len(e2.get_versions(p2.policy_id))
    e2.update_policy(p2)
    assert len(e2.get_versions(p2.policy_id)) == n + 1


def test_auto_save_false_writes_only_on_explicit_save(tmp_path):
    path = tmp_path / "s.json"
    e = engine(persist_to_file=True, storage_path=str(path), auto_save=False)
    e.register_policy(pol())
    assert not path.exists()
    e.save()
    assert len(json.loads(path.read_text())) == 1
    path2 = tmp_path / "s2.json"
    e2 = engine(persist_to_file=True, storage_path=str(path2), auto_save=True)
    e2.register_policy(pol())
    assert path2.exists()


def test_enabled_adapters_is_enforced():
    e = engine(enabled_adapters=[DSLFormat.JSON])
    p = pol()
    e.register_policy(p)
    assert e.export_to_dsl(p.policy_id, DSLFormat.JSON).success
    with pytest.raises(DSLAdapterError):
        e.export_to_dsl(p.policy_id, DSLFormat.YAML)
    with pytest.raises(DSLAdapterError):
        e.import_from_dsl("package x", DSLFormat.REGO)


def test_custom_adapter_modules_are_refused_not_imported():
    with pytest.raises(ValueError):
        PolicyEngineConfig(custom_adapter_modules=["os"])
    assert PolicyEngineConfig().custom_adapter_modules == []


def test_enable_async_is_removed_or_documented():
    # The engine is synchronous; the flag must not pretend to switch anything.
    assert (
        "synchronous" in (PolicyEngineConfig.model_fields["enable_async"].description or "").lower()
    )


# --- D4: ids, semantics, hygiene -------------------------------------------


@pytest.mark.parametrize("bad", ["", "   "])
def test_empty_policy_id_is_rejected_everywhere(bad):
    e = engine()
    e.register_policy(pol())
    e.activate_policy(e.list_policies()[0].policy_id)
    for call in (
        lambda: e.evaluate({"x": 1}, bad),
        lambda: e.get_policy(bad),
        lambda: e.simulate(bad, {"x": 1}),
        lambda: e.activate_policy(bad),
        lambda: e.export_to_dsl(bad, DSLFormat.JSON),
    ):
        with pytest.raises(PolicyEngineError, match="non-empty"):
            call()


def test_evaluate_without_id_requires_a_single_active_policy():
    e = engine()
    a, b = pol("a"), pol("b")
    for p in (a, b):
        e.register_policy(p)
        e.activate_policy(p.policy_id)
    with pytest.raises(PolicyEngineError):
        e.evaluate({"x": 1})
    assert len(e.evaluate_all({"x": 1})) == 2


def test_missing_field_semantics_are_consistent_under_negation():
    # Positive comparison on a missing field is false; NOT_* operators are true; negated inverts.
    assert cond("m", Op.GT, 1).evaluate({}) is False
    assert cond("m", Op.GT, 1, neg=True).evaluate({}) is True
    assert cond("m", Op.IN, ["a"]).evaluate({}) is False
    assert cond("m", Op.NOT_IN, ["a"]).evaluate({}) is True
    assert cond("m", Op.MATCHES, "a").evaluate({}) is False
    assert cond("m", Op.NOT_MATCHES, "a").evaluate({}) is True
    wrapped = CompoundCondition(operator=LogicalOperator.NOT, conditions=[cond("m", Op.GT, 1)])
    assert wrapped.evaluate({}) is cond("m", Op.GT, 1, neg=True).evaluate({})


def test_result_and_simulation_do_not_echo_secrets_or_alias_the_context():
    e = engine()
    p = pol()
    e.register_policy(p)
    e.activate_policy(p.policy_id)
    ctx = {"x": 1, "api_key": "sk-secret", "nested": {"password": "hunter2", "ok": 1}}
    r = e.evaluate(ctx, p.policy_id)
    assert "sk-secret" not in json.dumps(r.model_dump(mode="json"))
    assert "hunter2" not in json.dumps(r.model_dump(mode="json"))
    assert r.context["x"] == 1 and r.context is not ctx
    assert ctx["api_key"] == "sk-secret"  # the caller's dict is untouched
    s = e.simulate(p.policy_id, ctx)
    assert "sk-secret" not in json.dumps(s.model_dump(mode="json"))
    assert "sk-secret" not in json.dumps([ev.model_dump(mode="json") for ev in e.get_events()])


def test_event_buffer_is_bounded():
    e = engine()
    p = pol()
    e.register_policy(p)
    e.activate_policy(p.policy_id)
    for _ in range(50):
        e.evaluate({"x": 1}, p.policy_id)
    assert len(e.get_events()) <= MAX_EVENTS
    assert e._events.maxlen == MAX_EVENTS


def test_version_bump_with_non_numeric_version_does_not_raise():
    e = engine()
    p = pol(version="1.x.y")
    e.register_policy(p)
    e.update_policy(p)
    assert e.get_policy(p.policy_id).version == "1.0.0"
