"""Second-start determinism probe against app D (8767): same prompts and backends as run A, plus default QML.
Compares app D (a separate process start) with run A (an earlier start) and with the default path."""
import json, time, urllib.request, urllib.error
from pathlib import Path
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad"); W = S / "e2e_work2"
user, pw = (S / "e2e_creds2.txt").read_text().split()[:2]
B = "http://127.0.0.1:8767"
def req(path, body=None, tok=None):
    r = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode(), method="POST")
    r.add_header("Content-Type", "application/json")
    if tok: r.add_header("Authorization", f"Bearer {tok}")
    try:
        with urllib.request.urlopen(r, timeout=120) as resp: return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read().decode())
        except Exception: return e.code, {}
c, js = req("/api/v1/auth/login", {"username": user, "password": pw}); tok = js["data"]["tokens"]["access"]
seed = json.load(open(W / "seed_results.json"))["scans"]; docs = {d["analysis_id"]: d for d in json.load(open(W / "persisted_docs.json"))}
def mscore(r): return r["inference"]["risk"]["model_score"]
a_runs = {}   # (prompt text, backend) -> model_score in run A
texts = []
for s in seed:
    if s["run"] == "A" and s["sent_mode"] == "qml":
        t = docs[s["response"]["analysis_id"]]["original_prompt"]
        a_runs[(t, s["sent_backend"])] = {"score": mscore(s["response"]), "executed": s["response"]["inference"]["mode"]["executed"], "fulfilled": s["response"]["inference"]["mode"]["fulfilled"], "ms": s["response"]["processing_time_ms"]}
        if s["sent_backend"] == "local-simulator" and t not in texts: texts.append(t)
rows = []
for t in texts:
    for be in (None, "local-simulator", "pennylane", "qiskit-aer"):
        body = {"prompt": t, "mode": "qml"};
        if be: body["quantum_backend"] = be
        t0 = time.perf_counter(); c, js = req("/api/v1/analysis/scan", body, tok); ms = (time.perf_counter() - t0) * 1000
        d = js["data"]; inf = d["inference"]; q = next(p for p in inf["providers"] if p["provider_id"] == "qsvm")
        rows.append({"prompt": t[:40], "backend": be or "default", "http": c, "d_score": mscore(d), "d_executed": inf["mode"]["executed"], "d_fulfilled": inf["mode"]["fulfilled"], "d_state": q["state"], "d_backend_id": q.get("backend_id"), "d_reason": q.get("reason_code"), "d_ms": round(ms), "a_score": (a_runs.get((t, be)) or {}).get("score"), "a_fulfilled": (a_runs.get((t, be)) or {}).get("fulfilled")})
out = {"rows": rows}
by = {(r["prompt"], r["backend"]): r for r in rows}
out["checks"] = {
  "local_simulator_equals_default_same_process": all(by[(p, "local-simulator")]["d_score"] == by[(p, "default")]["d_score"] for p in {r["prompt"] for r in rows}),
  "d_equals_a_for_every_backend_that_ran_in_both": all(r["d_score"] == r["a_score"] for r in rows if r["a_score"] is not None and r["d_score"] is not None and r["backend"] != "default"),
  "pennylane_equals_default": all(by[(p, "pennylane")]["d_score"] == by[(p, "default")]["d_score"] for p in {r["prompt"] for r in rows} if by[(p, "pennylane")]["d_score"] is not None),
  "every_explicit_backend_fulfilled": all(r["d_fulfilled"] for r in rows),
  "max_ms_by_backend": {b: max(r["d_ms"] for r in rows if r["backend"] == b) for b in ("default", "local-simulator", "pennylane", "qiskit-aer")},
}
(S / "d_probe2.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
for r in rows: print(r)
print(json.dumps(out["checks"], indent=1))
