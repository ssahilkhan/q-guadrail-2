"""Pre-load checks for pickle-based artifacts (joblib).

Unpickling executes code, so none of this makes ``joblib.load`` safe for untrusted input.
It narrows the attack to "someone who can write both the artifact and its sidecar":
containment, symlink and size limits, and a sha256 sidecar that detects corruption or a
swapped artifact. A sidecar is integrity, not authenticity.

Trusted hash allowlist: a set of known-good artifact SHA256 digests that are explicitly
trusted. Artifacts not in the allowlist are rejected unless explicitly allowed by policy.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
from pathlib import Path

import structlog

from q_guardian.exceptions.base import SecurityError

logger = structlog.get_logger(__name__)

MAX_ARTIFACT_BYTES = 500 * 1024 * 1024

# Trusted hash allowlist: SHA256 digests of artifacts that are explicitly trusted.
# This is the mechanism for G-11: only artifacts with hashes in this allowlist
# (or explicitly approved by policy) may be loaded.
# Format: set of lowercase hex SHA256 digests.
TRUSTED_HASH_ALLOWLIST: set[str] = set()

# Path to the allowlist file (optional, loaded at startup)
ALLOWLIST_FILE_ENV = "QG_TRUSTED_ARTIFACTS_ALLOWLIST"


_PACKAGED_MANIFEST = Path(__file__).with_name("trusted_artifacts.txt")


def _read_digests(path: Path) -> set[str]:
    """Parse ``<sha256> [label]`` lines; ``#`` comments and malformed lines are skipped."""
    digests: set[str] = set()
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        token = line.split()[0].lower()
        if len(token) == 64 and all(c in "0123456789abcdef" for c in token):
            digests.add(token)
    return digests


def _load_allowlist() -> set[str]:
    """Packaged manifest of shipped bundles plus the optional operator allowlist file."""
    digests: set[str] = set()
    sources = [_PACKAGED_MANIFEST]
    extra = os.environ.get(ALLOWLIST_FILE_ENV)
    if extra:
        sources.append(Path(extra))
    for source in sources:
        try:
            digests |= _read_digests(source)
        except OSError as exc:
            logger.warning("allowlist_load_failed", path=str(source), error=str(exc))
    return digests


# Load allowlist at module import
TRUSTED_HASH_ALLOWLIST.update(_load_allowlist())


def add_trusted_hash(hash_digest: str) -> None:
    """Add a SHA256 digest to the trusted hash allowlist.

    Args:
        hash_digest: Lowercase hex SHA256 digest (64 characters).
    """
    digest = hash_digest.strip().lower()
    if len(digest) != 64:
        raise ValueError("SHA256 digest must be 64 hex characters")
    TRUSTED_HASH_ALLOWLIST.add(digest)
    logger.info("trusted_hash_added", digest=digest)


def is_trusted_hash(hash_digest: str) -> bool:
    """Check if a SHA256 digest is in the trusted allowlist."""
    return hash_digest.strip().lower() in TRUSTED_HASH_ALLOWLIST


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sidecar_path(artifact: Path) -> Path:
    return artifact.with_name(f"{artifact.name}.sha256")


SIGNING_KEY_ENV = "QG_ARTIFACT_HMAC_KEY"


def _signing_key() -> bytes | None:
    """Operator-held key. When set, sidecars are authenticated, not merely a checksum."""
    key = os.environ.get(SIGNING_KEY_ENV, "")
    return key.encode() if key else None


def _mac(digest: str, key: bytes) -> str:
    return hmac.new(key, digest.encode("ascii"), hashlib.sha256).hexdigest()


def write_sidecar(artifact: Path) -> None:
    """Write ``<artifact>.sha256``: the digest, plus an HMAC line when a signing key is set."""
    digest = sha256_file(artifact)
    key = _signing_key()
    text = digest if key is None else f"{digest}\nhmac:{_mac(digest, key)}"
    sidecar_path(artifact).write_text(text, encoding="ascii")
    # This process just produced the bytes, so it may reload them (process-local trust).
    TRUSTED_HASH_ALLOWLIST.add(digest)


