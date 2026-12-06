"""Run tracker: every experiment gets runs/<exp_id>/ with meta.json (revision, dataset hash, config, seed, model/backends, env, runtime, status)."""
import hashlib, json, platform, subprocess, sys, time, traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Run:
    def __init__(self, name, config, seed, backend="classical-cpu", model_version="n/a", dataset="data/benchmark_v1.parquet"):
        self.t0 = time.time(); self.id = f"{datetime.now():%Y%m%d_%H%M%S}_{name}"; self.dir = ROOT / "runs" / self.id; self.dir.mkdir(parents=True)
        import numpy, pandas, sklearn
        self.meta = dict(experiment_id=self.id, name=name, source_revision=(ROOT / "pinned_914dec0" / "PINNED_REVISION.txt").read_text().strip(),
                         dataset=dataset, dataset_sha256=_sha(ROOT / dataset), config=config, seed=seed, model_version=model_version, backend=backend,
                         environment=dict(python=sys.version.split()[0], platform=platform.platform(), numpy=numpy.__version__, pandas=pandas.__version__, sklearn=sklearn.__version__,
                                          lockfile_sha256=_sha(ROOT / "envs" / "requirements-research.lock.txt")),
                         status="running", metrics_file="metrics.json")

    def finish(self, metrics, status="ok", error=None):
        self.meta.update(status=status, runtime_s=round(time.time() - self.t0, 2), error=error)
        (self.dir / "metrics.json").write_text(json.dumps(metrics, indent=1, default=float), encoding="utf-8")
        (self.dir / "meta.json").write_text(json.dumps(self.meta, indent=1, default=str), encoding="utf-8")


def render_tracker_md():
    rows = []
    for m in sorted((ROOT / "runs").glob("*/meta.json")):
        d = json.loads(m.read_text(encoding="utf-8"))
        rows.append(f"| `{d['experiment_id']}` | {d['name']} | {d['status']} | {d['seed']} | {d['backend']} | `{d['dataset_sha256'][:10]}` | `{d['source_revision'][:7]}` | {d.get('runtime_s','')} |")
    head = "# EXPERIMENT_TRACKER\n\nAuto-generated from `runs/*/meta.json` (framework/tracker.py). Every reported number must trace to a row here.\n\n| experiment_id | name | status | seed | backend | dataset sha | source rev | runtime s |\n|---|---|---|---|---|---|---|---|\n"
    (ROOT / "research" / "EXPERIMENT_TRACKER.md").write_text(head + "\n".join(rows) + "\n", encoding="utf-8")
