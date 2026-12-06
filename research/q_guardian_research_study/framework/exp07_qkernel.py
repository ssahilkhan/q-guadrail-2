"""E7: quantum-kernel vs classical models on IDENTICAL reduced features (pre-registered in research/E7_PREREGISTRATION.md).
Usage: python -I exp07_qkernel.py <scheme: infam|lodo> <n_seeds> <n_jobs> [smoke]
All quantum kernels are exact noiseless statevector simulations (validated vs PennyLane); optional binomial shot-noise study at n=5."""
import os, sys
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(k, "1")
import hashlib, itertools, json, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np, pandas as pd
from joblib import Parallel, delayed
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.neural_network import MLPClassifier
from sklearn.svm import SVC
import qkernels as qk, tracker as T

ROOT = Path(__file__).resolve().parents[1]
SCHEME, NSEEDS, NJOBS = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); SMOKE = len(sys.argv) > 4
FAMS = ["deepset", "jackhhao", "spml", "jbb", "trustair"]; NQ = [3, 5, 8]; CAP_FAM, CAP_TRAIN_LODO = 400, 200
GQ = [0.25, 0.5, 1.0, 2.0]; CS = [0.1, 1.0, 10.0, 100.0]; GP = [0.1, 0.5, 2.0]
if SMOKE: FAMS, NQ = ["jbb", "deepset"], [3]

emb = np.load(ROOT / "data" / "embeddings_minilm_l6_v2.npz", allow_pickle=True); EID, EX = np.array([str(i) for i in emb["ids"]]), emb["X"]  # file produced by make_embeddings.py (sha256 recorded)
bm = pd.read_parquet(ROOT / "data" / "benchmark_v1.parquet").set_index("id"); idx_of = {i: k for k, i in enumerate(EID)}
meta = bm.loc[EID, ["family", "label"]].reset_index(); FAMILY = meta.family.values; LABEL = meta.label.values.astype(int)


def sample(fam, seed, cap):
    rs = np.random.default_rng(int(hashlib.sha256(f"{seed}|{fam}|{cap}".encode()).hexdigest()[:8], 16)); out = []
    for lab in (0, 1):
        ii = np.where((FAMILY == fam) & (LABEL == lab))[0]; out.append(rs.choice(ii, size=min(cap, len(ii)), replace=False))
    return np.sort(np.concatenate(out))


def auc(y, s):
    return float(roc_auc_score(y, s)) if len(set(y)) == 2 else float("nan")


def classical_configs(n):
    cfgs = [("LR", dict(C=c)) for c in (0.01, 0.1, 1, 10)] + [("LinSVM", dict(C=c)) for c in (0.01, 0.1, 1, 10)]
    cfgs += [("RBF-SVM", dict(gamma=g / n, C=c)) for g in (0.25, 0.5, 1, 2, 4) for c in CS]
    cfgs += [("Poly-SVM", dict(degree=d, C=c)) for d in (2, 3) for c in CS] + [("RF", dict(max_depth=d)) for d in (3, 6, None)] + [("MLP", dict(alpha=a)) for a in (1e-4, 1e-2, 1.0)]
    return cfgs


def fit_classical(name, p, Xtr, ytr, Xte, seed):
    if name == "LR": m = LogisticRegression(C=p["C"], max_iter=2000)
    elif name == "LinSVM": m = SVC(kernel="linear", C=p["C"])
    elif name == "RBF-SVM": m = SVC(kernel="rbf", gamma=p["gamma"], C=p["C"])
    elif name == "Poly-SVM": m = SVC(kernel="poly", degree=p["degree"], coef0=1.0, gamma="scale", C=p["C"])
    elif name == "RF": m = RandomForestClassifier(n_estimators=100, max_depth=p["max_depth"], random_state=seed, n_jobs=1)
    else: m = MLPClassifier(hidden_layer_sizes=(16,), alpha=p["alpha"], max_iter=300, random_state=seed)
    m.fit(Xtr, ytr)
    return m.decision_function(Xte) if hasattr(m, "decision_function") else m.predict_proba(Xte)[:, 1]


def states(Z, gq, base):
    X = gq * Z
    return qk.state_angle(X) if base == "angle" else qk.state_zz(X, reps=1 if base == "zz1" else 2)


def gram_from_states(psi, kind, n, gp=None):
    return qk.fidelity_gram(psi) if kind != "proj_zz2" else qk.projected_gram(qk.bloch_features(psi, n), gp)


