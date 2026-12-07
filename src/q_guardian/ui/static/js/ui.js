/* Q-Guardian Console — shared UI helpers.
 * Rendering primitives used by every view: escaping, formatting, badges,
 * stat cards, risk bars, verdict banners, empty/error/loading states,
 * key/value grids and the toast notification.
 */
(function () {
  "use strict";

  var QG = (window.QG = window.QG || {});
  var U = {};

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function text(value) {
    return esc(value);
  }

  function fmtBytes(bytes) {
    if (bytes == null || isNaN(bytes)) return "—";
    var value = Number(bytes);
    if (value < 1024) return value + " B";
    var units = ["KB", "MB", "GB"];
    var index = -1;
    do {
      value = value / 1024;
      index += 1;
    } while (value >= 1024 && index < units.length - 1);
    return value.toFixed(value >= 100 ? 0 : 1) + " " + units[index];
  }

  function fmtMs(ms) {
    if (ms == null || isNaN(ms)) return "—";
    var value = Number(ms);
    if (value >= 1000) return value.toFixed(2) + " s";
    return value.toFixed(2) + " ms";
  }

  function fmtNum(value) {
    if (value == null || isNaN(value)) return "—";
    return Number(value).toLocaleString("en-US");
  }

  function fmtPct(value) {
    if (value == null || isNaN(value)) return "—";
    return (Number(value) * 100).toFixed(2) + "%";
  }

  function fmtDateTime(value) {
    if (!value) return "—";
    var date = new Date(value);
    if (isNaN(date.getTime())) return String(value);
    return date.toLocaleString("en-US", {
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  }

  function relTime(value) {
    if (!value) return "—";
    var date = new Date(value);
    if (isNaN(date.getTime())) return String(value);
    var seconds = Math.round((date.getTime() - Date.now()) / 1000);
    var abs = Math.abs(seconds);
    var future = seconds < 0 ? " ago" : " from now";
    var unit;
    var count;
    if (abs < 60) {
      unit = "sec";
      count = abs;
    } else if (abs < 3600) {
      unit = "min";
      count = Math.round(abs / 60);
    } else if (abs < 86400) {
      unit = "hr";
      count = Math.round(abs / 3600);
    } else {
      unit = "day";
      count = Math.round(abs / 86400);
    }
    return count + " " + unit + future;
  }

  /* ---- Decision / severity / status metadata ------------------------- */

  var DECISIONS = {
    allow: { label: "Allowed", cls: "allowed" },
    allowed: { label: "Allowed", cls: "allowed" },
    warn: { label: "Warning", cls: "warn" },
    warning: { label: "Warning", cls: "warn" },
    review: { label: "Review", cls: "review" },
    block: { label: "Blocked", cls: "block" },
    blocked: { label: "Blocked", cls: "block" },
  };

  function decisionMeta(value) {
    var key = String(value || "").toLowerCase();
    return (
      DECISIONS[key] || { label: String(value || "Unknown"), cls: "allowed" }
    );
  }

  var SEVERITIES = {
    info: { label: "Info", cls: "neutral" },
    low: { label: "Low", cls: "low" },
    medium: { label: "Medium", cls: "medium" },
    high: { label: "High", cls: "high" },
    critical: { label: "Critical", cls: "critical" },
  };

  function severityMeta(value) {
    var key = String(value || "").toLowerCase();
    return (
      SEVERITIES[key] || { label: String(value || "Unknown"), cls: "neutral" }
    );
  }

  var CATEGORIES = {
    prompt_injection: "Prompt Injection",
    jailbreak: "Jailbreak",
    role_manipulation: "Role Manipulation",
    system_prompt_leak: "System Prompt Leak",
    data_exfiltration: "Data Exfiltration",
    excessive_encoding: "Excessive Encoding",
    suspicious_formatting: "Suspicious Formatting",
    oversized_prompt: "Oversized Prompt",
    malformed_input: "Malformed Input",
    unknown: "Unknown",
  };

  function categoryLabel(value) {
    var key = String(value || "").toLowerCase();
    return CATEGORIES[key] || String(value || "Unknown");
  }

  function badge(value, cls) {
    cls = cls || "neutral";
    return '<span class="badge badge-' + esc(cls) + '">' + text(value) + "</span>";
  }

  function decisionBadge(value) {
    var meta = decisionMeta(value);
    return badge(meta.label, meta.cls);
  }

  function severityBadge(value) {
    var meta = severityMeta(value);
    return badge(meta.label, meta.cls);
  }

  function statusBadge(value) {
    var key = String(value || "").toLowerCase();
    var map = {
      active: "success",
      enabled: "success",
      true: "success",
      valid: "success",
      healthy: "success",
      operational: "success",
      installed: "success",
      available: "warn",
      degraded: "warn",
      false: "warn",
      disabled: "low",
      inactive: "low",
      idle: "low",
      offline: "low",
      down: "block",
      failed: "block",
      missing: "block",
      not_installed: "low",
      unhealthy: "block",
      unavailable: "block",
      connected: "success",
      not_configured: "low",
    };
    return badge(key, map[key] || "neutral");
  }

  /* Scan verdict levels produced by the analysis pipeline. */
  var VERDICTS = {
    low_risk: { label: "Low Risk", cls: "low" },
    review: { label: "Review", cls: "review" },
    high_risk: { label: "High Risk", cls: "block" },
    unknown: { label: "Unknown", cls: "neutral" },
  };

  function verdictMeta(value) {
    var key = String(value || "").toLowerCase();
    return VERDICTS[key] || { label: String(value || "Unknown"), cls: "neutral" };
  }

  function verdictBadge(value) {
    var meta = verdictMeta(value);
    return badge(meta.label, meta.cls);
  }

  /* Asynchronous job states reported by the job runner. */
  function jobBadge(value) {
    var key = String(value || "").toLowerCase();
    var map = {
      running: "warn",
      succeeded: "success",
      completed: "success",
      failed: "block",
      cancelled: "low",
    };
    return badge(key === "" ? "idle" : key, map[key] || "neutral");
  }

  /* ---- Higher-level widgets ------------------------------------------- */

  function statCard(label, value, foot, tone) {
    tone = tone || "";
    return (
      '<div class="stat-card">' +
      '<span class="stat-label">' +
      (tone ? '<span class="badge badge-' + tone + ' badge-dot"></span>' : "") +
      text(label) +
      "</span>" +
      '<span class="stat-value">' +
      (value == null || value === "" ? "—" : text(value)) +
      "</span>" +
      (foot ? '<span class="stat-foot">' + text(foot) + "</span>" : "") +
      "</div>"
    );
  }

  // The headline risk_score comes from rule findings only, so a prompt with no finding showed
  // "Risk 0%" even when the ML score was 0.41 against a 0.50 threshold (P7-R1). This states the
  // ML score and its threshold next to it; it changes no decision. Returns plain text or "".
  var NEAR_THRESHOLD_MARGIN = 0.2;

  function mlRiskNote(metadata) {
    metadata = metadata || {};
    var score = Number(metadata.ml_risk_score);
    if (metadata.ml_risk_score == null || isNaN(score)) return "";
    var threshold = 0.5;
    var detectors = metadata.ml_detectors || {};
    Object.keys(detectors).forEach(function (key) {
      var value = Number((detectors[key] || {}).threshold);
      if (!isNaN(value) && (detectors[key] || {}).threshold != null) threshold = value;
    });
    var note =
      "ML " + Math.round(score * 100) + "% (threshold " + Math.round(threshold * 100) + "%)";
    if (score >= threshold) return note + " — at or above threshold";
    if (score >= threshold - NEAR_THRESHOLD_MARGIN) return note + " — near threshold, below it";
    return note;
  }

  function riskBar(score) {
    var value = Number(score);
    if (isNaN(value)) value = 0;
    value = Math.max(0, Math.min(1, value));
    var pct = Math.round(value * 100);
    var tone = value >= 0.75 ? "block" : value >= 0.5 ? "review" : value >= 0.25 ? "warn" : "";
    return (
      '<div class="risk-bar">' +
      '<div class="risk-label">Risk score &mdash; ' + pct + "%</div>" +
      '<div class="risk-track"><div class="risk-fill ' + tone + '" style="width:' + pct + '%"></div></div>' +
      "</div>"
    );
  }

  var VERDICT_ICONS = {
    allowed:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>',
    warn: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
    review:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
    block:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>',
  };

  function verdictBanner(decision, title, body) {
    var meta = decisionMeta(decision);
    var icon = VERDICT_ICONS[meta.cls] || VERDICT_ICONS.allowed;
    return (
      '<div class="verdict-banner ' + meta.cls + '" role="status">' +
      '<div class="verdict-icon">' + icon + "</div>" +
      "<div>" +
      "<h3>" + text(title || meta.label) + "</h3>" +
      (body ? "<p>" + text(body) + "</p>" : "") +
      "</div>" +
      "</div>"
    );
  }

  function emptyState(message) {
    return (
      '<div class="empty-state"><p>' + text(message || "No data available.") + "</p></div>"
    );
  }

  function errorState(message) {
    return (
      '<div class="error-state" role="alert">' +
      '<span>' + text(message || "An unexpected error occurred.") + "</span>" +
      "</div>"
    );
  }

  /* ---- Request outcome helpers ----------------------------------------
   * Views that load several independent endpoints use these so that a failed
   * request is never rendered as an empty or zero-valued dataset. api.js sets
   * `err.status` on HTTP failures and wraps transport failures with a `cause`. */

  var MAX_ERROR_DETAIL = 240;

  /* First line only (never a stack trace), credential-looking text removed,
   * bounded in length. Error text is also HTML-escaped when rendered. */
  function safeDetail(value) {
    var line = String(value == null ? "" : value).split(/\r?\n/)[0];
    line = line
      .replace(/Bearer\s+[A-Za-z0-9._~+\/=-]+/gi, "Bearer [redacted]")
      .replace(/\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*/g, "[redacted-token]")
      .replace(
        /\b(token|secret|password|passwd|api[_-]?key|authorization)(\s*[=:]\s*)\S+/gi,
        "$1$2[redacted]"
      );
    line = line.trim();
    if (line.length > MAX_ERROR_DETAIL) line = line.slice(0, MAX_ERROR_DETAIL - 1) + "…";
    return line;
  }

  /* Map an error thrown by QG.api to a failure kind a view can show honestly:
   * unauthenticated (401), forbidden (403), unavailable (404/502/503/504),
   * server (other 5xx), network (no response), request_failed (other 4xx),
   * error (anything else). `retryable` says whether trying again can help. */
  function classifyError(err) {
    var status = err && typeof err.status === "number" ? err.status : null;
    var detail = safeDetail(err && err.message);
    var info = { kind: "error", status: status, title: "Request failed", hint: "", retryable: true };

    if (status === 401) {
      info.kind = "unauthenticated";
      info.title = "Session expired";
      info.hint = "Your session is no longer valid. Sign in again to continue.";
      info.retryable = false;
    } else if (status === 403) {
      info.kind = "forbidden";
      info.title = "Permission denied";
      info.hint = "Your account is not permitted to view this data.";
      info.retryable = false;
    } else if (status === 404 || status === 502 || status === 503 || status === 504) {
      info.kind = "unavailable";
      info.title = "Service unavailable";
      info.hint = "The API endpoint for this data is not available right now.";
    } else if (status !== null && status >= 500) {
      info.kind = "server";
      info.title = "Server error";
      info.hint = "The server could not complete the request.";
    } else if (status !== null && status >= 400) {
      info.kind = "request_failed";
      info.title = "Request rejected";
      info.hint = "The server rejected the request.";
      info.retryable = status === 408 || status === 429;
    } else if (err && (err.cause !== undefined || /^Cannot reach/i.test(String(err.message || "")))) {
      info.kind = "network";
      info.title = "API unreachable";
      info.hint = "The console could not reach the Q-Guardian API.";
    }
    info.message = detail;
    return info;
  }

  /* Inline, per-section failure panel. Never reads as "no data": it names the
   * failure, shows the (sanitised) server message and offers Retry when that
   * can help. `retryKey` is placed in data-retry for the view to bind. */
  function sectionError(info, retryKey, label) {
    info = info || classifyError(null);
    var heading =
      (label ? label + ": " : "") + info.title + (info.status ? " (HTTP " + info.status + ")" : "");
    var body = info.hint ? "<div>" + text(info.hint) + "</div>" : "";
    if (info.message && info.message !== info.hint) {
      body += '<div class="text-dim">' + text(info.message) + "</div>";
    }
    var actions = "";
    if (info.retryable && retryKey) {
      actions +=
        '<button type="button" class="btn ghost" data-retry="' + esc(retryKey) + '">Retry</button>';
    }
    if (info.kind === "unauthenticated") {
      actions += '<a class="btn ghost" href="#/login">Sign in</a>';
    }
    return (
      '<div class="error-state" role="alert" data-error-kind="' + esc(info.kind) + '">' +
      "<div><strong>" + text(heading) + "</strong>" + body + "</div>" +
      actions +
      "</div>"
    );
  }

  /* Run independent loaders one after another (not in parallel: a burst of 401s
   * would race the refresh-token rotation) and never throw. Resolves to
   * { name: {ok: true, data} | {ok: false, error: classifyError(...)} }. */
  async function settle(loaders) {
    var out = {};
    var names = Object.keys(loaders);
    for (var i = 0; i < names.length; i += 1) {
      try {
        out[names[i]] = { ok: true, data: await loaders[names[i]]() };
      } catch (err) {
        out[names[i]] = { ok: false, error: classifyError(err) };
      }
    }
    return out;
  }

  function loadingState(message) {
    message = message || "Loading…";
    return (
      '<div class="loading-inline"><div class="spinner" aria-hidden="true"></div>' +
      text(message) +
      "</div>"
    );
  }

  function note(message, tone) {
    tone = tone || "";
    return (
      '<div class="note">' +
      '<svg class="note-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>' +
      "<span>" + text(message) + "</span>" +
      "</div>"
    );
  }

  function keyValue(items) {
    if (!items || !items.length) return emptyState("No values.");
    var rows = items
      .map(function (item) {
        return (
          '<div class="kv-item">' +
          '<div class="kv-key">' + text(item.label) + "</div>" +
          '<div class="kv-value' + (item.mono ? " mono" : "") + '">' +
          (item.html ? item.html : text(item.value)) +
          "</div>" +
          "</div>"
        );
      })
      .join("");
    return '<div class="kv-grid">' + rows + "</div>";
  }

  function codeBlock(json) {
    var content = json;
    if (typeof json !== "string") {
      try {
        content = JSON.stringify(json, null, 2);
      } catch (e) {
        content = String(json);
      }
    }
    return '<pre class="code-block">' + esc(content) + "</pre>";
  }

  /* ---- Table helper ---------------------------------------------------- */

  function table(headers, rows) {
    if (!rows || !rows.length) {
      return (
        '<div class="table-wrap"><table class="data-table"><thead><tr>' +
        headers
          .map(function (header) {
            return "<th>" + esc(header) + "</th>";
          })
          .join("") +
        '</tr></thead><tbody><tr class="empty-row"><td colspan="' +
        headers.length +
        '">No rows to display.</td></tr></tbody></table></div>'
      );
    }
    var head = headers
      .map(function (header) {
        return "<th>" + (header instanceof Object ? esc(header.label) : esc(header)) + "</th>";
      })
      .join("");
    var body = rows
      .map(function (row) {
        return (
          "<tr>" +
          row
            .map(function (cell) {
              if (cell == null || cell === "") return "<td>—</td>";
              if (cell instanceof Object) {
                var content =
                  cell.html != null ? cell.html : text(cell.value == null ? "" : cell.value);
                return (
                  "<td" +
                  (cell.cls ? ' class="' + esc(cell.cls) + '"' : "") +
                  (cell.title ? ' title="' + esc(cell.title) + '"' : "") +
                  ">" +
                  content +
                  "</td>"
                );
              }
              return "<td>" + text(cell) + "</td>";
            })
            .join("") +
          "</tr>"
        );
      })
      .join("");
    return (
      '<div class="table-wrap"><table class="data-table"><thead><tr>' +
      head +
      "</tr></thead><tbody>" +
      body +
      "</tbody></table></div>"
    );
  }

  /* ---- Toast ----------------------------------------------------------- */

  var toastTimer = null;

  function toast(message, tone, duration) {
    var el = document.getElementById("toast");
    if (!el) return;
    el.className = "toast" + (tone === "error" ? " error" : "");
    el.textContent = message;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.className = "toast hidden";
    }, duration || 3500);
  }

  /* ---- Params ---------------------------------------------------------- */

  function intParam(value, fallback) {
    var parsed = parseInt(value, 10);
    return isNaN(parsed) ? fallback : parsed;
  }

  /* ---- Charts (dependency-free SVG) -------------------------------------- */

  var CHART_COLORS = {
    allow: "chart-cls-allow",
    warn: "chart-cls-warn",
    warning: "chart-cls-warn",
    review: "chart-cls-review",
    block: "chart-cls-block",
    info: "chart-cls-info",
    low: "chart-cls-low",
    medium: "chart-cls-medium",
    high: "chart-cls-high",
    critical: "chart-cls-critical",
    accent: "chart-cls-accent",
  };

  function chartCls(key) {
    return CHART_COLORS[String(key || "").toLowerCase()] || "";
  }

  function chartValueLabel(value) {
    if (value == null || isNaN(Number(value))) return null;
    var num = Number(value);
    return String(Math.round(num) === num ? num : num.toFixed(2));
  }

  /* Charts are laid out in a fixed, landscape logical coordinate space so the
   * SVG never stretches into a portrait box (which previously ballooned the
   * rendered height to ~2x the width) and so axis text stays proportionate to
   * the plot instead of exploding relative to a 100-unit-wide viewBox. */
  var CHART_W = 720;
  var CHART_PAD = { left: 60, right: 16, top: 16, bottom: 46 };

  function chartNum(value) {
    var n = Number(value);
    if (!isFinite(n)) return "";
    var abs = Math.abs(n);
    if (abs >= 10) return U.fmtNum(Math.round(n));
    if (abs === 0) return "0";
    return U.fmtNum(Math.round(n * 10) / 10);
  }

  function chartLabelStep(n, plotWidth, maxLabelWidth) {
    if (n <= 1) return 1;
    var fits = Math.max(1, Math.floor(plotWidth / maxLabelWidth));
    return Math.max(1, Math.ceil(n / fits));
  }

  /* For count axes (scans / records) pick a rounded-up maximum and integer
   * step so ticks read 0, 20, 40, 60, 80 instead of 18.75 / 56.25. */
  function niceCountMax(max) {
    max = Number(max) || 0;
    if (max <= 4) return Math.max(1, Math.ceil(max));
    var rough = Math.ceil(max / 4);
    var mag = Math.pow(10, Math.floor(Math.log10(rough)));
    var norm = rough / mag;
    var niceNorm = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10;
    return niceNorm * mag * 4;
  }

  function chartPlotBox(pad, plotW, plotH) {
    return '<rect x="' + pad.left + '" y="' + pad.top + '" width="' + plotW +
      '" height="' + plotH + '" class="chart-plot" />';
  }

  function chartYAxis(min, max, pad, plotW, plotH, prefix, tickSuffix) {
    var span = (max - min) || 1;
    var ticks = 4;
    var out = "";
    for (var i = 0; i <= ticks; i++) {
      var v = min + (span * i) / ticks;
      var y = pad.top + plotH - ((v - min) / span) * plotH;
      out += '<text x="' + (pad.left - 8) + '" y="' + (y + 3.5).toFixed(2) +
        '" class="chart-axis-tick" text-anchor="end" dominant-baseline="middle">' +
        esc(prefix + chartNum(v) + (tickSuffix || "")) + "</text>";
      if (i > 0) {
        out += '<line x1="' + pad.left + '" y1="' + y.toFixed(2) + '" x2="' +
          (pad.left + plotW) + '" y2="' + y.toFixed(2) + '" class="chart-grid" />';
      }
    }
    return out;
  }

  function chartXAxis(coords, pad, plotW, plotH, maxLabelWidth) {
    var n = coords.length;
    var step = chartLabelStep(n, plotW, maxLabelWidth);
    return coords.map(function (c, i) {
      if (i % step !== 0) return "";
      return '<text x="' + c.x.toFixed(2) + '" y="' + (pad.top + plotH + 16).toFixed(2) +
        '" class="chart-axis-tick" text-anchor="middle" dominant-baseline="hanging">' +
        esc(c.label) + "</text>";
    }).join("");
  }

  function chartAxisTitles(opts, pad, plotW, plotH, H) {
    var x = opts.xAxisLabel
      ? '<text x="' + (pad.left + plotW / 2) + '" y="' + (H - 4) +
        '" class="chart-axis-title" text-anchor="middle">' + esc(opts.xAxisLabel) + "</text>"
      : "";
    var y = opts.yAxisLabel
      ? '<text x="14" y="' + (pad.top + plotH / 2) +
        '" class="chart-axis-title" text-anchor="middle" transform="rotate(-90,14,' +
        (pad.top + plotH / 2) + ')">' + esc(opts.yAxisLabel) + "</text>"
      : "";
    return x + y;
  }

  /* Vertical bar chart. data: [{label, value, cls, title}] */
  function barChart(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    if (!data.length) return U.emptyState(empty);
    var W = (opts && opts.width) || CHART_W;
    var H = (opts && opts.height) || 200;
    var pad = CHART_PAD;
    var plotW = W - pad.left - pad.right;
    var plotH = H - pad.top - pad.bottom;
    var values = data.map(function (d) { return Number(d.value) || 0; });
    var max = Math.max.apply(null, values) || 1;
    var scaleMax = niceCountMax(max);
    var n = data.length;
    var slot = plotW / n;
    var gap = Math.min(8, Math.max(1, slot * 0.22));
    var barW = Math.max(1, slot - gap);

    var bars = data.map(function (d, i) {
      var v = Number(d.value) || 0;
      var h = Math.max(0, (v / scaleMax) * plotH);
      var x = pad.left + i * slot + gap / 2;
      var y = pad.top + plotH - h;
      var title = d.title || (d.label + ": " + U.fmtNum(v));
      var cls = "chart-bar " + (d.cls || chartCls(d.clsKey || "accent"));
      return (
        '<rect class="' + cls.trim() + '" x="' + x.toFixed(2) + '" y="' + y.toFixed(2) +
        '" width="' + barW.toFixed(2) + '" height="' + h.toFixed(2) + '" rx="2">' +
        "<title>" + esc(title) + "</title></rect>"
      );
    }).join("");

    var yLabels = chartYAxis(0, scaleMax, pad, plotW, plotH, "", "");
    var coords = data.map(function (d, i) {
      return { x: pad.left + i * slot + slot / 2, label: d.label };
    });
    var xLabels = chartXAxis(coords, pad, plotW, plotH, 46);
    var titles = chartAxisTitles(opts, pad, plotW, plotH, H);

    var aria = (opts && opts.ariaLabel) ||
      ("Bar chart: " + data.map(function (d) { return d.label + " = " + U.fmtNum(d.value); }).join(", "));

    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      yLabels + bars +
      '<line x1="' + pad.left + '" y1="' + (pad.top + plotH) + '" x2="' + (pad.left + plotW) +
      '" y2="' + (pad.top + plotH) + '" class="chart-axis-line" />' +
      xLabels + titles +
      "</svg></div>" +
      "</figure>"
    );
  }

  /* Line chart. data: [{label, value, title}] */
  function lineChart(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    var notEnough = (opts && opts.notEnough) || "Not enough scan records to plot a trend.";
    if (!data.length) return U.emptyState(empty);
    var W = (opts && opts.width) || CHART_W;
    var H = (opts && opts.height) || 200;
    var pad = CHART_PAD;
    var plotW = W - pad.left - pad.right;
    var plotH = H - pad.top - pad.bottom;
    var series = data
      .map(function (d) { return { label: d.label, value: Number(d.value), title: d.title }; })
      .filter(function (d) { return !isNaN(d.value); });
    if (series.length < 2) {
      return U.note(notEnough);
    }
    var min = Math.min.apply(null, series.map(function (d) { return d.value; }));
    var max = Math.max.apply(null, series.map(function (d) { return d.value; }));
    if (min === max) { min -= 1; max += 1; }
    var span = max - min || 1;
    var n = series.length;
    var xStep = n === 1 ? 0 : plotW / (n - 1);
    var prefix = opts.valuePrefix != null ? opts.valuePrefix : "";
    var suffix = opts.valueSuffix != null ? opts.valueSuffix : "";
    var colorCls = chartCls(opts.clsKey || "accent");

    var coords = series.map(function (d, i) {
      var x = pad.left + (n === 1 ? plotW / 2 : i * xStep);
      var y = pad.top + plotH - ((d.value - min) / span) * plotH;
      return { x: x, y: y, label: d.label, value: d.value, title: d.title };
    });
    var points = coords.map(function (p) {
      return p.x.toFixed(2) + "," + p.y.toFixed(2);
    }).join(" ");
    var dots = coords.map(function (p) {
      var title = p.title || (p.label + ": " + prefix + U.fmtNum(p.value) + suffix);
      return (
        '<circle class="chart-dot ' + colorCls + '" cx="' + p.x.toFixed(2) + '" cy="' +
        p.y.toFixed(2) + '" r="2.5"><title>' + esc(title) + "</title></circle>"
      );
    }).join("");

    var yLabels = chartYAxis(min, max, pad, plotW, plotH, prefix, opts.yTickSuffix != null ? opts.yTickSuffix : suffix);
    var xLabels = chartXAxis(coords, pad, plotW, plotH, 54);
    var titles = chartAxisTitles(opts, pad, plotW, plotH, H);
    var aria = (opts && opts.ariaLabel) ||
      ("Line chart: " + coords.map(function (p) { return p.label + " = " + prefix + U.fmtNum(p.value) + suffix; }).join(", "));

    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      chartPlotBox(pad, plotW, plotH) +
      yLabels + xLabels +
      '<polyline class="chart-line ' + colorCls + '" points="' + points +
      '" fill="none" stroke-linejoin="round" stroke-linecap="round"/>' +
      dots + titles +
      "</svg></div>" +
      "</figure>"
    );
  }

  /* True histogram: vertical bars over labeled bins, counts on Y. */
  /* data: [{label, value, title}], axis labels optional. */
  function histogramChart(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    if (!data.length) return U.emptyState(empty);
    var W = (opts && opts.width) || CHART_W;
    var H = (opts && opts.height) || 240;
    var pad = CHART_PAD;
    var plotW = W - pad.left - pad.right;
    var plotH = H - pad.top - pad.bottom;
    var values = data.map(function (d) { return Number(d.value) || 0; });
    var max = Math.max.apply(null, values) || 1;
    var scaleMax = niceCountMax(max);
    var n = data.length;
    var slot = plotW / n;
    var gap = Math.min(10, Math.max(2, slot * 0.18));
    var barW = Math.max(1, slot - gap);

    var bars = data.map(function (d, i) {
      var v = Number(d.value) || 0;
      var h = v === 0 ? 0 : Math.max(1, (v / scaleMax) * plotH);
      var x = pad.left + i * slot + gap / 2;
      var y = pad.top + plotH - h;
      var title = d.title || (d.label + ": " + U.fmtNum(v) + " scans");
      return (
        '<rect class="chart-bar ' + chartCls(d.clsKey || "accent") + '" x="' + x.toFixed(2) +
        '" y="' + y.toFixed(2) + '" width="' + barW.toFixed(2) + '" height="' + h.toFixed(2) +
        '" rx="2"><title>' + esc(title) + "</title></rect>"
      );
    }).join("");

    var yLabels = chartYAxis(0, scaleMax, pad, plotW, plotH, "", "");
    var coords = data.map(function (d, i) {
      return { x: pad.left + i * slot + slot / 2, label: d.label };
    });
    var xLabels = chartXAxis(coords, pad, plotW, plotH, 40);
    var titles = chartAxisTitles(opts, pad, plotW, plotH, H);
    var aria = (opts && opts.ariaLabel) ||
      ("Histogram: " + data.map(function (d) { return d.label + " = " + U.fmtNum(d.value); }).join(", "));

    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      yLabels + bars +
      '<line x1="' + pad.left + '" y1="' + (pad.top + plotH) + '" x2="' + (pad.left + plotW) +
      '" y2="' + (pad.top + plotH) + '" class="chart-axis-line" />' +
      xLabels + titles +
      "</svg></div>" +
      "</figure>"
    );
  }

  /* Horizontal value rows. items: [{label, value, clsKey, title}] */
  function horizBars(items, empty) {
    if (!items || !items.length) return U.emptyState(empty || "No data to display.");
    var total = items.reduce(function (sum, item) { return sum + (Number(item.value) || 0); }, 0);
    var rows = items.map(function (item) {
      var count = Number(item.value) || 0;
      var pct = total ? Math.round((count / total) * 100) : 0;
      return (
        '<div class="dist-row">' +
        '<span class="dist-label" title="' + esc(item.label) + '">' + text(item.label) + "</span>" +
        '<div class="dist-track" role="img" aria-label="' + esc(item.label + ": " + count + " (" + pct + "%)") + '">' +
        '<div class="dist-fill ' + chartCls(item.clsKey || "accent") + '" style="width:' + pct + '%">' +
        "<span>" + (item.title || (count + " (" + pct + "%)")) + "</span>" +
        '</div></div>' +
        '<span class="dist-value">' + U.fmtNum(count) + "</span>" +
        "</div>"
      );
    }).join("");
    return '<div class="distribution">' + rows + "</div>";
  }

  /* Multi-series line chart with legend. series: [{key, label, color, data: [{label, value}]}] */
  function lineChartMulti(opts) {
    var series = (opts && opts.series) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    var notEnough = (opts && opts.notEnough) || "Not enough data to plot a trend.";
    var W = (opts && opts.width) || CHART_W;
    var H = (opts && opts.height) || 220;
    var pad = CHART_PAD;
    var plotW = W - pad.left - pad.right;
    var plotH = H - pad.top - pad.bottom;

    var validSeries = series.filter(function (s) {
      return s.data && s.data.some(function (p) { return p.value != null && !isNaN(Number(p.value)); });
    });
    if (!validSeries.length) return U.emptyState(empty);

    var allValues = validSeries.reduce(function (acc, s) {
      return acc.concat(s.data.map(function (p) { return Number(p.value); }).filter(function (v) { return !isNaN(v); }));
    }, []);
    if (allValues.length < 2) return U.note(notEnough);

    var min = Math.min.apply(null, allValues);
    var max = Math.max.apply(null, allValues);
    if (opts.countAxis) {
      min = 0;
      max = niceCountMax(max);
    } else if (min === max) {
      min -= 1;
      max += 1;
    }
    var span = max - min || 1;
    var n = validSeries[0].data.length;
    var xStep = n === 1 ? 0 : plotW / (n - 1);
    var prefix = opts.valuePrefix != null ? opts.valuePrefix : "";
    var suffix = opts.valueSuffix != null ? opts.valueSuffix : "";

    var lines = validSeries.map(function (s) {
      var colorCls = chartCls(s.color || s.key || "accent");
      var coords = s.data.map(function (p, i) {
        var value = Number(p.value);
        var x = pad.left + (n === 1 ? plotW / 2 : i * xStep);
        var y = pad.top + plotH - (isNaN(value) ? 0 : ((value - min) / span) * plotH);
        return { x: x, y: y, label: p.label, value: value };
      }).filter(function (c) { return !isNaN(c.value); });
      if (coords.length < 2) return "";
      var points = coords.map(function (c) { return c.x.toFixed(2) + "," + c.y.toFixed(2); }).join(" ");
      var dots = coords.map(function (c) {
        return (
          '<circle class="chart-dot ' + colorCls + '" cx="' + c.x.toFixed(2) + '" cy="' +
          c.y.toFixed(2) + '" r="2.5"><title>' + esc(s.label + ": " + c.label + " = " +
          prefix + U.fmtNum(c.value) + suffix) + "</title></circle>"
        );
      }).join("");
      return (
        '<polyline class="chart-line ' + colorCls + '" points="' + points +
        '" fill="none" stroke-linejoin="round" stroke-linecap="round"/>' + dots
      );
    }).join("");

    var legend = validSeries.map(function (s) {
      var colorCls = chartCls(s.color || s.key || "accent");
      return '<span class="chart-legend-item"><span class="chart-legend-color ' + colorCls + '"></span>' + text(s.label) + "</span>";
    }).join("");

    var yLabels = chartYAxis(min, max, pad, plotW, plotH, prefix, opts.yTickSuffix != null ? opts.yTickSuffix : suffix);
    var coords = validSeries[0].data.map(function (p, i) {
      return { x: pad.left + (n === 1 ? plotW / 2 : i * xStep), label: p.label };
    });
    var xLabels = chartXAxis(coords, pad, plotW, plotH, 54);
    var titles = chartAxisTitles(opts, pad, plotW, plotH, H);

    var aria = "Multi-series line chart: " + validSeries.map(function (s) {
      return s.label + ": " + s.data.map(function (p) { return p.label + "=" + prefix + U.fmtNum(p.value) + suffix; }).join(", ");
    }).join("; ");

    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      chartPlotBox(pad, plotW, plotH) +
      yLabels + xLabels + lines + titles +
      "</svg></div>" +
      '<figcaption class="chart-legend">' + legend + "</figcaption>" +
      "</figure>"
    );
  }

  /* Line chart with band (median + P95). data: [{label, value, p95, title}] */
  function lineChartWithBand(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    var notEnough = (opts && opts.notEnough) || "Not enough data to plot a trend.";
    var W = (opts && opts.width) || CHART_W;
    var H = (opts && opts.height) || 220;
    var pad = CHART_PAD;
    var plotW = W - pad.left - pad.right;
    var plotH = H - pad.top - pad.bottom;

    var series = data
      .map(function (d) { return { label: d.label, value: Number(d.value), p95: d.p95 != null ? Number(d.p95) : null }; })
      .filter(function (d) { return !isNaN(d.value); });
    if (series.length < 2) {
      if (!data.length) return U.emptyState(empty);
      return U.note(notEnough);
    }

    var allValues = series.reduce(function (acc, d) {
      var arr = [d.value];
      if (d.p95 != null && !isNaN(d.p95)) arr.push(d.p95);
      return acc.concat(arr);
    }, []);
    var min = Math.min.apply(null, allValues);
    var max = Math.max.apply(null, allValues);
    if (min === max) { min -= 1; max += 1; }
    var span = max - min || 1;

    var n = series.length;
    var xStep = n === 1 ? 0 : plotW / (n - 1);
    var prefix = opts.valuePrefix != null ? opts.valuePrefix : "";
    var suffix = opts.valueSuffix != null ? opts.valueSuffix : "";
    var colorCls = chartCls(opts.clsKey || "accent");

    var medianCoords = series.map(function (d, i) {
      var x = pad.left + (n === 1 ? plotW / 2 : i * xStep);
      var y = pad.top + plotH - ((d.value - min) / span) * plotH;
      return { x: x, y: y, label: d.label, value: d.value };
    });
    var p95Coords = series.map(function (d, i) {
      var x = pad.left + (n === 1 ? plotW / 2 : i * xStep);
      var y = pad.top + plotH - ((d.p95 != null && !isNaN(d.p95) ? d.p95 : d.value) - min) / span * plotH;
      return { x: x, y: y, label: d.label, value: d.p95 };
    }).filter(function (c) { return c.value != null && !isNaN(c.value); });

    var medianPoints = medianCoords.map(function (c) { return c.x.toFixed(2) + "," + c.y.toFixed(2); }).join(" ");
    var p95PointsUpper = p95Coords.map(function (c) { return c.x.toFixed(2) + "," + c.y.toFixed(2); }).join(" ");
    var p95PointsLower = medianCoords.map(function (c) { return c.x.toFixed(2) + "," + c.y.toFixed(2); }).reverse().join(" ");
    var bandPoints = p95PointsUpper + " " + p95PointsLower;

    var medianDots = medianCoords.map(function (c) {
      return (
        '<circle class="chart-dot ' + colorCls + '" cx="' + c.x.toFixed(2) + '" cy="' + c.y.toFixed(2) +
        '" r="2.5"><title>' + esc(c.label + ": median " + prefix + U.fmtNum(c.value) + suffix) + "</title></circle>"
      );
    }).join("");
    var p95Dots = p95Coords.map(function (c) {
      return (
        '<circle class="chart-dot ' + colorCls + '" cx="' + c.x.toFixed(2) + '" cy="' + c.y.toFixed(2) +
        '" r="2" fill-opacity="0.5"><title>' + esc(c.label + ": P95 " + prefix + U.fmtNum(c.value) + suffix) + "</title></circle>"
      );
    }).join("");

    var yLabels = chartYAxis(min, max, pad, plotW, plotH, prefix, opts.yTickSuffix != null ? opts.yTickSuffix : suffix);
    var xLabels = chartXAxis(medianCoords, pad, plotW, plotH, 54);
    var titles = chartAxisTitles(opts, pad, plotW, plotH, H);

    var aria = "Line chart with P95 band: " + series.map(function (d) {
      return d.label + " = median " + prefix + U.fmtNum(d.value) + suffix + (d.p95 ? ", P95 " + prefix + U.fmtNum(d.p95) + suffix : "");
    }).join(", ");

    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      chartPlotBox(pad, plotW, plotH) +
      '<polygon class="chart-band ' + colorCls + '" points="' + bandPoints + '" fill-opacity="0.15"/>' +
      yLabels + xLabels +
      '<polyline class="chart-line ' + colorCls + '" points="' + medianPoints + '" fill="none" stroke-linejoin="round" stroke-linecap="round"/>' +
      medianDots + p95Dots + titles +
      "</svg></div>" +
      '<figcaption class="chart-legend"><span class="chart-legend-item"><span class="chart-legend-color ' + colorCls + '"></span>Median</span><span class="chart-legend-item"><span class="chart-legend-color ' + colorCls + '" style="opacity:0.3"></span>P95</span></figcaption>' +
      "</figure>"
    );
  }

  /* Enhanced single-series line chart with axis labels */
  function lineChartEnhanced(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    var notEnough = (opts && opts.notEnough) || "Not enough scan records to plot a trend.";
    var W = (opts && opts.width) || CHART_W;
    var H = (opts && opts.height) || 200;
    var pad = CHART_PAD;
    var plotW = W - pad.left - pad.right;
    var plotH = H - pad.top - pad.bottom;

    var series = data
      .map(function (d) { return { label: d.label, value: Number(d.value), title: d.title }; })
      .filter(function (d) { return !isNaN(d.value); });
    if (!data.length) return U.emptyState(empty);
    if (series.length < 2) return U.note(notEnough);

    var min = Math.min.apply(null, series.map(function (d) { return d.value; }));
    var max = Math.max.apply(null, series.map(function (d) { return d.value; }));
    if (min === max) { min -= 1; max += 1; }
    var span = max - min || 1;

    var n = series.length;
    var xStep = n === 1 ? 0 : plotW / (n - 1);
    var prefix = opts.valuePrefix != null ? opts.valuePrefix : "";
    var suffix = opts.valueSuffix != null ? opts.valueSuffix : "";
    var colorCls = chartCls(opts.clsKey || "accent");

    var coords = series.map(function (d, i) {
      var x = pad.left + (n === 1 ? plotW / 2 : i * xStep);
      var y = pad.top + plotH - ((d.value - min) / span) * plotH;
      return { x: x, y: y, label: d.label, value: d.value, title: d.title };
    });

    var points = coords.map(function (c) { return c.x.toFixed(2) + "," + c.y.toFixed(2); }).join(" ");
    var dots = coords.map(function (c) {
      var title = c.title || (c.label + ": " + prefix + U.fmtNum(c.value) + suffix);
      return (
        '<circle class="chart-dot ' + colorCls + '" cx="' + c.x.toFixed(2) + '" cy="' +
        c.y.toFixed(2) + '" r="2.5"><title>' + esc(title) + "</title></circle>"
      );
    }).join("");

    var yLabels = chartYAxis(min, max, pad, plotW, plotH, prefix, opts.yTickSuffix != null ? opts.yTickSuffix : suffix);
    var xLabels = chartXAxis(coords, pad, plotW, plotH, 54);
    var titles = chartAxisTitles(opts, pad, plotW, plotH, H);
    var aria = "Line chart: " + coords.map(function (c) { return c.label + " = " + prefix + U.fmtNum(c.value) + suffix; }).join(", ");

    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 ' + W + " " + H + '" preserveAspectRatio="xMidYMid meet" aria-hidden="true">' +
      chartPlotBox(pad, plotW, plotH) +
      yLabels + xLabels +
      '<polyline class="chart-line ' + colorCls + '" points="' + points + '" fill="none" stroke-linejoin="round" stroke-linecap="round"/>' +
      dots + titles +
      "</svg></div>" +
      "</figure>"
    );
  }

  U.chart = {
    bars: barChart,
    line: lineChartEnhanced,
    lineMulti: lineChartMulti,
    lineWithBand: lineChartWithBand,
    histogram: histogramChart,
    horizBars: horizBars,
    color: chartCls,
  };

  U.esc = esc;
  U.text = text;
  U.fmtBytes = fmtBytes;
  U.fmtMs = fmtMs;
  U.fmtNum = fmtNum;
  U.fmtPct = fmtPct;
  U.fmtDateTime = fmtDateTime;
  U.relTime = relTime;
  U.decisionMeta = decisionMeta;
  U.severityMeta = severityMeta;
  U.categoryLabel = categoryLabel;
  U.badge = badge;
  U.decisionBadge = decisionBadge;
  U.severityBadge = severityBadge;
  U.statusBadge = statusBadge;
  U.verdictMeta = verdictMeta;
  U.verdictBadge = verdictBadge;
  U.jobBadge = jobBadge;
  U.statCard = statCard;
  U.riskBar = riskBar;
  U.mlRiskNote = mlRiskNote;
  U.verdictBanner = verdictBanner;
  U.emptyState = emptyState;
  U.errorState = errorState;
  U.classifyError = classifyError;
  U.sectionError = sectionError;
  U.settle = settle;
  U.loadingState = loadingState;
  U.note = note;
  U.keyValue = keyValue;
  U.codeBlock = codeBlock;
  U.table = table;
  U.toast = toast;
  U.flashMessage = function (message, tone, duration) {
    toast(message, tone === "error" ? "error" : tone, duration);
  };
  U.intParam = intParam;

  QG.ui = U;
})();
