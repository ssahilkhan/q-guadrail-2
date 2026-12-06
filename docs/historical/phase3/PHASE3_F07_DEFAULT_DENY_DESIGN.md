# Q-Guardian Phase 3 F-07 Default-Deny Policy Design

**Document Date**: 2026-12-02  
**Finding**: F-07 — Default-Allow Policy Semantics (HIGH, Security)  
**File**: `src/q_guardian/policy/data.py:187` — `default_action: str = "allow"`  
**Status**: TECHNICAL DESIGN — Awaiting ownership confirmation per PHASE3_OWNERSHIP_RECONCILIATION.md

---

## 1. Current Behavior Analysis

### 1.1 Existing Policy Evaluation Flow
```python
# In policy/engine.py (simplified)
def evaluate(self, policy: AdvancedPolicyDefinition, context: dict) -> PolicyEvaluationResult:
    matched_rules = []
    for rule in policy.enabled_rules():
        if rule.evaluate(context):
            matched_rules.append(rule)
    
    if matched_rules:
        # Highest priority rule wins
        winning_rule = max(matched_rules, key=lambda r: r.priority)
        return PolicyEvaluationResult(
            action=winning_rule.action,
            action_params=winning_rule.action_params,
            severity=winning_rule.severity,
            matched_rules=[r.rule_id for r in matched_rules]
        )
    
    # NO RULES MATCHED — DEFAULT ACTION APPLIES
    return PolicyEvaluationResult(
        action=policy.default_action,  # Currently "allow"
        action_params=policy.default_action_params,
        severity=policy.default_severity,
        matched_rules=[]
    )
```

### 1.2 Current Default: `"allow"` (Fail-Open)
- **Line 187**: `default_action: str = "allow"`
- **Impact**: Any request not matching explicit rules is **allowed**
- **Security Posture**: Fail-open — opposite of security best practice

### 1.3 Policy Definition Examples (Current)
```python
# Security policy — INTENDED to be restrictive
policy = AdvancedPolicyDefinition(
    name="strict-security",
    rules=[
        AdvancedRule(condition=..., action="block", priority=10),
        AdvancedRule(condition=..., action="review", priority=5),
    ],
    default_action="allow"  # DANGEROUS: gaps allow through
)
```

---

## 2. Migration Compatibility Requirements

### 2.1 Existing Persisted Policies
Policies are stored in MongoDB via `policy/storage/`. Existing policies have explicit `default_action` field.

**Compatibility Rule**: **Do not change existing policy documents**. Only change the **model default** for new policies.

### 2.2 Policies Omitting `default_action`
- **Current**: Defaults to `"allow"` via Pydantic model default
- **Target**: Default to `"deny"` via Pydantic model default
- **Migration**: New policies created after change get `"deny"`; existing policies retain their stored value

### 2.3 Explicit Allow Rules
Policies with explicit `default_action="allow"` or `default_action="deny"` are **unaffected** — they store their intent explicitly.

---

## 3. Technical Implementation Design

### 3.1 Model Change (Single Line)
**File**: `src/q_guardian/policy/data.py`  
**Line 187**: Change `default_action: str = "allow"` → `default_action: str = "deny"`

```python
# BEFORE
default_action: str = "allow"

# AFTER  
default_action: str = "deny"
```

### 3.2 Validation: Allowed Values
Add field validator to restrict `default_action` to known actions:

```python
from pydantic import field_validator

class AdvancedPolicyDefinition(BaseModel):
    # ... existing fields ...
    default_action: str = "deny"
    default_action_params: dict[str, Any] = Field(default_factory=dict)
    
    @field_validator("default_action")
    @classmethod
    def _validate_default_action(cls, value: str) -> str:
        allowed = {"allow", "deny", "review", "warn", "block"}
        if value not in allowed:
            raise ValueError(f"default_action must be one of {allowed}, got {value!r}")
        return value
```

### 3.3 Policy Engine — No Changes Required
The engine already reads `policy.default_action` — no logic change needed.

### 3.4 API/Serialization — No Changes Required
Pydantic handles serialization; `default_action` included in `model_dump()`.

---

## 4. Failure Behavior Specification

### 4.1 Evaluation Outcomes (Post-Change)

| Scenario | Rules Matched | `default_action` | Result |
|----------|---------------|------------------|--------|
| Explicit deny rule matches | Yes | (ignored) | **DENY** |
| Explicit allow rule matches | Yes | (ignored) | **ALLOW** |
| No rules match — new policy | No | `"deny"` (new default) | **DENY** ✅ |
| No rules match — existing policy | No | `"allow"` (stored) | **ALLOW** (legacy) |
| No rules match — explicit deny policy | No | `"deny"` (stored) | **DENY** ✅ |

### 4.2 Error Handling
- **Invalid `default_action`**: Pydantic validation error at policy creation (422)
- **Missing `default_action` in stored policy**: Impossible — field has default
- **Policy evaluation exception**: Returns `errored_rules` with error; `action` falls back to `default_action` (now `"deny"`)

