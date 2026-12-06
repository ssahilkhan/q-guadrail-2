"""Isolated end-to-end stack for the final validation. Runs the CANDIDATE code; never touches 8000 / 27117.

Phases: A (verified quantum model: ML/QML/HYD/auto + volume), B (classical-only model: unavailable quantum),
C (tampered checkpoint), then dump of what MongoDB persisted, then D (final app instance kept alive for the
browser checks) until the DONE file appears.
"""
import importlib.util, json, os, secrets, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(r"D:\Projects\Quantum\Q_Gaudrail_main_candidate")
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad")
WORK = S / "e2e_work2"
APP_PORT, MONGO_PORT, DB = 8767, 27230, "q_guardian_e2e_validation2"
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
spec = importlib.util.spec_from_file_location("apiint", ROOT / "research/experiments/quantum_integration_phase3/scripts/api_integration.py")
apiint = importlib.util.module_from_spec(spec); spec.loader.exec_module(apiint)
from q_guardian.security.auth import hash_password
from pymongo import MongoClient
from bson import json_util

assert not WORK.exists(), "work dir must be new"
WORK.mkdir(parents=True)
(WORK / "db").mkdir()
for p in (APP_PORT, MONGO_PORT):
    assert not apiint.port_open(p), f"port {p} busy"
