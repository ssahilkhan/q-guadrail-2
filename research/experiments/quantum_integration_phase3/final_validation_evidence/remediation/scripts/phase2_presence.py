import subprocess, json
from pathlib import Path
P2=Path(r"D:\Projects\Quantum\Q_Gaudrail_phase2"); C=Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate")
d=json.load(open("outside_work.json"))["Q_Gaudrail_phase2"]["rows"]
res=[]
for st,p,cl,sz in d:
    if not cl.startswith("DIFFERS"): continue
    diff=subprocess.run(["git","diff","HEAD","--",p],cwd=P2,capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
    added=[l[1:].strip() for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++") and l[1:].strip()]
    removed=[l[1:].strip() for l in diff.splitlines() if l.startswith("-") and not l.startswith("---") and l[1:].strip()]
    try: cw=set(l.strip() for l in (C/p).read_text(encoding="utf-8",errors="replace").splitlines())
    except Exception: cw=set()
    n=len(added); pr=sum(1 for l in added if l in cw)
    res.append((p,n,pr,len(removed)))
tot=sum(r[1] for r in res); pt=sum(r[2] for r in res)
print("DIFFERS files:",len(res),"added lines:",tot,"present in candidate:",pt,f"({100*pt//max(tot,1)}%)")
full=[r for r in res if r[1]==0 or r[2]/r[1]>=0.95]; part=[r for r in res if r[1] and r[2]/r[1]<0.95]
print("files >=95% present:",len(full),"| files <95% present:",len(part))
print("-- least-ported (by missing added lines):")
for p,n,pr,rm in sorted(part,key=lambda r:r[2]-r[1])[:40]: print(f"  missing {n-pr:>4} of {n:>4} added  {p}")
json.dump(res,open("phase2_presence.json","w"))
