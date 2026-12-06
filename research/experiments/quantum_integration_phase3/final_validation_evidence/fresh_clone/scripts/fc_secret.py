import re, subprocess, sys, os, json, collections
CL = sys.argv[1]
TERMS = [t.strip().lower() for t in os.environ.get("PRIVATE_TERMS", "").split(",") if t.strip()]
B = chr(92)
pats = {
 "private_key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "aws_key": r"\bAKIA[0-9A-Z]{16}\b", "github_token": r"\bgh[pousr]_[A-Za-z0-9]{30,}\b",
 "github_pat_fine": r"\bgithub_pat_[A-Za-z0-9_]{30,}\b", "hf_token": r"\bhf_[A-Za-z0-9]{30,}\b", "slack_token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
 "api_key_shape": r"\bsk-(?:ant-)?[A-Za-z0-9_-]{30,}", "jwt": r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
 "bcrypt_hash": r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{50,}", "mongo_uri_creds": r"mongodb(?:\+srv)?://[^/\s:@'\"]+:[^@\s'\"]+@",
 "email": r"[A-Za-z0-9._%+-]+@(?!example\.|users\.noreply|localhost)[A-Za-z0-9-]+\.[A-Za-z]{2,}",
 "assignment_secret": r"(?i)\b(secret_key|api[_-]?key|password|passwd|token)\b\s*[:=]\s*['\"][A-Za-z0-9+/=_-]{16,}['\"]",
}
rx = {k: re.compile(v) for k, v in pats.items()}
def scan(text, label, out):
    low = text.lower()
    for t in TERMS:
        if t in low: out.append((label, "private_term", "***"))
    for k, r in rx.items():
        for m in r.finditer(text): out.append((label, k, m.group(0)[:4] + "..."))
res = {}
# 1. every tracked text file in the clone
files = subprocess.check_output(["git", "-C", CL, "ls-files", "-z"]).decode("utf-8").split("\0")[:-1]
hits = []; scanned = 0; skipped = 0
for f in files:
    p = os.path.join(CL, f)
    if os.path.getsize(p) > 20_000_000 or f.endswith((".joblib", ".png", ".jpg", ".ico", ".pdf", ".woff", ".woff2", ".gif", ".npy", ".npz", ".pkl")): skipped += 1; continue
    try: txt = open(p, encoding="utf-8").read()
    except Exception: skipped += 1; continue
    scanned += 1; scan(txt, f, hits)
res["tracked_tree"] = {"files": len(files), "text_scanned": scanned, "skipped_binary_or_large": skipped, "hits": collections.Counter((h[0], h[1]) for h in hits).most_common(30)}
# 2. history: added lines of every commit reachable from HEAD
h2 = []
log = subprocess.run(["git", "-C", CL, "log", "--all", "-p", "--no-color", "--format=COMMIT %H", "--text", "-U0"], capture_output=True)
txt = log.stdout.decode("utf-8", "replace"); res["history_bytes"] = len(txt)
cur = None; chunk = []
for line in txt.split("\n"):
    if line.startswith("COMMIT "): cur = line[7:19]; continue
    if line.startswith("+") and not line.startswith("+++"): chunk.append((cur, line[1:]))
for c, l in chunk:
    scan(l, c, h2)
res["history_added_lines"] = len(chunk); res["history_hits"] = collections.Counter((h[1]) for h in h2).most_common(); 
res["history_hit_sample"] = [(h[0], h[1], h[2]) for h in h2 if h[1] != "email"][:15]
res["commits"] = subprocess.check_output(["git", "-C", CL, "rev-list", "--all", "--count"]).decode().strip()
print(json.dumps(res, indent=1, default=str)[:4000])
open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(res, indent=1, default=str))
