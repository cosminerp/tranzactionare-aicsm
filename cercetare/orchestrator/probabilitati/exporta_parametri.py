"""Parametrii livrati = exact cei ai testului pe 2026 (antrenare pana la 22.12.2025)."""
import numpy as np, pandas as pd, json
from baza import LUCRU, PRAG
from studiu_niveluri import potriveste, LIV
D = pd.read_pickle(LUCRU + "D.pkl"); D["ls2"] = np.log(D.s.astype("f8")**2 + 1e-7).astype("f4")
A = D[D.principal & D.mx7.notna() & (D.zi <= pd.Timestamp(2025, 12, 22))]; A = A.assign(w=1 / A.groupby("zi").s.transform("size"))
P = {"versiune": "niveluri-1", "antrenat_pana_la": "2025-12-22", "randuri": len(A), "lambda": .94, "eps": 1e-7, "istoric_minim": 60, "rang_minim": .005,
     "praguri": PRAG, "procente": [.03, .05, .1, .2], "pas_grila": .05, "directie": "fara avantaj dovedit", "orizont": {}}
for h in (1, 7):
    q = potriveste(A, "V2", h); f = lambda x: np.round(np.asarray(x, float), 6).tolist()
    P["orizont"][str(h)] = {"b": q["b"], "s2": q["s2"], **{k: f(q[k]) for k in ("Gs", "Gj", "Gb", "qs", "qj", "banda")}, "p_sus_baza": round(float(((A[f"rf{h}"] > 0) * A.w).sum() / A.w.sum()), 4)}
json.dump(P, open(LIV + "niveluri_parametri.json", "w")); print({h: (q["b"], q["qs"], q["qj"], q["banda"], q["p_sus_baza"]) for h, q in P["orizont"].items()})
