# GitHub release report

Date: 2026-12-04. Repository: <https://github.com/ssahilkhan/q-guardian> (existing, `origin`).
Source worktree: `integration/unified-inference` (the approved, complete project).

## A. Production quantum model findings

Full evidence: [`PRODUCTION_QUANTUM_MODEL_AUDIT.md`](PRODUCTION_QUANTUM_MODEL_AUDIT.md). Summary:

* **No production-ready quantum model exists.** 65 saved bundles were catalogued across five worktrees;
  exactly 2 are quantum-trained, both 24-sample test bundles on the built-in local simulator.
* The one published quantum bundle (`artifacts/test_model_quantum/`) is rejected by the runtime as
  `incompatible` (its feature map predates `input_range`); QML on it is "unavailable", not degraded.
* The production artifact (`artifacts/training_xgboost_fix/model`) has `quantum: false` because the
  training configuration (and the pipeline default) said so; its own benchmark did not favour the QSVM.
* Retraining a quantum bundle is required and was **not** done (out of scope, needs approval).
* The quantum implementation (local, Qiskit Aer, PennyLane simulators; per-scan backend selection) is
  real and tested. **No hardware run, no quantum-advantage claim.**

## B. Inventory and large artifacts

Full table: [`REPOSITORY_FILE_INVENTORY.md`](REPOSITORY_FILE_INVENTORY.md) and
[`.csv`](REPOSITORY_FILE_INVENTORY.csv). Counts: 1053 tracked, 111 new, 2366 ignored (not published),
1164 files / about 58.7 MB published; the largest published file is 7.9 MB (well under GitHub's 100 MB limit).

* Newly published: the production classical bundle with its sha256 sidecar and training/benchmark
  reports; the flagged quantum test bundle; curated experiment outputs; research documents (`docx`/`pdf`),
  status deck, architecture diagrams, notes; the Qiskit adapter and its tests; release audit docs.
* Withheld on purpose: `arm_d` research candidate (model card "Proprietary - internal use only"), 641 files of
  local training runs, caches derived from gated datasets, local logs and tool caches, large audit PDFs.
  See [`THIRD_PARTY_DATA_NOTICE.md`](THIRD_PARTY_DATA_NOTICE.md).
* Raw experiment datasets already in history since commit `705f034` (jailbreakv, trustair, harmful_behaviors)
  are untouched; their licences need owner review.
* No file named like a credential is published; `.env` is ignored (only `.env.example` is published).

## C. Documentation and dependencies

* `README.md` rewritten: 25 sections, honest working/experimental split, Python support matrix, quantum
  backend support, explicit "production artifact is classical" statement. The previous README is kept at
  `docs/historical/README_v2.0.0_previous.md`; its module, demo and documentation-index sections are carried over.
* Dependencies: core and quantum are separate. `pyproject.toml` gains a `quantum-all` extra;
  `requirements-quantum.txt` pins the verified Python 3.13 stack; `.env.example` documents
  `QGUARDIAN_ARTIFACTS_DIR`. No dependency was upgraded.

| Python | Verified | Quantum extras |
|---|---|---|
| 3.13.17 | full suite | Qiskit, Aer, Qiskit ML, PennyLane |
| 3.12.7 | full suite | PennyLane only |
| 3.14.6 | full suite (not a declared target) | none usable (no Aer / PennyLane) |

## D. Code integrity

* The 16 unrelated files rewritten by an accidental repo-wide `ruff --fix` earlier in the session were
  restored from the index and verified byte-identical to HEAD and to Phase 7 (264647f).
* The Qiskit Aer dict-to-circuit adapter was ported (`quantum/backends/qiskit_backend.py`), with
  `tests/unit/test_qiskit_backend_adapter.py` (executes only where Qiskit Aer is installed).
* Phase 7 and the main worktree were not modified. A full backup (git bundle, patch, tree copy) was made
  before any change. No model, threshold, weight or training artifact was changed or retrained.
* The approved degraded-detection policy (REVIEW, not HTTP 503) is unchanged.

## E. Verification

Environment: Windows 11, `PYTHONPATH=src`, `SECRET_KEY` set to a test-only value for the run,
`pytest tests -o addopts="" -q -p no:cacheprovider`.

| Interpreter | Passed | Failed | Skipped | xfailed |
|---|---:|---:|---:|---:|
| Python 3.13.17 (full quantum stack) | 5520 | 0 | 7 | 5 |
| Python 3.12.7 | 5486 | 0 | 41 | 5 |
| Python 3.14.6 | 5477 | 0 | 50 | 5 |

* Focused suites (inference contract, ML/QML/HYD modes, backend selection, Qiskit adapter, UI):
  138 passed on 3.13; 104 passed + 34 skipped on 3.12; 127 passed + 11 skipped on 3.14. On 3.13 one
  focused run (the first, cold start) reported 1 failure that I did not capture; 12 repeat runs
  (6 sequential, 6 concurrent) and the full suite all passed. **Cause not identified**; treat as an
  unexplained intermittent failure to investigate (suspects: cold-start timeout of a quantum scoring test).
* Known test `tests/e2e/test_phase3_security_adversarial.py::TestSecretsExposure::test_configuration_endpoint_redacts_secrets`
  fails when `SECRET_KEY` is the placeholder (reconfirmed) and passes with a real value. It was not weakened.
* Static analysis: `ruff check` on the changed/new files under `src/` and `tests/` is clean, and `ruff format --check`
  is clean on the four new files; `scripts/tools/archify_to_mermaid.py` (copied unmodified from the main worktree) has
  31 lint findings that CI does not cover (CI lints `src/` and `tests/`). Repo-wide there is pre-existing debt not touched
  by this release: `ruff check src tests` reports 307 findings and `mypy src/q_guardian` reports 208 errors in 14 files
  (datasets, quantum benchmarking/backends), none in a file this release changed. The five core files touched
  (`scan_backends`, `inference_contract`, `qiskit_backend`, `analysis` service, `console` schema) pass mypy.
* Live check: `uvicorn src.q_guardian.main:app` starts, `/ui/` and `/docs` return 200.
* Secret scan (all reachable history added lines + working tree): no real credentials.

## F. GitHub publication

* URL: <https://github.com/ssahilkhan/q-guardian>
* Branch pushed: `integration/unified-inference` (new branch; no force, no history rewrite)
* `origin/main` was **not** modified. It holds a collaborator commit (`dd76b08`, web-console UI) that is not
  in this branch; merging conflicts in 10 UI/config files. Decision needed from the owner: merge,
  replace, or open a pull request.
* Release commit: `dbd63ec984c2b52006f22c2c182f29fc51e76bd1` (133 files changed; message
  "release: unified ML/QML/HYD inference, per-scan quantum backend selection, production-model audit").
  A later commit only records these publication details in this report.
* Push: `git push -u origin integration/unified-inference` (new remote branch, not forced).
* Verification: `git ls-remote origin integration/unified-inference` returned the release commit hash
  above, equal to the local `HEAD`; `origin/main` still `dd76b08`. The remote tree has 1164 files; README,
  `pyproject.toml`, `requirements-quantum.txt`, `.env.example`, `scan_backends.py`, the Qiskit adapter test,
  the production model bundle and its sha256 sidecar, and the UI are present. No `.env` file, no `artifacts/models`
  (`arm_d_v1` model), no cache directories were pushed (the `arm_d` training scripts and dataset
  under `experiments/` were already in the repository).
* Final `git status`: clean (`## integration/unified-inference...origin/integration/unified-inference`).
* Pull request link: <https://github.com/ssahilkhan/q-guardian/pull/new/integration/unified-inference>
* Blockers: none for the branch push. Open decision: how to reconcile with `origin/main` (see above).

## G. Verdict

**PARTIAL PASS.** The complete approved project is audited, documented, verified on three interpreters
and published to the existing repository as a branch. It is partial because (1) no production quantum
model exists and none was created, (2) `main` was not updated because of the diverged collaborator commit,
(3) one intermittent test failure is unexplained, and (4) licence questions on `arm_d` and on older raw
datasets are open.
