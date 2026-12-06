# Q-Guardian documentation

Start with the repository [`README.md`](../README.md) (install, configure, run, test) and the current architecture
document [`architecture/Q_GUARDIAN_CURRENT_ARCHITECTURE.md`](architecture/Q_GUARDIAN_CURRENT_ARCHITECTURE.md).

| Folder | What is in it |
|---|---|
| [`architecture/`](architecture) | architecture, data model, database schema, quantum ML, plugin/event system, policy, response, observability, benchmark and training pipelines, the unified inference contract, diagrams |
| [`api/`](api) | HTTP and SDK API reference, endpoint testing notes |
| [`guides/`](guides) | user, developer, configuration, troubleshooting and migration guides; plugin development; web console; CLI and server-run notes |
| [`deployment/`](deployment) | deployment guide, operations guide (runbooks), Docker/CI notes |
| [`security/`](security) | security overview and review, 2026-11-30 security and dependency audits, ML security |
| [`testing/`](testing) | test registry, test-file documentation, verification checklist |
| [`reference/`](reference) | project overview, structure, folder, source-file and configuration reference |
| [`audits/`](audits) | audit reports (backend-to-UI integration, training pipeline, dataset access, multi-source datasets, multi-user isolation) |
| [`release/`](release) | release reports, release validation and verification (including the fresh-clone verification), deferred and held work, file inventory, the documentation move map |
| [`historical/`](historical) | superseded documents kept as written: phase reports, handoffs, older master documentation (see its README) |
| [`qa/`](qa) | QA outputs **written by scripts** (`scripts/qa/*`); not moved because the scripts target this path |
| [`analytics/`](analytics), [`presentations/`](presentations), [`assets/`](assets) | analytics schema notes, a status presentation, images |

Research papers are in [`../research/papers/`](../research/papers); research evidence in [`../research/`](../research).
Where every document went in the last reorganization: [`release/DOCUMENTATION_REORGANIZATION_MAP.csv`](release/DOCUMENTATION_REORGANIZATION_MAP.csv).
Verification of the reorganized repository from a fresh GitHub clone (build, runtime, tests): [`release/Q_GUARDIAN_DOCUMENTATION_AND_FRESH_CLONE_VERIFICATION.md`](release/Q_GUARDIAN_DOCUMENTATION_AND_FRESH_CLONE_VERIFICATION.md).
Documents outside `historical/` may still describe earlier states: when two disagree, prefer the current architecture document.
