"""The web console must not present a failed server-side logout as a success."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

AUTH_JS = Path(__file__).resolve().parents[2] / "src/q_guardian/ui/static/js/auth.js"
NODE = shutil.which("node")

# Loads the real auth.js against stubbed browser globals and runs one logout.
HARNESS = """
const fs = require("fs");
const [path, outcome] = process.argv.slice(1);
const store = new Map([["qg.access", "a"], ["qg.refresh", "r"]]);
const toasts = [];
global.window = {
  sessionStorage: {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, v),
    removeItem: (k) => store.delete(k),
  },
};
window.QG = {
  api: {
    endpoints: { logout: "/api/v1/auth/logout" },
    post: async () => { if (outcome === "fail") throw new Error("HTTP 503"); },
  },
  ui: { toast: (message, tone) => toasts.push({ message, tone }) },
};
eval(fs.readFileSync(path, "utf8"));
window.QG.auth.logout().then(() =>
  console.log(JSON.stringify({ toasts, remaining: [...store.keys()] })));
"""


def _logout(outcome: str) -> dict:
    result = subprocess.run(
        [str(NODE), "-e", HARNESS, str(AUTH_JS), outcome],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return json.loads(result.stdout)


@pytest.mark.skipif(NODE is None, reason="Node.js is required to execute auth.js")
def test_failed_revocation_warns_and_still_clears_the_local_session() -> None:
    state = _logout("fail")

    assert state["remaining"] == []
    assert len(state["toasts"]) == 1, state
    assert state["toasts"][0]["tone"] == "error"
    assert "could not revoke" in state["toasts"][0]["message"]


@pytest.mark.skipif(NODE is None, reason="Node.js is required to execute auth.js")
def test_successful_logout_shows_no_warning() -> None:
    assert _logout("ok") == {"toasts": [], "remaining": []}
