import subprocess, hashlib, json, os
from pathlib import Path
Q = Path(r"D:\Projects\Quantum"); CAND = Q / "Q_Gaudrail_main_candidate"
def run(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""): h.update(ch)
    return h.hexdigest()
def head_blob_sha(path):
    r = subprocess.run(["git", "show", "bd00869:" + path], cwd=CAND, capture_output=True)
    return hashlib.sha256(r.stdout).hexdigest() if r.returncode == 0 else None
out = {}
for w in ["Q_Gaudrail", "Q_Gaudrail_phase2", "Q_Gaudrail_phase2_verification", "Q_Gaudrail_phase3", "Q_Gaudrail_phase3_qv2", "Q_Gaudrail_research_qexp_20261204_111357", "Q_Gaudrail_unified"]:
    wt = Q / w
    raw = subprocess.run(["git", "status", "--porcelain=v1", "-uall", "-z"], cwd=wt, capture_output=True).stdout.decode("utf-8", "replace")
    rows = []
    for rec in raw.split("\0"):
        if len(rec) <= 3: continue
        st, path = rec[:2].strip(), rec[3:]
        p = wt / path
        if not p.is_file(): rows.append((st, path, "deleted-or-dir", 0)); continue
        size = p.stat().st_size; s = sha(p)
        cw = CAND / path
        if cw.is_file() and sha(cw) == s: cls = "same-as-candidate-worktree"
        elif head_blob_sha(path) == s: cls = "same-as-candidate-HEAD"
        elif cw.is_file() or head_blob_sha(path): cls = "DIFFERS-from-candidate"
        else: cls = "ABSENT-from-candidate"
        rows.append((st, path, cls, size))
    from collections import Counter
    c = Counter(r[2] for r in rows)
    out[w] = {"n": len(rows), "classes": dict(c), "rows": rows}
    print(f"{w}: {len(rows)} dirty -> {dict(c)}")
json.dump(out, open("outside_work.json", "w"), indent=1)
