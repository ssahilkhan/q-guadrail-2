/* Q-Guardian Console — dependency-free tests for the historical analytics
 * module (src/q_guardian/ui/static/js/analytics.js). Runs on plain Node
 * with no packages:  node tests/frontend/analytics.test.js
 *
 * These tests verify that analytics are computed from the real scan-record
 * shape the backend sends (analysis_id, decision, risk_score, is_valid,
 * finding_count, high_severity_count, processing_time_ms, timestamp,
 * payload.findings[], payload.metadata[]) and that no metric is fabricated.
 */
"use strict";

var assert = require("node:assert");
process.env.TZ = "UTC";
var A = require("../../src/q_guardian/ui/static/js/analytics.js");

function scan(overrides) {
  var base = {
    analysis_id: "abc12345",
    decision: "allow",
    risk_score: 0.12,
    is_valid: true,
    finding_count: 0,
    high_severity_count: 0,
    processing_time_ms: 4.2,
    timestamp: "2026-08-29T16:42:00Z",
    payload: {
      findings: [],
      metadata: { ml_findings_count: 0, rule_findings_count: 0 },
    },
  };
  var item = Object.assign({}, base, overrides || {});
  item.payload = Object.assign({ findings: [] }, base.payload, (overrides && overrides.payload) || {});
  return item;
}

(function testNormalizeDecision() {
  assert.strictEqual(A.normalizeDecision("allow"), "allow");
  assert.strictEqual(A.normalizeDecision("ALLOW"), "allow");
  assert.strictEqual(A.normalizeDecision("allowed"), "allow");
  assert.strictEqual(A.normalizeDecision("block"), "block");
  assert.strictEqual(A.normalizeDecision(null), "");
  console.log("ok — normalizeDecision");
})();

(function testDecisionCounts() {
  var items = [
    scan({ decision: "allow" }),
    scan({ decision: "ALLOW" }),
    scan({ decision: "review" }),
    scan({ decision: "block" }),
    scan({ decision: "warn" }),
  ];
  var counts = A.decisionCounts(items);
  assert.deepStrictEqual(counts, { allow: 2, warn: 1, review: 1, block: 1 });
  console.log("ok — decisionCounts");
})();

(function testSeverityAndCategoryCounts() {
  var findings = [
    { category: "prompt_injection", severity: "high" },
    { category: "prompt_injection", severity: "medium" },
    { category: "jailbreak", severity: "critical" },
  ];
  var items = [scan({ payload: { findings: findings } })];
  var severities = A.severityCounts(items);
  assert.deepStrictEqual(severities, { info: 0, low: 0, medium: 1, high: 1, critical: 1 });
  var cats = A.categoryFrequency(items);
  assert.strictEqual(cats.length, 2);
  assert.strictEqual(cats[0].category, "prompt_injection");
  assert.strictEqual(cats[0].count, 2);
  console.log("ok — severityCounts + categoryFrequency");
})();

(function testMlSummary() {
  var inactive = scan({ payload: { metadata: { ml_findings_count: 0 } } });
  var withMl = scan({ decision: "block", payload: { metadata: { ml_findings_count: 2, ml_risk_score: 0.9 } } });
  var summary = A.mlSummary([inactive, withMl]);
  assert.deepStrictEqual(summary, { scans_with_ml: 1, findings: 2 });
  console.log("ok — mlSummary");
})();

(function testSummarize() {
  var items = [
    scan({ risk_score: 0.0, processing_time_ms: 10, is_valid: true, high_severity_count: 0 }),
    scan({ risk_score: 0.8, processing_time_ms: 30, is_valid: false, high_severity_count: 2 }),
  ];
  var summary = A.summarize(items);
  assert.strictEqual(summary.total, 2);
  assert.ok(Math.abs(summary.avg_risk - 0.4) < 1e-9);
  assert.ok(Math.abs(summary.avg_processing_ms - 20) < 1e-9);
  assert.strictEqual(summary.invalid_count, 1);
  assert.strictEqual(summary.high_severity_count, 2);
  assert.strictEqual(summary.decisions.allow, 2);
  assert.strictEqual(summary.ml.scans_with_ml, 0);
  assert.strictEqual(summary.categories.length, 0);
  console.log("ok — summarize");
})();

(function testWithinHours() {
  var now = Date.now();
  var old = scan({ timestamp: new Date(now - 48 * 3600000).toISOString() });
  var fresh = scan({ timestamp: new Date(now - 2 * 3600000).toISOString() });
  var filtered = A.withinHours([old, fresh], 24);
  assert.strictEqual(filtered.length, 1);
  assert.strictEqual(filtered[0].analysis_id, fresh.analysis_id);
  assert.strictEqual(A.withinHours([old, fresh], null).length, 2);
  console.log("ok — withinHours");
})();

