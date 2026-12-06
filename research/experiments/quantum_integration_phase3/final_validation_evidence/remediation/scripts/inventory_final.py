"""Classify EVERY path (git status + the now-ignored local data) into exactly one class. Read-only: never stages anything."""
import json, os, subprocess, sys
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate")
raw = subprocess.run(["git", "status", "--porcelain=v1", "-uall", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8", "replace")
entries = []
for rec in raw.split("\0"):
    if len(rec) > 3: entries.append((rec[:2].strip(), rec[3:]))
# Local data now hidden by the narrow .gitignore rules: list it so the inventory still reconciles every path.
IGNORED_LOCAL = [".env.backup"]
for d in ("mongodb_data_27017", "test_mongodb_data", "mongodb_backups"):
    for dp, _dn, fns in os.walk(ROOT / d):
        for fn in fns: IGNORED_LOCAL.append(str((Path(dp) / fn).relative_to(ROOT)).replace("\\", "/"))
for p in IGNORED_LOCAL: entries.append(("ign", p))

INCLUDE_BACKEND = {
    "src/q_guardian/quantum/preprocessing.py", "src/q_guardian/quantum/models/qsvm.py", "src/q_guardian/evaluation/pipeline.py",
    "src/q_guardian/evaluation/scan_backends.py", "src/q_guardian/quantum/backends/qiskit_backend.py",
    "tests/unit/test_quantum_preprocessing.py", "tests/unit/test_quantum_preprocessing_integration.py",
    "tests/unit/test_scan_backend_seed_and_aer_native.py", "tests/unit/test_default_model_bundle.py", ".gitignore",
}
INCLUDE_DEFAULT_MODEL = {"README.md", "tests/integration/test_p0_detection_availability_api.py", "src/q_guardian/ml/detectors/hybrid_evaluator.py", "scripts/ops/provision_model_bundle.py", "tests/unit/test_phase7_model_bundle_provisioning.py"}
INCLUDE_UI = {
    "src/q_guardian/ui/static/css/console.css", "src/q_guardian/ui/static/index.html", "src/q_guardian/ui/static/js/analytics.js",
    "src/q_guardian/ui/static/js/console.js", "src/q_guardian/ui/static/js/ui.js", "src/q_guardian/ui/static/js/views/dashboard.js",
    "src/q_guardian/ui/static/js/views/historical_analytics.js", "src/q_guardian/ui/static/js/views/historical.js",
    "src/q_guardian/ui/static/js/views/quantum_intelligence.js", "tests/frontend/analytics.test.js", "tests/frontend/test_ui_views_wiring.py",
    "tests/frontend/ui_harness.py", "tests/frontend/test_historical_analytics.py", "tests/frontend/test_ui_dashboard_live_scans.py",
    "tests/frontend/test_ui_quantum_intelligence_view.py",
}
# O-A: owner decision 2026-12-06 -> include as a separately identifiable integration commit
INCLUDE_OA = {  # rule-engine hardening
    "src/q_guardian/security/pipeline.py", "src/q_guardian/security/models.py", "src/q_guardian/quantum/backends/pennylane_backend.py",
    "docs/qa/security_metrics.json", "docs/qa/security_metrics.md",
    "tests/security/corpus.py", "tests/security/test_evasion_regression.py", "tests/unit/test_pennylane_backend.py",
    "tests/unit/test_analysis_summary_history_counts.py", "tests/integration/test_runtime_ml_integration.py",
}
INCLUDE_DOCS = {"docs/Q_GUARDIAN_CURRENT_ARCHITECTURE.md", "docs/release/DEFERRED_AND_HELD_WORK.md"}
REVIEW_ROOT_REPORTS = {"MONGODB_DIAGNOSTIC_REPORT.md", "RELEASE_REMEDIATION_REPORT.md", "UI_AUDIT_REVERIFICATION_REPORT.md", "UI_END_TO_END_AUDIT_REPORT.md"}

def classify(path: str):
    p = path.replace("\\", "/")
    if p == ".env.backup": return "EXCLUDE", "credentials (ignored by narrow rule)", "contains a bcrypt password hash"
    if p.startswith(("mongodb_data_27017/", "test_mongodb_data/", "mongodb_backups/")): return "EXCLUDE", "database files (ignored by narrow rule)", "MongoDB data/backups (possibly real records)"
    if p == "set": return "EXCLUDE", "scratch", "empty stray file"
    if "/" not in p and (p.endswith(".png") or (p.endswith(".py") and p not in REVIEW_ROOT_REPORTS)): return "EXCLUDE", "scratch", "root scratch script or screenshot"
    if p in INCLUDE_BACKEND: return "INCLUDE", "A. backend and tests", ""
    if p in INCLUDE_OA: return "INCLUDE", "O-A. rule-engine hardening (separate commit)", ""
    if p in INCLUDE_DEFAULT_MODEL: return "INCLUDE", "B. default-model wiring", ""
    if p.startswith("artifacts/campaign_model_v2/"): return "INCLUDE", "B. default model bundle", ""
    if p.startswith("artifacts/quantum_model_v2_phase3/"): return "INCLUDE", "C. verified quantum artifact", ""
    if p.startswith("scripts/qa/campaign/"): return "INCLUDE", "A. campaign tooling", ""
    if p in INCLUDE_UI: return "INCLUDE", "D. UI", ""
    if p in INCLUDE_DOCS or p.startswith("docs/historical/"): return "INCLUDE", "G. documentation (current and historical)", ""
    if p.startswith("research/q_guardian_research_study/") or p.startswith("research/experiments/quantum_prompt_detection_50/"): return "INCLUDE", "H. curated research", ""
    if p in ("FINAL_END_TO_END_INTEGRATION_VALIDATION.md", "FINAL_Q_GUARDIAN_RELEASE_REPORT.md") or p.startswith("research/experiments/quantum_integration_phase3/"): return "INCLUDE", "E. reports and evidence", ""
    if p in REVIEW_ROOT_REPORTS: return "REVIEW", "root reports", "no decision yet; one mentions local paths"
    return "UNCLASSIFIED", "", ""

rows = []
for st, path in entries:
    c, g, why = classify(path)
    f = ROOT / path
    rows.append({"status": st, "path": path, "class": c, "group": g, "note": why, "bytes": f.stat().st_size if f.is_file() else None})
out = {"total": len(rows), "by_class": {}, "unclassified": [r["path"] for r in rows if r["class"] == "UNCLASSIFIED"], "rows": rows}
for r in rows: out["by_class"].setdefault(r["class"], {}).setdefault(r["group"], 0); out["by_class"][r["class"]][r["group"]] += 1
Path(sys.argv[1]).write_text(json.dumps(out, indent=1), encoding="utf-8")
print("total", len(rows)); print(json.dumps(out["by_class"], indent=1)); print("UNCLASSIFIED:", out["unclassified"])
