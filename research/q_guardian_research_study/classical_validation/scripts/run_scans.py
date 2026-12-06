"""Submit prompts one at a time to POST /api/v1/analysis/scan and keep the FULL raw response.

    python run_scans.py <input.json> <out.jsonl> <base_url> <creds.json> [repeat]

input.json: list of {"id": ..., "prompt": ...}  (no labels are read or sent).
Each prompt is a separate independent request. Failures are recorded verbatim (status code and body), never replaced.
Credentials come from a scratch file and are not written to the output.
"""

import json
import sys
import time
from pathlib import Path

import httpx

inp, out, base, credf = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4])
repeat = int(sys.argv[5]) if len(sys.argv) > 5 else 1
creds = json.loads(credf.read_text())
user, pw = next(iter(creds.items()))
c = httpx.Client(base_url=base, timeout=180)


def login():
    r = c.post("/api/v1/auth/login", json={"username": user, "password": pw})
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["data"]["tokens"]["access"]}


H = login()
items = json.loads(inp.read_text(encoding="utf-8"))
with out.open("w", encoding="utf-8") as fh:
    for rep in range(repeat):
        for it in items:
            t0 = time.perf_counter()
            status, body, text = None, None, None
            for attempt in range(3):
                try:
                    r = c.post("/api/v1/analysis/scan", json={"prompt": it["prompt"]}, headers=H)
                    status = r.status_code
                    if status == 401:
                        H = login()
                        continue
                    if status == 429:
                        time.sleep(5)
                        continue
                    text = r.text
                    try:
                        body = r.json()
                    except Exception:  # noqa: BLE001
                        body = None
                    break
                except Exception as exc:  # noqa: BLE001
                    text = f"CLIENT_EXCEPTION {type(exc).__name__}: {exc}"[:500]
            rec = {"id": it["id"], "repeat": rep, "http_status": status, "wall_ms": round((time.perf_counter() - t0) * 1000, 2),
                   "prompt_chars": len(it["prompt"]), "response": body, "response_text_if_unparsed": None if body is not None else (text or "")[:1000]}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
print("done", len(items) * repeat, "requests ->", out)