(function testScanVolume() {
  var items = [
    scan({ timestamp: "2026-08-29T10:00:00Z" }),
    scan({ timestamp: "2026-08-29T11:00:00Z" }),
    scan({ timestamp: "2026-08-30T10:00:00Z" }),
  ];
  var volume = A.scanVolume(items, A.DAY_MS);
  assert.strictEqual(volume.length, 2);
  var day0 = volume[0];
  var day1 = volume[1];
  assert.ok(day0.t < day1.t);
  assert.strictEqual(day0.count, 2);
  assert.strictEqual(day1.count, 1);
  assert.ok(day0.label);
  console.log("ok — scanVolume");
})();

(function testMetricTrend() {
  var items = [
    scan({ timestamp: "2026-08-29T12:00:00Z", risk_score: 0.1 }),
    scan({ timestamp: "2026-08-29T13:00:00Z", risk_score: 0.5 }),
  ];
  var trend = A.metricTrend(items, function (item) { return item.risk_score; });
  assert.strictEqual(trend.length, 2);
  assert.ok(trend[0].t < trend[1].t);
  assert.strictEqual(trend[0].value, 0.1);
  assert.strictEqual(trend[1].value, 0.5);
  var withNull = A.metricTrend(
    [scan({ timestamp: "2026-08-29T14:00:00Z", risk_score: null })],
    function (item) { return item.risk_score; }
  );
  assert.strictEqual(withNull.length, 0);
  console.log("ok — metricTrend");
})();

(function testGroupByDay() {
  var items = [
    scan({ timestamp: "2026-08-29T10:00:00Z" }),
    scan({ timestamp: "2026-08-29T22:30:00Z" }),
    scan({ timestamp: "2026-08-28T09:00:00Z" }),
  ];
  var groups = A.groupByDay(items);
  assert.strictEqual(groups.length, 2);
  assert.ok(groups[0].day > groups[1].day, "groups sorted most recent first");
  assert.strictEqual(groups[0].entries.length, 2);
  assert.strictEqual(groups[1].entries.length, 1);
  assert.ok(groups[0].label);
  console.log("ok — groupByDay");
})();

(function testPercentile() {
  var values = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100];
  assert.strictEqual(A.percentile(values, 50), 55); // linear interpolation: (50+60)/2
  assert.ok(A.percentile(values, 95) >= 95 && A.percentile(values, 95) <= 100);
  assert.strictEqual(A.percentile([5], 50), 5);
  assert.strictEqual(A.percentile([], 50), null);
  // Two elements: median should be average
  assert.strictEqual(A.percentile([10, 20], 50), 15);
  assert.strictEqual(A.percentile([10, 20, 30], 50), 20);
  console.log("ok — percentile");
})();

(function testSummarizeWithNewFields() {
  var items = [
    scan({ risk_score: 0.0, processing_time_ms: 10, is_valid: true, high_severity_count: 0, decision: "allow" }),
    scan({ risk_score: 0.8, processing_time_ms: 30, is_valid: false, high_severity_count: 2, decision: "block" }),
    scan({ risk_score: 0.5, processing_time_ms: 20, is_valid: true, high_severity_count: 1, decision: "review" }),
    scan({ risk_score: 0.2, processing_time_ms: 15, is_valid: true, high_severity_count: 0, decision: "warn" }),
  ];
  var summary = A.summarize(items);
  assert.strictEqual(summary.total, 4);
  assert.strictEqual(summary.malicious_count, 2); // block + review
  assert.strictEqual(summary.benign_count, 2);    // allow + warn
  assert.strictEqual(summary.detection_rate, 0.5);
  assert.ok(summary.median_processing_ms != null);
  assert.ok(summary.p95_processing_ms != null);
  console.log("ok — summarize with new fields");
})();

(function testScanVolumeWithZeroFill() {
  var items = [
    scan({ timestamp: "2026-08-29T10:00:00Z" }),
    scan({ timestamp: "2026-08-29T11:00:00Z" }),
    scan({ timestamp: "2026-08-31T10:00:00Z" }), // skip 30th
  ];
  var start = new Date("2026-08-29T00:00:00Z").getTime();
  var end = new Date("2026-08-31T23:59:59Z").getTime();
  var volume = A.scanVolumeWithZeroFill(items, A.DAY_MS, start, end);
  assert.strictEqual(volume.length, 3); // 29, 30, 31
  assert.strictEqual(volume[0].count, 2);
  assert.strictEqual(volume[1].count, 0); // zero-filled
  assert.strictEqual(volume[2].count, 1);
  console.log("ok — scanVolumeWithZeroFill");
})();

(function testDetectionTrendByDecision() {
  var items = [
    scan({ timestamp: "2026-08-29T10:00:00Z", decision: "allow" }),
    scan({ timestamp: "2026-08-29T11:00:00Z", decision: "block" }),
    scan({ timestamp: "2026-08-30T10:00:00Z", decision: "review" }),
    scan({ timestamp: "2026-08-30T11:00:00Z", decision: "warn" }),
  ];
  var trend = A.detectionTrendByDecision(items, A.DAY_MS);
  assert.strictEqual(trend.length, 2);
  assert.strictEqual(trend[0].allow, 1);
  assert.strictEqual(trend[0].block, 1);
  assert.strictEqual(trend[1].review, 1);
  assert.strictEqual(trend[1].warn, 1);
  console.log("ok — detectionTrendByDecision");
})();

