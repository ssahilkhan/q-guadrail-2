"""Run a real console view under node with only the network (``fetch``) faked.

The console is a dependency-free browser SPA, so there is no bundler or jsdom. This harness
loads the *real* ``ui.js``, ``api.js``, ``auth.js`` and one view, replaces ``fetch`` with a
scripted server, and gives the view a tiny DOM that supports exactly what the views use:
``#id`` and ``[data-attr]`` lookups, ``addEventListener`` and clicks. Because ``api.js`` and
``auth.js`` are the real ones, HTTP status handling, the 401 refresh-and-retry path and
transport-failure messages behave as they do in the browser.

A scenario is a plain dict:

``routes``
    ``"/api/v1/x"`` (GET) or ``"POST /api/v1/x"`` -> a response or a list of responses that is
    consumed in order (the last one repeats). A response is ``{"status": 200, "body": {...}}``,
    ``{"network": True}`` (fetch rejects) or ``{"hang": True}`` (never settles).
``steps``
    Actions applied after the first render, each ``{event: target}`` where the event is ``click``,
    ``input``, ``change`` or ``submit`` and the target is ``{"id": ...}`` or
    ``{"attr": ..., "value": ...}``
    (an optional ``"set"`` first assigns the element's ``value``), e.g.
    ``{"click": {"attr": "data-retry", "value": "auth"}}`` or
    ``{"input": {"id": "threatSearch", "set": "beta"}}``. The page HTML is captured after each.
``storage``
    Initial ``sessionStorage`` content (defaults to a signed-in session).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

JS = Path(__file__).resolve().parents[2] / "src" / "q_guardian" / "ui" / "static" / "js"

requires_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

SIGNED_IN = {"qg.access": "ACCESS-TOKEN-VALUE", "qg.refresh": "REFRESH-TOKEN-VALUE"}

RUNNER = r"""
const fs = require('fs');
const scenario = JSON.parse(fs.readFileSync(0, 'utf8'));
const calls = [], unrouted = [], toasts = [], bodies = [];

const queues = {};
for (const [key, value] of Object.entries(scenario.routes || {})) {
  queues[key] = Array.isArray(value) ? value.slice() : [value];
}
global.fetch = async (url, opts) => {
  const method = ((opts && opts.method) || 'GET').toUpperCase();
  const path = String(url).split('?')[0];
  calls.push(method + ' ' + String(url));
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  bodies.push({ call: method + ' ' + path, body });
  let key = null;
  if (queues[method + ' ' + path]) key = method + ' ' + path;
  else if (method === 'GET' && queues[path]) key = path;
  if (key === null) { unrouted.push(method + ' ' + path); throw new TypeError('fetch failed'); }
  const queue = queues[key];
  const response = queue.length > 1 ? queue.shift() : queue[0];
  if (response.network) throw new TypeError('fetch failed');
  if (response.hang) return new Promise(() => {});
  return {
    ok: response.status >= 200 && response.status < 300,
    status: response.status,
    json: async () => {
      if (response.body === undefined) throw new Error('empty body');
      return response.body;
    },
  };
};

const memory = Object.assign({}, scenario.storage || {});
const toastEl = { className: '', set textContent(v) { toasts.push(v); } };
global.window = {
  location: { hash: scenario.hash || '', search: '' },
  sessionStorage: {
    getItem: (k) => (k in memory ? memory[k] : null),
    setItem: (k, v) => { memory[k] = String(v); },
    removeItem: (k) => { delete memory[k]; },
  },
};
global.document = { getElementById: (id) => (id === 'toast' ? toastEl : null) };

// Load all files, and ensure analytics module is attached to window.QG for browser-like access
var analyticsModule = null;
for (const file of scenario.files) {
  const mod = require(file);
  if (file.indexOf('analytics.js') !== -1 && file.indexOf('views') === -1) {
    analyticsModule = mod;
  }
}
if (analyticsModule && window.QG) {
  window.QG.analytics = analyticsModule;
}
const QG = window.QG;

const unescape = (s) => s.replace(/&quot;/g, '"').replace(/&#39;/g, "'")
  .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
const escapeHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
  .replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function parseAttrs(tag) {
  const attrs = {};
  const re = /([\w-]+)="([^"]*)"/g;
  let m;
  while ((m = re.exec(tag))) attrs[m[1]] = unescape(m[2]);
  return attrs;
}

