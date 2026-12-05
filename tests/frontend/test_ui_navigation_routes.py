"""Every sidebar entry resolves to a loaded, renderable view (no dead navigation).

The audit reported the Threats entry as dead. Rather than special-casing one entry, this loads
every script ``index.html`` references, in order, under node and checks each ``NAV`` item in
``console.js`` against the views that actually registered.
"""

from __future__ import annotations

import json
import re
import subprocess
from typing import TYPE_CHECKING

from .ui_harness import JS, requires_node

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = requires_node

STATIC = JS.parent
LOADER = r"""
global.window = { location: { hash: '', search: '' }, sessionStorage: {
  getItem: () => null, setItem: () => {}, removeItem: () => {} } };
global.document = { getElementById: () => null };
const files = JSON.parse(process.argv[1]);
for (const file of files) require(file);
const views = {};
for (const [name, view] of Object.entries(window.QG.views || {})) {
  views[name] = typeof view.render === 'function';
}
console.log(JSON.stringify(views));
"""


def _nav_ids() -> list[str]:
    source = (JS / "console.js").read_text(encoding="utf-8")
    nav = source[source.index("var NAV = [") : source.index("var VIEWS = ")]
    return re.findall(r'\{ id: "([a-z_]+)", label:', nav)


def _view_scripts() -> list[Path]:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r'src="(js/[^"?]+)', html)
    # console.js needs a real DOM at load; the views are what routing resolves.
    return [
        STATIC / s
        for s in scripts
        if s.startswith("js/views/") or s.endswith(("ui.js", "api.js", "auth.js"))
    ]


def _registered_views() -> dict[str, bool]:
    result = subprocess.run(
        ["node", "-e", LOADER, json.dumps([str(p) for p in _view_scripts()])],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    registered: dict[str, bool] = json.loads(result.stdout.strip().splitlines()[-1])
    return registered


def test_nav_is_parsed() -> None:
    ids = _nav_ids()
    assert len(ids) >= 20, ids
    assert len(ids) == len(set(ids)), "duplicate navigation ids"


def test_every_nav_entry_has_a_registered_view_that_can_render() -> None:
    registered = _registered_views()

    dead = [nav_id for nav_id in _nav_ids() if not registered.get(nav_id)]
    assert dead == [], f"navigation entries with no renderable view: {dead}"


def test_threats_entry_resolves_to_the_threat_monitoring_view() -> None:
    assert "threats" in _nav_ids()
    assert _registered_views().get("threats") is True
    source = (JS / "console.js").read_text(encoding="utf-8")
    assert "href=\"#/' + item.id" in source  # entries link to #/<id>, which resolveRoute looks up
    assert "var view = VIEWS[first];" in source
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "js/views/threats.js" in html


def test_every_view_script_in_the_tree_is_loaded_by_index_html() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    loaded = set(re.findall(r'src="js/views/([a-z_]+)\.js', html))
    on_disk = {p.stem for p in (JS / "views").glob("*.js")}

    assert on_disk - loaded == set(), f"view files never loaded: {sorted(on_disk - loaded)}"


def test_api_keys_entry_is_wired_to_its_view_and_endpoints() -> None:
    assert "api_keys" in _nav_ids()
    assert _registered_views().get("api_keys") is True
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "js/views/api_keys.js" in html
    api = (JS / "api.js").read_text(encoding="utf-8")
    for endpoint in ("/api/v1/api-keys", "/api/v1/api-keys/options"):
        assert f'"{endpoint}"' in api
