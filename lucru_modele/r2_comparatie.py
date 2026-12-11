"""Mandatul 10 §2.4: semnificația reperului R2. `generatia.py` scria în `ref_r2` frecvența obișnuită (uf_baze) = R1 din
examen; examenul (`validare_urmeaza`) definește R2 = `proprie_factor` (z-ul rezidual al țintei × factorul comun, 9 celule,
antrenat pe versiune). Pe un lot COMUN (aceleași evenimente, ținte, orizonturi, timestampuri) se compară valorile și Brier-ul
activității (sus + jos) pentru: R1 (uf_baze), R2 (proprie_factor, calculat cu funcțiile examenului), fluxul (p_sus + p_jos) și
specialistul G1-ACT. Numai citire."""
import json
import sqlite3
import sys

import numpy as np
import pandas as pd

from _comun import PROIECT, log, rezultat

sys.path.insert(0, str(PROIECT))
from pariuai import validare_urmeaza as V            # noqa: E402
from pariuai.company import urmeaza                  # noqa: E402

con = sqlite3.connect(f"file:{(PROIECT / 'date' / 'memorie.db').as_posix()}?mode=ro", uri=True, timeout=60)
acum = con.execute("SELECT MAX(ts) FROM candles").fetchone()[0]
D0 = V._randuri(con, acum)
D0 = D0[D0["ts"] >= D0["ts"].max() - 10 * V.ZI]                      # lot comun: ultimele 10 zile cu rezultat matur
simb = sorted(set(D0["tinta"]) | set(D0["sursa"]))
P = urmeaza.Piata(con, acum, simb, zile=10 + V.FER_ZILE + 12)
car = V._caracteristici(con, P, P.sim)
vers = {v: int(t) for v, t in con.execute("SELECT versiune, antrenat_pana FROM uf_versiuni")}
D = V._repere(D0, P, car, vers)
g = pd.read_sql("SELECT cheie AS event_id, symbol AS tinta, h, p AS p_gen, ref_r2 AS r1_gen, ts_bara, emis_la FROM gen_emisii WHERE cand_id = 'G1-ACT' AND h > 0", con)
D = D.merge(g, on=["event_id", "tinta", "h"], how="inner")
D = D.dropna(subset=["proprie_factor_s", "proprie_factor_j"])
D["y"] = D["clasa"].isin([1, 2]).astype(float)
D["R1"] = D["b_sus"] + D["b_jos"]
D["R2"] = D["proprie_factor_s"] + D["proprie_factor_j"]
D["flux"] = D["p_sus"] + D["p_jos"]
out = {"lot": int(len(D)), "zile": int((D["ts"] // V.ZI).nunique()), "evenimente": int(D["event_id"].nunique()),
       "acelasi_timestamp": bool((D["ts"] == D["ts_bara"]).all()),
       "R1_gen_identic_cu_uf_baze": float(np.abs(D["r1_gen"] - D["R1"]).max()) if len(D) else None,
       "corelatie_R1_R2": round(float(np.corrcoef(D["R1"], D["R2"])[0, 1]), 4) if len(D) > 2 else None,
       "definitii": {"R1": "uf_baze: frecvența obișnuită sus + jos a țintei (versiunea relațiilor)", "R2": V.REGULI["repere"]["proprie_factor"],
                     "flux": "uf_prognoze p_sus + p_jos (relațiile „Cine urmează?”)", "G1-ACT": "specialistul de activitate (gen-1)"},
       "pe_orizont": {}}
for h, x in D.groupby("h"):
    out["pe_orizont"][int(h)] = {"n": int(len(x)), "rata": round(float(x["y"].mean()), 4),
                                 **{f"brier_{k}": round(float(np.mean((x[k].clip(0, 1) - x["y"]) ** 2)), 4) for k in ("R1", "R2", "flux", "p_gen")}}
out["concluzie"] = ("R1 și R2 sunt predictoare diferite (definiții diferite, corelație parțială): verdictele generației numesc explicit comparatorul; "
                    "până acum G1-ACT era comparat numai cu R1")
rezultat("r2_comparatie", out)
log("gata", out["lot"])
