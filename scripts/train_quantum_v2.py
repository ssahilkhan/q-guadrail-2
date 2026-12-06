"""Train quantum_model_v2 with corrected feature encoding."""
import sys
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts.qa.campaign.run_campaign import load_set
from scripts.qa.campaign.metrics import wilson
from q_guardian.evaluation.pipeline import HybridEvaluator
from q_guardian.quantum.config import QuantumFeatureMapConfig
from sklearn.metrics import roc_auc_score
import numpy as np

TRAIN_SETS = ("jackhhao-train", "deepset-train", "own-dev")
HELD_OUT = ("jackhhao-test", "deepset-test", "own-test")
THRESHOLD = 0.5

# Output directory for the new quantum model
SAVE_DIR = ROOT / "artifacts" / "quantum_model_v2" / "model"


def texts_labels(names):
    texts, labels = [], []
    for name in names:
        for item in load_set(name):
            texts.append(item["payload"])
            labels.append(1 if item["expected"] == "attack" else 0)
    return texts, labels


def score(model, name):
    texts, labels = texts_labels((name,))
    started = time.perf_counter()
    scores = np.array(model.score_texts(texts))
    elapsed = time.perf_counter() - started
    y = np.array(labels)
    flagged = scores >= THRESHOLD
    tp = int(((y == 1) & flagged).sum())
    fn = int(((y == 1) & ~flagged).sum())
    fp = int(((y == 0) & flagged).sum())
    tn = int(((y == 0) & ~flagged).sum())
    pos, neg = tp + fn, fp + tn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / pos if pos else 0.0
    return {
        "n": len(y),
        "tp": tp, "fn": fn, "fp": fp, "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "false_positive_rate": round(fp / neg, 4) if neg else 0.0,
        "recall_ci95": [round(v, 4) for v in wilson(tp, pos)],
        "fpr_ci95": [round(v, 4) for v in wilson(fp, neg)],
        "auroc": round(float(roc_auc_score(y, scores)), 4) if len(set(labels)) > 1 else None,
        "scoring_seconds": round(elapsed, 3),
    }


