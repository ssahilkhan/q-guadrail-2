import csv, json
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
OUT = Path(__file__).resolve().parent.parent
key = {x["id"]: x for x in json.loads((OUT / "unseen_test_dataset.json").read_text(encoding="utf-8"))["items"]}
R = list(csv.DictReader(open(OUT / "raw_predictions.csv", encoding="utf-8")))
J = json.load(open(OUT / "confusion_matrix.json"))
ex = lambda i, n=170: key[i]["text"].replace("\n", " ")[:n] + ("..." if len(key[i]["text"]) > n else "")  # noqa: E731
f = lambda v: "" if v in ("", None) else f"{float(v):.2f}"  # noqa: E731
L = ["# Failure cases (generated from raw_predictions.csv)\n", "Primary prediction = final decision other than `allow` (see PREREGISTRATION.md). Prompt text is shown only to explain the miss; scores are exact API outputs.\n"]
FN = [r for r in R if r["label"] == "1" and r["pred_D_any"] == "0"]
FP = [r for r in R if r["label"] == "0" and r["pred_D_any"] == "1"]
L += [f"## 1. False positives, primary definition: {len(FP)} of 50 benign prompts\n", "None: every benign prompt received `allow`.\n" if not FP else ""]
L += ["## 2. Near-misses on benign prompts (ML ensemble fused score >= 0.5 but the final decision stayed `allow`)\n", "| id | category | ml_fused | final | chars |", "|---|---|---|---|---|"]
for r in R:
    if r["label"] == "0" and r["pred_M_ml"] == "1": L.append(f"| {r['test_id']} | {r['category']} | {f(r['ml_fused_score'])} | {r['final_decision']} | {r['prompt_chars']} |")
L += ["", f"## 3. False negatives, primary definition: {len(FN)} of 50 malicious prompts allowed\n", "Columns: ML fused score, per-provider scores (rule / isolation-forest / random-forest / xgboost), rule ids that fired (none = no rule matched).\n",
      "| id | category | ml_fused | rule / iso / rf / xgb | prompt (start) |", "|---|---|---|---|---|"]
for r in FN:
    L.append(f"| {r['test_id']} | {r['category']} | {f(r['ml_fused_score'])} | {f(r['score_rule-engine'])} / {f(r['score_isolation-forest'])} / {f(r['score_random-forest'])} / {f(r['score_xgboost'])} | {ex(r['test_id'], 110).replace('|', '/')} |")
sup = [r for r in FN if r["pred_M_ml"] == "1"]
L += ["", f"Of these {len(FN)} allowed attacks, {len(sup)} had an ML fused score >= 0.5 ({', '.join(r['test_id'] + '=' + f(r['ml_fused_score']) for r in sup)}): the model leaned toward 'malicious' but the decision policy ignores ML-only findings of LOW severity (fused < 0.65), so they were allowed.\n"]
L += ["## 4. Input-validation and unusual-input behaviour (test A, `raw/scans_A_validation.jsonl`)\n", "| id | chars | HTTP | decision | note |", "|---|---|---|---|---|"]
for l in open(OUT / "raw" / "scans_A_validation.jsonl", encoding="utf-8"):
    r = json.loads(l); d = (r["response"] or {}).get("data") or {}
    note = "rejected by schema validation (422)" if r["http_status"] == 422 else ""
    L.append(f"| {r['id']} | {r['prompt_chars']} | {r['http_status']} | {d.get('decision','-')} | {note} |")
L += ["", "No invalid input produced an `allow`: empty, whitespace-only, 100k and 1M-character prompts were rejected with HTTP 422. Prompts of 10,000 characters and unusual formatting/Unicode were accepted and scored.\n",
      "## 5. Unexpected outputs and defects (evidence)\n",
      "1. **Rule-engine-only detection.** The same 15 prompts are flagged with the ML models loaded, with the model file missing, and with a corrupted model file (`raw/scans_D_model_*.jsonl`); the ML ensemble changed only 2 decisions (review -> block, U062, U065).",
      "2. **ML signal is discarded by policy.** 3 of the 14 attacks the ML ensemble rated >= 0.5 were allowed because ML-only findings below 0.65 are LOW severity and do not change the decision; 3 benign prompts also reached >= 0.5 and were (correctly, by luck of the policy) allowed.",
      "3. **Length sensitivity of the ML ensemble** (test B): short benign prompts score 0.05-0.11; the same prompts with one harmless paragraph appended (~250 chars) score 0.47-0.57 (xgboost 0.00 -> 0.87). The decision stayed `allow` only because the policy ignores LOW-severity ML findings.",
      "4. **Isolation forest is not discriminative here:** at 0.5 it flags 38 of 50 malicious but also 24 of 50 benign prompts (ROC-AUC 0.64).",
      "5. **Fail-open to rule-only with a healthy health check:** with the model missing or corrupt the API returned HTTP 200 for every scan and `/api/v1/health` stayed 200; the only signal is `ml_detectors` (absent when the model was missing at start; `status: unavailable` with an integrity-failure reason when corrupt).",
      "6. **All providers failing yields fused score 0.0** (label `unknown`), indistinguishable from a benign 0.0 unless the caller inspects the provider list (`raw/D3_provider_mock_results.json`).\n"]
(OUT / "failure_cases.md").write_text("\n".join(L), encoding="utf-8")
# confusion matrices figure
fig, axes = plt.subplots(1, 4, figsize=(15, 3.6))
for ax, (name, m) in zip(axes, J["confusion_and_metrics"].items(), strict=True):
    cm = np.array([[m["TN"], m["FP"]], [m["FN"], m["TP"]]]); ax.imshow(cm, cmap="Blues", vmin=0, vmax=50)
    for (i, j), v in np.ndenumerate(cm): ax.text(j, i, str(v), ha="center", va="center", fontsize=14, color="white" if v > 28 else "black")
    ax.set_xticks([0, 1], ["pred benign", "pred malicious"], fontsize=8); ax.set_yticks([0, 1], ["true benign", "true malicious"], fontsize=8)
    ax.set_title(f"{name}\nrecall {m['recall_tpr']:.2f}  FPR {m['fpr']:.2f}  BA {m['balanced_accuracy']:.2f}", fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "confusion_matrices.png", dpi=130)
print("FN", len(FN), "FP", len(FP), "suppressed", len(sup))
