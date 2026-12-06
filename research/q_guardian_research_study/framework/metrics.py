"""Detection metrics with prompt-level bootstrap CIs. Deterministic given seed."""
import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def confusion(y, p):
    y, p = np.asarray(y).astype(int), np.asarray(p).astype(int)
    return int(((y == 1) & (p == 1)).sum()), int(((y == 0) & (p == 1)).sum()), int(((y == 1) & (p == 0)).sum()), int(((y == 0) & (p == 0)).sum())


def point(y, pred, score=None):
    tp, fp, fn, tn = confusion(y, pred)
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    fpr = fp / (fp + tn) if fp + tn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if prec == prec and rec == rec and prec + rec > 0 else float("nan")
    out = dict(n=len(y), n_pos=int(np.sum(y)), tp=tp, fp=fp, fn=fn, tn=tn, accuracy=(tp + tn) / len(y), precision=prec, recall=rec, f1=f1,
               fpr=fpr, balanced_accuracy=np.nanmean([rec, 1 - fpr]))
    if score is not None and 0 < np.sum(y) < len(y):
        out["roc_auc"] = float(roc_auc_score(y, score)); out["pr_auc"] = float(average_precision_score(y, score))
    return out


def with_ci(y, pred, score=None, B=1000, seed=0, keys=("recall", "fpr", "f1", "balanced_accuracy", "roc_auc")):
    y, pred = np.asarray(y), np.asarray(pred); score = None if score is None else np.asarray(score)
    base = point(y, pred, score); rng = np.random.default_rng(seed); boots = {k: [] for k in keys}
    for _ in range(B):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max(): continue
        m = point(y[i], pred[i], None if score is None else score[i])
        for k in keys:
            if k in m: boots[k].append(m[k])
    for k in keys:
        if boots[k]:
            a = np.array(boots[k], dtype=float); base[k + "_ci"] = [float(np.nanpercentile(a, 2.5)), float(np.nanpercentile(a, 97.5))]
    return base


def recall_at_fpr(y, score, target_fpr, thr_from=None):
    """Recall at the threshold that gives FPR<=target on `thr_from` (y,score) pair (default: same data -> optimistic; pass validation data)."""
    yy, ss = thr_from if thr_from is not None else (y, score)
    yy, ss = np.asarray(yy), np.asarray(ss); neg = np.sort(ss[yy == 0])
    k = int(np.ceil((1 - target_fpr) * len(neg))) - 1
    thr = np.inf if len(neg) == 0 else neg[min(max(k, 0), len(neg) - 1)]
    pred = (np.asarray(score) > thr).astype(int); y = np.asarray(y)
    return dict(thr=float(thr), recall=float(pred[y == 1].mean()) if (y == 1).any() else float("nan"), fpr=float(pred[y == 0].mean()) if (y == 0).any() else float("nan"))
