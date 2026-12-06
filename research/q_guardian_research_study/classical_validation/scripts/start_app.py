"""Start an isolated Q-Guardian API instance from the read-only snapshot.

    python start_app.py <tag> <port> <mongo_db_name> <artifacts_dir>

* code: the `git archive e56cb6d` snapshot (scratchpad/snap_cv); the project worktrees are never imported.
* credentials: random throwaway admin user created at start, written to scratchpad/creds_<tag>.json (never to the experiment dir).
* database: a new, throwaway MongoDB database name (dropped at cleanup).
* artifacts_dir: directory handed to QGUARDIAN_ARTIFACTS_DIR (the bundle is expected at <dir>/artifacts/training_xgboost_fix/model).
"""

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

import bcrypt

tag, port, dbname, art = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
SP = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad")
APP = Path((SP / "cv_snap.txt").read_text().strip())
OUT = Path((SP / "cv_dir.txt").read_text().strip())
pw = secrets.token_urlsafe(18)
auth = {"cvadmin": {"password_hash": bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=10)).decode(), "roles": ["admin"]}}
(SP / f"creds_{tag}.json").write_text(json.dumps({"cvadmin": pw}))
env = os.environ.copy()
env.update({"PYTHONPATH": str(APP / "src"), "AUTH_USERS": json.dumps(auth), "SECRET_KEY": secrets.token_urlsafe(48), "MONGODB_URL": "mongodb://localhost:27017",
            "MONGODB_DATABASE": dbname, "AUTHZ_MODE": "enforce", "ENVIRONMENT": "development", "QGUARDIAN_ARTIFACTS_DIR": art})
(OUT / "raw").mkdir(exist_ok=True)
out = open(OUT / "raw" / f"server_{tag}_stdout.log", "w")
err = open(OUT / "raw" / f"server_{tag}_stderr.log", "w")
p = subprocess.Popen([r"C:\Python314\python.exe", "-m", "uvicorn", "q_guardian.main:app", "--host", "127.0.0.1", "--port", str(port), "--no-proxy-headers"],
                     cwd=str(APP), env=env, stdout=out, stderr=err, creationflags=0x00000008 | 0x00000200)
(SP / f"server_{tag}.pid").write_text(str(p.pid))
print("started", tag, "pid", p.pid, "port", port, "db", dbname)
