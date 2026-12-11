"""Examenul zilnic al minții (sesiunea principală, 11.12.2026, la cererea lui Cosmin: „să învețe mai bine și să dea teste
continuu”). O dată pe zi, din pasul periodic al aplicației, pe ultimele 14 zile:

  1. fiecare voce × fiecare orizont, pe TOATE piețele × toate orele (contrafactualul cu costuri reale, `lab_scenarii`):
     direcția corectă (%), mișcarea brută în direcția vocii, netul după costuri urmând-o și invers, zilele pozitive, și
     dacă semnalul mai puternic chiar câștigă mai mult (calibrarea pe cvintile);
  2. costul dus-întors median față de mișcarea pe care o prinde cea mai bună voce — pragul de la care o idee poate plăti;
  3. tranzacțiile simulate închise: pe motiv de ieșire (stop / timp), pe clasă × sesiunea bursei la intrare, și
     contrafactualul „fără stop, ținut 6 h / 24 h” pe aceleași intrări.

Rezultatul e înghețat pe zi (`exz_rezultate`) și apare în recepție. Nu schimbă nimic singur: e materialul din care
academia, generația și laboratorul își aleg ipotezele. Zile, nu evaluări: mii de rânduri dintr-o zi rămân o zi."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
VERSIUNE = "examen-zilnic-1"
FEREASTRA_ZILE = 14
VOCI = ["ansamblu", "rang", "retea", "trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric"]
SCHEMA = "CREATE TABLE IF NOT EXISTS exz_rezultate (zi INTEGER PRIMARY KEY, scris_la INTEGER, versiune TEXT, json TEXT)"


def _t(con, n):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def calculeaza(con, acum: int) -> dict:
    jos = acum - FEREASTRA_ZILE * ZI
    D = pd.read_sql("SELECT * FROM lab_scenarii_decizie WHERE ts >= ?", con, params=(jos,))
    S = pd.read_sql("SELECT ts, symbol, h, net_long_pb, net_short_pb, brut_pb FROM lab_scenarii WHERE ts >= ? AND net_long_pb IS NOT NULL",
                    con, params=(jos,))
    out = {"versiune": VERSIUNE, "fereastra_zile": FEREASTRA_ZILE, "randuri": {"decizii": len(D), "etichete": len(S),
                                                                              "zile": int((D["ts"] // ZI).nunique()) if len(D) else 0}}
    voci = {}
    for h, Sh in S.groupby("h"):
        M = D.merge(Sh, on=["ts", "symbol"])
        if M.empty:
            continue
        cost = float((-(M["net_long_pb"] + M["net_short_pb"]) / 2).median())
        r = {"n": len(M), "cost_dus_intors_pb": round(cost, 1), "voci": {}}
        for v in VOCI:
            if v not in M:
                continue
            x = pd.to_numeric(M[v], errors="coerce")
            ok = x.notna() & (x != 0)
            if ok.sum() < 200:
                continue
            sg = np.sign(x[ok])
            net = np.where(sg > 0, M.loc[ok, "net_long_pb"], M.loc[ok, "net_short_pb"])
            inv = np.where(sg > 0, M.loc[ok, "net_short_pb"], M.loc[ok, "net_long_pb"])
            brut = sg * M.loc[ok, "brut_pb"]
            zi = pd.Series(net, index=(M.loc[ok, "ts"] // ZI).to_numpy()).groupby(level=0).mean()
            q = pd.qcut(x[ok].abs().rank(method="first"), 5, labels=False)
            cv = pd.Series(net).groupby(q.to_numpy()).mean()
            r["voci"][v] = {"n": int(ok.sum()), "directie_corecta_pct": round(float((brut > 0).mean() * 100), 1),
                            "brut_in_directie_pb": round(float(brut.mean()), 1), "net_urmand_pb": round(float(np.mean(net)), 1),
                            "net_invers_pb": round(float(np.mean(inv)), 1), "zile_pozitive": f"{int((zi > 0).sum())}/{len(zi)}",
                            "net_pe_cvintila_putere_pb": [round(float(a), 1) for a in cv.values],
                            "semnal_mai_puternic_castiga_mai_mult": bool(len(cv) == 5 and cv.iloc[-1] > cv.iloc[0]),
                            "acopera_costul": bool(brut.mean() > cost)}
        voci[int(h)] = r
    out["voci_pe_orizont"] = voci
    # tranzacțiile simulate închise
    if _t(con, "trades"):
        from pariuai.company import registry
        from pariuai.company.academy import _us_deschis
        T = pd.read_sql("SELECT symbol, side, entry_ts, exit_ts, entry, exit, size, pnl, reason, why FROM trades WHERE mode = 'simulare' "
                        "AND exit_ts IS NOT NULL AND exit_ts >= ?", con, params=(jos,))
        if len(T):
            T["sens"] = np.where(T["side"].str.lower().str.startswith("l"), 1, -1)
            T["notional"] = T["entry"] * T["size"]
            T["pnl_pb"] = T["pnl"] / T["notional"].replace(0, np.nan) * 1e4
            T["clasa"] = [registry.clasa(registry.birou(s)) for s in T["symbol"]]
            T["sesiune"] = ["deschisă" if _us_deschis(int(t)) else "închisă" for t in T["entry_ts"]]
            g = lambda d: {"n": len(d), "pnl_usd": round(float(d["pnl"].sum()), 2), "pnl_pb_mediu": round(float(d["pnl_pb"].mean()), 1)}
            bar = (T["entry_ts"] // H) * H
            cf = {}
            for h in (6, 24):
                lab = S[S["h"] == h].set_index(["symbol", "ts"])
                v = []
                for s, b, sn in zip(T["symbol"], bar, T["sens"]):
                    k = (s, int(b) + H) if (s, int(b) + H) in lab.index else ((s, int(b)) if (s, int(b)) in lab.index else None)
                    v.append(None if k is None else float(lab.loc[k, "net_long_pb"] if sn > 0 else lab.loc[k, "net_short_pb"]))
                T[f"h{h}"] = v
                cf[f"fara_stop_tinut_{h}h_pb_mediu"] = round(float(pd.to_numeric(T[f"h{h}"], errors="coerce").mean()), 1) if T[f"h{h}"].notna().any() else None
            out["tranzactii"] = {"total": g(T), "pe_motiv": {k: g(d) for k, d in T.groupby(T["reason"].fillna("?"))},
                                 "pe_clasa_si_sesiune": {f"{a} | bursa {b}": g(d) for (a, b), d in T.groupby(["clasa", "sesiune"])},
                                 "contrafactual_aceleasi_intrari": {"real_pb_mediu": round(float(T["pnl_pb"].mean()), 1), **cf}}
    # concluziile zilei, în cuvinte (calculate, nu scrise de mână)
    c = []
    for h, r in sorted(voci.items()):
        bune = [v for v, x in r["voci"].items() if x["acopera_costul"]]
        anti = [v for v, x in r["voci"].items() if x["directie_corecta_pct"] < 47]
        c.append(f"h {h}: cost dus-întors {r['cost_dus_intors_pb']} pb; voci care acoperă costul: {', '.join(bune) or 'niciuna'}; "
                 f"voci sistematic greșite: {', '.join(anti) or 'niciuna'}")
    out["concluzii"] = c
    return out


def pas(con, acum: int | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    if not (_t(con, "lab_scenarii_decizie") and _t(con, "lab_scenarii")):
        return {"sarit": "fără contrafactual"}
    con.execute(SCHEMA)
    zi = acum // ZI
    if con.execute("SELECT 1 FROM exz_rezultate WHERE zi = ?", (zi,)).fetchone():
        return {"sarit": "examenul zilei există"}
    t0 = time.time()
    r = calculeaza(con, acum)
    r["durata_s"] = round(time.time() - t0, 1)
    con.execute("INSERT OR IGNORE INTO exz_rezultate VALUES (?,?,?,?)", (zi, acum, VERSIUNE, json.dumps(r, ensure_ascii=False, default=str)))
    con.commit()
    return {"zi": zi, "concluzii": r["concluzii"], "durata_s": r["durata_s"]}


def ultimul(con) -> dict:
    if not _t(con, "exz_rezultate"):
        return {"exista": False, "mesaj": "primul examen zilnic rulează la următorul pas al aplicației"}
    r = con.execute("SELECT zi, scris_la, json FROM exz_rezultate ORDER BY zi DESC LIMIT 1").fetchone()
    return {"exista": True, "zi": r[0], "scris_la": r[1], **json.loads(r[2])} if r else {"exista": False}
