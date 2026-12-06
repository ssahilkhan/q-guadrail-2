"""Model bundle files must be byte-identical on every platform (no line-ending conversion).

The bundles are verified with SHA-256 over their exact bytes (pinned in
``scripts/ops/provision_model_bundle.py`` and listed in each bundle's checksum file). Git's
``core.autocrlf`` rewrites text files on checkout, so a Windows checkout and a Linux checkout of
the same commit would hash differently. ``.gitattributes`` marks the bundle directories
``-text``; these tests fail if that protection is lost or if a file stops matching its digest.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BUNDLES = ("artifacts/campaign_model_v2", "artifacts/quantum_model_v2_phase3")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_gitattributes_exempts_every_model_bundle_from_text_conversion() -> None:
    attributes = ROOT / ".gitattributes"
    assert attributes.is_file(), ".gitattributes is missing"
    rules: dict[str, list[str]] = {}
    for line in attributes.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            pattern, *flags = line.split()
            rules[pattern] = flags
    for bundle in BUNDLES:
        assert "-text" in rules.get(f"{bundle}/**", []), f"{bundle} is not marked -text"


def test_quantum_bundle_files_match_their_checksum_file() -> None:
    base = ROOT / "artifacts" / "quantum_model_v2_phase3"
    listing = base / "ARTIFACT_CHECKSUMS.sha256"
    if not listing.is_file():
        pytest.skip("quantum_model_v2_phase3 is not present in this checkout")
    entries = []
    for line in listing.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            entries.append((digest, name.strip().lstrip("*")))
    assert entries, "the checksum file lists no files"
    bad = [
        name
        for digest, name in entries
        if not (base / name).is_file() or _sha256(base / name) != digest
    ]
    assert bad == [], f"files that do not match ARTIFACT_CHECKSUMS.sha256: {bad}"


def test_committed_bytes_equal_working_tree_bytes_for_every_bundle_file() -> None:
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    out = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--eol", "--", *BUNDLES],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert out.strip(), "no bundle files are tracked"
    problems = []
    for line in out.splitlines():
        info, _, path = line.partition("\t")
        fields = dict(part.split("/", 1) for part in info.split())
        if fields.get("i") != fields.get("w") or fields.get("attr") != "-text":
            problems.append(f"{path}: {info}")
    detail = "; ".join(problems)
    assert not problems, f"index and work tree differ in line endings: {detail}"