def validate_artifact(
    artifact: Path,
    trusted_root: str | Path | None = None,
    *,
    max_bytes: int = MAX_ARTIFACT_BYTES,
    require_sidecar: bool = False,
    allow_unlisted: bool = True,
) -> Path:
    """Return the resolved path once containment, type, size and sha256 checks pass.

    Raises:
        FileNotFoundError: The artifact does not exist.
        SecurityError: Symlink, outside ``trusted_root``, not a regular file, too large,
            missing sidecar (when required), sidecar mismatch, or (only when
            ``allow_unlisted=False``, which unpickling uses) hash not in the trusted allowlist.
    """
    if not artifact.exists():
        msg = f"Artifact not found: {artifact}"
        raise FileNotFoundError(msg)
    if artifact.is_symlink():
        msg = f"Artifact must not be a symlink: {artifact}"
        raise SecurityError(msg)
    resolved = artifact.resolve()
    if trusted_root is not None:
        try:
            resolved.relative_to(Path(trusted_root).resolve())
        except ValueError:
            msg = f"Artifact escapes trusted root: {artifact}"
            raise SecurityError(msg) from None
    if not resolved.is_file():
        msg = f"Artifact is not a regular file: {artifact}"
        raise SecurityError(msg)
    size = resolved.stat().st_size
    if size > max_bytes:
        msg = f"Artifact too large: {size} bytes"
        raise SecurityError(msg)

    # Compute SHA256 of the artifact
    actual = sha256_file(resolved)

    sidecar = sidecar_path(resolved)
    if sidecar.is_file():
        lines = sidecar.read_text(encoding="ascii", errors="replace").split()
        expected = lines[0] if lines else ""
        if not hmac.compare_digest(expected, actual):
            msg = f"Artifact integrity check failed: {artifact}"
            raise SecurityError(msg)
        key = _signing_key()
        if key is not None:
            # A signing key is configured, so an unsigned or wrongly-signed sidecar is refused:
            # whoever can write the artifact and its checksum still cannot forge the HMAC.
            given = next((x[5:] for x in lines[1:] if x.startswith("hmac:")), "")
            if not hmac.compare_digest(given, _mac(actual, key)):
                msg = f"Artifact signature check failed: {artifact}"
                raise SecurityError(msg)
    elif require_sidecar or _signing_key() is not None:
        msg = f"Artifact has no sha256 sidecar: {artifact}"
        raise SecurityError(msg)
    else:
        logger.warning("artifact_unverified", path=str(resolved), reason="no sha256 sidecar")
    # G-11: unpickling additionally requires the exact bytes to be on the trusted allowlist.
    if not allow_unlisted and not is_trusted_hash(actual):
        msg = f"Artifact hash not in trusted allowlist: {artifact} (sha256={actual})"
        raise SecurityError(msg)
    return resolved


_PICKLE_ALLOWED_PREFIXES = (
    "sklearn.",
    "numpy.core.",
    "numpy._core.",
    "numpy.random.",
    "scipy.sparse.",
    "xgboost.core",
    "xgboost.sklearn",
    # Q-Guardian's own model/config classes (data holders reconstructed via __setstate__).
    "q_guardian.ml.config",
    "q_guardian.ml.data",
    "q_guardian.ml.enums",
    "q_guardian.ml.models.",
    "q_guardian.quantum.",
    "q_guardian.security.detection_status",
)
_PICKLE_ALLOWED_EXACT = {
    ("numpy", "dtype"),
    ("numpy", "ndarray"),
    ("collections", "OrderedDict"),
    ("builtins", "set"),
    ("builtins", "frozenset"),
    ("builtins", "slice"),
    ("builtins", "complex"),
    ("builtins", "bytearray"),
    ("datetime", "datetime"),
    ("datetime", "timedelta"),
    ("datetime", "timezone"),
    ("pathlib", "WindowsPath"),
    ("pathlib", "PosixPath"),
    ("pathlib", "PurePosixPath"),
    ("pathlib", "PureWindowsPath"),
    ("pathlib._local", "WindowsPath"),
    ("pathlib._local", "PosixPath"),
    ("joblib.numpy_pickle", "NumpyArrayWrapper"),
    ("joblib.numpy_pickle", "NDArrayWrapper"),
}
_JOBLIB_LOAD_LOCK = threading.Lock()


def restricted_pickle_load(path: Path, trusted_root: str | Path | None = None) -> object:
    """Load a joblib/pickle artifact, resolving only allowlisted globals.

    Refuses anything outside scientific-stack and Q-Guardian model classes, which blocks the
    usual ``os.system`` / ``builtins.eval`` reduce gadgets. The artifact must also be
    contained, a regular file, within the size cap, match its sidecar and appear in the
    trusted-hash allowlist (G-11). It is a mitigation, not a sandbox: it narrows the
    callable surface, it does not make pickle safe for attacker-chosen input.
    """
    from joblib import numpy_pickle

    base = numpy_pickle.NumpyUnpickler

    class _Restricted(base):  # type: ignore[valid-type, misc]
        def find_class(self, module: str, name: str) -> object:
            if (module, name) in _PICKLE_ALLOWED_EXACT or module.startswith(
                _PICKLE_ALLOWED_PREFIXES
            ):
                return super().find_class(module, name)
            msg = f"Blocked pickle global: {module}.{name}"
            raise SecurityError(msg)

    resolved = validate_artifact(path, trusted_root, allow_unlisted=False)
    # joblib reads arrays through its own unpickler class; swap in the restricted subclass
    # for the duration of this load (serialised so concurrent loads cannot interleave).
    with _JOBLIB_LOAD_LOCK:
        numpy_pickle.NumpyUnpickler = _Restricted
        try:
            return numpy_pickle.load(resolved)
        finally:
            numpy_pickle.NumpyUnpickler = base


def main(argv: list[str] | None = None) -> int:
    """``python -m q_guardian.security.artifact_integrity trust <artifact> [--allowlist FILE]``.

    Prints the artifact's sha256 and appends it to the allowlist file (when given), so an
    operator can deliberately trust a model they trained themselves.
    """
    import argparse

    parser = argparse.ArgumentParser(prog="q_guardian.security.artifact_integrity")
    sub = parser.add_subparsers(dest="command", required=True)
    trust = sub.add_parser("trust", help="hash an artifact and add it to an allowlist file")
    trust.add_argument("artifact", type=Path)
    trust.add_argument("--allowlist", type=Path, default=None)
    args = parser.parse_args(argv)
    digest = sha256_file(args.artifact)
    print(digest)
    if args.allowlist is not None:
        with open(args.allowlist, "a", encoding="utf-8") as handle:
            handle.write(f"{digest} {args.artifact.name}\n")
        print(f"appended to {args.allowlist}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
