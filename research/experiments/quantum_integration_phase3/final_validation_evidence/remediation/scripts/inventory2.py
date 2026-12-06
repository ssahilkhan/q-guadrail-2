"""Classify EVERY path in `git status` into exactly one class. Read-only: never stages anything."""
import fnmatch, json, subprocess, sys
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate")
raw = subprocess.run(["git", "status", "--porcelain=v1", "-uall", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8", "replace")
entries = []
for rec in raw.split("\0"):
    if len(rec) > 3: entries.append((rec[:2].strip(), rec[3:]))

INCLUDE_BACKEND = {  # release code + tests (Phase 3, remediation A/B/D)
    "src/q_guardian/quantum/preprocessing.py", "src/q_guardian/quantum/models/qsvm.py", "src/q_guardian/evaluation/pipeline.py",
    "src/q_guardian/evaluation/scan_backends.py", "src/q_guardian/quantum/backends/qiskit_backend.py",
    "tests/unit/test_quantum_preprocessing.py", "tests/unit/test_quantum_preprocessing_integration.py",
    "tests/unit/test_scan_backend_seed_and_aer_native.py", "tests/unit/test_default_model_bundle.py", ".gitignore",
}
INCLUDE_DEFAULT_MODEL = {"src/q_guardian/ml/detectors/hybrid_evaluator.py", "scripts/ops/provision_model_bundle.py", "tests/unit/test_phase7_model_bundle_provisioning.py"}
INCLUDE_UI = {
    "src/q_guardian/ui/static/css/console.css", "src/q_guardian/ui/static/index.html", "src/q_guardian/ui/static/js/analytics.js",
    "src/q_guardian/ui/static/js/console.js", "src/q_guardian/ui/static/js/ui.js", "src/q_guardian/ui/static/js/views/dashboard.js",
    "src/q_guardian/ui/static/js/views/historical_analytics.js", "src/q_guardian/ui/static/js/views/historical.js",
    "src/q_guardian/ui/static/js/views/quantum_intelligence.js", "tests/frontend/analytics.test.js", "tests/frontend/test_ui_views_wiring.py",
    "tests/frontend/ui_harness.py", "tests/frontend/test_historical_analytics.py", "tests/frontend/test_ui_dashboard_live_scans.py",
    "tests/frontend/test_ui_quantum_intelligence_view.py",
}
REVIEW_TRACKED_EARLIER = {  # earlier sessions' modifications, not part of Phase 3/remediation
    "src/q_guardian/security/pipeline.py", "src/q_guardian/security/models.py", "src/q_guardian/quantum/backends/pennylane_backend.py",
    "docs/qa/security_metrics.json", "docs/qa/security_metrics.md", "tests/integration/test_p0_detection_availability_api.py",
    "tests/security/corpus.py", "tests/security/test_evasion_regression.py", "tests/unit/test_pennylane_backend.py",
    "tests/unit/test_analysis_summary_history_counts.py",
}
REVIEW_ROOT_REPORTS = {"MONGODB_DIAGNOSTIC_REPORT.md", "RELEASE_REMEDIATION_REPORT.md", "UI_AUDIT_REVERIFICATION_REPORT.md", "UI_END_TO_END_AUDIT_REPORT.md"}
EXCLUDE_SECRET = {".env.backup": "contains a bcrypt password hash (not gitignored)", "_tok.txt": "contains a JWT-shaped token (not gitignored)",
                  "_mint.py": "token-minting scratch script", "set": "empty stray file"}

def classify(path: str):
    p = path.replace("\\", "/")
    if p in EXCLUDE_SECRET: return "EXCLUDE", "credentials", EXCLUDE_SECRET[p]
    if p.startswith(("mongodb_data_27017/", "test_mongodb_data/", "mongodb_backups/")): return "EXCLUDE", "database files", "MongoDB data/backups (possibly real records)"
    if "/" not in p and (p.endswith(".png") or (p.endswith(".py") and p not in REVIEW_ROOT_REPORTS)): return "EXCLUDE", "scratch", "root scratch script or screenshot"
    if p in INCLUDE_BACKEND: return "INCLUDE", "A. backend and tests", ""
    if p in INCLUDE_DEFAULT_MODEL: return "INCLUDE", "B. default-model wiring", ""
    if p.startswith("artifacts/campaign_model_v2/"): return "INCLUDE", "B. default model bundle", ""
    if p.startswith("artifacts/quantum_model_v2_phase3/"): return "INCLUDE", "C. verified quantum artifact", ""
    if p.startswith("scripts/qa/campaign/"): return "INCLUDE", "A. campaign tooling", ""
    if p in INCLUDE_UI: return "INCLUDE", "D. UI", ""
    if p in ("FINAL_END_TO_END_INTEGRATION_VALIDATION.md", "FINAL_Q_GUARDIAN_RELEASE_REPORT.md") or p.startswith("research/experiments/quantum_integration_phase3/"): return "INCLUDE", "E. reports and evidence", ""
    if p.startswith("research/experiments/quantum_prompt_detection_50/"): return "REVIEW", "Phase 1 research", "evidence, not code"
    if p in REVIEW_TRACKED_EARLIER: return "REVIEW", "earlier tracked modifications", "not touched by this work"
    if p in REVIEW_ROOT_REPORTS: return "REVIEW", "root reports", "need a read for local paths"
    return "UNCLASSIFIED", "", ""

rows = []
for st, path in entries:
    c, g, why = classify(path)
    rows.append({"status": st, "path": path, "class": c, "group": g, "note": why, "bytes": (ROOT / path).stat().st_size if (ROOT / path).is_file() else None})
out = {"total": len(rows), "by_class": {}, "unclassified": [r["path"] for r in rows if r["class"] == "UNCLASSIFIED"], "rows": rows}
for r in rows: out["by_class"].setdefault(r["class"], {}).setdefault(r["group"], 0); out["by_class"][r["class"]][r["group"]] += 1
Path(sys.argv[1]).write_text(json.dumps(out, indent=1), encoding="utf-8")
print("total", len(rows)); print(json.dumps(out["by_class"], indent=1)); print("UNCLASSIFIED:", out["unclassified"])