function makeRoot() {
  let html = '';
  let els = {};

  function rendered() {
    let out = html;
    for (const e of Object.values(els)) {
      if (e._inner === null || !e.attrs.id) continue;
      const re = new RegExp(
        '(<(\\w+)\\b[^>]*\\sid="' + e.attrs.id + '"[^>]*>)([\\s\\S]*?)(</\\2>)');
      out = out.replace(re, (_m, open, _t, _old, close) => open + e._inner + close);
    }
    return out;
  }

  function tags() { return rendered().match(/<\w+\b[^>]*>/g) || []; }

  function getEl(tag) {
    if (!els[tag]) {
      const attrs = parseAttrs(tag);
      els[tag] = {
        tag, attrs, _inner: null, disabled: false,
        value: attrs.value !== undefined ? attrs.value : '',
        handlers: {},
        getAttribute: (name) => (name in attrs ? attrs[name] : null),
        addEventListener(event, fn) {
          (this.handlers[event] = this.handlers[event] || []).push(fn);
        },
        classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
        set innerHTML(v) { this._inner = String(v); },
        get innerHTML() { return this._inner === null ? '' : this._inner; },
        set textContent(v) { this._inner = escapeHtml(v); },
        get textContent() { return this._inner === null ? '' : this._inner; },
      };
    }
    return els[tag];
  }

  function matching(predicate) {
    return tags().filter((tag) => predicate(parseAttrs(tag))).map(getEl);
  }

  return {
    get innerHTML() { return rendered(); },
    set innerHTML(v) { html = String(v); els = {}; },
    querySelector(sel) {
      const m = /^#([\w-]+)$/.exec(sel);
      if (!m) return null;
      return matching((a) => a.id === m[1])[0] || null;
    },
    querySelectorAll(sel) {
      let m = /^\[([\w-]+)\]$/.exec(sel);
      if (m) return matching((a) => m[1] in a);
      m = /^\.([\w-]+)$/.exec(sel);
      if (m) return matching((a) => (a.class || '').split(/\s+/).indexOf(m[1]) !== -1);
      return [];
    },
    async fire(event, target) {
      const hits = matching(
        (a) => (target.id ? a.id === target.id : a[target.attr] === target.value));
      if (!hits.length) {
        throw new Error('no element for ' + JSON.stringify(target) + ' in the page');
      }
      const e = hits[0];
      if (target.set !== undefined) e.value = target.set;
      for (const handler of (e.handlers[event] || []).slice()) {
        await handler({ target: e, preventDefault() {} });
      }
      await new Promise((r) => setImmediate(r));
      await new Promise((r) => setImmediate(r));
    },
  };
}
(async () => {
  const view = QG.views[scenario.view];
  if (!view) throw new Error('view not registered: ' + scenario.view);
  const root = makeRoot();
  const frames = [];
  const rendering = view.render(root, scenario.params || {});
  const loading = root.innerHTML;
  let timer;
  const status = await Promise.race([
    rendering.then(() => 'done'),
    new Promise((r) => { timer = setTimeout(() => r('pending'), 300); }),
  ]);
  clearTimeout(timer);
  frames.push({ label: 'initial', status, loading, html: root.innerHTML });
  for (const step of scenario.steps || []) {
    const event = Object.keys(step)[0];
    await root.fire(event, step[event]);
    frames.push({ label: JSON.stringify(step), html: root.innerHTML });
  }
  const out = JSON.stringify({ frames, calls, bodies, toasts, unrouted, storage: memory });
  process.stdout.write(out + '\n', () => process.exit(0));
})().catch((err) => {
  process.stderr.write(String(err && err.stack || err) + '\n');
  process.exit(1);
});
"""


def run_view(
    view: str,
    scenario: dict[str, Any],
    *,
    extra_views: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Render ``view`` under node against the scripted server in ``scenario``."""
    files = [JS / "ui.js", JS / "api.js", JS / "auth.js"]
    files += [JS / "views" / f"{name}.js" for name in (*extra_views, view)]
    payload = {
        "view": view,
        "files": [str(f) for f in files],
        "storage": SIGNED_IN,
        **scenario,
    }
    result = subprocess.run(
        ["node", "-e", RUNNER],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    outcome: dict[str, Any] = json.loads(result.stdout.strip().splitlines()[-1])
    assert outcome["unrouted"] == [], (
        f"view requested an unscripted endpoint: {outcome['unrouted']}"
    )
    return outcome


def ok(body: Any) -> dict[str, Any]:
    """A 200 response wrapping ``body`` in the standard ``ResponseSchema`` envelope."""
    return {"status": 200, "body": {"success": True, "message": "ok", "data": body}}


def failure(status: int, message: str) -> dict[str, Any]:
    """An error response in the backend's ``{"error": {...}}`` envelope."""
    return {"status": status, "body": {"error": {"code": f"E{status}", "message": message}}}