(function testProcessingTimeTrend() {
  var items = [
    scan({ timestamp: "2026-08-29T10:00:00Z", processing_time_ms: 10 }),
    scan({ timestamp: "2026-08-29T11:00:00Z", processing_time_ms: 20 }),
    scan({ timestamp: "2026-08-30T10:00:00Z", processing_time_ms: 30 }),
    scan({ timestamp: "2026-08-30T11:00:00Z", processing_time_ms: 40 }),
  ];
  var trend = A.processingTimeTrend(items, A.DAY_MS);
  assert.strictEqual(trend.length, 2);
  assert.strictEqual(trend[0].median, 15);
  assert.strictEqual(trend[1].median, 35);
  console.log("ok — processingTimeTrend");
})();

(function testComparePeriods() {
  var now = Date.now();
  var current = [
    scan({ timestamp: new Date(now - 1 * 3600000).toISOString(), decision: "block" }),
    scan({ timestamp: new Date(now - 2 * 3600000).toISOString(), decision: "allow" }),
  ];
  var previous = [
    scan({ timestamp: new Date(now - 25 * 3600000).toISOString(), decision: "block" }),
    scan({ timestamp: new Date(now - 26 * 3600000).toISOString(), decision: "allow" }),
  ];
  var cmp = A.comparePeriods(current, previous, A.summarize);
  assert.ok(cmp.deltas.total != null);
  assert.ok(cmp.deltas.malicious_count != null);
  console.log("ok — comparePeriods");
})();

(function testSplitPeriods() {
  var now = Date.now();
  var items = [
    scan({ timestamp: new Date(now - 1 * 3600000).toISOString() }),      // current
    scan({ timestamp: new Date(now - 12 * 3600000).toISOString() }),     // current
    scan({ timestamp: new Date(now - 25 * 3600000).toISOString() }),     // previous
    scan({ timestamp: new Date(now - 36 * 3600000).toISOString() }),     // previous
    scan({ timestamp: new Date(now - 50 * 3600000).toISOString() }),     // older
  ];
  var periods = A.splitPeriods(items, 24);
  assert.strictEqual(periods.current.length, 2);
  assert.strictEqual(periods.previous.length, 2);
  console.log("ok — splitPeriods");
})();

(function testFindingsSummary() {
  var items = [
    scan({ timestamp: "2026-08-29T10:00:00Z", decision: "block", payload: { findings: [{ category: "prompt_injection", severity: "high" }] } }),
    scan({ timestamp: "2026-08-29T11:00:00Z", decision: "allow", payload: { findings: [{ category: "prompt_injection", severity: "medium" }] } }),
    scan({ timestamp: "2026-08-29T12:00:00Z", decision: "block", payload: { findings: [{ category: "prompt_injection", severity: "high" }] } }),
  ];
  var insights = A.findingsSummary(items, null);
  assert.ok(insights.length > 0);
  assert.ok(insights[0].includes("prompt injection"));
  console.log("ok — findingsSummary");
})();

(function testRangeToWindow() {
  var window24h = A.rangeToWindow("24h");
  assert.ok(window24h.start > 0);
  assert.ok(window24h.end > window24h.start);
  assert.strictEqual(window24h.bucketMs, A.HOUR_MS);

  var window7d = A.rangeToWindow("7d");
  assert.strictEqual(window7d.bucketMs, A.DAY_MS);

  var windowAll = A.rangeToWindow("all");
  assert.strictEqual(windowAll.start, 0);
  console.log("ok — rangeToWindow");
})();

(function testRiskHistogram() {
  var items = [
    { risk_score: 0.0 },
    { risk_score: 0.05 },
    { risk_score: 0.42 },
    { risk_score: 0.888 },
    { risk_score: null },
    { risk_score: "not-a-number" },
  ];
  var h = A.riskHistogram(items, 10);
  assert.strictEqual(h.total, 6);
  assert.strictEqual(h.valid, 4);
  assert.strictEqual(h.invalid, 2);
  assert.strictEqual(h.bins.length, 10);
  assert.strictEqual(h.bins[0].value, 2);   // 0% and 5% -> [0,10)
  assert.strictEqual(h.bins[4].value, 1);   // 42% -> [40,50)
  assert.strictEqual(h.bins[8].value, 1);   // 88.8% -> [80,90)
  var total = h.bins.reduce(function (s, b) { return s + b.value; }, 0);
  assert.strictEqual(total, 4);
  // Bin labels are explicit ranges.
  assert.strictEqual(h.bins[0].label, "0\u201310");
  assert.strictEqual(h.bins[9].label, "90\u2013100");
  console.log("ok — riskHistogram");
})();

console.log("\nAll analytics frontend tests passed.");