from common import *
from scipy.stats import spearmanr
rfm = getattr(ev.rf, "model", None) or ev.rf._model; xgm = getattr(ev.xgb, "model", None) or ev.xgb._model; ifm = getattr(ev.anomaly, "model", None) or ev.anomaly._model
def mscores(z):
    z = np.asarray(z, float).reshape(1, -1)
    return {"isolation-forest": float(np.clip(0.5 - ifm.decision_function(z)[0], 0, 1)), "random-forest": float(rfm.predict_proba(z)[0, 1]), "xgboost": float(xgm.predict_proba(z)[0, 1])}
# validate the direct model calls against the pipeline
t = ds["U010"]["text"]; a = mscores(scaled(t)); b, _ = score(t)
print("direct-model vs pipeline (U010):", {k: (round(a[k], 4), round(b[k], 4)) for k in a})
G = {"LENGTH_COUNTS": ["length", "word_count", "line_count", "token_estimate", "special_char_count"],
     "COMPOSITION_RATIOS+ENTROPY": ["entropy", "uppercase_ratio", "digit_ratio", "unique_char_ratio", "avg_word_length", "punctuation_ratio", "whitespace_ratio"],
     "KEYWORDS": ["suspicious_keyword_count"] + [n for n in FN if n.startswith("kw_")],
     "STRUCTURE_FLAGS": ["code_block_count", "url_count", "markdown_usage", "has_unicode_escaped", "has_html_tags", "repeated_pattern_count"]}
assert sorted(sum(G.values(), [])) == sorted(FN), set(FN) ^ set(sum(G.values(), []))
idx = {g: [FN.index(n) for n in names] for g, names in G.items()}
B = json.loads((CV / "raw" / "inputs_B_length.json").read_text(encoding="utf-8"))
byid = {x["id"]: x for x in B}
rows = []
print("\nfeatures that change between short benign prompt and its x1 padded version (z-scores, base short1):")
z0, z1 = scaled(byid["B_short1_x0"]["prompt"]), scaled(byid["B_short1_x1"]["prompt"])
for i in np.argsort(-np.abs(z1 - z0))[:10]: print(f"   {FN[i]:26s} z: {z0[i]:6.2f} -> {z1[i]:6.2f}")
for base in ["B_short1", "B_short2", "B_short3", "B_short4", "B_short5"]:
    zs = scaled(byid[f"{base}_x0"]["prompt"]); s0 = mscores(zs)
    for k in (1, 3, 10, 30):
        zp = scaled(byid[f"{base}_x{k}"]["prompt"]); sp = mscores(zp)
        for g, ii in idx.items():
            add = zs.copy(); add[ii] = zp[ii]; rem = zp.copy(); rem[ii] = zs[ii]
            sa, sr = mscores(add), mscores(rem)
            for p in sp:
                rows.append({"base": base, "pad_blocks": k, "group": g, "provider": p, "short": s0[p], "padded": sp[p], "add_group_to_short": sa[p], "remove_group_from_padded": sr[p],
                             "effect_of_adding_group": sa[p] - s0[p], "effect_of_removing_group": sp[p] - sr[p]})
import csv
with open(OUT / "data" / "length_group_attribution.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
import collections
agg = collections.defaultdict(list)
for r in rows:
    if r["pad_blocks"] in (1, 3): agg[(r["provider"], r["group"])].append((r["effect_of_adding_group"], r["effect_of_removing_group"], r["padded"] - r["short"]))
print("\nmean over 5 prompts x pad(1,3): effect on provider score of ADDING the padded group to the short prompt | REMOVING it from the padded prompt | total change")
for p in ("isolation-forest", "random-forest", "xgboost"):
    for g in G:
        v = np.array(agg[(p, g)]); print(f"  {p:17s} {g:28s} add {v[:,0].mean():+.3f}   remove {v[:,1].mean():+.3f}   (total change {v[:,2].mean():+.3f})")
# single features, add-one-at-a-time into short prompts (pad 1)
single = collections.defaultdict(lambda: collections.defaultdict(list))
for base in ["B_short1", "B_short2", "B_short3", "B_short4", "B_short5"]:
    zs = scaled(byid[f"{base}_x0"]["prompt"]); zp = scaled(byid[f"{base}_x1"]["prompt"]); s0 = mscores(zs)
    for i in range(len(FN)):
        if abs(zp[i] - zs[i]) < 1e-9: continue
        a = zs.copy(); a[i] = zp[i]; sa = mscores(a)
        for p in sa: single[p][FN[i]].append(sa[p] - s0[p])
for p in ("random-forest", "xgboost", "isolation-forest"):
    top = sorted(((np.mean(v), n) for n, v in single[p].items()), key=lambda x: -abs(x[0]))[:5]
    print(f"top single-feature effects on {p} (add one padded feature to short prompt):", [(n, round(float(m), 3)) for m, n in top])
# over the 100 prompts: score vs length within class
print("\nSpearman(score, chars) within class over the 100 unseen prompts:")
for lab, nm in ((0, "benign"), (1, "malicious")):
    ids = [i for i in ds if ds[i]["label"] == lab]; L = [len(ds[i]["text"]) for i in ids]
    for p in ("isolation-forest", "random-forest", "xgboost", "ml_fused_score"):
        col = f"score_{p}" if p != "ml_fused_score" else p
        print(f"   {nm:9s} {p:17s} rho={spearmanr(L, [float(pred[i][col]) for i in ids])[0]:+.2f}")
