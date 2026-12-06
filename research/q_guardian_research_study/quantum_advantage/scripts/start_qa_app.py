import json, os, secrets, subprocess
from pathlib import Path
import bcrypt
SP = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad")
APP = SP / "qa_snap"
RD = Path((SP / "qa_research_dir.txt").read_text().strip())
PORT = 8985
users = {"qaadmin": ["admin"], "qaanalyst": ["analyst"]}
creds, auth = {}, {}
for u, roles in users.items():
    pw = secrets.token_urlsafe(18); creds[u] = pw
    auth[u] = {"password_hash": bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=10)).decode(), "roles": roles}
(SP / "creds_qa.json").write_text(json.dumps(creds))
env = os.environ.copy()
env.update({"PYTHONPATH": str(APP / "src"), "AUTH_USERS": json.dumps(auth), "SECRET_KEY": secrets.token_urlsafe(48),
            "MONGODB_URL": "mongodb://localhost:27017", "MONGODB_DATABASE": "q_guardian_qa_live", "AUTHZ_MODE": "enforce",
            "ENVIRONMENT": "development", "QGUARDIAN_ARTIFACTS_DIR": str(APP / "art")})
(RD / "raw").mkdir(exist_ok=True)
out = open(RD / "raw" / "server_stdout.log", "w"); err = open(RD / "raw" / "server_stderr.log", "w")
p = subprocess.Popen([r"C:\Python314\python.exe", "-m", "uvicorn", "q_guardian.main:app", "--host", "127.0.0.1", "--port", str(PORT), "--no-proxy-headers"],
                     cwd=str(APP), env=env, stdout=out, stderr=err, creationflags=0x00000008 | 0x00000200)
(SP / "server_qa.pid").write_text(str(p.pid)); print("started pid", p.pid)
