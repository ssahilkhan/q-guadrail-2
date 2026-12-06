"""Probes against app D (8767): repeatability of explicit local-simulator vs default QML; raw invalid-token / no-token checks."""
import json, urllib.request, urllib.error
from pathlib import Path
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad")
user, pw = (S / "e2e_creds.txt").read_text().split()[:2]
B = "http://127.0.0.1:8767"
def req(path, body=None, tok=None, method="POST"):
    r = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode(), method=method)
    r.add_header("Content-Type", "application/json")
    if tok is not None: r.add_header("Authorization", f"Bearer {tok}")
    try:
        with urllib.request.urlopen(r, timeout=120) as resp: return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read().decode())
        except Exception: return e.code, {}
c, js = req("/api/v1/auth/login", {"username": user, "password": pw}); tok = js["data"]["tokens"]["access"]
out = {}
# raw auth negatives (no auto re-login)
out["no_token"] = req("/api/v1/analysis/scan", {"prompt": "x1"})[0]
out["garbage_token"] = req("/api/v1/analysis/scan", {"prompt": "x1"}, "bad.token.value")[0]
out["malformed_bearer_empty"] = req("/api/v1/analysis/scan", {"prompt": "x1"}, "")[0]
# repeatability
seed = json.load(open(S / "e2e_work" / "seed_results.json"))["scans"]
docs = {d["analysis_id"]: d for d in json.load(open(S / "e2e_work" / "persisted_docs.json"))}
cands = [s for s in seed if s["sent_backend"] == "local-simulator"]
reps = {}
for s in cands[:2]:
    text = docs[s["response"]["analysis_id"]]["original_prompt"]; key = text[:40]
    reps[key] = {"default_qml": [], "local_simulator": []}
    for _ in range(5):
        for lab, body in (("default_qml", {"prompt": text, "mode": "qml"}), ("local_simulator", {"prompt": text, "mode": "qml", "quantum_backend": "local-simulator"})):
            c, js = req("/api/v1/analysis/scan", body, tok)
            reps[key][lab].append(js["data"]["inference"]["risk"]["model_score"] if c == 200 else f"HTTP {c}")
out["repeatability"] = reps
# explicit-unavailable reason codes
text = docs[cands[0]["response"]["analysis_id"]]["original_prompt"]
for be in ("qiskit-aer", "pennylane"):
    c, js = req("/api/v1/analysis/scan", {"prompt": text, "mode": "qml", "quantum_backend": be}, tok)
    inf = js["data"]["inference"]; q = [p for p in inf["providers"] if p["provider_id"] == "qsvm"][0]
    out[f"explicit_{be}"] = {"http": c, "mode": inf["mode"], "qsvm_state": q["state"], "reason_code": q["reason_code"], "reason": q["reason"], "decision": js["data"]["decision"], "risk_score": js["data"]["risk_score"], "ml_status": js["data"]["ml_status"]}
(S / "d_probe.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1, default=str))
