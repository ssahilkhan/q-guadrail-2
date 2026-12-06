import pandas as pd, numpy as np
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent
d = pd.read_csv(r"D:\Projects\Quantum\Q_Gaudrail_research\classical_validation_20261204_145307\raw_predictions.csv")
P = ["rule-engine","isolation-forest","random-forest","xgboost"]; W = dict(zip(P,[.15,.10,.35,.25]))
for p in P: d[f"s_{p}"] = d[f"score_{p}"]
d["recon_fused"] = sum(W[p]*d[f"s_{p}"] for p in P)/sum(W.values())
print("max |recon-recorded| fused:", float((d.recon_fused-d.ml_fused_score).abs().max()))
d["ml_only"] = sum(W[p]*d[f"s_{p}"] for p in P[1:])/sum(list(W.values())[1:])
d["rule_flag"] = d.rule_ids.fillna("").ne("")
g = d.groupby(["label","rule_flag"])
print(g[[f"s_{p}" for p in P]+["ml_fused_score","ml_only"]].mean().round(3).to_string())
print(g.size().to_string())
print("\nML-only (no rule provider) fused >=0.5 / >=0.65 / >=0.85 by label (n=%d)"%len(d))
for lab in (1,0):
    v=d[d.label==lab].ml_only; print(lab, int((v>=.5).sum()),int((v>=.65).sum()),int((v>=.85).sum()), "of",len(v))
# Is ML finding ever the *only* thing keeping fused>=0.5 for rule-flagged prompts? count prompts where fused>=0.5 & rule_flag
print("\nfused>=0.5 & rule_flag:", int(((d.ml_fused_score>=.5)&d.rule_flag).sum()), " fused>=0.5 & not rule_flag:", int(((d.ml_fused_score>=.5)&~d.rule_flag).sum()))
print("rule_flag & fused<0.5 (ML finding absent despite rule hit):", int((d.rule_flag&(d.ml_fused_score<.5)).sum()))
# severity of the ML finding for rule-flagged ones
d["ml_band"]=pd.cut(d.ml_fused_score,[-1,.5,.65,.85,2],right=False,labels=["none","LOW","MEDIUM","HIGH"])
print(pd.crosstab([d.label,d.rule_flag],d.ml_band).to_string())
# ML provider scores at rule-flag-only vs unflagged malicious: isolation forest baseline
b=d[d.label==0]
print("\nbenign IF anomaly score mean/min/max:", b["s_isolation-forest"].mean().round(3), b["s_isolation-forest"].min().round(3), b["s_isolation-forest"].max().round(3))
# maximum fused reachable w/o rule when IF at baseline .5 and RF/XGB =1
print("max ML-only fused if RF=XGB=1, IF=0.5, rule=0:", round((.15*0+.10*.5+.35+.25)/1.0,3))
d.drop(columns=[c for c in d.columns if c.startswith("_p_")]).to_csv(OUT/"data"/"fusion_decomposition.csv", index=False)
