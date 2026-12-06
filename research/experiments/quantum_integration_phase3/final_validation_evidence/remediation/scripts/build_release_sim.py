"""Build a scratch tree = `git archive HEAD` + exactly the INCLUDE files from the inventory. Nothing is staged."""
import hashlib, json, shutil, subprocess, sys, zipfile
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate"); S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad")
dst = S / sys.argv[1]; assert not dst.exists(), "target exists"; dst.mkdir()
zp = S / "head_sim.zip"; subprocess.run(["git", "archive", "--format=zip", "-o", str(zp), "HEAD"], cwd=ROOT, check=True)
with zipfile.ZipFile(zp) as z: z.extractall(dst)
inv = json.load(open(S / "inventory2.json")); n = 0; removed = []
for r in inv["rows"]:
    if r["class"] != "INCLUDE": continue
    s, d = ROOT / r["path"], dst / r["path"]
    if r["status"] == "D": 
        if d.exists(): d.unlink(); removed.append(r["path"])
        continue
    d.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(s, d); n += 1
h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
bad = [r["path"] for r in inv["rows"] if r["class"] == "INCLUDE" and r["status"] != "D" and h(ROOT / r["path"]) != h(dst / r["path"])]
leak = [p for p in (".env.backup", "set", "_tok.txt", "_mint.py", "mongodb_data_27017", "test_mongodb_data", "mongodb_backups") if (dst / p).exists()]
print("overlaid", n, "removed", removed, "hash mismatches", bad, "excluded paths present in sim:", leak)
