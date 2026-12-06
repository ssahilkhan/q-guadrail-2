import pandas as pd, glob
b=r"D:\Projects\Quantum\Q_Gaudrail_research\data_raw"
nc=pd.concat([pd.read_parquet(f) for f in glob.glob(b+r"\neuralchemy__Prompt-injection-dataset\core__*.parquet")])
print("neuralchemy core", len(nc)); print(pd.crosstab(nc.source, nc.label)); print(pd.crosstab(nc.category, nc.label))
jh=pd.concat([pd.read_parquet(f) for f in glob.glob(b+r"\jackhhao__*\*.parquet")]); print(jh.type.value_counts().to_dict())
sp=pd.read_parquet(glob.glob(b+r"\reshabhs__*\*.parquet")[0]); print("SPML", sp['Prompt injection'].value_counts().to_dict(), sp['Source'].value_counts(dropna=False).head(6).to_dict(), "unique user prompts", sp['User Prompt'].nunique())
ni=pd.concat([pd.read_parquet(f) for f in glob.glob(b+r"\leolee99__*\*.parquet")]); print("NotInject", len(ni), ni.prompt.nunique())
