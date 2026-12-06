"""Independent aggregates from the throwaway MongoDB (live, 27230) for comparison with Dashboard / Historical UI."""
import json, statistics, collections
from pathlib import Path
from pymongo import MongoClient
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad")
db = MongoClient("mongodb://127.0.0.1:27230", serverSelectionTimeoutMS=5000)["q_guardian_e2e_validation"]
col = db["analysis_history"]
total = col.count_documents({})
docs = list(col.find({}).sort("timestamp", -1).limit(200))
def pct(vals, p):
    s = sorted(vals); n = len(s)
    if n == 1: return s[0]
    pos = p / 100 * (n - 1); b = int(pos); r = pos - b
    return s[b] + r * (s[b + 1] - s[b]) if b + 1 < n else s[b]
out = {"total_stored": total, "slice": len(docs)}
out["verdicts_newest200"] = dict(collections.Counter(d["decision"] for d in docs))
out["verdicts_all"] = dict(collections.Counter(d["decision"] for d in col.find({}, {"decision": 1})))
bins = [0] * 10
for d in docs:
    p = max(0, min(100, d["risk_score"] * 100)); bins[min(9, int(p // 10))] += 1
out["histogram_newest200"] = bins
ms = [d["processing_time_ms"] for d in docs]
out["processing_ms"] = {"median": pct(ms, 50), "p95": pct(ms, 95), "mean": statistics.mean(ms)}
risk = [d["risk_score"] for d in docs]; out["avg_risk"] = statistics.mean(risk)
cats = collections.Counter(); sev = collections.Counter()
for d in docs:
    for f in d["findings"]:
        cats[str(f.get("category") or "unknown").lower()] += 1; sev[str(f.get("severity")).lower()] += 1
out["categories"] = cats.most_common(); out["severity"] = dict(sev)
mal = out["verdicts_newest200"].get("block", 0) + out["verdicts_newest200"].get("review", 0)
out["detection_rate_pct"] = round(100 * mal / len(docs))
out["scans_with_ml_metric"] = sum(1 for d in docs if "ml_risk_score" in d["metadata"] or d["metadata"].get("ml_findings_count", 0) > 0)
mode = collections.Counter(); req = collections.Counter(); qb = collections.Counter(); mlst = collections.Counter(); qcontrib = 0; notfulfilled = 0
for d in docs:
    i = d["inference"]; m = i["mode"]
    mode[m["executed"] or "none"] += 1; req[m["requested"]] += 1; mlst[d["detection"]["ml_status"]] += 1
    if not m["fulfilled"]: notfulfilled += 1
    for p in i["providers"]:
        if p["provider_id"] == "qsvm" and p.get("contributed"): qcontrib += 1; qb[p.get("backend_id")] += 1
out.update({"executed_mode": dict(mode), "requested_mode": dict(req), "ml_status": dict(mlst), "quantum_contributed": qcontrib, "quantum_backend_ran": dict(qb), "mode_not_fulfilled": notfulfilled})
# earliest/latest
out["ts_range"] = [str(docs[-1]["timestamp"]), str(docs[0]["timestamp"])]
# the decision-risk vs model-score relationship over the slice
rel = [(d["risk_score"], d["inference"]["risk"]["model_score"]) for d in docs if d["inference"]["risk"]["model_score"] is not None]
out["risk_vs_model_score"] = {"n": len(rel), "equal": sum(1 for a, b in rel if abs(a - b) < 1e-9), "decision_risk_gt_model": sum(1 for a, b in rel if a > b + 1e-9), "decision_risk_lt_model": sum(1 for a, b in rel if a < b - 1e-9)}
(S / "db_aggregates.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1, default=str))