### 4.3 Fail-Closed Guarantee
After change, **any policy without explicit `default_action="allow"` denies by default**:
- New policies: deny (secure)
- Existing security policies: likely already have explicit `default_action="deny"`
- Legacy permissive policies: remain `"allow"` (explicit in storage)

---

## 5. Migration Strategy

### 5.1 Phase 1: Model Default Change (This Finding)
- Change line 187: `"allow"` → `"deny"`
- Add field validator
- **Zero data migration** — existing policies untouched

### 5.2 Phase 2: Policy Audit (Post-Implementation)
```python
# Script to audit existing policies
async def audit_default_actions():
    from q_guardian.database.repositories.policy import PolicyRepository
    repo = PolicyRepository()
    policies = await repo.list_all()
    
    for policy in policies:
        if policy.default_action == "allow" and policy.name.startswith("security-"):
            print(f"WARNING: Security policy '{policy.name}' has default_action=allow")
```

### 5.3 Phase 3: Documentation Update
- Update policy authoring guide
- Document `"deny"` as secure default
- Provide migration examples

---

## 6. Regression Testing Plan

### 6.1 Unit Tests (New)
```python
# tests/unit/test_policy_default_deny.py

def test_new_policy_defaults_to_deny():
    policy = AdvancedPolicyDefinition(name="test")
    assert policy.default_action == "deny"

def test_explicit_allow_preserved():
    policy = AdvancedPolicyDefinition(name="test", default_action="allow")
    assert policy.default_action == "allow"

def test_invalid_default_action_rejected():
    with pytest.raises(ValidationError):
        AdvancedPolicyDefinition(name="test", default_action="invalid")

def test_evaluation_uses_default_when_no_rules_match():
    policy = AdvancedPolicyDefinition(name="test", rules=[])
    result = engine.evaluate(policy, {"user": "test"})
    assert result.action == "deny"  # New default

def test_existing_policy_with_stored_allow_still_allows():
    # Simulate loaded policy with stored default_action="allow"
    policy = AdvancedPolicyDefinition(name="legacy", default_action="allow", rules=[])
    result = engine.evaluate(policy, {"user": "test"})
    assert result.action == "allow"  # Stored value respected
```

### 6.2 Integration Tests
- `test_policy_engine_integration.py` — Add default-deny scenario
- `test_phase3_e2e_workflows.py` — Verify scan path denies unmatched requests

### 6.3 Edge Cases
- Empty rule list → deny
- All rules disabled → deny  
- Temporal rules all expired → deny
- Policy with `default_action="review"` → review (not deny)

---

## 7. Phase 2 Divergence Coordination (Critical)

Per **PHASE3_OWNERSHIP_RECONCILIATION.md**, `policy/data.py` has **high divergence** in Phase 2:

### Phase 2 Changes (Must Be Merged First)
```python
# Phase 2 additions NOT in main:
from q_guardian.policy.core import safe_regex
MAX_CONDITION_DEPTH = 32

def _finite(value: Any) -> float: ...

class Condition(BaseModel):
    def evaluate(self, context: dict, _depth: int = 0): ...
    def _compare(self, actual, op, expected):
        # Uses safe_regex.search() not re.search()
        # Uses _finite() for numeric ops
        ...

class CompoundCondition(BaseModel):
    def evaluate(self, context: dict, _depth: int = 0): ...

class AdvancedRule(BaseModel):
    @field_validator("valid_from", "valid_until")
    @classmethod
    def _require_timezone(cls, value): ...
```

### Required Sequence
1. **Phase 2 merges hardening to main** (or Phase 3 cherry-picks)
2. **Phase 3 applies F-07 change** on top of hardened model
3. **Single PR** with both changes

### Conflict Resolution
If Phase 2 hasn't merged:
```bash
# In Phase 3 branch:
git fetch origin phase2/architecture
git checkout origin/phase2/architecture -- src/q_guardian/policy/data.py
# Apply F-07 change (line 187 + validator) on top
git add src/q_guardian/policy/data.py
git commit -m "F-07: default-deny + Phase 2 hardening merge"
```

---

## 8. Approval Requirements

| Approval | Required From | Condition |
|----------|---------------|-----------|
| Model default change | Project Owner | After Phase 2 merge confirmed |
| Field validator addition | Project Owner | Part of same change |
| Policy audit script | Project Owner | Post-implementation |
| Regression tests | Project Owner | Must pass before merge |

**Do not modify `policy/data.py` until ownership confirmed per PHASE3_OWNERSHIP_RECONCILIATION.md**

---

## 9. Summary

| Aspect | Decision |
|--------|----------|
| Default value | `"deny"` (changed from `"allow"`) |
| Validation | Restrict to `{"allow", "deny", "review", "warn", "block"}` |
| Existing policies | Unchanged — retain stored `default_action` |
| New policies | Secure by default (`"deny"`) |
| Engine changes | None required |
| Phase 2 coordination | **Required** — merge hardening first |
| Tests | 5 new unit tests + integration scenarios |
| Risk | LOW — Single line default change, validator adds safety |

---

*End of F-07 Default-Deny Design*