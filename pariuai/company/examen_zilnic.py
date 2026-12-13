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
VERSIUNE = "examen-zilnic-2"
# Istoricul formulei (mandatul 13 §2):
#  examen-zilnic-1 (11.12 16:05): `acopera_costul` = media BRUTĂ a vocii > costul MEDIAN al întregului orizont — greșit când
#     costul e asimetric (250 de direcții corecte, +10 pb brut, cost 1 pb pe 150 și 100 pb pe 100: v1 spunea True la un net de
#     −30,6 pb); contrafactualul lua eticheta barei următoare sau, lipsă, a celei curente, iar media reală și cea alternativă
#     puteau avea populații diferite; cvintilele cu rank(method="first") depindeau de ordinea rândurilor la semnale egale.
#  examen-zilnic-2: verdictul descriptiv pe NETUL efectiv al acelorași observații; media pe semnal separată de randamentul
#     agregat ponderat cu expunerea (|semnal|) și de verdictul statistic (care e al examenelor prospective, nu al acestui
#     raport); cost necunoscut ⇒ rezultat incomplet; contrafactualul pe ID-ul intrării, la prima fotografie executabilă după
#     intrare (nu înainte), aceeași populație matură pentru ambele medii, cu perechi incluse / lipsă / nemature;
#     cvintile pe valori (legăturile cad în aceeași cvintilă) — stabile la permutarea rândurilor.
FEREASTRA_ZILE = 14
VOCI = ["ansamblu", "rang", "retea", "trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric"]
SCHEMA = "CREATE TABLE IF NOT EXISTS exz_rezultate (zi INTEGER PRIMARY KEY, scris_la INTEGER, versiune TEXT, json TEXT)"
ARHIVA = "CREATE TABLE IF NOT EXISTS exz_arhiva (zi INTEGER, versiune TEXT, scris_la INTEGER, json TEXT, PRIMARY KEY (zi, versiune))"


