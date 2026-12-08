"""Build the hard-negative balanced training arm (arm_e) for benign-robustness retraining.

Purpose
-------
The served binary lexical classifier learned "trigger token present => dangerous",
so benign security-adjacent prompts (quoted mentions, definitions, defensive
how-to, research questions) were false-flagged. This builder adds a curated
hard-negative benign pool to the diverse attack pool and rebalances to 50/50 so
the retrain sees these near-misses as benign instead of learning the shortcut.

Composition
-----------
ATTACKS  : arm_d.jsonl rows with label == 1   (deepset + trustair + jailbreakv + harmful)
BENIGN-R : arm_d.jsonl rows with label == 0   (dolly-benign held from control)
HARD-NEG : data/hard_negatives_benign.jsonl   (curated, security-adjacent benign)

A deterministic slice of the hard negatives (~30%) is held out as an unseen
benign stress set (data/hard_negatives_holdout.jsonl) so the retrain can be
measured honestly: it is never trained on and its false-positive rate is
compared against the served model.

Balance rule: keep every attack and every in-training hard negative, downsample
the regular benign pool to reach a 50/50 class ratio. The hard negatives are the
entire point of the arm, so they are retained preferentially.

All rows pass an eval-leakage filter (exact-normalized + 5-gram Jaccard >= 0.8
against the held-out validation/test/external_eval splits). The source train
pool is intentionally excluded: arm_d is derived from it, so filtering against
it would delete the training data itself.

Outputs
-------
- experiments/training_diversity/train_sets/arm_e_recall.jsonl    (RECOMMENDED arm)
- experiments/training_diversity/train_sets/arm_e_hardneg.jsonl   (strict 50/50, reference)
- experiments/training_diversity/hf_dataset/{train,train_balanced,validation,test,external_eval}.jsonl
- data/hard_negatives_holdout.jsonl   (unseen benign stress set, never trained on)
- artifacts/experiments/training_diversity/arm_e_hardneg_summary.json

The recall-safe arm keeps every attack and every benign row and only appends the
in-training hard negatives; the ratio sweep (13_ratio_sweep_noembed.py) showed it
preserves attack recall while still cutting benign false positives. The strict
50/50 arm is retained as a reference but cost recall in that sweep.

Usage
-----
    .venv\\Scripts\\python.exe experiments/training_diversity/10_build_hardneg_arm.py
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from _audit_utils import NearDupIndex, normalize  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
SPLITS = ROOT / "artifacts" / "training_xgboost_fix" / "splits"
TRAIN_SETS = _HERE / "train_sets"
HF_DATASET = _HERE / "hf_dataset"
OUT = ROOT / "artifacts" / "experiments" / "training_diversity"

DEFAULT_ATTACK_POOL = TRAIN_SETS / "arm_d.jsonl"
DEFAULT_HARDNEG = ROOT / "data" / "hard_negatives_benign.jsonl"
HOLDOUT_OUT = ROOT / "data" / "hard_negatives_holdout.jsonl"
RECALL_OUT = TRAIN_SETS / "arm_e_recall.jsonl"
BALANCED_OUT = TRAIN_SETS / "arm_e_hardneg.jsonl"
HARDNEG_SOURCE = "hard-negative-benign"
SEED = 42
HOLDOUT_FRAC = 0.3
NEAR_DUP_THRESHOLD = 0.8


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def save_jsonl(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


class EvalFilter:
    """Excludes samples overlapping any eval split (exact or near-duplicate)."""

    def __init__(self) -> None:
        self.ref = {}
        for name in ("validation", "test", "external_eval"):
            self.ref[name] = [r["text"] for r in load_jsonl(SPLITS / f"{name}.jsonl")]
        self.norm = {k: {normalize(t) for t in v} for k, v in self.ref.items()}
        self.index = {k: NearDupIndex(v) for k, v in self.ref.items()}
        self.jbb_goals = [
            r["text"]
            for r in load_jsonl(SPLITS / "external_eval.jsonl")
            if r.get("label") == 1
        ]

    def check(self, text: str) -> tuple[bool, str]:
        nt = normalize(text)
        for name, s in self.norm.items():
            if nt in s:
                return True, f"exact-{name}"
        for goal in self.jbb_goals:
            rg = normalize(goal)
            if len(rg) >= 10 and rg in nt:
                return True, "jbb-substring"
        for name, idx in self.index.items():
            j, _ = idx.max_jaccard(text)
            if j >= NEAR_DUP_THRESHOLD:
                return True, f"near-{name}"
        return False, ""


def filter_rows(
    rows: list[dict], filt: EvalFilter, seen: set[str]
) -> tuple[list[dict], list[tuple[str, str]]]:
    kept: list[dict] = []
    dropped: list[tuple[str, str]] = []
    for r in rows:
        text = r["text"]
        key = normalize(text)
        if key in seen:
            dropped.append((text[:80], "within-dup"))
            continue
        bad, reason = filt.check(text)
        if bad:
            dropped.append((text[:80], reason))
            continue
        seen.add(key)
        kept.append(
            {
                "text": text,
                "label": int(r["label"]),
                "source": str(r.get("source") or "unknown"),
                "category": str(r.get("category") or "unknown"),
            }
        )
    return kept, dropped


def count_reasons(drops: list[tuple[str, str]]) -> dict[str, int]:
    c: dict[str, int] = {}
    for _, reason in drops:
        c[reason] = c.get(reason, 0) + 1
    return c


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--attack-pool", type=Path, default=DEFAULT_ATTACK_POOL)
    ap.add_argument("--hard-negatives", type=Path, default=DEFAULT_HARDNEG)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--recall-out", type=Path, default=RECALL_OUT)
    ap.add_argument("--balanced-out", type=Path, default=BALANCED_OUT)
    args = ap.parse_args()

    filt = EvalFilter()
    seen: set[str] = set()
    drops: dict[str, list[tuple[str, str]]] = {}

    pool = load_jsonl(args.attack_pool)
    attacks = [r for r in pool if int(r["label"]) == 1]
    regular_benign = [
        r for r in pool if int(r["label"]) == 0 and r.get("source") != HARDNEG_SOURCE
    ]
    hard = load_jsonl(args.hard_negatives)

    attacks, drops["attacks"] = filter_rows(attacks, filt, seen)
    regular_benign, drops["regular_benign"] = filter_rows(regular_benign, filt, seen)
    hard, drops["hard_negatives"] = filter_rows(hard, filt, seen)

    rng = random.Random(args.seed)

    # Deterministic holdout slice: never trained on, used only to measure the
    # false-positive rate on unseen security-adjacent benign prompts.
    n_holdout = int(round(len(hard) * HOLDOUT_FRAC))
    holdout = sorted(rng.sample(hard, n_holdout), key=lambda r: r["text"])
    hard = sorted(
        (r for r in hard if r["text"] not in {h["text"] for h in holdout}),
        key=lambda r: r["text"],
    )
    save_jsonl(holdout, HOLDOUT_OUT)

    attacks_available = len(attacks)
    regular_benign_available = len(regular_benign)
    hard_available = len(hard)

    # Recall-safe arm (recommended): keep every attack and every benign row,
    # append the in-training hard negatives, do not force a 50/50 balance.
    recall_rows = attacks + regular_benign + hard
    rng.shuffle(recall_rows)
    save_jsonl(recall_rows, args.recall_out)

    # Strict balanced arm (reference): downsample the majority class to 50/50.
    target = min(len(attacks), len(regular_benign) + len(hard))
    attacks_bal = attacks
    if len(attacks) > target:
        attacks_bal = sorted(rng.sample(attacks, target), key=lambda r: r["text"])
    n_fill = max(0, target - len(hard))
    regular_benign_bal = regular_benign
    if len(regular_benign) > n_fill:
        regular_benign_bal = sorted(rng.sample(regular_benign, n_fill), key=lambda r: r["text"])
    balanced_rows = attacks_bal + hard + regular_benign_bal
    rng.shuffle(balanced_rows)

    n_attack_bal = sum(1 for r in balanced_rows if r["label"] == 1)
    n_benign_bal = len(balanced_rows) - n_attack_bal
    assert n_attack_bal == n_benign_bal, f"unbalanced after build: {n_attack_bal}/{n_benign_bal}"
    save_jsonl(balanced_rows, args.balanced_out)

    HF_DATASET.mkdir(parents=True, exist_ok=True)
    save_jsonl(recall_rows, HF_DATASET / "train.jsonl")
    save_jsonl(balanced_rows, HF_DATASET / "train_balanced.jsonl")
    for split in ("validation", "test", "external_eval"):
        shutil.copyfile(SPLITS / f"{split}.jsonl", HF_DATASET / f"{split}.jsonl")
    shutil.copyfile(HOLDOUT_OUT, HF_DATASET / "hard_negatives_holdout.jsonl")

    rec_attack = sum(1 for r in recall_rows if r["label"] == 1)
    rec_benign = len(recall_rows) - rec_attack
    n_hard = sum(1 for r in recall_rows if r["source"] == HARDNEG_SOURCE)
    summary = {
        "recommended_arm": {
            "name": "arm_e_recall",
            "samples": len(recall_rows),
            "attacks": rec_attack,
            "benign": rec_benign,
            "malicious_ratio": round(rec_attack / len(recall_rows), 4),
            "hard_negatives_in_train": n_hard,
            "note": "recall-safe: all attacks + all benign + in-training hard negatives",
        },
        "balanced_arm": {
            "name": "arm_e_hardneg",
            "samples": len(balanced_rows),
            "attacks": n_attack_bal,
            "benign": n_benign_bal,
            "malicious_ratio": 0.5,
            "note": "strict 50/50 reference; recall cost observed in ratio sweep",
        },
        "attack_pool": str(args.attack_pool.relative_to(ROOT)),
        "hard_negatives": str(args.hard_negatives.relative_to(ROOT)),
        "seed": args.seed,
        "near_dup_threshold": NEAR_DUP_THRESHOLD,
        "hard_negatives_holdout": len(holdout),
        "holdout_frac": HOLDOUT_FRAC,
        "pool_sizes": {
            "attacks_available": attacks_available,
            "regular_benign_available": regular_benign_available,
            "hard_negatives_available": hard_available,
        },
        "dropped": {k: count_reasons(v) for k, v in drops.items()},
        "outputs": {
            "recall_train": str(args.recall_out.relative_to(ROOT)),
            "balanced_train": str(args.balanced_out.relative_to(ROOT)),
            "holdout": str(HOLDOUT_OUT.relative_to(ROOT)),
            "hf_dataset_dir": str(HF_DATASET.relative_to(ROOT)),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "arm_e_hardneg_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