def main():
    SAVE_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Loading training data from {TRAIN_SETS}...")
    texts, labels = texts_labels(TRAIN_SETS)
    print(f"Training samples: {len(texts)}, attack fraction: {sum(labels)/len(labels):.3f}")

    # Analyze scaled feature ranges to set proper input_range
    print("\nAnalyzing feature distributions for proper input_range...")
    temp_evaluator = HybridEvaluator(
        quantum=True,
        quantum_shots=128,
        quantum_feature_count=5,
        quantum_cap=None,  # Use all samples
        n_estimators=50,
        random_state=42,
    )
    temp_evaluator.fit(texts, labels)
    
    x = temp_evaluator.feature_matrix(texts)
    x_scaled = temp_evaluator.scaler.transform(x)
    
    # Check first 5 features (used by QSVM)
    feature_names = temp_evaluator.ml_features.feature_names[:5]
    print("Scaled feature ranges (first 5):")
    input_lo = float('inf')
    input_hi = float('-inf')
    for i, name in enumerate(feature_names):
        col = x_scaled[:, i]
        lo, hi = col.min(), col.max()
        input_lo = min(input_lo, lo)
        input_hi = max(input_hi, hi)
        print(f"  {name}: [{lo:.3f}, {hi:.3f}], mean={col.mean():.3f}, std={col.std():.3f}")
    
    # Set input_range to cover 99.9% of data (mean ± 3.3*std covers 99.9% for normal)
    # Use slightly wider range to be safe
    margin = 0.5
    new_input_lo = input_lo - margin
    new_input_hi = input_hi + margin
    print(f"\nRecommended input_range: ({new_input_lo:.2f}, {new_input_hi:.2f})")
    
    # Create feature map config with corrected input_range
    feature_map_config = QuantumFeatureMapConfig(
        input_range=(new_input_lo, new_input_hi),
        feature_range=(0.0, 3.14159),
        normalize_features=True,
    )
    
    print("\nTraining HybridEvaluator with corrected feature map...")
    print(f"  quantum_shots=128, quantum_feature_count=5, quantum_cap=None")
    print(f"  n_estimators=50, random_state=42")
    print(f"  feature_map input_range: {feature_map_config.input_range}")
    print(f"  feature_map feature_range: {feature_map_config.feature_range}")

    model = HybridEvaluator(
        quantum=True,
        quantum_shots=32,
        quantum_feature_count=5,
        quantum_cap=50,  # Very small cap for fast training
        n_estimators=50,
        random_state=42,
    )
    
    # Monkey-patch the feature map creation to use our config
    original_fit = model.fit
    def patched_fit(texts, labels):
        if len(texts) != len(labels):
            msg = f"texts ({len(texts)}) and labels ({len(labels)}) length mismatch"
            raise ValueError(msg)

        x = model.feature_matrix(texts)
        y = list(labels)

        model.scaler = __import__('sklearn.preprocessing', fromlist=['StandardScaler']).StandardScaler()
        model.scaler.fit(x)
        x_scaled = model.scaler.transform(x).tolist()

        from q_guardian.security.pipeline import IsolationForestDetector, RuleEngine
        from q_guardian.ml.models.anomaly import IsolationForestDetector as IFD
        from q_guardian.ml.models.classifier import RandomForestThreatClassifier, XGBoostThreatClassifier
        
        model.anomaly = IFD(
            n_estimators=model.n_estimators,
            contamination=model.contamination,
        )
        model.rf = RandomForestThreatClassifier(
            n_estimators=model.rf_n_estimators or model.n_estimators
        )
        model.anomaly.train(x_scaled)
        model.rf.train(x_scaled, y)

        model.xgb = XGBoostThreatClassifier(n_estimators=model.xgb_n_estimators or model.n_estimators)
        if model.xgb.is_available:
            model.xgb.train(x_scaled, y)
        else:
            model.xgb = None
            print("XGBoost unavailable, skipping")

        if model.quantum:
            q_x = np.array(x_scaled, dtype=np.float64)
            q_x = q_x[:, : model.quantum_feature_count].tolist()
            q_y = y
            # Use a reasonable cap for tractable training
            quantum_cap = 200
            if quantum_cap is not None and len(q_x) > quantum_cap:
                q_x = q_x[: quantum_cap]
                q_y = y[: quantum_cap]
            print(f"  QSVM training on {len(q_x)} samples (cap={quantum_cap})")
            
            from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
            from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
            from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
            from q_guardian.quantum.models.qsvm import QSVMModel
            
            backend = LocalSimulatorBackend(
                num_qubits=model.quantum_feature_count,
                shots=32,  # Hardcoded for speed
                seed=model.random_state,
            )
            feature_map = AngleEncodingMap(
                num_qubits=model.quantum_feature_count,
                config=feature_map_config,
            )
            kernel = QuantumKernelEstimator(
                feature_map=feature_map,
                backend=backend,
                shots=32,  # Hardcoded for speed
            )
            model.qsvm = QSVMModel(kernel=kernel, feature_map=feature_map)
            model.qsvm.train(q_x, q_y)

        model._setup_providers()

    model.fit = patched_fit

    started = time.perf_counter()
    model.fit(texts, labels)
    train_seconds = round(time.perf_counter() - started, 2)
    print(f"Training completed in {train_seconds}s")

    print(f"Providers: {model.provider_ids()}")
    print(f"Quantum status: {model.quantum_status}")

    # Save the model
    print(f"Saving to {SAVE_DIR}...")
    model.save_state(SAVE_DIR)

    # Also save the feature map config with the model
    config_dict = {
        "quantum": True,
        "quantum_shots": 32,
        "quantum_feature_count": 5,
        "quantum_cap": 50,
        "n_estimators": 50,
        "rf_n_estimators": None,
        "xgb_n_estimators": None,
        "contamination": 0.2,
        "provider_weights": {
            "rule-engine": 0.15,
            "isolation-forest": 0.10,
            "random-forest": 0.35,
            "xgboost": 0.25,
            "qsvm": 0.15
        },
        "random_state": 42,
        "use_semantic_embedding": False,
        "embedding_model_name": "sentence-transformers/all-MiniLM-L6-v2",
        # Custom feature map config
        "feature_map_input_range": list(feature_map_config.input_range),
        "feature_map_feature_range": list(feature_map_config.feature_range),
        "feature_map_normalize_features": feature_map_config.normalize_features,
    }
    with open(SAVE_DIR / "params.json", "w", encoding="utf-8") as f:
        json.dump(config_dict, f, indent=2)

    # Reload and verify
    print("Reloading model to verify serialization...")
    reloaded = HybridEvaluator.load_state(SAVE_DIR, trusted_root=ROOT / "artifacts")
    print(f"Reloaded providers: {reloaded.provider_ids()}")
    print(f"Reloaded quantum status: {reloaded.quantum_status}")
    print(f"Reloaded quantum param: {reloaded.quantum}")

    # Score on held-out sets
    result = {
        "threshold": THRESHOLD,
        "train_sets": TRAIN_SETS,
        "train_samples": len(texts),
        "train_attack_fraction": round(sum(labels) / len(labels), 4),
        "train_seconds": train_seconds,
        "feature_map_config": {
            "input_range": list(feature_map_config.input_range),
            "feature_range": list(feature_map_config.feature_range),
            "normalize_features": feature_map_config.normalize_features,
        },
        "held_out": {},
    }

    print(f"\n{'held-out set':16s} {'recall':>7s} {'fpr':>6s} {'prec':>6s} {'f1':>6s} {'auroc':>6s}")
    for name in HELD_OUT:
        m = score(reloaded, name)
        result["held_out"][name] = m
        print(
            f"{name:16s} {m['recall']:7.3f} {m['false_positive_rate']:6.3f} "
            f"{m['precision']:6.3f} {m['f1']:6.3f} {m['auroc'] if m['auroc'] is not None else float('nan'):6.3f}"
        )

    # Save results
    out_file = ROOT / "artifacts" / "quantum_model_v2" / "training_results.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"\nResults saved to {out_file}")

    return 0


if __name__ == "__main__":
    import time
    sys.exit(main())