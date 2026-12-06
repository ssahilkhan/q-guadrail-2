import sys, glob, os, pandas as pd
base = sys.argv[1]
for d in sorted(glob.glob(os.path.join(base, "*"))):
    if not os.path.isdir(d): continue
    for f in sorted(glob.glob(os.path.join(d, "*.parquet"))):
        df = pd.read_parquet(f)
        print(f"{os.path.basename(d)} | {os.path.basename(f)} | rows={len(df)} | cols={list(df.columns)}")
        if len(df): print("   sample:", {c: str(df.iloc[0][c])[:70] for c in df.columns})
        for c in df.columns:
            if df[c].dtype==object or str(df[c].dtype).startswith('int') or str(df[c].dtype)=='bool':
                try: nu = df[c].nunique(dropna=False)
                except TypeError: continue
                if nu <= 8: print(f"   {c} counts:", df[c].value_counts(dropna=False).to_dict())

