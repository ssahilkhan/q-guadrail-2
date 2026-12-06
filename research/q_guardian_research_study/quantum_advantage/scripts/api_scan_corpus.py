"""Submit every corpus prompt to the live Q-Guardian API (POST /api/v1/analysis/scan) and record the response.

Usage: api_scan_corpus.py <corpus.csv> <out.jsonl> [base_url] [creds.json]
Only fields the existing API exposes are recorded. Nothing is inferred for fields it does not expose.
Credentials are read from a scratch file and never written to the output.
"""

import csv
import json
import sys
import time
from pathlib import Path

import httpx

corpus, out = Path(sys.argv[1]), Path(sys.argv[2])
base = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8985"
creds = json.loads(Path(sys.argv[4] if len(sys.argv) > 4 else r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad\creds_qa.json").read_text())
c = httpx.Client(base_url=base, timeout=120)


def login():
    r = c.post("/api/v1/auth/login", json={"username": "qaadmin", "password": creds["qaadmin"]})
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["data"]["tokens"]["access"]}


H = login()
done = set()
if out.exists():
    done = {json.loads(line)["id"] for line in out.read_text(encoding="utf-8").splitlines() if line.strip()}
rows = list(csv.DictReader(corpus.open(encoding="utf-8")))
n = 0
with out.open("a", encoding="utf-8") as fh:
    for row in rows:
        if row["id"] in done:
            continue
        t0 = time.perf_counter()
        status, body, err = None, None, None
        for attempt in range(3):
            try:
                r = c.post("/api/v1/analysis/scan", json={"prompt": row["prompt"]}, headers=H)
                status = r.status_code
                if status == 401:
                    H = login()
                    continue
                if status == 429:
                    time.sleep(5)
                    continue
                body = r.json() if status == 200 else None
                err = None if status == 200 else r.text[:200]
                break
            except Exception as exc:  # noqa: BLE001
                err = f"{type(exc).__name__}: {exc}"[:200]
        wall_ms = (time.perf_counter() - t0) * 1000
        rec = {"id": row["id"], "http_status": status, "wall_ms": round(wall_ms, 2), "error": err}
        if body:
            d = body["data"]
            p = d["payload"]
            md = p.get("metadata", {})
            det = (md.get("ml_detectors") or {}).get("hybrid-evaluator", {})
            rec.update({
                "decision": d["decision"], "risk_score": d["risk_score"], "is_valid": d["is_valid"],
                "finding_count": d["finding_count"], "processing_time_ms": d["processing_time_ms"],
                "ml_status": det.get("status"), "ml_fused_score": det.get("fused_score"), "ml_threshold": det.get("threshold"),
                "per_provider_scores": det.get("per_provider_scores"), "providers": det.get("providers"),
                "excluded_providers": det.get("excluded_providers"), "rule_findings_count": md.get("rule_findings_count"),
                "rule_ids": [f["rule_id"] for f in p.get("findings", []) if f.get("rule_id") != "hybrid-evaluator"],
            })
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fh.flush()
        n += 1
print("submitted", n, "prompts")
