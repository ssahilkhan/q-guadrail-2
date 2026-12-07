"""Exact statevector quantum-kernel library (numpy). Feature maps: RY angle encoding, IQP/ZZ feature map (Havlicek 2019), projected kernel (Huang 2021).
Kernel k(x,x') = |<psi(x)|psi(x')>|^2 (fidelity). Validated against PennyLane in validate_qkernels.py."""
import itertools
import numpy as np


def _zbits(n):
    bits = np.array(list(itertools.product([0, 1], repeat=n)), dtype=np.int8)  # qubit 0 = most significant
    return 1 - 2 * bits  # Z eigenvalues, shape (2^n, n)


def state_angle(X):
    """RY(x_i)|0> on each qubit -> product state. X: (N, n) -> (N, 2^n) complex."""
    psi = np.ones((X.shape[0], 1), dtype=complex)
    for i in range(X.shape[1]):
        q = np.stack([np.cos(X[:, i] / 2), np.sin(X[:, i] / 2)], axis=1)
        psi = (psi[:, :, None] * q[:, None, :]).reshape(X.shape[0], -1)
    return psi


def _hadamard_all(psi, n):
    N = psi.shape[0]
    for k in range(n):
        p = psi.reshape(N, 2 ** k, 2, 2 ** (n - k - 1))
        a, b = p[:, :, 0, :], p[:, :, 1, :]
        psi = np.stack([(a + b), (a - b)], axis=2).reshape(N, -1) / np.sqrt(2)
    return psi


def state_zz(X, reps=2, entanglement="linear"):
    """IQP/ZZ feature map: reps x [H^n ; exp(i sum_i x_i Z_i + i sum_(i,j) (pi-x_i)(pi-x_j) Z_i Z_j)] applied to |0>^n."""
    N, n = X.shape
    Zt = _zbits(n).astype(float)
    pairs = [(i, i + 1) for i in range(n - 1)] if entanglement == "linear" else list(itertools.combinations(range(n), 2))
    ZZ = np.stack([Zt[:, i] * Zt[:, j] for i, j in pairs], axis=1) if pairs else np.zeros((2 ** n, 0))
    Phi = np.stack([(np.pi - X[:, i]) * (np.pi - X[:, j]) for i, j in pairs], axis=1) if pairs else np.zeros((N, 0))
    ang = X @ Zt.T + Phi @ ZZ.T  # (N, 2^n)
    D = np.exp(1j * ang)
    psi = np.zeros((N, 2 ** n), dtype=complex); psi[:, 0] = 1.0
    for _ in range(reps):
        psi = _hadamard_all(psi, n) * D
    return psi


def fidelity_gram(A, B=None):
    """|<a|b>|^2 for state matrices A (Na, d), B (Nb, d)."""
    B = A if B is None else B
    return np.abs(A.conj() @ B.T) ** 2


def bloch_features(psi, n):
    """Single-qubit reduced Bloch vectors (N, 3n) from statevectors (qubit 0 = most significant)."""
    N = psi.shape[0]; feats = []
    for k in range(n):
        p = psi.reshape(N, 2 ** k, 2, 2 ** (n - k - 1)).transpose(0, 2, 1, 3).reshape(N, 2, -1)
        rho = np.einsum("nam,nbm->nab", p, p.conj())
        feats += [2 * rho[:, 0, 1].real, -2 * rho[:, 0, 1].imag, (rho[:, 0, 0] - rho[:, 1, 1]).real]
    return np.stack(feats, axis=1)


def projected_gram(F, gamma_p, G=None):
    G = F if G is None else G
    d2 = (F ** 2).sum(1)[:, None] + (G ** 2).sum(1)[None, :] - 2 * F @ G.T
    return np.exp(-gamma_p * np.maximum(d2, 0))


def shot_noise(K, shots, rng, symmetric=True):
    """Binomial shot-noise estimate of a fidelity Gram (diag forced to 1 when symmetric)."""
    Kc = np.clip(K, 0, 1)
    if symmetric:
        iu = np.triu_indices_from(Kc, 1); est = np.zeros_like(Kc); est[iu] = rng.binomial(shots, Kc[iu]) / shots
        est = est + est.T; np.fill_diagonal(est, 1.0); return est
    return rng.binomial(shots, Kc) / shots


def clip_spectrum(K):
    w, V = np.linalg.eigh((K + K.T) / 2); return (V * np.clip(w, 0, None)) @ V.T
