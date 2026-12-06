"""Run the targeted O-A / integration validation suite inside a given tree with a given interpreter's pytest."""
import os, subprocess, sys
from pathlib import Path
tree = Path(sys.argv[1]); out = Path(sys.argv[2]); extra_paths = sys.argv[3] if len(sys.argv) > 3 else "src"
want = ["tests"]
sel = [p for p in want if (tree / p).exists()]; missing = [p for p in want if not (tree / p).exists()]
env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
env.update({"PYTHONPATH": os.pathsep.join(str(tree / x) if x != "." else str(tree) for x in extra_paths.split(",")), "MONGODB_URL": "mongodb://localhost:27017",
            "MONGODB_DATABASE": "q_guardian_test", "SECRET_KEY": "test-secret-key-for-ci-only", "PYTHONDONTWRITEBYTECODE": "1"})
if len(sys.argv) > 4: env["PATH"] = sys.argv[4] + os.pathsep + env["PATH"]
cmd = [os.environ["PYEXE"], "-m", "pytest", *sel, "-p", "no:cacheprovider", "-q", "--no-header", "-rfs", "--tb=line"]
with open(out, "w", encoding="utf-8") as f:
    f.write(f"tree={tree}\nselected={len(sel)} missing={missing}\n"); f.flush()
    r = subprocess.run(cmd, cwd=tree, env=env, stdout=f, stderr=subprocess.STDOUT)
    f.write(f"\nEXIT {r.returncode}\n")
print("done", r.returncode)
