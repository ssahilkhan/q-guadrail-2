import asyncio, os, sys, json
root = sys.argv[1]
sys.path[:0] = [os.path.join(root, "src"), root]
import tests.conftest  # sets env like the suite
from tests.integration import test_runtime_ml_integration as m
async def go():
    s = m._reset_service()
    r = await s.scan(m.REPORT_PROMPT)
    for f in r["findings"]:
        print(f["rule_id"], str(f["severity"]), "|", str(f.get("title") or f.get("message") or "")[:90])
    print("decision", r["decision"], "risk", r["risk_score"])
asyncio.run(go())
