import json, re
from pathlib import Path
from pymongo import MongoClient
S = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\075961589010\scratchpad")
col = MongoClient("mongodb://127.0.0.1:27230", serverSelectionTimeoutMS=5000)["q_guardian_e2e_validation"]["analysis_history"]
picks = json.load(open(S / "detail_picks.json")); rows = []; allok = True
LBL = {"allow": "Allowed", "warn": "Warning", "review": "Review", "block": "Blocked"}
MODE = {"ml": "ML (classical providers only)", "qml": "QML (quantum provider only)", "hyd": "HYD", "auto": "AUTO"}
def field(t, name, nxt=1):
    m = re.search(r"(?m)^" + re.escape(name) + r"\n(.+)$", t); return m.group(1).strip() if m else None
for k, aid in picks.items():
    t = json.loads((S / "ui_detail" / f"{k}.raw").read_text(encoding="utf-8"))
    d = col.find_one({"analysis_id": aid}); inf = d["inference"]; m = inf["mode"]
    q = next((p for p in inf["providers"] if p["provider_id"] == "qsvm"), {})
    chk = []
    def c(name, ui, exp, ok=None):
        global allok
        ok = (ui == exp) if ok is None else ok
        chk.append({"field": name, "ui": ui, "db": exp, "ok": bool(ok)}); allok &= bool(ok)
    c("decision", field(t, "DECISION"), LBL[d["decision"]])
    rs = re.search(r"Risk score — (\d+)%", t); c("risk score %", rs and int(rs.group(1)), round(d["risk_score"] * 100), rs and int(rs.group(1)) == round(d["risk_score"] * 100))
    pt = field(t, "PROCESSING TIME"); c("processing time", pt, f"{d['processing_time_ms']:.2f} ms".replace(".00 ms", ".00 ms"), pt and abs(float(pt.split()[0]) - d["processing_time_ms"]) < 0.006)
    c("findings", field(t, "FINDINGS"), str(len(d["findings"])))
    dr = field(t, "DECISION RISK"); c("decision risk", dr, f"{d['risk_score']:.4f}", dr and dr.startswith(f"{d['risk_score']:.4f}"))
    ms = field(t, "MODEL SCORE"); mv = inf["risk"]["model_score"]
    c("model score", ms, None if mv is None else f"{mv:.4f}", (ms is None or ms.startswith("—") or ms.startswith("n/a")) if mv is None else bool(ms and ms.startswith(f"{mv:.4f}")))
    rq = field(t, "REQUEST FULFILLED"); c("request fulfilled", rq, "yes" if m["fulfilled"] else "no")
    st = field(t, "STATUS"); c("ml status", st, d["detection"]["ml_status"])
    qb = field(t, "QUANTUM BACKEND THAT RAN"); expb = q.get("backend_id") if q.get("contributed") else None
    c("quantum backend that ran", qb, expb, (expb is None and (qb is None or qb.lower().startswith(("none", "—", "n/a", "not", "no quantum provider")))) or (expb == "local-simulator" and bool(qb) and "Local simulator" in qb and "not quantum hardware" in qb))
    em = field(t, "EXECUTED MODE"); c("executed mode (non-null)", em, m["executed"], (m["executed"] is None and (em is None or "none" in em.lower() or "not" in em.lower() or em.startswith("—"))) or (m["executed"] and em and em.lower().startswith(m["executed"] if m["executed"] != "hyd" else "hyd")) )
    rows.append({"case": k, "id": aid, "requested": m["requested"], "executed": m["executed"], "fulfilled": m["fulfilled"], "checks": chk, "all_ok": all(x["ok"] for x in chk)})
(S / "ui_detail_compare.json").write_text(json.dumps(rows, indent=1, default=str), encoding="utf-8")
for r in rows:
    bad = [x for x in r["checks"] if not x["ok"]]
    print(f"{r['case']:<26} req={r['requested']:<4} exec={str(r['executed']):<5} fulfilled={r['fulfilled']!s:<5} checks={len(r['checks'])} {'OK' if r['all_ok'] else 'MISMATCH ' + json.dumps(bad, ensure_ascii=True)}")
print("ALL OK" if allok else "SOME MISMATCH")
