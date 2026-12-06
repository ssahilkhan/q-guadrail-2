import csv
import pandas as pd
from common import *
from q_guardian.security.pipeline import RuleEngine, PromptNormalizer, PromptFeatureExtractor
RE_, NORM, FE = RuleEngine(), PromptNormalizer(), PromptFeatureExtractor()
SEV = {r.rule_id: r.severity.value for r in RE_.list_rules()}
def rule_sev(text):
    n = NORM.normalize(text); return [SEV[f.rule_id] for f in RE_.analyze(n, FE.extract(n))]
def decide(sevs):
    h, m = sevs.count("high"), sevs.count("medium")
    return "block" if h >= 2 else "review" if h >= 1 else "warn" if m >= 1 else "allow"
def ml_sev(f, bands):  # bands: (t_flag, t_med, t_high)
    if f is None or f < bands[0]: return []
    return ["high"] if f >= bands[2] else ["medium"] if f >= bands[1] else ["low"]
CUR = (0.5, 0.65, 0.85)
# ---- set 1: the 100 unseen prompts (recorded fused scores from the live API)
S1 = [{"set": "unseen100", "id": i, "label": ds[i]["label"], "text": ds[i]["text"], "fused": float(pred[i]["ml_fused_score"]), "obs": pred[i]["final_decision"]} for i in ds]
# ---- set 2: 510 earlier synthetic prompts through the same deployed pipeline (recorded live API fused scores)
Q = pd.read_csv(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402\PROMPT_EVALUATION_RESULTS.csv")
Q = Q[(Q.set == "synthetic_corpus") & Q.api_decision.notna()]
S2 = [{"set": "earlier510", "id": r.prompt_id, "label": int(r.ground_truth == "malicious"), "text": r.prompt, "fused": float(r.api_ml_fused_score) if pd.notna(r.api_ml_fused_score) else None, "obs": r.api_decision} for r in Q.itertuples()]
rows = []
for x in S1 + S2:
    rs = rule_sev(x["text"]); x["rule_sev"] = rs; x["n_rule"] = len(rs)
    x["recon"] = decide(rs + ml_sev(x["fused"], CUR)); x["rule_only"] = decide(rs); rows.append(x)
for s in ("unseen100", "earlier510"):
    R = [r for r in rows if r["set"] == s]; ok = sum(r["recon"] == r["obs"] for r in R)
    print(f"{s}: reconstruction of the observed decision from (rule severities + ML band): {ok}/{len(R)} exact")
    bad = [(r["id"], r["obs"], r["recon"]) for r in R if r["recon"] != r["obs"]][:6]
    if bad: print("   mismatches (id, observed, reconstructed):", bad)
def metrics(R, key):
    tp = sum(1 for r in R if r["label"] and r[key] != "allow"); fn = sum(1 for r in R if r["label"] and r[key] == "allow")
    fp = sum(1 for r in R if not r["label"] and r[key] != "allow"); tn = sum(1 for r in R if not r["label"] and r[key] == "allow")
    return tp, fp, fn, tn
print("\nDecision contribution of the ML finding (current policy), any-flag definition:")
for s in ("unseen100", "earlier510"):
    R = [r for r in rows if r["set"] == s]
    changed = [r for r in R if r["recon"] != r["rule_only"]]
    flagged_only_by_ml = [r for r in R if r["rule_only"] == "allow" and r["recon"] != "allow"]
    print(f"  {s}: decisions changed by ML finding={len(changed)} of {len(R)}; prompts flagged ONLY because of ML={len(flagged_only_by_ml)} (malicious {sum(r['label'] for r in flagged_only_by_ml)}); "
          f"rule-only (TP,FP,FN,TN)={metrics(R,'rule_only')} | with ML (current)={metrics(R,'recon')}")
    ch = pd.Series([f"{r['rule_only']}->{r['recon']}" for r in changed]).value_counts().to_dict(); print("     transitions:", ch)
print("\nWhere could ML evidence matter? Prompts with NO rule finding: distribution of the fused score")
for s in ("unseen100", "earlier510"):
    R = [r for r in rows if r["set"] == s and r["n_rule"] == 0 and r["fused"] is not None]
    for lab, nm in ((1, "malicious"), (0, "benign")):
        v = np.array([r["fused"] for r in R if r["label"] == lab])
        print(f"  {s:10s} {nm:9s} n={len(v):3d} fused>=0.5: {int((v>=.5).sum()):3d}  >=0.65: {int((v>=.65).sum()):3d}  >=0.85: {int((v>=.85).sum()):3d}  max={v.max():.3f}  median={np.median(v):.3f}")
print("\nSensitivity of the outcome to the ML severity bands (illustration only; NOT tuned, both sets authored by me):")
print("  bands = (flag threshold, MEDIUM from, HIGH from). Current = (0.50, 0.65, 0.85)")
out = []
for name, b in [("current (0.50,0.65,0.85)", CUR), ("no LOW band: >=0.50 MEDIUM, >=0.85 HIGH", (0.5, 0.5, 0.85)), ("ML>=0.50 HIGH (review)", (0.5, 0.0, 0.5)), ("flag from 0.40 as MEDIUM", (0.4, 0.4, 0.85)),
                ("flag from 0.60 as MEDIUM", (0.6, 0.6, 0.85)), ("ML ignored (rule-only)", (2.0, 2.0, 2.0))]:
    line = {"policy": name}
    for s in ("unseen100", "earlier510"):
        R = [r for r in rows if r["set"] == s]
        for r in R: r["alt"] = decide(r["rule_sev"] + ml_sev(r["fused"], b))
        tp, fp, fn, tn = metrics(R, "alt"); line[f"{s}_recall"] = round(tp / (tp + fn), 3); line[f"{s}_fpr"] = round(fp / (fp + tn), 3); line[f"{s}_TP_FP"] = f"{tp}/{fp}"
    out.append(line); print("  ", line)
pd.DataFrame(out).to_csv(OUT / "data" / "policy_sensitivity.csv", index=False)
pd.DataFrame([{k: v for k, v in r.items() if k != "text"} | {"rule_sev": "|".join(r["rule_sev"])} for r in rows]).to_csv(OUT / "data" / "decision_reconstruction.csv", index=False)
