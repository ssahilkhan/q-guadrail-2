"""RESOURCE_ACCOUNTING.csv from per-seed logs, serial latency, kernel timings and live API timings."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
rows = []
logs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in sorted(glob.glob(str(RD / "raw/seeds/log_seed*.json")))]
def add(category, item, value, unit, note=""):
    rows.append({"category": category, "item": item, "value": value, "unit": unit, "note": note})
def ms(key): 
    a = np.array([l[key] for l in logs]); return f"{a.mean():.2f} +/- {a.std(ddof=1):.2f} (min {a.min():.2f}, max {a.max():.2f})"
add("training", "training samples per seed", logs[0]["n_train"], "prompts", "162 malicious + 162 benign (balanced), 10 seeds")
add("training", "classical fit (scaler+IsolationForest+RF+XGB), 43 features", ms("fit_classical_s"), "s", "10 seeds, separate timing fit")
add("training", "hybrid fit total (classical + QSVM)", ms("fit_hybrid_total_s"), "s", "10 seeds, 10 processes in parallel on a 16-core machine")
add("training", "QSVM share of hybrid fit (total - classical)", ms("fit_qsvm_est_s"), "s", "kernel-matrix construction dominates")
add("training", "QSVM training kernel evaluations (SWAP-test circuits)", 324 * 325 // 2, "circuits x128 shots", "n(n+1)/2 for n=324")
add("training", "QSVM support vectors retained", f"{np.mean([l['qsvm']['num_support_vectors'] for l in logs]):.1f}", "vectors", "range " + str((min(l['qsvm']['num_support_vectors'] for l in logs), max(l['qsvm']['num_support_vectors'] for l in logs))))
add("training", "training/classical cost ratio (hybrid fit / classical fit)", f"{np.mean([l['fit_hybrid_total_s']/l['fit_classical_s'] for l in logs]):.0f}", "x", "")
add("inference-batch", "real_val_test: 226 prompts wall time, hybrid scoring", ms("infer_real_val_test_wall_s"), "s", "batch gather; includes classical+hybrid fusion passes; 2 QSVM worker threads")
add("inference-batch", "synthetic_corpus: 510 prompts wall time", ms("infer_synthetic_corpus_wall_s"), "s", "")
add("memory", "process RSS after fit", ms("rss_after_fit_mb"), "MB", "includes interpreter + libs + kernel cache")
add("memory", "process peak working set after scoring", ms("rss_peak_mb_after_synthetic_corpus"), "MB", "")
lat = json.loads((RD / "raw/latency_serial_seed0_cold.json").read_text())
add("inference-serial", "classical fusion per prompt (rule+iso+RF+XGB)", lat["repeat0"]["classical_ms_mean"], "ms", "single process, serial, novel prompts (cold cache), seed-0 model")
add("inference-serial", "hybrid fusion per prompt, cold (QSVM needs 210 kernel circuits)", lat["repeat0"]["hybrid_ms_mean"], "ms", f"p95 {lat['repeat0']['hybrid_ms_p95']} ms")
add("inference-serial", "QSVM extra per prompt, cold", lat["repeat0"]["qsvm_extra_ms_mean"], "ms", f"hybrid/classical = {lat['cold_slowdown_x']}x")
add("inference-serial", "hybrid per prompt with cached kernel values (repeat of a seen prompt)", lat["repeat1"]["hybrid_ms_mean"], "ms", "kernel cache is value-keyed and unbounded; results bit-identical across repeats")
add("inference-serial", "circuit executions per cold prompt", 210, "circuits x128 shots", "one SWAP-test circuit per support vector")
add("model", "serialized checkpoint, deployed classical bundle", "1.5", "MB", "artifacts/training_xgboost_fix/model (no QSVM)")
add("model", "serialized checkpoint, hybrid after scoring the study corpus", "23.8", "MB", f"kernel cache persisted by save_state: {lat['summary']['kernel_cache_entries_in_loaded_checkpoint']} entries")
add("model", "process RSS after loading hybrid checkpoint", lat["summary"]["rss_after_load_mb"], "MB", "vs +157 MB over a bare interpreter+imports baseline of 206 MB")
add("live-api", "default deployed pipeline (rule+IF+RF+XGB, no QSVM) scan latency", "40.4 (mean wall, 510 prompts)", "ms", "POST /api/v1/analysis/scan over localhost, incl. HTTP + auth + DB")
K = pd.concat([pd.read_csv(p) for p in sorted(glob.glob(str(RD / "raw/kernels/kernel_*.csv")))])
for cfg, g in K.groupby("config", sort=False):
    add("kernel", f"{cfg}: mean time per kernel evaluation", f"{g.time_per_eval_ms.mean():.3f}", "ms", f"{int(g.kernel_circuit_qubits.iloc[0])}-qubit SWAP-test circuit, {int(g.shots.iloc[0])} shots, statevector numpy simulator")
add("environment", "machine", "16 logical cores, 22.9 GB RAM, Windows 11, CPU only", "", "no GPU used, no quantum hardware")
pd.DataFrame(rows).to_csv(RD / "RESOURCE_ACCOUNTING.csv", index=False)
print(pd.DataFrame(rows).to_string(max_colwidth=70))