def gram(Z, n, kind, gq, gp=None):
    return gram_from_states(states(Z, gq, "zz2" if kind == "proj_zz2" else kind), kind, n, gp)


def qconfigs():
    c = [(k, dict(gq=g, C=C)) for k in ("angle", "zz1", "zz2") for g in GQ for C in CS]
    return c + [("proj_zz2", dict(gq=g, gp=gp, C=C)) for g in GQ for gp in GP for C in CS]


def eval_quantum_inner_outer(Zall, y, tr, te, inner_splits, n, seed):
    """For each quantum config: inner-CV AUC on `tr` and outer AUC on `te` (refit on all `tr`). Returns dict[(kind,params)] -> (inner, outer, secs)."""
    out = {}; t_kernel = {}
    for kind in ("angle", "zz1", "zz2", "proj_zz2"):
        for gq in GQ:
            t0 = time.time(); psi = states(Zall, gq, "zz2" if kind == "proj_zz2" else kind)
            for gp in (GP if kind == "proj_zz2" else [None]):
                K = gram_from_states(psi, kind, n, gp)
                for C in CS:
                    ins = []
                    for a, b in inner_splits:
                        m = SVC(kernel="precomputed", C=C).fit(K[np.ix_(a, a)], y[a]); ins.append(auc(y[b], m.decision_function(K[np.ix_(b, a)])))
                    m = SVC(kernel="precomputed", C=C).fit(K[np.ix_(tr, tr)], y[tr]); o = auc(y[te], m.decision_function(K[np.ix_(te, tr)]))
                    p = dict(gq=gq, C=C) if gp is None else dict(gq=gq, gp=gp, C=C)
                    out[(kind, json.dumps(p, sort_keys=True))] = (float(np.nanmean(ins)), o)
            t_kernel[(kind, gq)] = time.time() - t0
    return out, t_kernel


