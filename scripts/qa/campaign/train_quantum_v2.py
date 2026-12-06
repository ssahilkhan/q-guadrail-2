"""Train ``quantum_model_v2``: train-only per-feature preprocessing + stratified QSVM + calibration.

Writes ONLY into a new directory (default ``artifacts/quantum_model_v2``) and refuses to run if it
already holds anything, so ``quantum_model_v1`` / ``campaign_model_v2`` can never be overwritten.

Data hygiene
------------
* Training pool: ``jackhhao-train`` + ``deepset-train`` + ``own-dev`` (the same pool as v1 and the
  classical baseline). The evaluation sets (``*-test``) are never read here.
* The pool is split once, stratified by (source, label), seed 42: fit 70 % / validation 15 % /
  calibration 15 %. The QSVM trains on a stratified subset of the *fit* rows only; the validation
  rows chose the hyper-parameters (``ablation_validation.py``); the calibration rows fit Platt
  scaling. The classical models see every pool row, exactly as in the baseline, so the only
  component that differs between the classical baseline and the hybrid is the quantum provider.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as md
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.preprocessing import exact_product_kernel  # noqa: E402
from scripts.qa.campaign.run_campaign import load_set  # noqa: E402

TRAIN_SETS = ("jackhhao-train", "deepset-train", "own-dev")
DEPENDENCIES = (
    "qiskit",
    "qiskit-aer",
    "pennylane",
    "scikit-learn",
    "xgboost",
    "numpy",
    "scipy",
    "joblib",
    "pydantic",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=ROOT / "artifacts" / "quantum_model_v2")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--shots", type=int, default=2048)
    ap.add_argument("--qubits", type=int, default=5)
    ap.add_argument("--squash-width", type=float, default=3.0)
    ap.add_argument("--c", type=float, default=10.0)
    ap.add_argument("--quantum-rows", type=int, default=600)
    args = ap.parse_args()

    out = args.out_dir.resolve()
    if out.exists() and any(out.iterdir()):
        print(f"REFUSING: {out} already exists and is not empty. Nothing was written.")
        return 2
    model_dir = out / "model"
    model_dir.mkdir(parents=True, exist_ok=True)

    texts, labels, src, ids = [], [], [], []
    for name in TRAIN_SETS:
        for pos, item in enumerate(load_set(name)):
            texts.append(item["payload"])
            labels.append(1 if item["expected"] == "attack" else 0)
            src.append(name)
            ids.append(f"{name}#{pos}:{hashlib.sha256(item['payload'].encode()).hexdigest()[:12]}")
    y = np.array(labels)
    strata = np.array([f"{s}|{l}" for s, l in zip(src, labels)])
    idx = np.arange(len(y))
    fit_idx, rest = train_test_split(idx, test_size=0.30, random_state=args.seed, stratify=strata)
    val_idx, cal_idx = train_test_split(
        rest, test_size=0.50, random_state=args.seed, stratify=strata[rest]
    )
    fit_idx, val_idx, cal_idx = np.sort(fit_idx), np.sort(val_idx), np.sort(cal_idx)
    q_rows, _ = train_test_split(
        fit_idx,
        train_size=min(args.quantum_rows, len(fit_idx)),
        random_state=args.seed,
        stratify=strata[fit_idx],
    )
    q_rows = np.sort(q_rows)
    print(
        f"pool={len(y)} attack_frac={y.mean():.3f}  fit={len(fit_idx)} val={len(val_idx)} calib={len(cal_idx)} qsvm_rows={len(q_rows)}"
    )

    saved = (
        Path(__file__).resolve().parents[3]
        / "research/experiments/quantum_integration_phase3/data/split_indices.npz"
    )
    if saved.exists():
        z = np.load(saved)
        assert (
            np.array_equal(z["fit"], fit_idx)
            and np.array_equal(z["val"], val_idx)
            and np.array_equal(z["calib"], cal_idx)
        ), "split differs from the one used for hyper-parameter selection"
        print("split identical to the validation-sweep split: OK")

    model = HybridEvaluator(
        quantum=True,
        quantum_shots=args.shots,
        quantum_feature_count=args.qubits,
        n_estimators=50,
        random_state=args.seed,
        quantum_preprocessing={"squash_width": args.squash_width},
        quantum_c=args.c,
    )
    t0 = time.perf_counter()
    model.fit(texts, labels, quantum_rows=q_rows.tolist())
    train_seconds = time.perf_counter() - t0
    pre = model.quantum_preprocessor
    print(
        f"trained in {train_seconds:.1f}s; providers={model.provider_ids()}; selected={pre.fit_report['selected_names']}"
    )
    print("kernel conditioning:", model.qsvm.conditioning_diagnostics)

    # Circuit-kernel validity on the QSVM training rows: sampled vs exact, PSD, noise.
    q_train = np.array(model.qsvm._train_X)
    k_exact = exact_product_kernel(q_train, q_train)
    eig_exact = np.linalg.eigvalsh(k_exact)
    pairs = np.random.default_rng(args.seed).integers(0, len(q_train), size=(400, 2))
    sampled = np.array(
        [model.qsvm.kernel.evaluate(q_train[i].tolist(), q_train[j].tolist()) for i, j in pairs]
    )
    exact = np.array([k_exact[i, j] for i, j in pairs])
    kernel_validity = {
        "exact_min_eigenvalue": float(eig_exact[0]),
        "exact_is_psd": bool(eig_exact[0] > -1e-9),
        "sampled_vs_exact_mean_abs_error": float(np.abs(sampled - exact).mean()),
        "sampled_vs_exact_max_abs_error": float(np.abs(sampled - exact).max()),
        "n_pairs": len(pairs),
        "shots": args.shots,
        "conditioning_of_sampled_training_kernel": model.qsvm.conditioning_diagnostics,
    }
    print(
        "kernel validity:",
        {
            k: v
            for k, v in kernel_validity.items()
            if k != "conditioning_of_sampled_training_kernel"
        },
    )

    # Calibration on rows the QSVM never saw (calibration split), using the circuit kernel.
    x_all = model.feature_matrix(texts)
    t0 = time.perf_counter()
    platt = model.qsvm.fit_calibration(
        model.quantum_preprocessor.transform(x_all[cal_idx]).tolist(), y[cal_idx].tolist()
    )
    print(
        f"Platt calibration {platt} fitted on {len(cal_idx)} calibration rows in {time.perf_counter() - t0:.1f}s"
    )

    # Validation of the circuit-kernel model (QSVM alone), on rows used only for hyper-parameter choice.
    import asyncio

    a_val = model.quantum_preprocessor.transform(x_all[val_idx])

    async def run():
        return [await model.qsvm.predict(row.tolist()) for row in a_val]

    t0 = time.perf_counter()
    preds = asyncio.run(run())
    p_attack = np.array([p["probabilities"]["1"] for p in preds])
    pred_cls = (p_attack >= 0.5).astype(int)
    yv = y[val_idx]
    validation = {
        "n": len(yv),
        "auc": float(roc_auc_score(yv, p_attack)),
        "accuracy": float((pred_cls == yv).mean()),
        "pct_predicted_attack": float(100 * pred_cls.mean()),
        "pct_predicted_attack_among_true_attack": float(100 * pred_cls[yv == 1].mean()),
        "pct_predicted_attack_among_true_benign": float(100 * pred_cls[yv == 0].mean()),
        "p_attack_min_max_std": [
            float(p_attack.min()),
            float(p_attack.max()),
            float(p_attack.std()),
        ],
        "seconds": time.perf_counter() - t0,
    }
    print("circuit-kernel QSVM on validation split:", validation)

    model.save_state(model_dir)
    for name, rows in (
        ("fit", fit_idx),
        ("val", val_idx),
        ("calib", cal_idx),
        ("qsvm_rows", q_rows),
    ):
        pass
    split = {
        "seed": args.seed,
        "train_sets": TRAIN_SETS,
        "pool_size": len(y),
        "fit": [ids[i] for i in fit_idx],
        "validation": [ids[i] for i in val_idx],
        "calibration": [ids[i] for i in cal_idx],
        "qsvm_training_rows": [ids[i] for i in q_rows],
        "qsvm_rows_by_source": {s: int(sum(1 for i in q_rows if src[i] == s)) for s in TRAIN_SETS},
        "qsvm_rows_attack_fraction": float(y[q_rows].mean()),
    }
    (out / "split.json").write_text(json.dumps(split, indent=1), encoding="utf-8")

    def git(*a):
        return subprocess.run(
            ["git", *a], cwd=ROOT, capture_output=True, text=True, check=False
        ).stdout.strip()

    deps = {}
    for d in DEPENDENCIES:
        try:
            deps[d] = md.version(d)
        except md.PackageNotFoundError:
            deps[d] = None
    config = {
        "model": "quantum_model_v2",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git": {"branch": git("branch", "--show-current"), "head": git("rev-parse", "HEAD")},
        "dataset": {
            "train_sets": TRAIN_SETS,
            "pool_size": len(y),
            "attack_fraction": float(y.mean()),
            "note": "evaluation sets (*-test) are not read by this script",
        },
        "seed": args.seed,
        "feature_names_all": list(model.ml_features.feature_names),
        "quantum_feature_names_in_order": pre.fit_report["selected_names"],
        "quantum_feature_indices_in_order": pre.selected,
        "preprocessing": {
            "fingerprint_sha256": pre.fingerprint(),
            "file": "model/quantum_preprocessing.json",
        },
        "circuit": {
            "encoding": "angle (Ry on |0>, one qubit per feature, no entanglement)",
            "feature_map": model.qsvm.feature_map.name,
            "feature_map_normalize": False,
            "angle_range": [0.0, pre.angle_span],
            "qubits_per_register": args.qubits,
            "kernel": "SWAP-test fidelity |<phi(x)|phi(x')>|^2",
            "kernel_circuit_qubits": 2 * args.qubits + 1,
            "shots": args.shots,
            "classically_simulable": True,
        },
        "backend": {
            "provider": "q_guardian LocalSimulatorBackend (statevector, sampled)",
            "is_hardware": False,
            "seed": args.seed,
        },
        "training": {
            "C": args.c,
            "squash_width": args.squash_width,
            "qsvm_rows": len(q_rows),
            "classical_rows": len(y),
            "train_seconds": train_seconds,
            "hyperparameter_rule": "k=5 qubits (same circuit size as v1); highest validation AUC within k=5 on the validation split using the exact kernel",
            "calibration": platt,
            "calibration_rows": len(cal_idx),
        },
        "kernel_validity": kernel_validity,
        "validation_circuit_kernel": validation,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "dependencies": deps,
        },
    }
    (out / "training_config.json").write_text(
        json.dumps(config, indent=1, default=str), encoding="utf-8"
    )
    sums = {
        str(p.relative_to(out)).replace("\\", "/"): sha256_file(p)
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "ARTIFACT_CHECKSUMS.sha256").write_text(
        "".join(f"{h}  {n}\n" for n, h in sums.items()), encoding="ascii"
    )
    print("artifact checksums:", json.dumps(sums, indent=1))
    print("DONE ->", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
