/* Q-Guardian Console — Historical Analytics view (route #/historical).
 * Trends, aggregates, and insights derived from REAL persisted scan records
 * returned by GET /api/v1/analysis. Every count on this page is computed
 * from the records actually served by the backend — nothing is fabricated.
 *
 * Scope note: the backend keeps a bounded history (200 records max per session).
 * Date-range filters are client-side over exactly what the API returned.
 * They never pretend to represent more history than the backend holds.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;
  function A() { return QG.analytics; }

  var VERDICT_FILTERS = [
    { key: "all", label: "All" },
    { key: "block", label: "Blocked" },
    { key: "review", label: "Review" },
    { key: "warn", label: "Warning" },
    { key: "allow", label: "Allowed" },
  ];

  var RANGE_KEYS = ["24h", "7d", "30d", "90d", "all"];

  var SEVERITY_LABELS = {
    info: "Info",
    low: "Low",
    medium: "Medium",
    high: "High",
    critical: "Critical",
  };

  function nonZeroEntries(counts) {
    return Object.keys(counts)
      .map(function (key) {
        return { label: labelOf(key), value: counts[key], key: key };
      })
      .filter(function (entry) { return entry.value > 0; });
  }

  function labelOf(key) {
    var labels = {
      allow: "Allowed",
      block: "Blocked",
      review: "Review",
      warn: "Warning",
    };
    return labels[key] || SEVERITY_LABELS[key] || key;
  }

  function severityOfScan(item) {
    var findings = (item.payload && item.payload.findings) || [];
    var order = ["info", "low", "medium", "high", "critical"];
    var highest = null;
    findings.forEach(function (finding) {
      var sev = String((finding && finding.severity) || "").toLowerCase();
      var rank = order.indexOf(sev);
      if (rank > highest) highest = rank;
    });
    return highest == null ? null : order[highest];
  }

  function categoriesOfScan(item) {
    var findings = (item.payload && item.payload.findings) || [];
    var seen = {};
    findings.forEach(function (finding) {
      var category = String((finding && finding.category) || "unknown").toLowerCase();
      seen[category] = true;
    });
    return Object.keys(seen).map(function (key) { return U.categoryLabel(key); });
  }

  function mlText(item) {
    var metadata = (item.payload && item.payload.metadata) || {};
    var count = metadata.ml_findings_count || 0;
    var hasMl = count > 0 || metadata.ml_risk_score !== undefined;
    if (!hasMl) return "ML inactive";
    var risk = metadata.ml_risk_score;
    return (
      "ML: " + count + " finding" + (count === 1 ? "" : "s") +
      (risk !== undefined ? " (risk " + Math.round(Number(risk) * 100) + "%)" : "")
    );
  }

  function searchMatches(item, query) {
    var text = item.analysis_id + " " +
      item.decision + " " +
      (item.payload && (item.payload.original_prompt || "")) + " " +
      JSON.stringify((item.payload && item.payload.findings) || []);
    return text.toLowerCase().indexOf(query) !== -1;
  }

  function formatDelta(delta) {
    if (delta == null) return "";
    var pct = Math.round(delta * 100);
    var sign = pct > 0 ? "+" : "";
    var cls = pct > 0 ? "delta-up" : pct < 0 ? "delta-down" : "delta-neutral";
    var dir = pct > 0 ? "↑" : pct < 0 ? "↓" : "→";
    return '<span class="stat-delta ' + cls + '">' + dir + " " + sign + pct + "%</span>";
  }

  function statCardWithDelta(label, value, foot, tone, delta) {
    tone = tone || "";
    var deltaHtml = formatDelta(delta);
    return (
      '<div class="stat-card">' +
      '<span class="stat-label">' +
      (tone ? '<span class="badge badge-' + tone + ' badge-dot"></span>' : "") +
      U.text(label) +
      (deltaHtml ? " " + deltaHtml : "") +
      "</span>" +
      '<span class="stat-value">' +
      (value == null || value === "" ? "—" : U.text(value)) +
      "</span>" +
      (foot ? '<span class="stat-foot">' + U.text(foot) + "</span>" : "") +
      "</div>"
    );
  }

  function chartCard(title, sub, body) {
    return (
      '<div class="card"><div class="card-head"><div class="card-title">' +
      U.text(title) + "</div>" +
      (sub ? '<div class="card-sub">' + U.text(sub) + "</div>" : "") +
      "</div>" + body + "</div>"
    );
  }

  function renderFindings(insights) {
    if (!insights.length) return "";
    var items = insights.map(function (insight) {
      return '<li>' + insight + "</li>";
    }).join("");
    return (
      '<div class="card">' +
      '<div class="card-head"><div class="card-title">Key Findings</div>' +
      '<div class="card-sub">Derived from scan records in the selected period</div></div>' +
      '<ul class="findings-list">' + items + "</ul>" +
      "</div>"
    );
  }

  function renderTimeline(records) {
    if (!records.length) {
      return U.emptyState("No scans in the selected range.");
    }
        var groups = A().groupByDay(records);
    var html = groups.map(function (group) {
      var items = group.entries.map(function (item) {
        var highest = severityOfScan(item);
        var cats = categoriesOfScan(item);
        var time = new Date(item.timestamp).toLocaleTimeString("en-US", {
          hour: "2-digit",
          minute: "2-digit",
        });
        return (
          '<div class="tl-row">' +
          '<span class="tl-time" aria-hidden="true">' + U.text(time) + "</span>" +
          '<div class="tl-body">' +
          '<span class="tl-summary">' +
          '<a class="row-link" href="#/detection/' + encodeURIComponent(item.analysis_id) + '">' +
          U.text(item.analysis_id.slice(0, 8)) + "</a> " +
          U.decisionBadge(item.decision) +
          " · risk " + Math.round(Number(item.risk_score || 0) * 100) + "%" +
          (highest ? " · " + U.severityBadge(highest) : "") +
          "</span>" +
          '<span class="tl-detail">' +
          (cats.length ? U.text(U.categoryLabel(cats.join(", "))) : U.text("No detected categories")) +
          " · " + U.text(mlText(item)) +
          " · " + U.statusBadge(item.is_valid ? "valid" : "invalid") +
          '<span class="tl-meta">' + U.fmtDateTime(item.timestamp) + "</span>" +
          "</span>" +
          "</div>" +
          "</div>"
        );
      });
      return (
        '<div class="tl-group">' +
        '<div class="tl-day">' + U.text(group.label) + "</div>" +
        items.join("") +
        "</div>"
      );
    }).join("");
    return '<div class="timeline analytics-timeline">' + html + "</div>";
  }

  QG.views.historical = {
    title: "Historical Analytics",
    group: "analysis",
    render: async function (el, params) {
      var decisionFilter = params && params.decision ? params.decision : "all";
      if (VERDICT_FILTERS.every(function (f) { return f.key !== decisionFilter; })) {
        decisionFilter = "all";
      }
      var rangeKey = params && params.range ? params.range : "7d";
      if (RANGE_KEYS.indexOf(rangeKey) === -1) rangeKey = "7d";

      var state = { decision: decisionFilter, range: rangeKey, query: "" };

      function bindEvents(records) {
        var refresh = el.querySelector("#refreshAnalytics");
        if (refresh) {
          refresh.addEventListener("click", function () {
            QG.views.historical.render(el);
          });
        }
        var search = el.querySelector("#analyticsSearch");
        if (search) {
          search.addEventListener("input", function () {
            state.query = search.value;
            renderBody(records);
          });
        }
        el.querySelectorAll("[data-verdict]").forEach(function (chip) {
          chip.addEventListener("click", function () {
            state.decision = chip.dataset.verdict;
            window.location.hash = "#/historical" +
              (state.decision !== "all" ? "?decision=" + state.decision + "&range=" + state.range : "?range=" + state.range);
          });
        });
        el.querySelectorAll("[data-range]").forEach(function (chip) {
          chip.addEventListener("click", function () {
            state.range = chip.dataset.range;
            window.location.hash = "#/historical" +
              (state.decision !== "all" ? "?decision=" + state.decision + "&range=" + state.range : "?range=" + state.range);
          });
        });
      }

      function renderBody(records) {
        var range = A().RANGES[state.range];
        var windowInfo = A().rangeToWindow(state.range);
        var ranged = range.hours !== null
          ? A().withinHours(records, range.hours)
          : records;
        var query = state.query.trim().toLowerCase();
        var visible = query
          ? ranged.filter(function (item) { return searchMatches(item, query); })
          : ranged;
        if (state.decision !== "all") {
          visible = visible.filter(function (item) {
            return A().normalizeDecision(item.decision) === state.decision;
          });
        }

        // Period comparison
        var comparison = null;
        if (range.hours !== null) {
          var periods = A().splitPeriods(records, range.hours);
          comparison = A().comparePeriods(periods.current, periods.previous, A().summarize);
        }

        var summary = A().summarize(visible);
        var allSummary = A().summarize(records);
        var hourWindow = range.hours !== null && range.hours <= 48;
        var bucketMs = range.bucketMs || (hourWindow ? A().HOUR_MS : A().DAY_MS);

        // Scan volume with zero-fill for missing dates
        var volume = range.hours !== null
          ? A().scanVolumeWithZeroFill(visible, bucketMs, windowInfo.start, windowInfo.end)
          : A().scanVolume(visible, bucketMs);

        // Detection trend by decision (multi-series)
        var detectionTrend = range.hours !== null
          ? A().detectionTrendByDecision(visible, bucketMs)
          : [];

        // Processing time trend with median/P95
        var processingTrend = range.hours !== null
          ? A().processingTimeTrend(visible, bucketMs)
          : [];

        // Risk-score distribution (histogram over 0..100% in 10-point bins).
        // The backend history here spans only hours, so a per-scan "trend"
        // would plot hundreds of near-identical x positions — a distribution
        // is the honest, readable view of these risk scores.
        var riskDist = A().riskHistogram(visible, 10);

        // Verdict distribution
        var decisions = nonZeroEntries(summary.decisions).map(function (entry) {
          return {
            label: entry.label,
            value: entry.value,
            title: entry.label + ": " + entry.value + " scans",
            clsKey: entry.key === "allow" ? "allow" : entry.key === "warn" ? "warn" : entry.key === "review" ? "review" : "block",
          };
        });

        // Severity distribution
        var severities = nonZeroEntries(summary.severities).map(function (entry) {
          return {
            label: entry.label,
            value: entry.value,
            title: entry.label + " severity findings: " + entry.value,
            clsKey: entry.key === "critical" ? "critical" : entry.key === "high" ? "high" : entry.key === "medium" ? "medium" : entry.key === "low" ? "low" : "info",
          };
        });

        // Detection categories
        var categories = summary.categories.map(function (entry) {
          var label = U.categoryLabel(entry.category);
          var totalFindings = summary.categories.reduce(function (s, c) { return s + c.count; }, 0);
          var pct = totalFindings ? Math.round((entry.count / totalFindings) * 100) : 0;
          return {
            label: label,
            value: entry.count,
            title: label + ": " + entry.count + " findings (" + pct + "%)",
            clsKey: "accent",
          };
        });

        // Volume chart data
        var volumeBars = volume.map(function (bucket) {
          return { label: bucket.label, value: bucket.count, title: bucket.label + ": " + bucket.count + " scans", clsKey: "accent" };
        });

        // Detection trend chart data (multi-series)
        var detectionSeries = [
          { key: "block", label: "Blocked", color: "block", data: detectionTrend.map(function (d) { return { label: d.label, value: d.block }; }) },
          { key: "review", label: "Review", color: "review", data: detectionTrend.map(function (d) { return { label: d.label, value: d.review }; }) },
          { key: "warn", label: "Warning", color: "warn", data: detectionTrend.map(function (d) { return { label: d.label, value: d.warn }; }) },
          { key: "allow", label: "Allowed", color: "allow", data: detectionTrend.map(function (d) { return { label: d.label, value: d.allow }; }) },
        ].filter(function (s) { return s.data.some(function (p) { return p.value > 0; }); });

        // Processing time chart data (median primary, P95 secondary)
        var processingPoints = processingTrend.map(function (point) {
          return { label: point.label, value: point.median, p95: point.p95, avg: point.avg, title: point.label + ": median " + U.fmtMs(point.median) + (point.p95 ? ", P95 " + U.fmtMs(point.p95) : "") };
        });

        // Charts
        // Render at the card's real pixel width so axis text stays ~1:1 px
        // (a fixed viewBox would shrink labels to ~5px on a 390px phone).
        // Fall back to the logical default when layout APIs are unavailable.
        var chartWidth = 720;
        try {
          var cs = (window.getComputedStyle && window.getComputedStyle(el)) || null;
          var padL = cs ? (parseFloat(cs.paddingLeft) || 0) : 0;
          var padR = cs ? (parseFloat(cs.paddingRight) || 0) : 0;
          var contentW = (el.clientWidth || 0) - padL - padR;
          if (contentW > 0) chartWidth = Math.max(300, Math.round(contentW - 48));
        } catch (e) {
          chartWidth = 720;
        }

        var volumeChart = volumeBars.length
          ? U.chart.bars({
              data: volumeBars,
              width: chartWidth,
              height: 220,
              empty: "No scans in the selected range.",
              xAxisLabel: hourWindow ? "Hour" : "Date",
              yAxisLabel: "Scans",
              ariaLabel: "Scan volume over time. " + volumeBars.map(function (b) { return b.label + ": " + b.value + " scans"; }).join(", "),
            })
          : U.note("No scans in the selected range.");

        var detectionChart = detectionSeries.length
          ? U.chart.lineMulti({
              series: detectionSeries,
              width: chartWidth,
              height: 240,
              countAxis: true,
              valueSuffix: " scans",
              yTickSuffix: "",
              empty: "No detection data in the selected range.",
              notEnough: "At least two time buckets are needed to plot a trend.",
              xAxisLabel: "Date",
              yAxisLabel: "Detections",
            })
          : U.note("No detection data in the selected range.");

        var processingChart = processingPoints.length
          ? U.chart.lineWithBand({
              data: processingPoints,
              width: chartWidth,
              height: 240,
              valueSuffix: " ms",
              yTickSuffix: "",
              empty: "No processing times in the selected range.",
              notEnough: "At least two scans are needed to plot a processing-time trend.",
              xAxisLabel: "Date",
              yAxisLabel: "Latency (ms)",
              clsKey: "accent",
            })
          : U.note("No processing times in the selected range.");

        var riskValidNote = riskDist.invalid
          ? " " + riskDist.invalid + " record" + (riskDist.invalid === 1 ? "" : "s") + " without a usable risk score excluded."
          : "";
        var riskChart = riskDist.valid
          ? U.chart.histogram({
              data: riskDist.bins,
              width: chartWidth,
              height: 240,
              empty: "No risk scores in the selected range.",
              xAxisLabel: "Risk score (%)",
              yAxisLabel: "Scan count",
              ariaLabel:
                "Risk score histogram: " +
                riskDist.bins.filter(function (b) { return b.value > 0; })
                  .map(function (b) { return b.label + "% = " + b.value; }).join(", ") +
                ". " + riskDist.valid + " valid scores" + riskValidNote,
            })
          : U.note("No valid risk score was recorded for the scans in this range.");

        // Summary cards with period comparison
        var totalDelta = comparison ? comparison.deltas.total : null;
        var maliciousDelta = comparison ? comparison.deltas.malicious_count : null;
        var benignDelta = comparison ? comparison.deltas.benign_count : null;
        var detectionRateDelta = comparison ? comparison.deltas.detection_rate : null;
        var medianLatencyDelta = comparison ? comparison.deltas.median_processing_ms : null;
        var invalidDelta = comparison ? comparison.deltas.invalid_count : null;

        var detectionRatePct = summary.detection_rate != null
          ? Math.round(summary.detection_rate * 100) + "%"
          : "—";

        var verdictCards =
          '<div class="grid grid-6">' +
          statCardWithDelta("Total Scans", visible.length, range.label + " · of " + records.length + " retained", "", totalDelta) +
          statCardWithDelta("Malicious / Review", summary.malicious_count, "Blocked + Review decisions", summary.malicious_count > 0 ? "block" : "success", maliciousDelta) +
          statCardWithDelta("Benign / Allowed", summary.benign_count, "Allowed + Warning decisions", "", benignDelta) +
          statCardWithDelta("Detection Rate", detectionRatePct, "Malicious / (Malicious + Benign)", summary.detection_rate != null ? (summary.detection_rate > 0.5 ? "warning" : "success") : "", detectionRateDelta) +
          statCardWithDelta("Median Latency", summary.median_processing_ms != null ? U.fmtMs(summary.median_processing_ms) : "—", "P50 processing time per scan", "", medianLatencyDelta) +
          statCardWithDelta("Invalid Inputs", summary.invalid_count, "Validation failures in range", summary.invalid_count > 0 ? "warning" : "success", invalidDelta) +
          "</div>";

        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Historical Analytics</h2>' +
          '<p class="page-sub">Trends, distributions, and insights computed from real scan records the backend has retained this session. Range, verdict, and text filters run client-side over exactly these records (max 200).</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshAnalytics">Refresh</button>' +
          "</div>" +

          U.note("Data source: GET /api/v1/analysis (the backend's retained scan history, bounded to 200 records in this release). Filters apply to what the API returned — they do not represent database-wide history. " +
            (allSummary.total ? allSummary.total + " records retained." : "No records retained yet — run a scan from the Scanner page.")) +

          '<div class="card">' +
          '<div class="toolbar" style="margin-bottom:0;">' +
          '<input type="search" id="analyticsSearch" class="search-input" placeholder="Search scans, prompts, findings…" aria-label="Search scans" />' +
          '<div class="chips" role="group" aria-label="Filter by verdict">' +
          VERDICT_FILTERS.map(function (f) {
            return '<button type="button" class="chip' + (f.key === state.decision ? " active" : "") + '" data-verdict="' + f.key + '">' + U.text(f.label) + "</button>";
          }).join("") +
          "</div></div>" +
          '<div class="toolbar" style="margin-bottom:0;">' +
          '<div class="chips" role="group" aria-label="Filter by time range">' +
          RANGE_KEYS.map(function (key) {
            return '<button type="button" class="chip' + (key === state.range ? " active" : "") + '" data-range="' + key + '">' + U.text(A().RANGES[key].label) + "</button>";
          }).join("") +
          "</div>" +
          "<span class='pagination-note'>Filters are applied to the " + records.length + " retained record" + (records.length === 1 ? "" : "s") + ".</span>" +
          "</div>" +
          "</div>" +

          verdictCards +

          renderFindings(A().findingsSummary(visible, comparison)) +

          '<div class="section-title">Scan Volume Over Time</div>' +
          '<div class="grid grid-1">' +
          chartCard("", range.label + (hourWindow ? " · hourly buckets" : " · daily buckets"), volumeChart) +
          "</div>" +

          '<div class="section-title">Detection Trend by Verdict</div>' +
          '<div class="grid grid-1">' +
          chartCard("", "Stacked by decision outcome", detectionChart) +
          "</div>" +

          '<div class="section-title">Processing Time Trend (Median ± P95)</div>' +
          '<div class="grid grid-1">' +
          chartCard("", "Median line with P95 band", processingChart) +
          "</div>" +

          '<div class="grid grid-2">' +
          chartCard("Verdict Distribution", visible.length + " scans in range", decisions.length
            ? U.chart.horizBars(decisions, "No scans in the selected range.")
            : U.note("No scans in the selected range.")) +
          chartCard("Severity Distribution", "from detection findings", severities.length
            ? U.chart.horizBars(severities, "No findings recorded in the selected range.")
            : U.note("No findings recorded in the selected range.")) +
          "</div>" +

          '<div class="grid grid-1">' +
          chartCard("Detection Categories", "frequency across findings (" + range.label + ")", categories.length
            ? U.chart.horizBars(categories, "No findings recorded in the selected range.")
            : U.note("No findings recorded in the selected range.")) +
          "</div>" +

          '<div class="section-title">Risk Score Distribution</div>' +
          '<div class="grid grid-1">' +
          chartCard("", "Scans per 0–100% risk-score bin · " + riskDist.valid + " valid score" + (riskDist.valid === 1 ? "" : "s") + riskValidNote, riskChart) +
          "</div>" +

          '<div class="grid grid-3">' +
          U.statCard("Scans with ML", summary.ml.scans_with_ml, "of scans in range that ran ML inference", summary.ml.scans_with_ml > 0 ? "info" : "low") +
          U.statCard("ML Findings", summary.ml.findings, "from ML inference in range", summary.ml.findings > 0 ? "warning" : "success") +
          U.statCard("High/Critical Findings", summary.high_severity_count, "across scan findings", summary.high_severity_count > 0 ? "block" : "success") +
          "</div>" +

          (summary.ml.scans_with_ml === 0
            ? U.note("Classical ML inference was inactive for the scans in this range (no models loaded in the pipeline). ML values are reported only when the backend records them.")
            : "") +

          '<div class="section-title">Scan Timeline</div>' +
          '<div class="card">' +
          renderTimeline(visible) +
          "</div>";

        bindEvents(records);
      }

      el.innerHTML = U.loadingState("Computing historical analytics…");
      try {
        var payload = await api.get(api.endpoints.analysis + "?limit=200");
        var envelope = api.envelope(payload);
        var records = envelope.items;

        renderBody(records);
      } catch (err) {
        el.innerHTML = U.errorState(err.message || "Could not load historical analytics.");
      }
    },
  };
})();