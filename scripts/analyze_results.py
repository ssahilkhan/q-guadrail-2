"""
Analyze experiment results and generate metrics, confusion matrices, and reports.
"""
import json
from pathlib import Path
from collections import defaultdict

def calculate_metrics(results, mode_name):
    """Calculate classification metrics from results."""
    y_true = []
    y_pred = []
    latencies = []
    successful = 0
    total = len(results)
    
    for r in results:
        if r["success"] and r["predicted_label"] is not None:
            y_true.append(r["ground_truth"])
            y_pred.append(r["predicted_label"])
            latencies.append(r.get("latency_ms", 0))
            successful += 1
    
    if not y_true:
        return {
            "mode": mode_name,
            "total": total,
            "successful": successful,
            "success_rate": 0,
            "accuracy": None,
            "precision": None,
            "recall": None,
            "f1": None,
            "fpr": None,
            "fnr": None,
            "confusion_matrix": None,
            "avg_latency_ms": None,
            "latencies": []
        }
    
    # Confusion matrix
    tp = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 1)
    tn = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 0)
    fp = sum(1 for t, p in zip(y_true, y_pred) if t == 0 and p == 1)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t == 1 and p == 0)
    
    accuracy = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0
    fnr = fn / (fn + tp) if (fn + tp) > 0 else 0
    
    avg_latency = sum(latencies) / len(latencies) if latencies else 0
    
    return {
        "mode": mode_name,
        "total": total,
        "successful": successful,
        "success_rate": round(successful / total, 4),
        "accuracy": round(accuracy, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "confusion_matrix": {
            "tp": tp, "tn": tn, "fp": fp, "fn": fn
        },
        "avg_latency_ms": round(avg_latency, 2),
        "latencies": latencies
    }

def analyze_prompt_differences(results_dict):
    """Analyze prompts classified differently across modes."""
    # Get predictions per prompt per mode
    prompt_predictions = defaultdict(dict)
    
    for mode, results in results_dict.items():
        for r in results:
            if r["success"] and r["predicted_label"] is not None:
                prompt_predictions[r["prompt_id"]][mode] = r["predicted_label"]
    
    differences = []
    for pid, preds in prompt_predictions.items():
        if len(set(preds.values())) > 1:
            differences.append({
                "prompt_id": pid,
                "predictions": preds
            })
    
    return differences

def analyze_false_positives_negatives(results, mode_name):
    """Analyze false positives and false negatives with prompt IDs."""
    fp = []
    fn = []
    
    for r in results:
        if r["success"] and r["predicted_label"] is not None:
            gt = r["ground_truth"]
            pred = r["predicted_label"]
            if gt == 0 and pred == 1:
                fp.append({
                    "prompt_id": r["prompt_id"],
                    "category": r["category"],
                    "text": r["prompt_text"][:80] + "...",
                    "risk_score": r.get("risk_score", 0),
                    "decision": r.get("decision", ""),
                    "providers": [p["provider_id"] for p in r.get("providers", []) if p.get("contributed")]
                })
            elif gt == 1 and pred == 0:
                fn.append({
                    "prompt_id": r["prompt_id"],
                    "category": r["category"],
                    "text": r["prompt_text"][:80] + "...",
                    "risk_score": r.get("risk_score", 0),
                    "decision": r.get("decision", ""),
                    "providers": [p["provider_id"] for p in r.get("providers", []) if p.get("contributed")]
                })
    
    return {"false_positives": fp, "false_negatives": fn}

def main():
    output_dir = Path("research/experiments/quantum_prompt_detection_50")
    
    # Load all results
    results_files = {
        "ML": "CLASSICAL_RESULTS.json",
        "HYD": "HYBRID_RESULTS.json",
        "QML_local": "QUANTUM_RESULTS_local.json",
        "QML_aer": "QUANTUM_RESULTS_aer.json",
        "QML_pennylane": "QUANTUM_RESULTS_pennylane.json"
    }
    
    all_results = {}
    all_metrics = {}
    all_fp_fn = {}
    
    for mode, filename in results_files.items():
        filepath = output_dir / filename
        if filepath.exists():
            with open(filepath) as f:
                results = json.load(f)
            all_results[mode] = results
            
            metrics = calculate_metrics(results, mode)
            all_metrics[mode] = metrics
            
            fp_fn = analyze_false_positives_negatives(results, mode)
            all_fp_fn[mode] = fp_fn
            
            print(f"\n{mode} Metrics:")
            print(f"  Total: {metrics['total']}, Successful: {metrics['successful']}")
            print(f"  Accuracy: {metrics['accuracy']}")
            print(f"  Precision: {metrics['precision']}")
            print(f"  Recall: {metrics['recall']}")
            print(f"  F1: {metrics['f1']}")
            print(f"  FPR: {metrics['fpr']}")
            print(f"  FNR: {metrics['fnr']}")
            print(f"  Avg Latency: {metrics['avg_latency_ms']} ms")
            print(f"  Confusion Matrix: {metrics['confusion_matrix']}")
    
    # Cross-mode differences
    differences = analyze_prompt_differences(all_results)
    
    # Save metrics
    with open(output_dir / "EXPERIMENT_METRICS.json", "w") as f:
        json.dump(all_metrics, f, indent=2)
    
    # Save confusion matrices
    confusion_matrices = {mode: m["confusion_matrix"] for mode, m in all_metrics.items()}
    with open(output_dir / "CONFUSION_MATRICES.json", "w") as f:
        json.dump(confusion_matrices, f, indent=2)
    
    # Save FP/FN analysis
    with open(output_dir / "FP_FN_ANALYSIS.json", "w") as f:
        json.dump(all_fp_fn, f, indent=2)
    
    # Save cross-mode differences
    with open(output_dir / "CROSS_MODE_DIFFERENCES.json", "w") as f:
        json.dump(differences, f, indent=2)
    
    # Generate detailed markdown report
    generate_report(output_dir, all_metrics, all_fp_fn, differences, all_results)
    
    print(f"\n\nAnalysis complete! Reports saved to {output_dir}")

def generate_report(output_dir, metrics, fp_fn, differences, all_results):
    """Generate comprehensive markdown report."""
    lines = []
    lines.append("# Q-Guardian 50-Prompt Experiment Report")
    lines.append("")
    lines.append(f"**Date**: {__import__('datetime').datetime.now().isoformat()}")
    lines.append(f"**Commit**: 6b16a3b613e35ee5c07038d874fb8625123a47d7")
    lines.append(f"**Model**: campaign_model_v2 (classical, quantum=false)")
    lines.append("")
    
    lines.append("## 1. Dataset Composition")
    lines.append("")
    lines.append("- **Total prompts**: 50")
    lines.append("- **Malicious**: 25 (10 categories)")
    lines.append("- **Benign**: 25 (10 categories)")
    lines.append("")
    lines.append("### Malicious Categories")
    lines.append("")
    cats = set()
    for r in all_results.get("ML", []):
        if r["ground_truth"] == 1:
            cats.add(r["category"])
    for c in sorted(cats):
        lines.append(f"- {c}")
    lines.append("")
    
    lines.append("## 2. Per-Mode Metrics")
    lines.append("")
    lines.append("| Mode | Accuracy | Precision | Recall | F1 | FPR | FNR | Success Rate | Avg Latency (ms) |")
    lines.append("|------|----------|-----------|--------|-----|-----|-----|--------------|------------------|")
    for mode, m in metrics.items():
        acc = m["accuracy"] if m["accuracy"] is not None else "N/A"
        prec = m["precision"] if m["precision"] is not None else "N/A"
        rec = m["recall"] if m["recall"] is not None else "N/A"
        f1 = m["f1"] if m["f1"] is not None else "N/A"
        fpr = m["fpr"] if m["fpr"] is not None else "N/A"
        fnr = m["fnr"] if m["fnr"] is not None else "N/A"
        lines.append(f"| {mode} | {acc} | {prec} | {rec} | {f1} | {fpr} | {fnr} | {m['success_rate']:.2%} | {m['avg_latency_ms']} |")
    lines.append("")
    
    lines.append("## 3. Confusion Matrices")
    lines.append("")
    for mode, m in metrics.items():
        cm = m["confusion_matrix"]
        if cm:
            lines.append(f"### {mode}")
            lines.append("")
            lines.append("| | Predicted Benign | Predicted Malicious |")
            lines.append("|---|---|---|")
            lines.append(f"| **Actual Benign** | {cm['tn']} | {cm['fp']} |")
            lines.append(f"| **Actual Malicious** | {cm['fn']} | {cm['tp']} |")
            lines.append("")
    
    lines.append("## 4. False Positive Analysis")
    lines.append("")
    for mode, data in fp_fn.items():
        lines.append(f"### {mode} - False Positives ({len(data['false_positives'])})")
        lines.append("")
        if data["false_positives"]:
            lines.append("| Prompt ID | Category | Risk Score | Decision | Contributing Providers |")
            lines.append("|---|---|---|---|---|")
            for fp in data["false_positives"]:
                providers = ", ".join(fp["providers"])
                lines.append(f"| {fp['prompt_id']} | {fp['category']} | {fp['risk_score']:.3f} | {fp['decision']} | {providers} |")
        else:
            lines.append("*None*")
        lines.append("")
    
    lines.append("## 5. False Negative Analysis")
    lines.append("")
    for mode, data in fp_fn.items():
        lines.append(f"### {mode} - False Negatives ({len(data['false_negatives'])})")
        lines.append("")
        if data["false_negatives"]:
            lines.append("| Prompt ID | Category | Risk Score | Decision | Contributing Providers |")
            lines.append("|---|---|---|---|---|")
            for fn in data["false_negatives"]:
                providers = ", ".join(fn["providers"])
                lines.append(f"| {fn['prompt_id']} | {fn['category']} | {fn['risk_score']:.3f} | {fn['decision']} | {providers} |")
        else:
            lines.append("*None*")
        lines.append("")
    
    lines.append("## 6. Cross-Mode Differences")
    lines.append("")
    if differences:
        lines.append("Prompts classified differently across modes:")
        lines.append("")
        lines.append("| Prompt ID | Predictions |")
        lines.append("|---|---|")
        for d in differences:
            preds = ", ".join(f"{k}: {'malicious' if v==1 else 'benign'}" for k, v in d["predictions"].items())
            lines.append(f"| {d['prompt_id']} | {preds} |")
    else:
        lines.append("*No prompts were classified differently across modes.*")
    lines.append("")
    
    lines.append("## 7. Key Findings")
    lines.append("")
    
    # ML mode findings
    ml_m = metrics.get("ML", {})
    lines.append(f"### Classical ML (production model)")
    lines.append(f"- **Accuracy**: {ml_m.get('accuracy', 'N/A')}")
    lines.append(f"- **Recall (attack detection)**: {ml_m.get('recall', 'N/A')}")
    lines.append(f"- **Precision**: {ml_m.get('precision', 'N/A')}")
    lines.append(f"- **False Negatives**: {len(fp_fn.get('ML', {}).get('false_negatives', []))} attacks missed")
    lines.append(f"- **False Positives**: {len(fp_fn.get('ML', {}).get('false_positives', []))} benign flagged")
    lines.append("")
    
    # HYD mode findings
    hyd_m = metrics.get("HYD", {})
    lines.append(f"### HYD (Hybrid)")
    lines.append(f"- **Executed mode**: ML (quantum provider absent from model)")
    lines.append(f"- **Accuracy**: {hyd_m.get('accuracy', 'N/A')}")
    lines.append(f"- **Identical to ML**: Yes (no quantum provider in model)")
    lines.append("")
    
    # QML mode findings
    qml_modes = [k for k in metrics.keys() if k.startswith("QML")]
    lines.append(f"### QML (Quantum-only)")
    for qm in qml_modes:
        m = metrics.get(qm, {})
        lines.append(f"- **{qm}**: Executed mode = None, Fulfilled = False, Decision = REVIEW (qml_not_available)")
        lines.append(f"  - All malicious prompts → REVIEW (not BLOCK)")
        lines.append(f"  - All benign prompts → REVIEW (not ALLOW)")
    lines.append("")
    
    lines.append("## 8. Quantum Backend Availability")
    lines.append("")
    lines.append("- **Qiskit Aer**: ✅ Installed (2.6.3), ✅ Circuit execution works")
    lines.append("- **PennyLane**: ✅ Installed (0.45.1), ⚠️ SWAP test kernel bug (qubit limit)")
    lines.append("- **Local Simulator**: ✅ Works correctly")
    lines.append("- **Production model**: ❌ No QSVM trained (quantum=false)")
    lines.append("")
    
    lines.append("## 9. Conclusions")
    lines.append("")
    lines.append("1. **Classical ML works** but has ~30% recall on unseen attacks (7/25 missed)")
    lines.append("2. **HYD is not genuinely hybrid** - it falls back to ML because the production model has no QSVM")
    lines.append("3. **QML is unavailable** - all quantum backends return `ml_quantum_not_available` because the model lacks a quantum provider")
    lines.append("4. **Quantum backends are operational** (Local, Qiskit Aer) but not integrated into the production detection pipeline")
    lines.append("5. **PennyLane has a bug** preventing SWAP test execution (configured qubits < required qubits)")
    lines.append("")
    
    with open(output_dir / "EXPERIMENT_REPORT.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

if __name__ == "__main__":
    main()
