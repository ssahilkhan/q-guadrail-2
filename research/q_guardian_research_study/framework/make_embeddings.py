"""Sentence embeddings for the five LODO families (run with envs/py313_embed). all-MiniLM-L6-v2, max 256 word-pieces (longer prompts are TRUNCATED), L2-normalised."""
import hashlib, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
import sentence_transformers, torch
from sentence_transformers import SentenceTransformer
ROOT = Path(sys.argv[1]); torch.manual_seed(0)
df = pd.read_parquet(ROOT / "data" / "benchmark_v1.parquet"); df = df[df.family.isin(["deepset", "jackhhao", "spml", "jbb", "trustair"])].reset_index(drop=True)
name = "sentence-transformers/all-MiniLM-L6-v2"; m = SentenceTransformer(name, device="cpu")
t0 = time.time(); X = m.encode(df.text.tolist(), batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype(np.float32); dt = time.time() - t0
out = ROOT / "data" / "embeddings_minilm_l6_v2.npz"; np.savez_compressed(out, ids=df.id.values.astype(str), X=X)
info = dict(model=name, max_seq_length=int(m.max_seq_length), n=len(df), dim=int(X.shape[1]), seconds=round(dt, 1), sha256=hashlib.sha256(out.read_bytes()).hexdigest(),
            sentence_transformers=sentence_transformers.__version__, torch=torch.__version__, benchmark_sha256=hashlib.sha256((ROOT / "data" / "benchmark_v1.parquet").read_bytes()).hexdigest(),
            frac_truncated=float(np.mean([len(m.tokenizer.encode(t, add_special_tokens=True, truncation=False)) > m.max_seq_length for t in df.text.sample(1000, random_state=0)])))
(ROOT / "data" / "embeddings_minilm_l6_v2.json").write_text(json.dumps(info, indent=1)); print(json.dumps(info, indent=1))
