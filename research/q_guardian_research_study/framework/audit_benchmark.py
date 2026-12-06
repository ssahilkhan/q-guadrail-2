"""S1 leakage audit: near-duplicate pairs across families + length-as-score AUC (no model training)."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.stats import mannwhitneyu

root = Path(sys.argv[1]); df = pd.read_parquet(root/"data"/"benchmark_v1.parquet")
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(5,5), min_df=1, sublinear_tf=True, dtype=np.float32)
X = vec.fit_transform(df.text.str.lower())
fam = df.family.to_numpy(); n = len(df); THR = 0.90; pairs = []
for s in range(0, n, 1000):
    S = (X[s:s+1000] @ X.T).tocoo()
    m = (S.data >= THR) & ((S.row + s) < S.col) & (fam[S.row + s] != fam[S.col])
    for r, c, v in zip(S.row[m], S.col[m], S.data[m]):
        pairs.append((int(r+s), int(c), float(v)))
pairs_df = pd.DataFrame(pairs, columns=["i","j","cos"])
if len(pairs_df):
    pairs_df["fam_i"]=fam[pairs_df.i]; pairs_df["fam_j"]=fam[pairs_df.j]
    pairs_df["same_label"]=(df.label.to_numpy()[pairs_df.i]==df.label.to_numpy()[pairs_df.j])
    summ = pairs_df.groupby(["fam_i","fam_j","same_label"]).size().reset_index(name="n_pairs")
else: summ = pd.DataFrame()
print("cross-family near-duplicate pairs (char5 tfidf cos>=%.2f): %d" % (THR, len(pairs_df)))
print(summ.to_string() if len(summ) else "none")
pairs_df.to_csv(root/"data"/"near_duplicate_pairs.csv", index=False)

rows=[]
for f,g in df[df.family.isin(["deepset","jackhhao","spml","jbb","trustair"])].groupby("family"):
    for col in ["n_chars","n_words"]:
        a=g[g.label==1][col]; b=g[g.label==0][col]
        u=mannwhitneyu(a,b).statistic; auc=u/(len(a)*len(b)); rows.append((f,col,len(g),round(auc,3)))
print("\nAUC of raw length as a score (malicious > benign):")
print(pd.DataFrame(rows,columns=["family","feature","n","auc"]).to_string(index=False))
pd.DataFrame(rows,columns=["family","feature","n","auc"]).to_csv(root/"data"/"length_auc.csv",index=False)
