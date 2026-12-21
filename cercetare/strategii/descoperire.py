import sys, json, numpy as np, pandas as pd
sys.path.insert(0, "/home/claude/strat")
from familii import *
rows = []
for nume, (z, un) in REZ.items():
    a, _ = imparte(z)
    s = stat(a)
    zs = ruleaza  # placeholder
    rows.append({"varianta": nume, "unitate": un, **{k: float(v) if v is not None else None for k, v in s.items()}})
df = pd.DataFrame(rows)
df.to_csv("/home/claude/strat/descoperire.csv", index=False)
print(len(df), "variante")
