"""Every public Guardian operation is permission-mapped or explicitly exempt.

Adding a public method or property to ``Guardian`` without classifying it fails
here; so does a mapped operation that does not actually call the guard.
"""

from __future__ import annotations

import inspect

import pytest

from q_guardian.sdk.guardian import Guardian
from q_guardian.sdk.permissions import EXEMPT_OPERATIONS, OPERATION_PERMISSIONS, SDK_PERMISSIONS


def _public() -> set[str]:
    return {n for n in dir(Guardian) if not n.startswith("_")}


def _unclassified() -> set[str]:
    return _public() - set(OPERATION_PERMISSIONS) - set(EXEMPT_OPERATIONS)


def _source(name: str) -> str:
    member = inspect.getattr_static(Guardian, name)
    func = member.fget if isinstance(member, property) else member
    return inspect.getsource(func)  # type: ignore[arg-type]


def test_every_public_member_is_classified() -> None:
    assert not _unclassified(), (
        f"classify in sdk/permissions.py (or exempt with a reason): {_unclassified()}"
    )


def test_no_stale_or_double_classification() -> None:
    assert set(OPERATION_PERMISSIONS) <= _public()
    assert set(EXEMPT_OPERATIONS) <= _public()
    assert not set(OPERATION_PERMISSIONS) & set(EXEMPT_OPERATIONS)


def test_exemptions_are_documented() -> None:
    assert all(len(reason) > 20 for reason in EXEMPT_OPERATIONS.values())


def test_mapped_permissions_are_declared() -> None:
    assert set(OPERATION_PERMISSIONS.values()) <= SDK_PERMISSIONS


@pytest.mark.parametrize("name", sorted(OPERATION_PERMISSIONS))
def test_mapped_operation_calls_the_guard_with_its_own_name(name: str) -> None:
    source = _source(name)
    assert f'_guard("{name}")' in source or f'_guard_sync("{name}")' in source


def test_a_new_unclassified_operation_fails_the_coverage_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not _unclassified()
    monkeypatch.setattr(Guardian, "brand_new_operation", lambda self: None, raising=False)
    assert _unclassified() == {"brand_new_operation"}
