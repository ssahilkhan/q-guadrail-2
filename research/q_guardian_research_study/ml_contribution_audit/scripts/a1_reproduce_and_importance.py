from common import *
print("n features:", len(FN), "| scaler n_features_in_:", ev.scaler.n_features_in_)
# 1. reproduce recorded API scores in-process
mx = {p: 0.0 for p in PROV + ["fusion"]}; n = 0
rows = []
for tid, x in ds.items():
    sc, rep = score(x["text"]); r = pred[tid]; n += 1
    for p in PROV:
        mx[p] = max(mx[p], abs(sc.get(p, 0) - float(r[f"score_{p}"])))
    mx["fusion"] = max(mx["fusion"], abs(sc["fusion"] - float(r["ml_fused_score"])))
print("max |in-process - recorded API| per provider (API rounds to 4 dp):", {k: round(v, 5) for k, v in mx.items()})
# 2. global importances
def top(imp, k=12):
    o = np.argsort(-imp)[:k]; return [(FN[i], round(float(imp[i]), 4)) for i in o]
rf, xgb = ev.rf, ev.xgb
rfm = getattr(rf, "model", None) or getattr(rf, "_model", None); xgm = getattr(xgb, "model", None) or getattr(xgb, "_model", None)
imp = {"random-forest": rfm.feature_importances_, "xgboost": xgm.feature_importances_}
for k, v in imp.items(): print(k, "top features:", top(v))
ifm = getattr(ev.anomaly, "model", None) or getattr(ev.anomaly, "_model", None)
print("iso-forest params: n_estimators", ifm.n_estimators, "contamination", getattr(ifm, "contamination", None), "offset_", round(float(ifm.offset_), 4), "max_samples_", ifm.max_samples_)
print("RF n_estimators", rfm.n_estimators, "class_weight", rfm.class_weight, "max_depth", rfm.max_depth, "classes", rfm.classes_)
print("XGB params:", {k: v for k, v in xgm.get_params().items() if k in ("n_estimators","max_depth","learning_rate","scale_pos_weight","objective")})
mean = ev.scaler.mean_; scl = ev.scaler.scale_
lens = ["length","word_count","line_count","token_estimate","special_char_count"]
print("scaler mean/scale for length features:", {n: (round(float(mean[FN.index(n)]),2), round(float(scl[FN.index(n)]),2)) for n in lens})
json.dump({"feature_names": FN, "rf_importance": {FN[i]: float(imp["random-forest"][i]) for i in range(len(FN))}, "xgb_importance": {FN[i]: float(imp["xgboost"][i]) for i in range(len(FN))},
           "scaler_mean": {FN[i]: float(mean[i]) for i in range(len(FN))}, "scaler_scale": {FN[i]: float(scl[i]) for i in range(len(FN))}}, open(OUT / "data" / "model_inspection.json", "w"), indent=1)
