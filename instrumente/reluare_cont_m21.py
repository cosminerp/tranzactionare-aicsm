"""Reluare EXPLORATORIE a conturilor M21/M22 pe cohortele auditului (cote Kraken arhivate, 1 sep – 12 dec 2026), cu mecanica de
producție (`portofoliu_m21.Cont`). [M22 §3] Calendar complet: o zi absentă din cohortă (ex. 30 octombrie, rată lipsă) nu prelungește
pozițiile — expiră la scadență și se închid la prima cotație; ultima fereastră se închide la cotația de la +24 h; lipsurile sunt
raportate explicit; reconciliere pe tranzacție. Varianta marginală primește v_long, v_short, costul și banda cunoscute la decizie
(din scoruri22.csv, refăcute cronologic cu modelul proiectului). Predicțiile sunt scrise direct (istorice): nu e registru prospectiv.

Utilizare: python reluare_cont_m21.py <repo> <director_pachet> [--reconciliere fisier.csv] [--vechi]
  --vechi reproduce măsurarea M21 (fără calendar complet și fără închiderea ultimei ferestre), pentru punte."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, sys.argv[1])
from pariuai import portofoliu_m21 as pm, registru_m21 as rg  # noqa: E402

H = rg.H
pach = Path(sys.argv[2])
a = pd.read_csv(pach / "cohorte_24h.csv")
a["t"] = pd.to_datetime(a["t"], utc=True)
sc = pach / "scoruri22.csv"
if sc.exists():
    s = pd.read_csv(sc)
    s["t"] = pd.to_datetime(s["t"], utc=True)
    a = a.merge(s[["t", "sym", "p", "v_long", "v_short"]], on=["t", "sym"], how="left")
q = {f.stem: pd.read_csv(f, index_col="ts") for f in (pach / "cote").glob("PF_*.csv")}
VECHI = "--vechi" in sys.argv
zile = sorted(a["t"].unique())
calendar = pd.date_range(zile[0], zile[-1], freq="1D", tz="UTC")
lipsa_zile = [str(d.date()) for d in calendar if d not in set(zile)]


def fin(s, de, pana):
    d = q[s]
    cer = list(range((de // H + 1) * H, pana // H * H + 1, H))
    out = []
    for t in cer:
        ts = t // 1000
        if ts not in d.index or not np.isfinite(d.at[ts, "funding_abs"]):
            return None
        mid = (d.at[ts, "bid"] + d.at[ts, "ask"]) / 2
        out.append((t, float(d.at[ts, "funding_abs"]) / mid, float(mid)))     # rata × referința orei = rata absolută pe unitate
    return out


def instantaneu(reg, Tm):
    rows = []
    for s_, d in q.items():
        ts = Tm // 1000
        if ts in d.index:
            rows.append((Tm + 1000, s_, float(d.at[ts, "bid"]), float(d.at[ts, "ask"]), None, None, None, None, "cote-audit", None))
    rg.instantaneu(reg, rows)


out = {"eticheta": "reluare istorică exploratorie (NU predicții emise la timp)", "ferestre_complete": len(zile), "zile_calendar": len(calendar),
       "zile_lipsa_din_cohorta": lipsa_zile}
reconc = []
for strat, col in (("total_logit_economic", "C_economic"),):
    with tempfile.TemporaryDirectory() as td:
        reg = rg.deschide(Path(td) / "r.db")
        cont = pm.Cont(Path(td), "reluare")
        for T, G in a.groupby("t"):
            Tm = int(T.value // 1_000_000)
            for _, r in G.iterrows():
                k = rg.cheie("reluare", strat, r.sym, Tm, 24)
                pl = rg.encode(rg._curat({"k": k, "cohorta": "reluare", "strategie": strat, "simbol": r.sym, "t": Tm, "h": 24, "emis": Tm,
                                          "pondere": float(r[col]), "v_long": r.get("v_long"), "v_short": r.get("v_short"), "cost_pb": 16.0,
                                          "p": r.get("p")}))
                reg.execute("INSERT OR IGNORE INTO pred21 VALUES (?,?,?,?,?,?,?,?)", (k, "reluare", Tm, 24, strat, r.sym, pl, rg.digest(pl)))
        for d in calendar:
            Tm = int(d.value // 1_000_000)
            instantaneu(reg, Tm)
            if d in set(zile):
                cont.pas(reg, Tm, fin, now=lambda Tm=Tm: Tm + 10 ** 7)
            if not VECHI:
                cont.inchide_expirate(reg, fin, now=lambda Tm=Tm: Tm + 10 ** 7)
        Tend = int(calendar[-1].value // 1_000_000) + 24 * H
        if not VECHI:
            instantaneu(reg, Tend)                                       # ultima fereastră: închidere la cotația de la +24 h
            cont.inchide_expirate(reg, fin, now=lambda: Tend + 10 ** 7)
        cont.deconteaza(fin, now=lambda: Tend + 10 ** 7)
        rp = cont.raport(reg, Tend + 10 ** 7)
        o = {}
        for v in pm.VARIANTE:
            x = rp[v]
            o[v] = {k: x.get(k) for k in ("termene", "tranzactii", "variatie_usd", "capital_lichidare_usd", "realizat_usd", "latent_usd", "comisioane_usd",
                                          "alunecare_usd", "finantare_decontata_usd", "cost_iesire_ipotetica_usd", "cost_executie_usd",
                                          "iesiri_la_scadenta_cost_usd", "pastrari_marginale", "refuzuri_marginale", "scadere_maxima_intraperioada_pct",
                                          "economie_executie_fata_de_rotatie_pct", "pozitii")}
        o["ore_finantare_nedecontate"] = rp["ore_finantare_nedecontate"]
        o["experiment_rang_fata_de_doua_treimi"] = rp["experiment_rang_fata_de_doua_treimi"]
        out[strat] = o
        c = sqlite3.connect(cont.db)
        T_ = pd.read_sql("SELECT * FROM tranz21 ORDER BY varianta, ts_cotatie, faza", c)
        c.close()
        reconc.append(T_)
if "--reconciliere" in sys.argv:
    pd.concat(reconc).to_csv(sys.argv[sys.argv.index("--reconciliere") + 1], index=False)
print(json.dumps(rg._curat(out), indent=1, ensure_ascii=False))
