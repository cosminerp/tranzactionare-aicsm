"""Reluare EXPLORATORIE a contului M21 pe cohortele auditului (cote Kraken reale, sep–dec 2026): aceeași mecanică ca în producție,
cu predicțiile scrise direct (fără fereastra de emitere, fiind istorice). Compară rotația cu diferența și cu executie21."""
import json, sqlite3, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, sys.argv[1])
from pariuai import registru_m21 as rg, portofoliu_m21 as pm
pach = Path(sys.argv[2])
a = pd.read_csv(pach / "cohorte_24h.csv"); a["t"] = pd.to_datetime(a["t"], utc=True)
q = {f.stem: pd.read_csv(f, index_col="ts") for f in (pach / "cote").glob("PF_*.csv")}
out = {}
for strat, col in (("total_logit_economic", "C_economic"), ("A_economic", "A_economic")):
    with tempfile.TemporaryDirectory() as td:
        reg = rg.deschide(Path(td) / "r.db")
        cont = pm.Cont(Path(td))
        pm.STRATEGIE = strat
        for T, G in a.groupby("t"):
            Tm = int(T.value // 1_000_000)
            for _, r in G.iterrows():
                k = rg.cheie("reluare", strat, r.sym, Tm, 24)
                pl = rg.encode({"k": k, "cohorta": "reluare", "strategie": strat, "simbol": r.sym, "t": Tm, "h": 24, "emis": Tm,
                                "pondere": float(r[col])})
                reg.execute("INSERT OR IGNORE INTO pred21 VALUES (?,?,?,?,?,?,?,?)", (k, "reluare", Tm, 24, strat, r.sym, pl, rg.digest(pl)))
            # cotația agregată etichetată la t este aproximată la sfârșitul orei (ca în audit): instantaneu la t + 1 s
            rows = []
            for s, d in q.items():
                ts = Tm // 1000
                if ts in d.index:
                    rows.append((Tm + 1000, s, float(d.at[ts, "bid"]), float(d.at[ts, "ask"]), None, None, None, None, "cote-audit", None))
            rg.instantaneu(reg, rows)
        def fin(s, de, pana):
            d = q[s]; ts0, ts1 = de // 1000, pana // 1000
            r = d[(d.index > ts0 - 3600 + 1) & (d.index <= ts1 - 3600)]           # funding_abs pe orele de deținere (ca în audit)
            mid = (d["bid"] + d["ask"]) / 2
            return list((r["funding_abs"] / mid.loc[r.index]).astype(float)) if len(r) else None
        for T in sorted(a["t"].unique()):
            Tm = int(pd.Timestamp(T).value // 1_000_000)
            cont.pas(reg, Tm, fin, now=lambda Tm=Tm: Tm + 10 ** 7)
        rp = cont.raport()
        c = sqlite3.connect(cont.db)
        out[strat] = {v: {k: rp[v].get(k) for k in ("termene", "tranzactii", "cost_executie_usd", "finantare_usd", "capital_lichidare_usd", "variatie_usd",
                                                     "scadere_maxima_intraperioada_pct", "expunere_bruta_medie_pct")} for v in pm.VARIANTE}
        out[strat]["economie_executie_pct"] = rp["economie_executie_pct"]
        n = len(a["t"].unique())
        out[strat]["cost_mediu_pb_pe_termen"] = {v: round(rp[v]["cost_executie_usd"] / pm.CAPITAL * 1e4 / n, 3) for v in pm.VARIANTE}
print(json.dumps(out, indent=1, ensure_ascii=False))
