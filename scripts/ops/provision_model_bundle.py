"""Provision the runtime ML bundle into a fresh checkout and verify it.

The default scan model, the classical HybridEvaluator bundle ``artifacts/campaign_model_v2/model``
(2.3 MB; see artifacts/campaign_model_v2/MODEL_CARD.md and PROVENANCE_AND_VERIFICATION.md), is
committed to the repository, so a clean clone already has it. This script is the recovery path
for a checkout where it is missing or damaged: it is not rebuilt offline (training needs the
Hugging Face datasets), so it copies the bundle from a trusted source directory (another checkout,
a release download, a backup) and refuses any copy whose files do not match the pinned SHA-256
digests of the verified bundle.

Usage:
    python -m scripts.ops.provision_model_bundle --source <dir containing hybrid_evaluator.joblib>
    python -m scripts.ops.provision_model_bundle --check

Tests that need the bundle are marked ``requires_model_bundle``. Without it they skip with a
reason that names this script; with ``QGUARDIAN_REQUIRE_MODEL_BUNDLE=1`` they fail instead.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

BUNDLE_LABEL = Path("artifacts") / "campaign_model_v2" / "model"

# Digests of the bundle verified in docs/release/26_P0.3_Runtime_ML_Integration_Report.md and Phase 7.
# They are SHA-256 over the exact committed bytes. .gitattributes marks the bundle directories
# "-text", so no platform converts line endings (params.json is committed with CRLF, as it was
# originally written); a Windows and a Linux checkout therefore verify identically.
PINNED_SHA256 = {
    "hybrid_evaluator.joblib": "88b17155ba4ea2b74f79b0a1e4f2ee0cf344d227ed38ea14969cb87cfd0e296f",
    "params.json": "eabca7c583682ed6d5adfeef35d1b89af12a4dcaff9e2f37340bebe3b6e2ecb3",
}
SIDECAR = "hybrid_evaluator.joblib.sha256"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def default_target() -> Path:
    """Bundle directory under the product artifact root (QGUARDIAN_ARTIFACTS_DIR honoured)."""
    override = os.environ.get("QGUARDIAN_ARTIFACTS_DIR")
    root = Path(override).expanduser().resolve() if override else Path.cwd().resolve()
    return root / BUNDLE_LABEL


def verify(directory: Path) -> list[str]:
    """Return the problems with the bundle in ``directory``; an empty list means it is verified."""
    problems = []
    for name, expected in PINNED_SHA256.items():
        path = directory / name
        if not path.is_file():
            problems.append(f"{name}: missing")
        elif (actual := _sha256(path)) != expected:
            problems.append(f"{name}: sha256 {actual} does not match the pinned {expected}")
    return problems


def provision(source: Path, target: Path) -> None:
    """Copy a verified bundle from ``source`` to ``target``; refuse a mismatched source."""
    problems = verify(source)
    if problems:
        raise SystemExit("refusing to provision from " + str(source) + ": " + "; ".join(problems))
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".bundle-", dir=target.parent))
    try:
        for name in PINNED_SHA256:
            shutil.copy2(source / name, staging / name)
        (staging / SIDECAR).write_text(PINNED_SHA256["hybrid_evaluator.joblib"], encoding="ascii")
        problems = verify(staging)
        if problems:
            raise SystemExit("copy failed verification: " + "; ".join(problems))
        if target.exists():
            shutil.rmtree(target)
        staging.rename(target)
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source", type=Path, help="directory holding a copy of the bundle")
    group.add_argument("--check", action="store_true", help="verify the provisioned bundle only")
    parser.add_argument("--target", type=Path, default=None, help=f"default: <root>/{BUNDLE_LABEL}")
    args = parser.parse_args(argv)
    target = (args.target or default_target()).resolve()
    if args.source is not None:
        provision(args.source.resolve(), target)
        print(f"provisioned and verified: {target}")
        return 0
    problems = verify(target)
    if problems:
        print(f"bundle at {target} is not usable: " + "; ".join(problems), file=sys.stderr)
        return 1
    print(f"verified: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
