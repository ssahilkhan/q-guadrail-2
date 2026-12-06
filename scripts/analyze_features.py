"""Analyze feature distributions in the training data."""
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve()
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts.qa.campaign.run_campaign import load_set
from q_guardian.evaluation.pipeline import HybridEvaluator

TRAIN_SETS = ("jackhhao-train", "deepset-train", "own-dev")

def main():
    texts, labels = [], []
    for name in TRAIN_SETS:
        for item in load_set(name):
            texts.append(item["payload"])
            labels.append(1 if item["expected"] == "attack" else 0)
    
    print(f"Total samples: {len(texts)}, Attack fraction: {sum(labels)/len(labels):.3f}")
    
    # Create evaluator to extract features
    evaluator = HybridEvaluator(
        quantum=True,
        quantum_shots=128,
        quantum_feature_count=5,
        quantum_cap=200,
        n_estimators=50,
        random_state=42,
    )
    
    # Extract feature vectors for all texts
    feature_matrix = evaluator.feature_matrix(texts)
    print(f"Feature matrix shape: {feature_matrix.shape}")
    print(f"Feature names: {evaluator.ml_features.feature_names[:10]}...")
    
    # Analyze first 5 features (used by QSVM)
    feature_names = evaluator.ml_features.feature_names[:5]
    print(f"\nFirst 5 features (used by QSVM): {feature_names}")
    
    for i, name in enumerate(feature_names):
        col = feature_matrix[:, i]
        print(f"\n  {name}:")
        print(f"    min={col.min():.4f}, max={col.max():.4f}, mean={col.mean():.4f}, std={col.std():.4f}")
        print(f"    percentiles: 0%={np.percentile(col, 0):.2f}, 25%={np.percentile(col, 25):.2f}, 50%={np.percentile(col, 50):.2f}, 75%={np.percentile(col, 75):.2f}, 100%={np.percentile(col, 100):.2f}")
        # How many are outside (-3, 3)?
        outside = np.sum((col < -3) | (col > 3))
        print(f"    Outside (-3, 3): {outside}/{len(col)} ({100*outside/len(col):.1f}%)")
    
    # Also check the rest of the features briefly
    print(f"\nAll {feature_matrix.shape[1]} features summary:")
    for i in range(min(20, feature_matrix.shape[1])):
        col = feature_matrix[:, i]
        name = evaluator.ml_features.feature_names[i] if i < len(evaluator.ml_features.feature_names) else f"feat_{i}"
        outside = np.sum((col < -3) | (col > 3))
        print(f"  {i}: {name:30s} min={col.min():8.2f} max={col.max():8.2f} mean={col.mean():8.2f} std={col.std():8.2f} outside(-3,3)={outside}")

if __name__ == "__main__":
    main()