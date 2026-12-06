import json, sys, statistics, collections
from pathlib import Path
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad"); W = S / "e2e_work"
seed = json.load(open(W / "seed_results.json")); docs = json.load(open(W / "persisted_docs.json"))
by_id = {d["analysis_id"]: d for d in docs}
scans = seed["scans"]
FIELDS = ["decision", "risk_score", "processing_time_ms", "is_valid"]
mism = collections.Counter(); rows = []; missing = []
ok_http = [s for s in scans if s["http"] == 200]
for s in ok_http:
    r = s["response"]; d = by_id.get(r["analysis_id"])
    if d is None: missing.append(r["analysis_id"]); continue
    for f in FIELDS:
        if r[f] != d[f]: mism[f] += 1; rows.append((r["analysis_id"], f, r[f], d[f]))
    if r["inference"] != d["inference"]: mism["inference(deep)"] += 1; rows.append((r["analysis_id"], "inference", "...", "..."))
    if r["detection"] != d["detection"]: mism["detection(deep)"] += 1
    if r["ml_status"] != d["detection"]["ml_status"]: mism["ml_status"] += 1
    if r["detection_degraded"] != d["detection"]["degraded"]: mism["degraded"] += 1
    if r["finding_count"] != len(d["findings"]): mism["finding_count"] += 1; rows.append((r["analysis_id"], "finding_count", r["finding_count"], len(d["findings"])))
    ts_r = r["timestamp"]; ts_d = d["timestamp"]["$date"] if isinstance(d["timestamp"], dict) else d["timestamp"]
    if str(ts_r)[:19] != str(ts_d)[:19]: mism["timestamp"] += 1; rows.append((r["analysis_id"], "timestamp", ts_r, ts_d))
    if r["inference"]["risk"]["score"] != r["risk_score"]: mism["inference.risk.score!=risk_score"] += 1
    if r["inference"]["decision"] != r["decision"]: mism["inference.decision!=decision"] += 1
    if r["inference"]["execution"]["processing_time_ms"] != r["processing_time_ms"]: mism["inference.exec.ms!=processing_time_ms"] += 1
    if r["inference"]["risk"]["model_score"] != (d["metadata"].get("ml_risk_score")): mism["model_score!=metadata.ml_risk_score"] += 1; rows.append((r["analysis_id"], "model_score_vs_meta", r["inference"]["risk"]["model_score"], d["metadata"].get("ml_risk_score")))
out = {"api_scans_http200": len(ok_http), "api_non200": len(scans) - len(ok_http), "stored_docs": len(docs), "missing_in_db": missing, "mismatch_counts": dict(mism), "mismatch_examples": rows[:25]}
# docs with no API counterpart
api_ids = {s["response"]["analysis_id"] for s in ok_http}
out["db_docs_without_scan_response"] = [d["analysis_id"] for d in docs if d["analysis_id"] not in api_ids]
extra = [by_id[i] for i in out["db_docs_without_scan_response"]]
out["db_extra_prompts"] = [e["original_prompt"][:40] for e in extra]
# mode matrix
mat = collections.Counter()
for s in ok_http:
    m = s["response"]["inference"]["mode"]; mat[(s["run"], s["sent_mode"], s["sent_backend"], m["requested"], m["executed"], m["fulfilled"], s["response"]["ml_status"])] += 1
out["mode_matrix"] = [{"run": k[0], "sent_mode": k[1], "sent_backend": k[2], "requested": k[3], "executed": k[4], "fulfilled": k[5], "ml_status": k[6], "n": v} for k, v in sorted(mat.items(), key=str)]
(S / "compare_api_db.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "mode_matrix"}, indent=1, default=str)[:3000])
for m in out["mode_matrix"]: print(m)
