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

  /* Vertical bar chart. data: [{label, value, cls, title}] */
  function barChart(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    if (!data.length) return U.emptyState(empty);
    var values = data.map(function (d) { return Number(d.value) || 0; });
    var max = Math.max.apply(null, values) || 1;
    var height = (opts && opts.height) || 150;
    var plotH = height - 8;
    var n = data.length;
    var gap = Math.min(4, Math.max(1, 100 / n - 2));
    var bars = data.map(function (d, i) {
      var h = Math.max(0, Math.round((Number(d.value) || 0) / max * plotH));
      var x = (i / n) * 100 + gap / 2;
      var w = Math.max(2, 100 / n - gap);
      var title = (d.title || (d.label + ": " + U.fmtNum(d.value)));
      var cls = "chart-bar " + (d.cls || chartCls(d.clsKey || "accent"));
      return (
        '<rect class="' + cls.trim() + '" x="' + x.toFixed(4) + '" y="' +
        (plotH - h) + '" width="' + w.toFixed(4) + '" height="' + h + '" rx="2">' +
        "<title>" + esc(title) + "</title></rect>"
      );
    });
    var ticks = data.map(function (d) {
      return '<span class="chart-tick" title="' + esc(d.label) + '">' + text(d.label) + "</span>";
    }).join("");
    var aria = (opts && opts.ariaLabel) ||
      ("Bar chart: " + data.map(function (d) { return d.label + " = " + U.fmtNum(d.value); }).join(", "));
    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 100 ' + height + '" preserveAspectRatio="none" aria-hidden="true">' +
      bars.join("") +
      "</svg></div>" +
      '<figcaption class="chart-ticks">' + ticks + "</figcaption>" +
      "</figure>"
    );
  }

  /* Line chart. data: [{label, value, title}] */
  function lineChart(opts) {
    var data = (opts && opts.data) || [];
    var empty = (opts && opts.empty) || "No data to display.";
    var notEnough = (opts && opts.notEnough) || "Not enough scan records to plot a trend.";
    if (!data.length) return U.emptyState(empty);
    var height = (opts && opts.height) || 150;
    var plotH = height - 8;
    var series = data
      .map(function (d) { return { label: d.label, value: Number(d.value) }; })
      .filter(function (d) { return !isNaN(d.value); });
    if (series.length < 2) {
      return U.note(notEnough);
    }
    var min = Math.min.apply(null, series.map(function (d) { return d.value; }));
    var max = Math.max.apply(null, series.map(function (d) { return d.value; }));
    var span = max - min || 1;
    var n = series.length;
    var coords = series.map(function (d, i) {
      var x = n === 1 ? 50 : (i / (n - 1)) * 100;
      var y = plotH - ((d.value - min) / span) * plotH;
      return { x: x, y: y, label: d.label, value: d.value };
    });
    var linePoints = coords.map(function (p) {
      return p.x.toFixed(4) + "," + p.y.toFixed(4);
    }).join(" ");
    var dots = coords.map(function (p) {
      return (
        '<circle class="chart-dot" cx="' + p.x.toFixed(4) + '" cy="' + p.y.toFixed(4) + '" r="2.5">' +
        "<title>" + esc(p.label + ": " + U.fmtNum(p.value)) + "</title></circle>"
      );
    }).join("");
    var prefix = opts.valuePrefix != null ? opts.valuePrefix : "";
    var suffix = opts.valueSuffix != null ? opts.valueSuffix : "";
    var ticks = coords.map(function (p) {
      return (
        '<span class="chart-tick" title="' + esc(p.label + " = " + prefix + U.fmtNum(p.value) + suffix) + '">' +
        text(p.label) + "</span>"
      );
    }).join("");
    var aria = (opts && opts.ariaLabel) ||
      ("Line chart: " + coords.map(function (p) { return p.label + " = " + prefix + U.fmtNum(p.value) + suffix; }).join(", "));
    return (
      '<figure class="chart-figure">' +
      '<div class="chart" role="img" aria-label="' + esc(aria) + '">' +
      '<svg viewBox="0 0 100 ' + height + '" preserveAspectRatio="none" aria-hidden="true">' +
      '<polyline class="chart-line ' + (opts.clsKey ? chartCls(opts.clsKey) : "") + '" points="' + linePoints +
      '" fill="none" stroke-linejoin="round" stroke-linecap="round"/>' +
      dots +
      "</svg></div>" +
      '<figcaption class="chart-ticks">' + ticks + "</figcaption>" +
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

  U.chart = {
    bars: barChart,
    line: lineChart,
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
  U.intParam = intParam;

  QG.ui = U;
})();
