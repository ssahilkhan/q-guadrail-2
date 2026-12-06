import asyncio, hashlib, json, sys
from pathlib import Path
ROOT=Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from scripts.qa.campaign.run_campaign import load_set
from q_guardian.evaluation.pipeline import HybridEvaluator
out={}
tot=0; att=0
for s in ("jackhhao-train","deepset-train","own-dev"):
    items=load_set(s); a=sum(1 for i in items if i["expected"]=="attack"); out[s]={"rows":len(items),"attacks":a}; tot+=len(items); att+=a
out["pool"]={"rows":tot,"attacks":att,"attack_fraction":round(att/tot,4)}
base=HybridEvaluator.load_state(ROOT/"artifacts"/"campaign_model_v2"/"model", require_integrity=True)
p3=HybridEvaluator.load_state(ROOT/"artifacts"/"quantum_model_v2_phase3"/"model", require_integrity=True)
out["campaign_providers"]=base.provider_ids(); out["campaign_quantum_status"]=getattr(base,"quantum_status",None)
cls={"rule-engine","isolation-forest","random-forest","xgboost"}
texts=[i["payload"] for s in ("jackhhao-test","deepset-test","own-test") for i in load_set(s)][::8]
async def go():
    mx=0; n=0
    for t in texts:
        a,_,_=await base.score_text_inference(t,None); b,_,_=await p3.score_text_inference(t,cls)
        mx=max(mx,abs(a["fusion"]-b["fusion"])); n+=1
    return mx,n
mx,n=asyncio.run(go()); out["classical_lineage_vs_phase3_classical_component"]={"prompts":n,"max_abs_diff":mx}
for k in ("hybrid_evaluator.joblib","params.json"):
    out[k]=hashlib.sha256((ROOT/"artifacts"/"campaign_model_v2"/"model"/k).read_bytes()).hexdigest()
json.dump(out,open(r"C:/Users/hp/AppData/Local/Temp/claude/s/075961589010/scratchpad/campaign_provenance.json","w"),indent=1)
print(json.dumps(out,indent=1))
