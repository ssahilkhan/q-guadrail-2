# Dependency Audit — 2026-11-30

Tool: `pip-audit 2.10.1`, installed in a **throwaway venv outside the repo** (no change to `requirements.txt`, `pyproject.toml` or the project venv).
Command: `pip-audit --path venv/Lib/site-packages -f json` (scans what is installed in the project venv, against the PyPI/OSV advisory data).
Raw output: `reports/security/pip_audit_2026-11-30.json`.
Result: **46 advisories in 10 packages.** pip-audit does not report CVSS severity; the "Exposure" column below is my reading of the advisory text against how Q-Guardian uses the package. It is not a CVSS score and has not been independently verified.

| Package (installed) | Advisories | Fixed in | Declared by project? | Exposure in Q-Guardian | Remediation |
|---|---|---|---|---|---|
| pyjwt 2.13.0 | 15 | 2.15.0 | **Yes** (`requirements.txt` pin, `pyproject` `>=2.8.0`) | Low. Most concern `PyJWKClient`/JWKS/JWK paths, PEM keys, or mixed HMAC+asymmetric algorithm lists. `security/auth.py` uses `jwt.decode(..., algorithms=[HS256])` with a symmetric secret string and no JWKS. PYSEC-2026-4147 (junk bytes accepted in signature) would matter only if revocation were keyed on the raw token; revocation is keyed on `jti` (`auth.py:338`), so it is not exploitable here. | Recommend bump pin to `pyjwt==2.15.0`, then rerun `tests/unit/test_auth_hardening.py`, `tests/integration/test_api_security.py` and the auth tests. **Not applied**: production pin change needs your approval. |
| pymongo 4.17.0 | 5 | 4.18.3 | **Yes** | Low–medium. KMS endpoint parsing and client-side encryption (unused), GridFS (unused), connection-string host decoding (operator-supplied `MONGODB_URL`, not attacker input), BSON C-extension regex decode / integer overflow (affects decoding untrusted BSON; the app only reads its own database). | Recommend bump to `4.18.3`; retest the Mongo-backed tests (mongoguard shim only — do not touch the live DB). **Not applied.** |
| setuptools 84.0.0 | 1 | 84.1.0 | build-time only | Low. Windows wheel `.dist-info` handling at install time. | Upgrade in build/CI environments. |
| python-jose 3.5.0 | 1 | none | **No** — not in `pyproject.toml`, not in `requirements.txt`, not imported in `src/` or `scripts/` | None at runtime. Stale package in the dev venv from older editable metadata (`pip show` still lists `q-guardian` as requirer). | `pip uninstall python-jose ecdsa` in the dev venv (no production effect). Not done: environment cleanup was out of scope. |
| ecdsa 0.19.2 | 2 (one advisory, listed twice) | none (maintainers: side channels out of scope) | No (transitive of python-jose) | None; unused. | Same as above. |
| pyasn1 0.6.4 | 4 | 0.6.5 | No (via python-jose, rsa) | None; unused ASN.1 decoding. | Goes away with python-jose removal or upgrade to 0.6.5. |
| filelock 3.32.4 | 12 | 4.0.9 / 4.2.1 | No (via huggingface_hub, torch) | Low. Not used by Q-Guardian code; pulled in by ML libs. | Upgrade only if torch/huggingface_hub allow; track. |
| dnspython 2.8.0 | 2 | 2.9.2 | No (via pymongo) | Low. Malformed DNS message / zone-file WKS records; used for SRV lookup of Mongo URIs. | Upgrade with pymongo. |
| certifi 2026.7.22 | 2 (one advisory, listed twice) | 2026.10.18 | No (via httpx) | Low. Includes a distrusted root CA bundle entry. | `pip install -U certifi` (safe, data-only package). |
| pip 26.1.2 | 2 (one advisory, listed twice) | 26.2 | tooling | Low. Doubly-encoded package URLs from a malicious index. | Upgrade pip in dev/CI. |

## What was and was not changed

- **No production dependency was changed.** Recommendations above are for your approval.
- The scan covers the installed dev venv, which is a superset of production. Only `pyjwt`, `pymongo` and `setuptools` are actually pinned/declared by the project.
- Not covered: the Docker image's installed set (scan `requirements.txt` in CI with `pip-audit -r requirements.txt`), npm/JS assets (none audited), OS packages.
- Advisory data is live as of 2026-11-30; findings will drift.

## Suggested follow-up (needs approval)

1. `pyjwt==2.15.0`, `pymongo==4.18.3` in `requirements.txt` + `pyproject.toml` floors; rerun auth and Mongo-shim tests.
2. Add `pip-audit -r requirements.txt` as a CI job.
3. Remove stale `python-jose`/`ecdsa` from the dev venv.
## Update: bumps applied (2026-11-30, after approval)
- `requirements.txt`: `pyjwt==2.13.0` -> `2.15.0`, `pymongo==4.17.0` -> `4.18.3`. Two lines changed, CRLF kept.
- Compatibility checked before the change: `pip install --dry-run` showed only these two packages changing; `motor==3.7.1` (needs `pymongo>=4.9,<5`) and `dnspython 2.8.0` (needs `>=2.7,<3`) stay valid; `pip check` reports no broken requirements. Code uses only `jwt` (HS256 encode/decode) and `pymongo.errors`/`motor`.
- Re-scan of the upgraded venv: **26 advisories in 8 packages (was 46 in 10)**. No `pyjwt` or `pymongo` advisories remain (`reports/security/pip_audit_2026-11-30_after_bump.json`). Remaining: filelock 12, pyasn1 4, certifi 2, dnspython 2, ecdsa 2, pip 2, python-jose 1, setuptools 1. None is a project pin; python-jose, ecdsa and pyasn1 are unused leftovers in the dev venv.
- `pyproject.toml` floors (`pyjwt>=2.8.0`, `pymongo>=4.11.0`) were NOT raised. Decision for you: raising them would stop a fresh install from resolving to a vulnerable version.
- Rollback: `pip install pyjwt==2.13.0 pymongo==4.17.0` and revert the two lines.
- Not verified by me: whether `pip-audit -r requirements.txt` (the CI form) gives the same result; the scan above is of the installed venv.
