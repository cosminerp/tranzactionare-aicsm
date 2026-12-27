"""Examenul modelelor AI din afară, pe piețele noastre. Hotărât înainte de cifre (27.12.2026): în fiecare joi din iulie 2024 până în decembrie 2026, modelul vede numai lumânările zilnice de dinainte și spune cât urcă fiecare piață în 7 zile.
Trece dacă ordinea lui se potrivește cu ce a urmat (corelație de rang, t >= 2,5 pe săptămâni) și aduce ceva peste Modelul zilnic 2 (t >= 2 după ce scoatem ce știa deja acela). Numai citire de date publice; niciun ordin."""
import json, sys, time
from pathlib import Path
import numpy as np
AICI = Path(__file__).resolve().parent; REZ = AICI.parent
def date():
    z = np.load(AICI / "examen_externe.npz", allow_pickle=False); return {k: z[k] for k in z.files}
def joi(D, minim=120, cate=120):
    """(indicele zilei, piețele) pentru fiecare joi: cel puțin `minim` zile întregi de istorie, cele mai tranzacționate `cate`"""
    for i, zi in enumerate(D["zile"]):
        if zi % 7 == 0 and zi >= 19908 and i + 7 <= len(D["zile"]):                      # 04.07.2024
            H = np.isfinite(D["c"][i - minim:i]).all(0) & (D["med"][i] > 2e5); j = np.flatnonzero(H); yield i, j[np.argsort(-D["med"][i][j])][:cate]
def scrie(nume, D, R, extra):
    f = REZ / f"rezultate_examen_{nume}.json"; f.write_text(json.dumps({**extra, "zile": [int(D["zile"][i]) for i, _, _ in R], "piete": [[str(D["sim"][k]) for k in j] for _, j, _ in R], "scor": [[None if x != x else round(float(x), 6) for x in s] for _, _, s in R]}), encoding="utf-8"); print("scris", f, len(R), flush=True)