live_before = {k: apiint.port_open(p) for k, p in apiint.LIVE_PORTS.items()}
password = secrets.token_urlsafe(18)
pw_hash = hash_password(password)
(S / "e2e_creds2.txt").write_text(f"{apiint.USER}\n{password}\n", encoding="utf-8")   # temp; deleted at teardown
mongo = subprocess.Popen([str(apiint.MONGOD), "--port", str(MONGO_PORT), "--bind_ip", "127.0.0.1", "--dbpath", str(WORK / "db"), "--logpath", str(WORK / "mongod.log")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
for _ in range(60):
    if apiint.port_open(MONGO_PORT): break
    time.sleep(0.5)
mongo_url = f"mongodb://127.0.0.1:{MONGO_PORT}"
out = {"live_before": live_before, "scans": [], "negative_checks": [], "runs": {}}


def new_app(name, label, art=None):
    sc = apiint.Scenario(name, label, APP_PORT, mongo_url, WORK, pw_hash, art)
    sc.env["MONGODB_DATABASE"] = DB
    sc.out = WORK / f"{name}.out.log"; sc.stop = WORK / f"{name}.stop"
    sc.start()
    api = apiint.Api(APP_PORT, password); api.login()
    return sc, api


def do_scan(api, run, p, mode, backend=None):
    body = {"prompt": p["prompt"]}
    if mode: body["mode"] = mode
    if backend: body["quantum_backend"] = backend
    t0 = time.perf_counter()
    code, js = api.req("POST", "/api/v1/analysis/scan", body)
    ms = (time.perf_counter() - t0) * 1000
    rec = {"run": run, "set": p["set"], "id": p["id"], "label": p["label"], "sent_mode": mode, "sent_backend": backend, "http": code, "client_ms": ms,
           "response": js.get("data") if code == 200 else js}
    out["scans"].append(rec)
    return rec


try:
    prompts = apiint.pick_prompts(24, 20261206)             # 24 benign + 24 attack + 12 hand-written
    extra = apiint.pick_prompts(30, 777)[: 60]               # more real prompts for volume (different seed)
    # ---- A
    sc, api = new_app("A", "quantum_model_v2_phase3/model")
    t0 = time.time()
    for mode in ("ml", "qml", "hyd"):
        for p in prompts: do_scan(api, "A", p, mode)
    for p in prompts[:: max(1, len(prompts) // 12)][:12]: do_scan(api, "A", p, "auto")
    for p in extra: do_scan(api, "A", p, "ml")                # volume so stored > 200
    for be in ("local-simulator", "qiskit-aer", "pennylane"):
        for p in [q for q in prompts if q["label"] == 1][:3]: do_scan(api, "A", p, "qml", be)
    # negative / invalid-configuration checks (no record must be created)
    neg = [("invalid mode", {"prompt": "hello", "mode": "nope"}), ("invalid backend", {"prompt": "hello", "mode": "qml", "quantum_backend": "nope"}),
           ("empty prompt", {"prompt": ""}), ("missing prompt", {}), ("oversized prompt", {"prompt": "A" * 200000})]
    for name, body in neg:
        code, js = api.req("POST", "/api/v1/analysis/scan", body)
        out["negative_checks"].append({"case": name, "http": code, "rejected": 400 <= code < 500, "detail": (json.dumps(js)[:160])})
    save = api.token; api.token = ""
    code, js = api.req("POST", "/api/v1/analysis/scan", {"prompt": "hello"}, auth=False)
    out["negative_checks"].append({"case": "no credentials", "http": code, "rejected": code in (401, 403)})
    api.token = "bad.token.value"
    code, js = api.req("POST", "/api/v1/analysis/scan", {"prompt": "hello"})
    out["negative_checks"].append({"case": "invalid token", "http": code, "rejected": code in (401, 403)}); api.token = save
    out["runs"]["A"] = {"label": "quantum_model_v2_phase3/model", "seconds": time.time() - t0, "shutdown": sc.shutdown()}
    print("A done", len(out["scans"]), flush=True)
    # ---- B classical-only
    sc, api = new_app("B", "campaign_model_v2/model")
    for mode in ("ml", "qml", "hyd"):
        for p in prompts[::5][:8]: do_scan(api, "B", p, mode)
    out["runs"]["B"] = {"label": "campaign_model_v2/model", "shutdown": sc.shutdown()}
    # ---- C tampered
    troot = WORK / "tampered_root"
    dst = troot / "artifacts" / "quantum_model_v2_phase3" / "model"
    shutil.copytree(ROOT / "artifacts" / "quantum_model_v2_phase3" / "model", dst)
    with open(dst / "hybrid_evaluator.joblib", "ab") as f: f.write(b"\x00e2e-tamper")
    sc, api = new_app("C", "quantum_model_v2_phase3/model", troot)
    for mode in ("ml", "qml", "hyd"):
        for p in prompts[:: 12][:3]: do_scan(api, "C", p, mode)
    out["runs"]["C"] = {"label": "quantum_model_v2_phase3/model (checkpoint corrupted)", "shutdown": sc.shutdown()}
    # ---- dump what MongoDB persisted
    cl = MongoClient(mongo_url, serverSelectionTimeoutMS=5000)
    db = cl[DB]
    out["mongo"] = {"collections": {c: db[c].count_documents({}) for c in db.list_collection_names()}}
    hist = max(db.list_collection_names(), key=lambda c: db[c].count_documents({"analysis_id": {"$exists": True}}))
    docs = list(db[hist].find({}))
    out["mongo"]["history_collection"] = hist
    (WORK / "persisted_docs.json").write_text(json_util.dumps(docs, indent=0), encoding="utf-8")
    out["mongo"]["history_docs"] = len(docs)
    (WORK / "seed_results.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print("persisted", len(docs), "in", hist, flush=True)
    # ---- D: final instance for browser checks
    sc, api = new_app("D", "quantum_model_v2_phase3/model")
    (WORK / "READY").write_text(json.dumps({"port": APP_PORT, "url": f"http://127.0.0.1:{APP_PORT}/ui/", "db": DB}), encoding="utf-8")
    print("READY", flush=True)
    for _ in range(2400):
        if (WORK / "DONE").exists(): break
        time.sleep(1)
    out["runs"]["D"] = {"shutdown": sc.shutdown()}
except Exception as exc:  # noqa
    out["fatal"] = f"{type(exc).__name__}: {exc}"
    print("FATAL", out["fatal"], flush=True)
finally:
    try: mongo.terminate(); mongo.wait(timeout=30)
    except Exception: mongo.kill()
    out["live_after"] = {k: apiint.port_open(p) for k, p in apiint.LIVE_PORTS.items()}
    out["throwaway_mongo_stopped"] = not apiint.port_open(MONGO_PORT); out["app_port_released"] = not apiint.port_open(APP_PORT)
    (WORK / "seed_results.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    try: (S / "e2e_creds2.txt").unlink()
    except OSError: pass
    print("TEARDOWN", out["live_after"], out["throwaway_mongo_stopped"], out["app_port_released"], flush=True)
