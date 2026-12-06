import os, sys
from pathlib import Path
SNAP = Path(Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad\cv_snap.txt").read_text().strip())
sys.path.insert(0, str(SNAP / "src")); os.environ.setdefault("SECRET_KEY", "x" * 48)
from q_guardian.security.pipeline import RuleEngine
re_ = RuleEngine()
rules = re_.list_rules()
print(type(rules), len(rules))
for r in rules:
    d = r if isinstance(r, dict) else r.model_dump() if hasattr(r, "model_dump") else vars(r)
    print({k: (v if not isinstance(v, (list, tuple)) else list(v)[:12]) for k, v in d.items() if k in ("rule_id","id","name","severity","category","keywords","patterns","pattern","confidence","enabled")})
