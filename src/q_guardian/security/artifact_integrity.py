"""Pre-load checks for pickle-based artifacts (joblib).

Unpickling executes code, so none of this makes ``joblib.load`` safe for untrusted input.
It narrows the attack to "someone who can write both the artifact and its sidecar":
containment, symlink and size limits, and a sha256 sidecar that detects corruption or a
swapped artifact. A sidecar is integrity, not authenticity.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path

import structlog

from q_guardian.exceptions.base import SecurityError

logger = structlog.get_logger(__name__)

MAX_ARTIFACT_BYTES = 500 * 1024 * 1024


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


def validate_artifact(
    artifact: Path,
    trusted_root: str | Path | None = None,
    *,
    max_bytes: int = MAX_ARTIFACT_BYTES,
    require_sidecar: bool = False,
) -> Path:
    """Return the resolved path once containment, type, size and sha256 checks pass.

    Raises:
        FileNotFoundError: The artifact does not exist.
        SecurityError: Symlink, outside ``trusted_root``, not a regular file, too large,
            missing sidecar (when required) or sidecar mismatch.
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
    sidecar = sidecar_path(resolved)
    if sidecar.is_file():
        lines = sidecar.read_text(encoding="ascii", errors="replace").split()
        expected = lines[0] if lines else ""
        actual = sha256_file(resolved)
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
    return resolved


_PICKLE_ALLOWED_PREFIXES = (
    "sklearn.",
    "numpy.core.",
    "numpy._core.",
    "numpy.random.",
    "scipy.sparse.",
)
_PICKLE_ALLOWED_EXACT = {
    ("numpy", "dtype"),
    ("numpy", "ndarray"),
    ("collections", "OrderedDict"),
    ("builtins", "set"),
    ("builtins", "frozenset"),
    ("builtins", "slice"),
    ("builtins", "complex"),
}


def restricted_pickle_load(path: Path, trusted_root: str | Path | None = None) -> object:
    """Unpickle only classes from scientific-stack modules; refuse everything else.

    Blocks the usual ``os.system`` / ``builtins.eval`` reduce gadgets. It is a mitigation,
    not a sandbox: it narrows the callable surface, it does not make pickle safe for
    untrusted input.
    """
    import pickle

    class _Restricted(pickle.Unpickler):
        def find_class(self, module: str, name: str) -> object:
            if (module, name) in _PICKLE_ALLOWED_EXACT or module.startswith(
                _PICKLE_ALLOWED_PREFIXES
            ):
                return super().find_class(module, name)
            msg = f"Blocked pickle global: {module}.{name}"
            raise SecurityError(msg)

    resolved = validate_artifact(path, trusted_root)
    with open(resolved, "rb") as handle:
        return _Restricted(handle).load()
