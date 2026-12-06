"""Cross-check numpy statevector kernels against PennyLane circuits built from the same gates. Exits non-zero on mismatch."""
import sys; sys.path.insert(0, __import__("pathlib").Path(__file__).parent.as_posix())
import numpy as np, pennylane as qml, qkernels as qk
rng = np.random.default_rng(0); worst = {}
for n in (3, 4, 5):
    X = rng.uniform(-2, 2, size=(6, n)); dev = qml.device("default.qubit", wires=n)
    @qml.qnode(dev)
    def c_angle(x):
        for i in range(n): qml.RY(x[i], wires=i)
        return qml.state()
    @qml.qnode(dev)
    def c_zz(x, reps):
        for _ in range(reps):
            for i in range(n): qml.Hadamard(wires=i)
            for i in range(n): qml.RZ(-2 * x[i], wires=i)               # exp(+i x Z)
            for i in range(n - 1): qml.MultiRZ(-2 * (np.pi - x[i]) * (np.pi - x[i + 1]), wires=[i, i + 1])
        return qml.state()
    for name, ours, theirs in (("angle", qk.state_angle(X), np.array([c_angle(x) for x in X])), ("zz1", qk.state_zz(X, 1), np.array([c_zz(x, 1) for x in X])), ("zz2", qk.state_zz(X, 2), np.array([c_zz(x, 2) for x in X]))):
        Ko, Kt = qk.fidelity_gram(ours), qk.fidelity_gram(theirs); d = float(np.abs(Ko - Kt).max()); worst[(name, n)] = d
        if name == "zz2":
            @qml.qnode(dev)
            def c_bloch(x):
                for _ in range(2):
                    for i in range(n): qml.Hadamard(wires=i)
                    for i in range(n): qml.RZ(-2 * x[i], wires=i)
                    for i in range(n - 1): qml.MultiRZ(-2 * (np.pi - x[i]) * (np.pi - x[i + 1]), wires=[i, i + 1])
                return [qml.expval(op(k)) for k in range(n) for op in (qml.PauliX, qml.PauliY, qml.PauliZ)]
            fo = qk.bloch_features(ours, n); ft = np.array([np.array(c_bloch(x), dtype=float) for x in X]); worst[("bloch", n)] = float(np.abs(fo - ft).max())
print({f"{k[0]}-n{k[1]}": f"{v:.1e}" for k, v in worst.items()})
mx = max(worst.values()); print("max |K_numpy - K_pennylane| =", f"{mx:.2e}"); sys.exit(0 if mx < 1e-9 else 1)
