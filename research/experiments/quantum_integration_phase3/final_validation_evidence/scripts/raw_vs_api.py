"""Fresh-process raw scoring (HybridEvaluator.score_text_inference) vs what the API returned for the same stored prompts."""
import asyncio, json, sys, statistics, collections
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from q_guardian.evaluation.pipeline import QUANTUM_PROVIDER, HybridEvaluator
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad"); W = S / "e2e_work"
seed = json.load(open(W / "seed_results.json")); docs = {d["analysis_id"]: d for d in json.load(open(W / "persisted_docs.json"))}
CLASSICAL = {"rule-engine", "isolation-forest", "random-forest", "xgboost"}
model = HybridEvaluator.load_state(ROOT / "artifacts" / "quantum_model_v2_phase3" / "model", require_integrity=True)
cls = CLASSICAL & set(model.provider_ids())
INC = {"ml": cls, "qml": {QUANTUM_PROVIDER}, "hyd": None, "auto": None}
rows = []; cache = {}
async def main():
    for s in seed["scans"]:
        if s["run"] != "A" or s["http"] != 200 or s["sent_backend"] not in (None, "local-simulator"): continue
        r = s["response"]; d = docs[r["analysis_id"]]; text = d["original_prompt"]; mode = s["sent_mode"]
        inc = INC[mode]; key = (text, mode)
        if key not in cache: cache[key] = await model.score_text_inference(text, inc)
        scores, report, valid = cache[key]
        inf = r["inference"]; provs = {p["provider_id"]: p for p in inf["providers"]}
        api_model = inf["risk"]["model_score"]; raw_fused = scores.get("fusion")
        pdiff = {}
        for pid, v in scores.items():
            if pid == "fusion": continue
            a = provs.get(pid, {}).get("score")
            if a is not None and provs[pid].get("contributed"): pdiff[pid] = abs(a - v)
        rows.append({"id": r["analysis_id"], "mode": mode, "exec": inf["mode"]["executed"], "label": s["label"], "api_model_score": api_model, "raw_fusion": raw_fused,
                     "fusion_absdiff": None if api_model is None or raw_fused is None else abs(api_model - raw_fused), "provider_absdiff": pdiff,
                     "api_valid": r["inference"]["mode"]["fulfilled"], "raw_valid": bool(valid)})
asyncio.run(main())
d_f = [x["fusion_absdiff"] for x in rows if x["fusion_absdiff"] is not None]
d_p = [v for x in rows for v in x["provider_absdiff"].values()]
by_mode = {}
for m in ("ml", "qml", "hyd", "auto"):
    v = [x["fusion_absdiff"] for x in rows if x["mode"] == m and x["fusion_absdiff"] is not None]
    by_mode[m] = {"n": len(v), "max_absdiff": max(v) if v else None, "mean_absdiff": statistics.mean(v) if v else None, "n_over_0.0005": sum(1 for z in v if z > 0.0005)}
worst = sorted([x for x in rows if x["fusion_absdiff"] is not None], key=lambda x: -x["fusion_absdiff"])[:5]
out = {"compared_scans": len(rows), "unique_raw_calls": len(cache), "fusion": {"n": len(d_f), "max": max(d_f), "mean": statistics.mean(d_f), "n_over_5e-4": sum(1 for z in d_f if z > 5e-4)},
       "provider": {"n": len(d_p), "max": max(d_p), "n_over_5e-4": sum(1 for z in d_p if z > 5e-4)}, "by_mode": by_mode, "worst5": worst,
       "validity_disagreements": sum(1 for x in rows if x["api_valid"] != x["raw_valid"])}
(S / "raw_vs_api.json").write_text(json.dumps({"summary": out, "rows": rows}, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1, default=str))
