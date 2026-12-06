import json, re, sys
from pathlib import Path
ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate")
import os
inv = json.load(open(sys.argv[1]))
OUT = sys.argv[2]
TERMS = [t.strip().lower() for t in os.environ.get("PRIVATE_TERMS", "").split(",") if t.strip()]  # supplied at run time, never stored in this file
inc = [r for r in inv["rows"] if r["class"] == "INCLUDE"]
pats = {
 "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
 "aws_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
 "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
 "hf_token": re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),
 "slack_token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
 "anthropic_openai_key": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{30,}"),
 "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
 "bcrypt_hash": re.compile(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{50,}"),
 "mongo_uri_with_creds": re.compile(r"mongodb(?:\+srv)?://[^/\s:@'\"]+:[^@\s'\"]+@"),
 "email": re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.|users\.noreply|localhost)[A-Za-z0-9-]+\.[A-Za-z]{2,}"),
 "local_user_path_INFO": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[A-Za-z0-9_.-]+"),
 "assignment_secret": re.compile(r"(?i)\b(secret_key|api[_-]?key|password|passwd|token)\b\s*[:=]\s*['\"][A-Za-z0-9+/=_-]{16,}['\"]"),
}
BIN = {".joblib", ".png", ".jpg", ".gif", ".ico", ".woff", ".woff2", ".pkl", ".npy", ".npz", ".pdf"}
hits, scanned, skipped = [], 0, []
for r in inc:
    p = ROOT / r["path"]
    if not p.is_file(): continue
    if p.suffix.lower() in BIN:
        skipped.append(r["path"])
        if TERMS and p.suffix.lower() != ".joblib":
            raw = p.read_bytes().lower()
            for t in TERMS:
                if t.encode() in raw: hits.append({"file": r["path"], "line": 0, "pattern": "private_term_in_binary", "match_len": len(t), "sample": "***"})
        continue
    try: txt = p.read_text(encoding="utf-8", errors="strict")
    except Exception: skipped.append(r["path"] + " (non-utf8)"); continue
    scanned += 1
    low = txt.lower()
    for t in TERMS:
        if t in low: hits.append({"file": r["path"], "line": low.count("\n", 0, low.index(t)) + 1, "pattern": "private_term", "match_len": len(t), "sample": "***"})
    for name, rx in pats.items():
        for m in rx.finditer(txt):
            line = txt.count("\n", 0, m.start()) + 1
            hits.append({"file": r["path"], "line": line, "pattern": name, "match_len": len(m.group(0)), "sample": m.group(0)[:6] + "…"})
out = {"private_terms_checked": len(TERMS), "files_in_include": len(inc), "text_files_scanned": scanned, "binary_or_skipped": skipped, "hits": hits}
Path(OUT).write_text(json.dumps(out, indent=1), encoding="utf-8")
print("include:", len(inc), "scanned:", scanned, "skipped:", len(skipped), "hits:", len(hits))
from collections import Counter
print(Counter((h["file"], h["pattern"]) for h in hits).most_common(40))