def cell(scheme, fam, n, seed):
    rows, diag = [], []
    if scheme == "infam":
        ii = sample(fam, seed, CAP_FAM); X, y = EX[ii], LABEL[ii]
        outer = list(StratifiedKFold(5, shuffle=True, random_state=seed).split(X, y)); groups = None
    else:
        tr_idx = np.concatenate([sample(f, seed, CAP_TRAIN_LODO) for f in FAMS if f != fam]); te_idx = sample(fam, seed, CAP_FAM)
        ii = np.concatenate([tr_idx, te_idx]); X, y = EX[ii], LABEL[ii]; groups = FAMILY[ii]
        outer = [(np.arange(len(tr_idx)), np.arange(len(tr_idx), len(ii)))]
    for fold, (tr, te) in enumerate(outer):
        pca = PCA(n_components=n, random_state=seed).fit(X[tr]); Z = pca.transform(X); Z = Z / Z[tr].std(0)
        if scheme == "infam": inner = list(StratifiedKFold(3, shuffle=True, random_state=seed + 1).split(Z[tr], y[tr]))
        else: inner = list(GroupKFold(n_splits=4).split(Z[tr], y[tr], groups[tr]))
        inner = [(tr[a], tr[b]) for a, b in inner]
        res = {}
        t0 = time.time()
        for name, p in classical_configs(n):
            ins = [auc(y[b], fit_classical(name, p, Z[a], y[a], Z[b], seed)) for a, b in inner]
            o = auc(y[te], fit_classical(name, p, Z[tr], y[tr], Z[te], seed))
            res[(name, json.dumps(p, sort_keys=True))] = (float(np.nanmean(ins)), o, "classical")
        t_classical = time.time() - t0
        t0 = time.time(); q, tk = eval_quantum_inner_outer(Z, y, tr, te, inner, n, seed); t_q = time.time() - t0
        for k, (i_, o_) in q.items(): res[k] = (i_, o_, "quantum")
        by_model = {}
        for (m, p), (i_, o_, grp) in res.items():
            if m not in by_model or i_ > by_model[m][0]: by_model[m] = (i_, o_, p, grp)
        for m, (i_, o_, p, grp) in by_model.items():
            rows.append(dict(scheme=scheme, fam=fam, n_qubits=n, seed=seed, fold=fold, model=m, group=grp, inner_auc=i_, outer_auc=o_, params=p, shots=0))
        for grp in ("classical", "quantum"):
            m = max((x for x in by_model.items() if x[1][3] == grp), key=lambda x: x[1][0])
            rows.append(dict(scheme=scheme, fam=fam, n_qubits=n, seed=seed, fold=fold, model=f"BEST_{grp.upper()}", group=grp, inner_auc=m[1][0], outer_auc=m[1][1], params=f"{m[0]}:{m[1][2]}", shots=0))
        rows.append(dict(scheme=scheme, fam=fam, n_qubits=n, seed=seed, fold=fold, model="_timing", group="timing", inner_auc=t_classical, outer_auc=t_q, params="classical_s,quantum_s", shots=0))
        if fold == 0 and seed < 5:  # diagnostics on the chosen configs
            ytr = 2 * y[tr] - 1; yy = np.outer(ytr, ytr).astype(float)
            rb = by_model["RBF-SVM"]; pr = json.loads(rb[2]); d2 = ((Z[tr][:, None, :] - Z[tr][None, :, :]) ** 2).sum(-1); Kc = np.exp(-pr["gamma"] * d2)
            for kind in ("angle", "zz1", "zz2", "proj_zz2"):
                p = json.loads(by_model[kind][2]); K = gram(Z[tr], n, kind, p["gq"], p.get("gp"))
                off = K[np.triu_indices_from(K, 1)]; kta = float((K * yy).sum() / (np.linalg.norm(K) * np.linalg.norm(yy)))
                N = len(K); Kn, Kcn = K * N / np.trace(K), Kc * N / np.trace(Kc); w, V = np.linalg.eigh((Kn + Kn.T) / 2); sq = (V * np.sqrt(np.clip(w, 0, None))) @ V.T
                M = sq @ np.linalg.solve(Kcn + 1e-3 * np.eye(N), sq); g = float(np.sqrt(np.linalg.eigvalsh((M + M.T) / 2).max()))
                diag.append(dict(scheme=scheme, fam=fam, n_qubits=n, seed=seed, kernel=kind, params=by_model[kind][2], offdiag_mean=float(off.mean()), offdiag_var=float(off.var()), kta=kta, geo_diff_vs_rbf=g, sqrt_N=float(np.sqrt(N))))
        if scheme == "infam" and n == 5 and fold == 0 and seed < 5:  # shot-noise study at the selected configs
            rs = np.random.default_rng(seed)
            for kind in ("angle", "zz2"):
                p = json.loads(by_model[kind][2]); K = gram(Z, n, kind, p["gq"])
                for shots in (128, 1024):
                    Ktr = qk.clip_spectrum(qk.shot_noise(K[np.ix_(tr, tr)], shots, rs)); Kte = qk.shot_noise(K[np.ix_(te, tr)], shots, rs, symmetric=False)
                    m = SVC(kernel="precomputed", C=p["C"]).fit(Ktr, y[tr]); rows.append(dict(scheme=scheme, fam=fam, n_qubits=n, seed=seed, fold=fold, model=kind + "_shots", group="quantum_shots", inner_auc=np.nan, outer_auc=auc(y[te], m.decision_function(Kte)), params=by_model[kind][2], shots=shots))
    return rows, diag


tasks = [(SCHEME, f, n, s) for f in FAMS for n in NQ for s in range(NSEEDS)]
if SMOKE: tasks = tasks[:2]
run = T.Run(f"E7_qkernel_{SCHEME}", dict(scheme=SCHEME, n_seeds=NSEEDS, families=FAMS, n_qubits=NQ, cap_per_class=CAP_FAM, cap_train_lodo=CAP_TRAIN_LODO, grids=dict(gq=GQ, C=CS, gp=GP),
            embeddings=json.loads((ROOT / "data" / "embeddings_minilm_l6_v2.json").read_text()), qkernels_sha256=hashlib.sha256((Path(__file__).parent / "qkernels.py").read_bytes()).hexdigest(), smoke=SMOKE),
            0, backend="numpy exact statevector (noiseless) + binomial shot noise at n=5", model_version="qkernels.py (validated vs PennyLane 0.45.1)")
t0 = time.time(); results = Parallel(n_jobs=NJOBS, verbose=5)(delayed(cell)(*t) for t in tasks)
R = pd.DataFrame([r for rr, _ in results for r in rr]); Dg = pd.DataFrame([d for _, dd in results for d in dd])
R.to_parquet(run.dir / "results.parquet", index=False); Dg.to_parquet(run.dir / "diagnostics.parquet", index=False)
run.finish(dict(n_tasks=len(tasks), n_rows=len(R), wall_s=round(time.time() - t0, 1))); T.render_tracker_md(); print("done", len(R), "rows", round(time.time() - t0), "s")
