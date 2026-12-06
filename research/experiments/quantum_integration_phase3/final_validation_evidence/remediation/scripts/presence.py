import subprocess,sys
C=r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"
def git(*a,cwd=C):
    return subprocess.run(["git",*a],cwd=cwd,capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
src=sys.argv[1]; commit=sys.argv[2]
files=[f for f in git("diff-tree","--no-commit-id","--name-only","-r",commit,cwd=src).split() if f]
for f in files:
    d=git("diff",commit+"^",commit,"--",f,cwd=src)
    added=[l[1:] for l in d.splitlines() if l.startswith("+") and not l.startswith("+++") and l[1:].strip()]
    try: head=subprocess.run(["git","show","bd00869:"+f],cwd=C,capture_output=True,text=True,encoding="utf-8",errors="replace").stdout
    except Exception: head=""
    try: wt=open(C+"\\"+f.replace("/","\\"),encoding="utf-8",errors="replace").read()
    except Exception: wt=""
    hs=set(l.strip() for l in head.splitlines()); ws=set(l.strip() for l in wt.splitlines())
    n=len(added)
    if n==0: print(f"{f}: no added lines"); continue
    ph=sum(1 for l in added if l.strip() in hs); pw=sum(1 for l in added if l.strip() in ws)
    print(f"{f}: added={n} present_in_candidate_HEAD={ph} ({100*ph//n}%) present_in_candidate_worktree={pw} ({100*pw//n}%)")
