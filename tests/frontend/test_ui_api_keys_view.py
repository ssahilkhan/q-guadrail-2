"""API Keys view: lifecycle actions, one-time secret handling and honest failure states.

The real ``api_keys.js`` runs under node against a scripted server (see ``ui_harness``). The
important properties are about the key secret (shown once, held only in memory, kept visible even
if the follow-up list refresh fails) and about never presenting a failed request as "no keys".
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from .ui_harness import JS, failure, ok, requires_node, run_view

pytestmark = requires_node

KEYS = "/api/v1/api-keys"
OPTIONS = "/api/v1/api-keys/options"
RAW = "qg_" + "ab12" * 16
FUTURE = "2999-01-01T00:00:00+00:00"
PAST = "2001-01-01T00:00:00+00:00"

OPTION_DATA = {
    "roles": ["admin", "analyst", "operator", "service"],
    "permissions": ["analysis:read", "apikey:manage", "scan:create"],
    "role_permissions": {
        "admin": ["*"],
        "analyst": ["analysis:read"],
        "operator": ["scan:create"],
        "service": ["analysis:read", "scan:create"],
    },
    "max_ttl_days": 365,
}


def _key(key_id: str, name: str = "", **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "key_id": key_id,
        "key_prefix": "qg_" + key_id[:5],
        "name": name or f"key-{key_id}",
        "owner": "svc",
        "roles": ["service"],
        "scopes": None,
        "created_at": "2026-01-02T03:04:05+00:00",
        "expires_at": FUTURE,
        "revoked": False,
        "revoked_at": None,
        "last_used_at": None,
        "source": "managed",
    }
    return {**base, **extra}


def _created(key_id: str = "newkey", **extra: Any) -> dict[str, Any]:
    return {**_key(key_id, "ci"), "api_key": RAW, **extra}


def _run(
    keys: Any = None,
    *,
    steps: list[dict[str, Any]] | None = None,
    routes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    scripted: dict[str, Any] = {
        KEYS: ok(keys if keys is not None else []),
        OPTIONS: ok(OPTION_DATA),
        **(routes or {}),
    }
    scenario: dict[str, Any] = {"view": "api_keys", "routes": scripted}
    if steps:
        scenario["steps"] = steps
    return run_view("api_keys", scenario)


def _html(outcome: dict[str, Any], frame: int = -1) -> str:
    html: str = outcome["frames"][frame]["html"]
    return html


def _errors(html: str) -> list[str]:
    return re.findall(r'data-error-kind="([^"]+)"', html)


def _fill(name: str = "ci", owner: str = "svc") -> list[dict[str, Any]]:
    return [
        {"input": {"id": "keyName", "set": name}},
        {"input": {"id": "keyOwner", "set": owner}},
    ]


SUBMIT = {"submit": {"id": "keyForm"}}


def _posts(outcome: dict[str, Any]) -> list[dict[str, Any]]:
    return [b for b in outcome["bodies"] if b["call"].startswith("POST")]


# ------------------------------------------------------------------ listing


def test_lists_keys_with_status_scopes_and_no_secret_material() -> None:
    keys = [
        _key("aaaaa1", "ci-scanner", scopes=["analysis:read", "scan:create"], last_used_at=PAST),
        _key("bbbbb2", "wide"),
        _key("ccccc3", "mute", scopes=[]),
        _key("ddddd4", "old", expires_at=PAST),
        _key("env-0", "env-key-0", source="environment", key_prefix="qg_*****"),
    ]
    html = _html(_run(keys))

    assert "ci-scanner" in html and "qg_aaaaa…" in html
    assert "analysis:read, scan:create" in html
    assert "all permissions of its roles" in html  # scopes null
    assert "none (this key can do nothing)" in html  # scopes []
    assert 'badge-success">active' in html
    assert 'badge-warn">expired' in html
    assert 'badge-info">environment' in html
    assert html.count("never") >= 3  # last used: never, for keys that were never used
    assert "Managed through the API_KEYS secret" in html
    assert 'data-revoke="env-0"' not in html and 'data-rotate="env-0"' not in html
    assert 'data-revoke="aaaaa1"' in html and 'data-rotate="aaaaa1"' in html
    assert RAW not in html and "key_hash" not in html


def test_an_empty_list_is_an_empty_state_not_an_error() -> None:
    html = _html(_run([]))

    assert "No active API keys" in html
    assert _errors(html) == []


def test_show_revoked_asks_the_server_for_revoked_keys() -> None:
    outcome = _run(
        [_key("aaaaa1", "live")],
        steps=[{"click": {"attr": "data-toggle-revoked", "value": "1"}}],
    )

    assert any("include_revoked=false" in c for c in outcome["calls"])
    assert any("include_revoked=true" in c for c in outcome["calls"])
    assert 'aria-pressed="true">Show revoked keys' in _html(outcome)


def test_revoked_keys_offer_no_actions() -> None:
    html = _html(
        _run(
            [_key("aaaaa1", "gone", revoked=True)],
            steps=[{"click": {"attr": "data-toggle-revoked", "value": "1"}}],
            routes={},
        )
    )

    assert 'badge-block">revoked' in html
    assert "data-revoke=" not in html and "data-rotate=" not in html


def test_server_strings_are_escaped() -> None:
    html = _html(_run([_key("aaaaa1", "<img src=x onerror=alert(1)>", owner="<b>x</b>")]))

    assert "<img src=x" not in html and "<b>x</b>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


@pytest.mark.parametrize(
    ("response", "kind", "heading", "retry"),
    [
        (failure(401, "Not authenticated"), "unauthenticated", "Session expired (HTTP 401)", False),
        (failure(403, "Forbidden"), "forbidden", "Permission denied (HTTP 403)", False),
        (failure(500, "boom"), "server", "Server error (HTTP 500)", True),
        ({"network": True}, "network", "API unreachable", True),
    ],
)
def test_a_failed_list_is_a_classified_error_never_an_empty_list(
    response: dict[str, Any], kind: str, heading: str, retry: bool
) -> None:
    html = _html(
        run_view(
            "api_keys",
            {
                "view": "api_keys",
                "routes": {
                    KEYS: response,
                    OPTIONS: ok(OPTION_DATA),
                    "POST /api/v1/auth/refresh": failure(401, "Invalid refresh token"),
                },
            },
        )
    )

    assert _errors(html) == [kind]
    assert f"Could not load API keys: {heading}" in html
    assert ('data-retry="keys"' in html) is retry
    assert "No active API keys" not in html
    assert "<table" not in html


def test_a_list_response_that_is_not_a_list_is_an_error() -> None:
    html = _html(_run(keys=None, routes={KEYS: ok({"unexpected": True})}))

    assert "The server returned an unexpected response." in html
    assert "No active API keys" not in html


def test_failed_options_disable_creation_but_keep_the_key_list() -> None:
    html = _html(_run([_key("aaaaa1", "live")], routes={OPTIONS: failure(500, "boom")}))

    assert "Could not load key options" in html
    assert 'id="keyForm"' not in html  # nothing to offer, so no form to submit
    assert "live" in html  # the list is independent


def test_retry_after_a_server_error_recovers() -> None:
    outcome = run_view(
        "api_keys",
        {
            "view": "api_keys",
            "routes": {
                KEYS: [failure(500, "boom"), ok([_key("aaaaa1", "live")])],
                OPTIONS: ok(OPTION_DATA),
            },
            "steps": [{"click": {"attr": "data-retry", "value": "keys"}}],
        },
    )

    assert 'data-error-kind="server"' in _html(outcome, 0)
    assert "live" in _html(outcome) and "data-error-kind" not in _html(outcome)


# ------------------------------------------------------------------ creating


def test_create_sends_exactly_what_the_form_shows_and_reveals_the_key_once() -> None:
    outcome = _run(
        [],
        steps=[
            *_fill("ci", "svc"),
            {"change": {"id": "keyRole", "set": "operator"}},
            {"change": {"id": "keyTtl", "set": "90"}},
            SUBMIT,
        ],
        routes={
            f"POST {KEYS}": ok(_created()),
        },
    )

    (post,) = _posts(outcome)
    assert post["body"] == {"name": "ci", "owner": "svc", "roles": ["operator"], "ttl_days": 90}
    html = _html(outcome)
    assert f'<pre class="code-block" id="newKeySecret">{RAW}</pre>' in html
    assert "only time the key is shown" in html
    assert json.dumps(outcome["storage"]).count(RAW) == 0  # never persisted
    assert RAW not in json.dumps(outcome["toasts"]) and RAW not in json.dumps(outcome["calls"])
    assert outcome["calls"].count(f"GET {KEYS}?include_revoked=false") == 2  # list was refreshed
    assert 'keyName" type="text" maxlength="128" value=""' in html  # form reset for next key


def test_dismissing_the_panel_removes_the_secret_from_the_page() -> None:
    outcome = _run(
        [],
        steps=[
            *_fill(),
            SUBMIT,
            {"click": {"attr": "data-dismiss-secret", "value": "1"}},
        ],
        routes={f"POST {KEYS}": ok(_created())},
    )

    assert RAW in _html(outcome, -2)
    assert RAW not in _html(outcome, -1)


def test_never_expires_omits_ttl_and_warns() -> None:
    outcome = _run(
        [],
        steps=[
            *_fill(),
            {"change": {"id": "keyTtl", "set": "never"}},
            SUBMIT,
        ],
        routes={f"POST {KEYS}": ok(_created(expires_at=None))},
    )

    assert "ttl_days" not in _posts(outcome)[0]["body"]
    assert "stays valid until someone revokes it" in _html(outcome, -2)


def test_admin_role_is_flagged_and_role_permissions_are_explained() -> None:
    outcome = _run([], steps=[{"change": {"id": "keyRole", "set": "admin"}}])
    html = _html(outcome)

    assert "can manage API keys and everything else" in html
    assert "admin allows: everything (administrator)" in html


def test_scoped_creation_sends_only_the_chosen_permissions() -> None:
    outcome = _run(
        [],
        steps=[
            *_fill(),
            {"click": {"attr": "data-scope-mode", "value": "custom"}},
            {"click": {"attr": "data-scope", "value": "scan:create"}},
            {"click": {"attr": "data-scope", "value": "analysis:read"}},
            {"click": {"attr": "data-scope", "value": "analysis:read"}},  # toggled back off
            SUBMIT,
        ],
        routes={f"POST {KEYS}": ok(_created(scopes=["scan:create"]))},
    )

    assert _posts(outcome)[0]["body"]["scopes"] == ["scan:create"]


def test_role_defaults_send_no_scopes_field() -> None:
    outcome = _run([], steps=[*_fill(), SUBMIT], routes={f"POST {KEYS}": ok(_created())})

    assert "scopes" not in _posts(outcome)[0]["body"]


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ([], "Enter a name for the key."),
        (_fill("   ", "svc"), "Enter a name for the key."),
        (_fill("ci", ""), "Enter an owner"),
        (
            [*_fill(), {"click": {"attr": "data-scope-mode", "value": "custom"}}],
            "Select at least one permission",
        ),
    ],
)
def test_invalid_forms_are_refused_before_any_request(
    steps: list[dict[str, Any]], message: str
) -> None:
    outcome = _run([], steps=[*steps, SUBMIT])

    assert _posts(outcome) == []
    assert message in _html(outcome)
    assert "newKeySecret" not in _html(outcome)


@pytest.mark.parametrize(
    ("response", "kind"),
    [
        (failure(403, "Forbidden"), "forbidden"),
        (failure(422, "Unknown scopes"), "request_failed"),
        (failure(503, "database down"), "unavailable"),
        ({"network": True}, "network"),
    ],
)
def test_a_failed_create_shows_the_error_and_no_key(response: dict[str, Any], kind: str) -> None:
    outcome = _run(
        [],
        steps=[*_fill("ci", "svc"), SUBMIT],
        routes={
            f"POST {KEYS}": response,
            "POST /api/v1/auth/refresh": failure(401, "Invalid refresh token"),
        },
    )
    html = _html(outcome)

    assert kind in _errors(html)
    assert "Could not create the key" in html
    assert "newKeySecret" not in html
    assert 'value="ci"' in html  # what was typed is kept for a retry


def test_a_create_response_without_a_key_is_an_error_not_a_blank_panel() -> None:
    outcome = _run(
        [],
        steps=[*_fill(), SUBMIT],
        routes={f"POST {KEYS}": ok({**_key("newkey"), "api_key": ""})},
    )
    html = _html(outcome)

    assert "The server did not return the new key" in html
    assert "newKeySecret" not in html


def test_the_secret_stays_visible_when_the_refresh_after_creating_fails() -> None:
    outcome = _run(
        [],
        steps=[*_fill(), SUBMIT],
        routes={
            KEYS: [ok([]), failure(500, "boom")],
            f"POST {KEYS}": ok(_created()),
        },
    )
    html = _html(outcome)

    assert RAW in html  # it can never be shown again, so a list failure must not hide it
    assert "Could not load API keys: Server error (HTTP 500)" in html


# ------------------------------------------------------------------ revoking and rotating


def test_revoke_needs_confirmation_and_cancel_changes_nothing() -> None:
    outcome = _run(
        [_key("aaaaa1", "live")],
        steps=[
            {"click": {"attr": "data-revoke", "value": "aaaaa1"}},
            {"click": {"attr": "data-cancel", "value": "aaaaa1"}},
        ],
    )

    assert "Revoke this key? It stops working immediately." in _html(outcome, 1)
    assert 'data-confirm-revoke="aaaaa1"' in _html(outcome, 1)
    assert _posts(outcome) == []
    assert 'data-revoke="aaaaa1"' in _html(outcome)  # back to the normal row


def test_confirmed_revoke_posts_to_that_key_and_refreshes() -> None:
    outcome = _run(
        [_key("aaaaa1", "live")],
        steps=[
            {"click": {"attr": "data-revoke", "value": "aaaaa1"}},
            {"click": {"attr": "data-confirm-revoke", "value": "aaaaa1"}},
        ],
        routes={f"POST {KEYS}/aaaaa1/revoke": ok({"key_id": "aaaaa1", "revoked": True})},
    )

    assert [p["call"] for p in _posts(outcome)] == [f"POST {KEYS}/aaaaa1/revoke"]
    assert outcome["calls"].count(f"GET {KEYS}?include_revoked=false") == 2


def test_a_refused_revoke_shows_the_server_reason() -> None:
    outcome = _run(
        [_key("aaaaa1", "live")],
        steps=[
            {"click": {"attr": "data-revoke", "value": "aaaaa1"}},
            {"click": {"attr": "data-confirm-revoke", "value": "aaaaa1"}},
        ],
        routes={f"POST {KEYS}/aaaaa1/revoke": failure(404, "API key not found or already revoked")},
    )
    html = _html(outcome)

    assert "Could not revoke the key" in html
    assert "API key not found or already revoked" in html


def test_signing_in_with_an_api_key_adds_a_self_revocation_warning() -> None:
    outcome = run_view(
        "api_keys",
        {
            "view": "api_keys",
            "storage": {"qg.access": "qg_session", "qg.kind": "api_key"},
            "routes": {KEYS: ok([_key("aaaaa1", "live")]), OPTIONS: ok(OPTION_DATA)},
            "steps": [{"click": {"attr": "data-revoke", "value": "aaaaa1"}}],
        },
    )

    assert "You are signed in with an API key" in _html(outcome)


def test_rotate_posts_the_chosen_expiry_and_reveals_the_replacement_once() -> None:
    outcome = _run(
        [_key("aaaaa1", "live")],
        steps=[
            {"click": {"attr": "data-rotate", "value": "aaaaa1"}},
            {"change": {"attr": "data-rotate-ttl", "value": "aaaaa1", "set": "90"}},
            {"click": {"attr": "data-confirm-rotate", "value": "aaaaa1"}},
        ],
        routes={f"POST {KEYS}/aaaaa1/rotate": ok(_created("rotated"))},
    )
    html = _html(outcome)

    (post,) = _posts(outcome)
    assert post == {"call": f"POST {KEYS}/aaaaa1/rotate", "body": {"ttl_days": 90}}
    assert "Key rotated: copy the new key now" in html
    assert RAW in html


def test_rotate_keeps_the_current_expiry_by_default() -> None:
    outcome = _run(
        [_key("aaaaa1", "live")],
        steps=[
            {"click": {"attr": "data-rotate", "value": "aaaaa1"}},
            {"click": {"attr": "data-confirm-rotate", "value": "aaaaa1"}},
        ],
        routes={f"POST {KEYS}/aaaaa1/rotate": ok(_created("rotated"))},
    )

    assert _posts(outcome)[0]["body"] == {}


def test_rotating_an_expired_key_requires_a_new_expiry() -> None:
    outcome = _run(
        [_key("aaaaa1", "old", expires_at=PAST)],
        steps=[
            {"click": {"attr": "data-rotate", "value": "aaaaa1"}},
            {"click": {"attr": "data-confirm-rotate", "value": "aaaaa1"}},
        ],
    )

    assert _posts(outcome) == []
    assert "Choose a new expiry" in _html(outcome)


# ------------------------------------------------------------------ source-level guards


def test_the_view_never_writes_the_secret_anywhere_but_its_own_panel() -> None:
    source = (JS / "views" / "api_keys.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/", "", source, flags=re.S)  # the header comment names these APIs

    for forbidden in (
        "localStorage",
        "sessionStorage",
        "console.",
        "location.hash",
        "document.cookie",
    ):
        assert forbidden not in code, f"api_keys.js must not use {forbidden}"
