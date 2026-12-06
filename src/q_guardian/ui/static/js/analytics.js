/* Q-Guardian Console — Historical analytics computations.
 * Pure functions that derive timeline groups, trend series and aggregates
 * from *real* scan records returned by GET /api/v1/analysis. The module is
 * isomorphic so the same code runs in the browser (window.QG.analytics) and
 * under Node for the dependency-free frontend tests (module.exports).
 *
 * All inputs are the AnalysisItemSchema records the backend actually sends:
 *   { analysis_id, decision, risk_score, is_valid, finding_count,
 *     high_severity_count, processing_time_ms, timestamp, payload }
 * and payload.findings[].{category, severity, ...} plus
 * payload.metadata.{ml_findings_count, ml_risk_score, ...}.
 *
 * Nothing here fabricates data: every metric is counted from the items it is
 * given. If a metric cannot be computed reliably it is omitted.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
    // Also attach to global for test harness compatibility (browser-like access via global.QG.analytics)
    if (typeof global !== "undefined") {
      global.QG = global.QG || {};
      global.QG.analytics = module.exports;
    }
  } else {
    root.QG = root.QG || {};
    root.QG.analytics = factory();
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var HOUR_MS = 3600000;
  var DAY_MS = 86400000;
  var WEEK_MS = 7 * DAY_MS;
  var MONTH_MS = 30 * DAY_MS;

  function normalizeDecision(value) {
    var key = String(value || "").toLowerCase();
    if (key === "allowed") return "allow";
    return key;
  }

  function timestampOf(item) {
    if (!item || !item.timestamp) return NaN;
    var t = new Date(item.timestamp);
    return isNaN(t.getTime()) ? NaN : t.getTime();
  }

  function payloadOf(item) {
    return (item && item.payload) || {};
  }

  function findingsOf(item) {
    return payloadOf(item).findings || [];
  }

  function metadataOf(item) {
    return payloadOf(item).metadata || {};
  }

  /* ---- Filters --------------------------------------------------------- */

  function withinHours(items, hours) {
    if (hours == null) return items;
    var cutoff = Date.now() - hours * HOUR_MS;
    return items.filter(function (item) {
      var t = timestampOf(item);
      return !isNaN(t) && t >= cutoff;
    });
  }

  function withinRange(items, rangeStart, rangeEnd) {
    return items.filter(function (item) {
      var t = timestampOf(item);
      return !isNaN(t) && t >= rangeStart && t <= rangeEnd;
    });
  }

  /* ---- Aggregation ------------------------------------------------------ */

  function decisionCounts(items) {
    var counts = { allow: 0, warn: 0, review: 0, block: 0 };
    items.forEach(function (item) {
      var key = normalizeDecision(item && item.decision);
      if (counts[key] !== undefined) counts[key] += 1;
    });
    return counts;
  }

  function severityCounts(items) {
    var counts = { info: 0, low: 0, medium: 0, high: 0, critical: 0 };
    items.forEach(function (item) {
      findingsOf(item).forEach(function (finding) {
        var key = String((finding && finding.severity) || "").toLowerCase();
        if (counts[key] !== undefined) counts[key] += 1;
      });
    });
    return counts;
  }

  function categoryFrequency(items) {
    var map = {};
    items.forEach(function (item) {
      findingsOf(item).forEach(function (finding) {
        var key = String((finding && finding.category) || "unknown").toLowerCase();
        if (!map[key]) map[key] = 0;
        map[key] += 1;
      });
    });
    return Object.keys(map)
      .map(function (key) {
        return { category: key, count: map[key] };
      })
      .sort(function (a, b) {
        return b.count - a.count;
      });
  }

  function mlSummary(items) {
    var scansWithMl = 0;
    var findings = 0;
    items.forEach(function (item) {
      var metadata = metadataOf(item);
      var count = metadata.ml_findings_count || 0;
      var hasMl = count > 0 || metadata.ml_risk_score !== undefined;
      if (hasMl) {
        scansWithMl += 1;
        findings += count;
      }
    });
    return { scans_with_ml: scansWithMl, findings: findings };
  }

  function invalidCount(items) {
    var count = 0;
    items.forEach(function (item) {
      if (item && item.is_valid === false) count += 1;
    });
    return count;
  }

  function highSeverityCount(items) {
    var total = 0;
    items.forEach(function (item) {
      total += Number(item && item.high_severity_count) || 0;
    });
    return total;
  }

  function average(values) {
    if (!values.length) return null;
    return values.reduce(function (a, b) { return a + b; }, 0) / values.length;
  }

  function percentile(values, p) {
    if (!values.length) return null;
    var sorted = values.slice().sort(function (a, b) { return a - b; });
    var n = sorted.length;
    if (n === 1) return sorted[0];
    var pos = (p / 100) * (n - 1);
    var base = Math.floor(pos);
    var rest = pos - base;
    if (base + 1 < n) {
      return sorted[base] + rest * (sorted[base + 1] - sorted[base]);
    }
    return sorted[base];
  }

  function summarize(items) {
    var decisions = decisionCounts(items);
    var severities = severityCounts(items);
    var ml = mlSummary(items);
    var riskScores = [];
    var processingTimes = [];
    var invalid = 0;
    var highSeverity = 0;
    items.forEach(function (item) {
      var risk = Number(item && item.risk_score);
      if (!isNaN(risk) && item.risk_score != null) {
        riskScores.push(Math.max(0, Math.min(1, risk)));
      }
      var ms = Number(item && item.processing_time_ms);
      if (!isNaN(ms) && item.processing_time_ms != null) {
        processingTimes.push(ms);
      }
      if (item && item.is_valid === false) invalid += 1;
      highSeverity += Number(item && item.high_severity_count) || 0;
    });

    var malicious = decisions.block + decisions.review;
    var benign = decisions.allow + decisions.warn;
    var detectionRate = (malicious + benign) > 0 ? malicious / (malicious + benign) : null;

    return {
      total: items.length,
      decisions: decisions,
      severities: severities,
      categories: categoryFrequency(items),
      ml: ml,
      avg_risk: average(riskScores),
      avg_processing_ms: average(processingTimes),
      median_processing_ms: percentile(processingTimes, 50),
      p95_processing_ms: percentile(processingTimes, 95),
      invalid_count: invalid,
      high_severity_count: highSeverity,
      detection_rate: detectionRate,
      malicious_count: malicious,
      benign_count: benign,
    };
  }

  /* ---- Time series ------------------------------------------------------- */

  function scanVolume(items, bucketMs) {
    var buckets = {};
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      var key = Math.floor(t / bucketMs) * bucketMs;
      if (!buckets[key]) buckets[key] = 0;
      buckets[key] += 1;
    });
    return Object.keys(buckets)
      .map(function (key) {
        var t = Number(key);
        return { t: t, label: bucketLabel(t, bucketMs), count: buckets[key] };
      })
      .sort(function (a, b) { return a.t - b.t; });
  }

  function scanVolumeWithZeroFill(items, bucketMs, rangeStart, rangeEnd) {
    var buckets = {};
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      var key = Math.floor(t / bucketMs) * bucketMs;
      if (!buckets[key]) buckets[key] = 0;
      buckets[key] += 1;
    });
    var result = [];
    for (var t = rangeStart; t <= rangeEnd; t += bucketMs) {
      var bucketKey = Math.floor(t / bucketMs) * bucketMs;
      result.push({
        t: bucketKey,
        label: bucketLabel(bucketKey, bucketMs),
        count: buckets[bucketKey] || 0,
      });
    }
    return result;
  }

  function bucketLabel(t, bucketMs) {
    var date = new Date(t);
    if (bucketMs < HOUR_MS * 24) {
      return (
        String(date.getHours()).padStart(2, "0") + ":" + String(date.getMinutes()).padStart(2, "0")
      );
    }
    if (bucketMs < WEEK_MS) {
      return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
    }
    if (bucketMs < MONTH_MS * 2) {
      return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
    }
    return date.toLocaleDateString("en-US", { month: "short", year: "2-digit" });
  }

  function bucketLabelForAxis(t, bucketMs) {
    var date = new Date(t);
    if (bucketMs < HOUR_MS * 24) {
      return String(date.getHours()).padStart(2, "0") + ":00";
    }
    if (bucketMs < WEEK_MS) {
      return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
    }
    if (bucketMs < MONTH_MS * 2) {
      return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
    }
    return date.toLocaleDateString("en-US", { month: "short", year: "2-digit" });
  }

  function metricTrend(items, pick) {
    var points = [];
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      var value = pick(item);
      if (value == null || isNaN(Number(value))) return;
      points.push({ t: t, label: bucketLabel(t, HOUR_MS * 6), value: Number(value) });
    });
    points.sort(function (a, b) { return a.t - b.t; });
    return points;
  }

  function detectionTrendByDecision(items, bucketMs) {
    var buckets = {};
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      var key = Math.floor(t / bucketMs) * bucketMs;
      var decision = normalizeDecision(item.decision);
      if (!buckets[key]) {
        buckets[key] = { allow: 0, warn: 0, review: 0, block: 0 };
      }
      if (buckets[key][decision] !== undefined) {
        buckets[key][decision] += 1;
      }
    });
    return Object.keys(buckets)
      .map(function (key) {
        var t = Number(key);
        var b = buckets[key];
        return {
          t: t,
          label: bucketLabel(t, bucketMs),
          allow: b.allow,
          warn: b.warn,
          review: b.review,
          block: b.block,
          total: b.allow + b.warn + b.review + b.block,
        };
      })
      .sort(function (a, b) { return a.t - b.t; });
  }

  function processingTimeTrend(items, bucketMs) {
    var buckets = {};
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      var ms = Number(item.processing_time_ms);
      if (isNaN(ms) || item.processing_time_ms == null) return;
      var key = Math.floor(t / bucketMs) * bucketMs;
      if (!buckets[key]) buckets[key] = [];
      buckets[key].push(ms);
    });
    return Object.keys(buckets)
      .map(function (key) {
        var t = Number(key);
        var values = buckets[key].sort(function (a, b) { return a - b; });
        return {
          t: t,
          label: bucketLabel(t, bucketMs),
          avg: average(values),
          median: percentile(values, 50),
          p95: percentile(values, 95),
          min: values[0],
          max: values[values.length - 1],
          count: values.length,
        };
      })
      .sort(function (a, b) { return a.t - b.t; });
  }

  /* Risk-score distribution as a true histogram.
   * risk_score is stored as 0..1; it is scaled to 0..100% and bucketed. Each
   * bin reports the number of scans whose score falls in [low, high). Missing
   * or non-numeric scores are counted separately as invalid, never guessed. */
  function riskHistogram(items, binWidth) {
    binWidth = binWidth || 10;
    var nBins = Math.ceil(100 / binWidth);
    var counts = [];
    for (var b = 0; b < nBins; b++) counts.push(0);
    var valid = 0;
    var invalid = 0;
    (items || []).forEach(function (item) {
      var raw = item && item.risk_score;
      if (raw == null) { invalid += 1; return; }
      var value = Number(raw);
      if (isNaN(value)) { invalid += 1; return; }
      var pct = Math.max(0, Math.min(100, value * 100));
      var idx = Math.min(nBins - 1, Math.floor(pct / binWidth));
      counts[idx] += 1;
      valid += 1;
    });
    var bins = [];
    for (var i = 0; i < nBins; i++) {
      var low = i * binWidth;
      var high = (i + 1) * binWidth;
      bins.push({
        low: low,
        high: high,
        label: low + "\u2013" + high,
        value: counts[i],
        title: low + "\u2013" + high + "%: " + counts[i] + " scan" + (counts[i] === 1 ? "" : "s"),
      });
    }
    return { bins: bins, valid: valid, invalid: invalid, total: (items || []).length, binWidth: binWidth };
  }

  /* ---- Period comparison ------------------------------------------------- */

  function comparePeriods(currentItems, previousItems, summarizeFn) {
    var current = summarizeFn(currentItems);
    var previous = summarizeFn(previousItems);
    function delta(curr, prev) {
      if (curr == null || prev == null || prev === 0) return null;
      return (curr - prev) / prev;
    }
    return {
      current: current,
      previous: previous,
      deltas: {
        total: delta(current.total, previous.total),
        avg_risk: delta(current.avg_risk, previous.avg_risk),
        avg_processing_ms: delta(current.avg_processing_ms, previous.avg_processing_ms),
        median_processing_ms: delta(current.median_processing_ms, previous.median_processing_ms),
        p95_processing_ms: delta(current.p95_processing_ms, previous.p95_processing_ms),
        invalid_count: delta(current.invalid_count, previous.invalid_count),
        high_severity_count: delta(current.high_severity_count, previous.high_severity_count),
        detection_rate: delta(current.detection_rate, previous.detection_rate),
        malicious_count: delta(current.malicious_count, previous.malicious_count),
        benign_count: delta(current.benign_count, previous.benign_count),
        decisions: {
          allow: delta(current.decisions.allow, previous.decisions.allow),
          warn: delta(current.decisions.warn, previous.decisions.warn),
          review: delta(current.decisions.review, previous.decisions.review),
          block: delta(current.decisions.block, previous.decisions.block),
        },
      },
    };
  }

  function splitPeriods(items, hours) {
    var now = Date.now();
    var cutoff = now - hours * HOUR_MS;
    var previousCutoff = cutoff - hours * HOUR_MS;
    var current = [];
    var previous = [];
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      if (t >= cutoff) current.push(item);
      else if (t >= previousCutoff) previous.push(item);
    });
    return { current: current, previous: previous };
  }

  /* ---- Findings / Insights ---------------------------------------------- */

  function findingsSummary(items, comparison) {
    var summary = summarize(items);
    var insights = [];

    if (!items.length) {
      insights.push("No scans in the selected period.");
      return insights;
    }

    // Top detection category
    if (summary.categories.length) {
      var top = summary.categories[0];
      insights.push(
        "Most frequent detection: <strong>" +
          top.category.replace(/_/g, " ") +
          "</strong> (" + top.count + " findings)."
      );
    }

    // Scan volume trend
    if (comparison && comparison.deltas.total != null) {
      var pct = Math.round(comparison.deltas.total * 100);
      var dir = comparison.deltas.total > 0 ? "increased" : "decreased";
      insights.push(
        "Scan volume <strong>" + dir + " " + Math.abs(pct) + "%</strong> vs. previous period."
      );
    }

    // Malicious detections trend
    if (comparison && comparison.deltas.malicious_count != null) {
      var pct = Math.round(comparison.deltas.malicious_count * 100);
      var dir = comparison.deltas.malicious_count > 0 ? "increased" : "decreased";
      insights.push(
        "Malicious/Review detections <strong>" + dir + " " + Math.abs(pct) + "%</strong> vs. previous period."
      );
    }

    // Processing time trend
    if (comparison && comparison.deltas.median_processing_ms != null) {
      var pct = Math.round(comparison.deltas.median_processing_ms * 100);
      var dir = comparison.deltas.median_processing_ms > 0 ? "increased" : "decreased";
      insights.push(
        "Median processing time <strong>" + dir + " " + Math.abs(pct) + "%</strong> vs. previous period."
      );
    }

    // Detection rate
    if (summary.detection_rate != null) {
      insights.push(
        "Detection rate (malicious / total decided): <strong>" +
          Math.round(summary.detection_rate * 100) + "%</strong>."
      );
    }

    // Concentration check: top category > 50% of findings
    if (summary.categories.length) {
      var totalFindings = summary.categories.reduce(function (s, c) { return s + c.count; }, 0);
      var topPct = (summary.categories[0].count / totalFindings) * 100;
      if (topPct > 50 && totalFindings > 5) {
        insights.push(
          "<strong>Concentration:</strong> " +
            Math.round(topPct) + "% of findings are " +
            summary.categories[0].category.replace(/_/g, " ") + "."
        );
      }
    }

    return insights;
  }

  /* ---- Timeline grouping -------------------------------------------------- */

  function groupByDay(items) {
    var groups = {};
    items.forEach(function (item) {
      var t = timestampOf(item);
      if (isNaN(t)) return;
      var day = new Date(t);
      day.setHours(0, 0, 0, 0);
      var key = day.getTime();
      if (!groups[key]) {
        groups[key] = {
          day: key,
          label: day.toLocaleDateString("en-US", {
            weekday: "short",
            month: "short",
            day: "numeric",
          }),
          entries: [],
        };
      }
      groups[key].entries.push(item);
    });
    return Object.keys(groups)
      .map(function (key) { return groups[key]; })
      .sort(function (a, b) { return b.day - a.day; });
  }

  /* ---- Range helpers (client-side, documented as such) -------------------- */

  var RANGES = {
    "24h": { hours: 24, label: "Last 24 hours", bucketMs: HOUR_MS },
    "7d": { hours: 7 * 24, label: "Last 7 days", bucketMs: DAY_MS },
    "30d": { hours: 30 * 24, label: "Last 30 days", bucketMs: DAY_MS },
    "90d": { hours: 90 * 24, label: "Last 90 days", bucketMs: DAY_MS },
    all: { hours: null, label: "All time", bucketMs: DAY_MS },
  };

  function rangeToWindow(rangeKey) {
    var range = RANGES[rangeKey];
    if (!range) return { start: 0, end: Date.now(), bucketMs: DAY_MS };
    var end = Date.now();
    var start = range.hours ? end - range.hours * HOUR_MS : 0;
    return { start: start, end: end, bucketMs: range.bucketMs };
  }

  return {
    HOUR_MS: HOUR_MS,
    DAY_MS: DAY_MS,
    WEEK_MS: WEEK_MS,
    MONTH_MS: MONTH_MS,
    normalizeDecision: normalizeDecision,
    timestampOf: timestampOf,
    withinHours: withinHours,
    withinRange: withinRange,
    decisionCounts: decisionCounts,
    severityCounts: severityCounts,
    categoryFrequency: categoryFrequency,
    mlSummary: mlSummary,
    invalidCount: invalidCount,
    highSeverityCount: highSeverityCount,
    summarize: summarize,
    scanVolume: scanVolume,
    scanVolumeWithZeroFill: scanVolumeWithZeroFill,
    bucketLabel: bucketLabel,
    bucketLabelForAxis: bucketLabelForAxis,
    metricTrend: metricTrend,
    detectionTrendByDecision: detectionTrendByDecision,
    processingTimeTrend: processingTimeTrend,
    riskHistogram: riskHistogram,
    comparePeriods: comparePeriods,
    splitPeriods: splitPeriods,
    findingsSummary: findingsSummary,
    groupByDay: groupByDay,
    RANGES: RANGES,
    rangeToWindow: rangeToWindow,
    average: average,
    percentile: percentile,
  };
});