"""Run the targeted O-A / integration validation suite inside a given tree with a given interpreter's pytest."""
import os, subprocess, sys
from pathlib import Path
tree = Path(sys.argv[1]); out = Path(sys.argv[2]); extra_paths = sys.argv[3] if len(sys.argv) > 3 else "src"
want = """tests/security
tests/unit/test_security_pipeline.py tests/unit/test_security_models.py tests/unit/test_security_decision.py tests/unit/test_security_plugin.py
tests/unit/test_normalization_contract.py tests/unit/test_edge_cases.py tests/unit/test_ml_detectors.py tests/unit/test_ml_ensemble.py
tests/unit/test_ml_feature_contract.py tests/unit/test_ml_features.py tests/unit/test_ml_inference.py tests/unit/test_ml_qa_lifecycle.py
tests/unit/test_hybrid_evaluator_detector.py tests/unit/test_p0_detection_availability.py tests/unit/test_fusion_adapters.py tests/unit/test_embeddings_fusion.py
tests/unit/test_quantum_qsvm.py tests/unit/test_pennylane_backend.py tests/unit/test_pennylane_scientific.py tests/unit/test_analysis_summary_history_counts.py
tests/unit/test_default_model_bundle.py tests/unit/test_phase7_model_bundle_provisioning.py tests/unit/test_scan_backend_seed_and_aer_native.py
tests/unit/test_quantum_preprocessing.py tests/unit/test_quantum_preprocessing_integration.py tests/unit/test_production_config.py tests/unit/test_secret_management.py
tests/unit/test_qiskit_backend_adapter.py
tests/integration/test_scan_quantum_robustness.py tests/integration/test_product_api.py tests/integration/test_runtime_ml_integration.py
tests/integration/test_p0_detection_availability_api.py tests/integration/test_unified_inference_modes.py tests/integration/test_scan_backend_selection.py
tests/integration/test_ml_status_semantics.py tests/integration/test_scan_quantum_integration.py tests/integration/test_phase5_ui_wiring.py
tests/integration/test_phase7_ui_badges.py tests/integration/test_phase7_ui_risk_note.py tests/integration/test_sdk_quickstart.py
tests/frontend tests/deployment""".split()
sel = [p for p in want if (tree / p).exists()]; missing = [p for p in want if not (tree / p).exists()]
env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
env.update({"PYTHONPATH": os.pathsep.join(str(tree / x) if x != "." else str(tree) for x in extra_paths.split(",")), "MONGODB_URL": "mongodb://localhost:27017",
            "MONGODB_DATABASE": "q_guardian_test", "SECRET_KEY": "test-secret-key-for-ci-only", "PYTHONDONTWRITEBYTECODE": "1"})
if len(sys.argv) > 4: env["PATH"] = sys.argv[4] + os.pathsep + env["PATH"]
cmd = [os.environ["PYEXE"], "-m", "pytest", *sel, "-p", "no:cacheprovider", "-q", "--no-header", "-rfs", "--tb=line"]
with open(out, "w", encoding="utf-8") as f:
    f.write(f"tree={tree}\nselected={len(sel)} missing={missing}\n"); f.flush()
    r = subprocess.run(cmd, cwd=tree, env=env, stdout=f, stderr=subprocess.STDOUT)
    f.write(f"\nEXIT {r.returncode}\n")
print("done", r.returncode)
