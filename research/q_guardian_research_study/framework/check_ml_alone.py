"""Direct check: does adding the ML finding ever turn a rules-only ALLOW/WARN into REVIEW/BLOCK? Uses the real decision engine via qg_adapter on all E2 test rows."""
import glob, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pandas as pd
import qg_adapter as qg
ROOT = Path(__file__).resolve().parents[1]
S = pd.concat([pd.read_parquet(f) for f in glob.glob(str(ROOT / "runs/*E2_scores_seed*/scores.parquet"))])
S = S[(S.split == "test") & (S.scheme == "lodo")]
C = pd.read_parquet(ROOT / "data/rule_sev_counts.parquet").set_index("id")
n = {"rows": 0, "no_rule_hit_rows": 0, "ml_alone_review_block": 0, "rules_allow_to_review_block": 0, "rules_nonblock_to_block": 0, "ml_finding_rows": 0}
for i, f in zip(S.id, S.fusion):
    c = tuple(int(x) for x in C.loc[i, ["crit", "high", "med", "low", "info"]]); r = qg.decide_counts(c, None); h = qg.decide_counts(c, qg.ml_severity(f))
    n["rows"] += 1; n["ml_finding_rows"] += qg.ml_severity(f) is not None
    if sum(c[:4]) == 0:
        n["no_rule_hit_rows"] += 1; n["ml_alone_review_block"] += h in ("review", "block")
    n["rules_allow_to_review_block"] += (r not in ("review", "block")) and h in ("review", "block")
    n["rules_nonblock_to_block"] += r != "block" and h == "block"
print(n)