def _t(con, n):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def evalueaza_voce(M: pd.DataFrame, v: str) -> dict:
    """O voce pe un orizont. `M` are coloanele vocii, net_long_pb, net_short_pb, brut_pb, ts. Verdictul descriptiv se dă pe
    netul efectiv al ACELORAȘI observații (nu pe media brută față de costul median al orizontului)."""
    x = pd.to_numeric(M[v], errors="coerce")
    ok = x.notna() & (x != 0)
    if ok.sum() < 200:
        return {"n": int(ok.sum()), "incomplet": "sub 200 de observații"}
    sg = np.sign(x[ok]).to_numpy()
    nl, ns = M.loc[ok, "net_long_pb"].to_numpy(float), M.loc[ok, "net_short_pb"].to_numpy(float)
    net = np.where(sg > 0, nl, ns)
    inv = np.where(sg > 0, ns, nl)
    brut = sg * M.loc[ok, "brut_pb"].to_numpy(float)
    cunoscut = np.isfinite(net)
    w = np.abs(x[ok].to_numpy(float))
    zi = pd.Series(net[cunoscut], index=(M.loc[ok, "ts"].to_numpy()[cunoscut] // ZI)).groupby(level=0).mean()
    a = np.abs(x[ok].to_numpy(float))[cunoscut]
    try:
        q = pd.qcut(a, 5, labels=False, duplicates="drop")          # pe valori: legăturile cad în aceeași cvintilă
    except ValueError:
        q = np.zeros(len(a), dtype=int)
    cv = pd.Series(net[cunoscut]).groupby(np.asarray(q)).mean()
    complet = bool(cunoscut.all())
    net_mediu = float(np.mean(net[cunoscut])) if cunoscut.any() else None
    return {"n": int(ok.sum()), "cu_cost_cunoscut": int(cunoscut.sum()),
            "directie_corecta_pct": round(float((brut > 0).mean() * 100), 1),
            "brut_in_directie_pb": round(float(np.nanmean(brut)), 1),
            "net_urmand_pb": None if net_mediu is None else round(net_mediu, 1),
            "net_ponderat_expunere_pb": round(float(np.sum(w[cunoscut] * net[cunoscut]) / np.sum(w[cunoscut])), 1) if cunoscut.any() and np.sum(w[cunoscut]) > 0 else None,
            "net_invers_pb": round(float(np.nanmean(inv)), 1), "zile_pozitive": f"{int((zi > 0).sum())}/{len(zi)}",
            "net_pe_cvintila_putere_pb": [round(float(a_), 1) for a_ in cv.values],
            "semnal_mai_puternic_castiga_mai_mult": bool(len(cv) >= 2 and cv.iloc[-1] > cv.iloc[0]),
            "acopera_costul": (net_mediu > 0) if complet and net_mediu is not None else None,
            "incomplet": None if complet else f"{int((~cunoscut).sum())} observații fără cost cunoscut",
            "nota": "descriptiv pe aceleași observații; verdictul statistic e al examenelor prospective (zile noi)"}


def tranzactii(con, S: pd.DataFrame, jos: int) -> dict:
    """Tranzacțiile simulate închise: netul complet din registru (mandatul 13), pe motiv, clasă × sesiune, și contrafactualul
    „ținut h ore fără stop” pe ID-ul intrării, la prima fotografie executabilă DUPĂ intrare, pe aceeași populație matură."""
    from pariuai.company import registry
    from pariuai.company.academy import _us_deschis
    from pariuai import net_complet
    T = pd.read_sql("SELECT id, symbol, side, entry_ts, exit_ts, entry, exit, size, pnl, reason, why FROM trades WHERE mode = 'simulare' "
                    "AND exit_ts IS NOT NULL AND exit_ts >= ?", con, params=(jos,))
    if T.empty:
        return {"total": {"n": 0}}
    N = net_complet.per_tranzactie(con, list(T["id"]))
    T = T.merge(N[["trade_id", "net_complet", "finantare"]], left_on="id", right_on="trade_id", how="left")
    T["sens"] = np.where(T["side"].str.lower().str.startswith("l"), 1, -1)
    T["notional"] = T["entry"] * T["size"]
    T["net"] = T["net_complet"].fillna(T["pnl"])
    T["net_pb"] = T["net"] / T["notional"].replace(0, np.nan) * 1e4
    T["clasa"] = [registry.clasa(registry.birou(s) or "Z") for s in T["symbol"]]   # fără birou (monedă stabilă): „special”
    T["sesiune"] = ["deschisă" if _us_deschis(int(t)) else "închisă" for t in T["entry_ts"]]
    g = lambda d: {"n": len(d), "net_complet_usd": round(float(d["net"].sum()), 2), "net_pb_mediu": round(float(d["net_pb"].mean()), 1)}
    cf = {}
    acum = int(time.time() * 1000)
    for h in (6, 24):
        Sh = S[S["h"] == h]
        idx = {s: g_.sort_values("ts") for s, g_ in Sh.groupby("symbol")}
        inc, lip, nem, real, alt = 0, 0, 0, [], []
        for r in T.itertuples():
            s = idx.get(r.symbol)
            # prima fotografie executabilă la sau după intrare (cel mult 1 h), niciodată una dinainte
            cand = s[(s["ts"] >= r.entry_ts) & (s["ts"] <= r.entry_ts + H)] if s is not None else None
            if cand is None or cand.empty:
                if r.entry_ts + (h + 1) * H > acum:
                    nem += 1
                else:
                    lip += 1
                continue
            v = float(cand["net_long_pb"].iloc[0] if r.sens > 0 else cand["net_short_pb"].iloc[0])
            if not np.isfinite(v) or not np.isfinite(r.net_pb):
                lip += 1
                continue
            inc += 1
            real.append(r.net_pb)
            alt.append(v)
        cf[f"tinut_{h}h"] = {"perechi_incluse": inc, "lipsa": lip, "nemature": nem,
                             "real_pb_mediu": round(float(np.mean(real)), 1) if real else None,
                             "alternativ_pb_mediu": round(float(np.mean(alt)), 1) if alt else None,
                             "nota": "aceeași populație: numai intrările cu ambele rezultate mature"}
    return {"total": g(T), "pe_motiv": {k: g(d) for k, d in T.groupby(T["reason"].fillna("?"))},
            "pe_clasa_si_sesiune": {f"{a} | bursa {b}": g(d) for (a, b), d in T.groupby(["clasa", "sesiune"])},
            "contrafactual_aceleasi_intrari": cf,
            "definitie_net": "net complet = Σ registru pe trade_id: pnl brut + comision intrare + comision ieșire + finanțare"}


def calculeaza(con, acum: int) -> dict:
    jos = acum - FEREASTRA_ZILE * ZI
    D = pd.read_sql("SELECT * FROM lab_scenarii_decizie WHERE ts >= ?", con, params=(jos,))
    S = pd.read_sql("SELECT ts, symbol, h, net_long_pb, net_short_pb, brut_pb FROM lab_scenarii WHERE ts >= ? AND brut_pb IS NOT NULL",
                    con, params=(jos,))       # costul lipsă rămâne NaN: observația se marchează incompletă, nu dispare
    out = {"versiune": VERSIUNE, "fereastra_zile": FEREASTRA_ZILE, "randuri": {"decizii": len(D), "etichete": len(S),
                                                                              "zile": int((D["ts"] // ZI).nunique()) if len(D) else 0}}
    voci = {}
    for h, Sh in S.groupby("h"):
        M = D.merge(Sh, on=["ts", "symbol"])
        if M.empty:
            continue
        r = {"n": len(M), "voci": {}}
        cost = (-(M["net_long_pb"] + M["net_short_pb"]) / 2).dropna()  # costul dus-întors implicit pe fiecare observație
        r["cost_dus_intors_pb"] = round(float(cost.median()), 1)
        r["cost_dus_intors_mediu_pb"] = round(float(cost.mean()), 1)
        for v in VOCI:
            if v not in M:
                continue
            r["voci"][v] = evalueaza_voce(M, v)
        voci[int(h)] = r
    out["voci_pe_orizont"] = voci
    # tranzacțiile simulate închise
    if _t(con, "trades"):
        out["tranzactii"] = tranzactii(con, S, jos)
    # concluziile zilei, în cuvinte (calculate, nu scrise de mână)
    c = []
    for h, r in sorted(voci.items()):
        bune = [v for v, x in r["voci"].items() if x.get("acopera_costul")]
        incomplete = [v for v, x in r["voci"].items() if x.get("acopera_costul") is None]
        anti = [v for v, x in r["voci"].items() if x.get("directie_corecta_pct", 100) < 47]
        c.append(f"h {h}: cost dus-întors {r['cost_dus_intors_pb']} pb; voci care acoperă costul: {', '.join(bune) or 'niciuna'}; "
                 f"voci sistematic greșite: {', '.join(anti) or 'niciuna'}"
                 + (f"; incomplete (cost necunoscut): {', '.join(incomplete)}" if incomplete else ""))
    out["concluzii"] = c
    return out


def pas(con, acum: int | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    if not (_t(con, "lab_scenarii_decizie") and _t(con, "lab_scenarii")):
        return {"sarit": "fără contrafactual"}
    con.execute(SCHEMA)
    con.execute(ARHIVA)
    zi = acum // ZI
    ex = con.execute("SELECT versiune FROM exz_rezultate WHERE zi = ?", (zi,)).fetchone()
    if ex and ex[0] == VERSIUNE:
        return {"sarit": "examenul zilei există"}
    # o formulă nouă: rezultatele vechi se păstrează în arhivă cu versiunea lor, apoi se recalculează (toate zilele)
    for z, sl, v, j in con.execute("SELECT zi, scris_la, versiune, json FROM exz_rezultate WHERE versiune != ?", (VERSIUNE,)).fetchall():
        con.execute("INSERT OR IGNORE INTO exz_arhiva VALUES (?,?,?,?)", (z, v, sl, j))
    con.execute("DELETE FROM exz_rezultate WHERE versiune != ?", (VERSIUNE,))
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
