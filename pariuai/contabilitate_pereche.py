"""[CONT] Conturile pereche ale politicilor (mandatul 10 §3, mandatul 08 §4 = M5, mandatul 07 §1 / 05 §3 = M3 / U3).
Versiunea `pereche-2` (r27: cascada U3 brut → cost → întârziere, contul abținerilor, zilele lipsă). SIMULARE, în umbră: numai citire din baza aplicației; nu schimbă nicio decizie, ordin, limită sau setare.

Problema. `invatare.comparatie` aduna rezultatul fiecărei oportunități (eveniment × țintă) ca pe un pariu separat de până la
1.000 USD, cu plafonul de 3 × capitalul: zece evenimente care spun același lucru despre aceeași piață în aceeași oră deveneau
zece tranzacții, ideile opuse nu se compensau, costul se plătea pe fiecare, scăderea maximă se lua din sumele zilnice, nu din
contul marcat la piață, iar fundingul folosea rata orei care abia începe. Asta nu e un cont.

Ce face aici. Deciziile fiecărei politici (`pol_decizii`) trec prin ACEEAȘI mașinărie ca toate conturile firmei
(`company/positions.py`): o singură poziție economică pe instrument, ideile opuse se compensează, CRO cu plafonul pe poziție
(10% din capital) și pe expunerea brută (100%), stopul contului, execuția la bid / ask (spreadul traversat e în preț),
comisionul o dată, fundingul orei [L, L + 1 h) decontat la L + 1 h cu rata oficială Kraken (altfel rata tickerului, numărată
separat ca NERECONCILIATĂ), marcajul orar la mijloc. Totul într-o bază SQLite în memorie (o copie a cotațiilor și a ratelor
din fereastră): registrele firmei `pm_*` rămân neatinse.

Fiecare decizie LONG / SHORT devine o propunere la bara de intrare (`ts_intrare` = prima cotație executabilă după emitere),
cu termenul T + h, mărimea politicii și identitatea informației (`info` = eveniment|țintă). Aceeași informație venită de
la doi agenți e o singură idee (positions.unice, M5).

Conturile (pe provenință: reluare / emisie prospectivă, niciodată amestecate):
  • campionul, pe toate deciziile lui;
  • controlul multiplicării (08 §4): campionul DUPLICAT (fiecare propunere de două ori, de la doi agenți) trebuie să dea
    aceeași expunere, același număr de tranzacții și același P&L; și, ca martor al regulii vechi, duplicatul FĂRĂ
    identitatea informației (cum ar fi adunat CIO până acum);
  • „fără informație” (M3 / U3): aceleași momente, aceleași mărimi, aceeași execuție, dar sensul dat de o monedă
    deterministă (hash-ul cheii) — diferența față de campion = valoarea informației de direcție după cost și întârziere;
  • perechea campion / candidat pe oportunitățile comune (10 §3): P&L net absolut și diferența pe zi (interval pe zile
    întregi), scăderea maximă marcată la piață, costurile, expunerea, calibrarea, acoperirea, finanțarea nereconciliată izolată.
Tranzacția economică = o poziție pe instrument de la 0 până înapoi la 0 (o schimbare de sens închide una și deschide alta),
numărată o singură dată oricâte decizii au contribuit. Abținerile (CASH, inclusiv veto) se evaluează contrafactual, la mărimea
minimă a politicii, cu costul ei: câștiguri ratate și pierderi evitate. Puntea față de suma pe oportunități (`pol_rezultate`)
arată de unde vine diferența.

[CONT] r27 (`pereche-2`), mandatul 05 §3 / 07 §1 = U3 / M3 și 08 §4 = M5:
  • cascada „cât din avantajul brut rămâne după cost și întârziere”: brut = P&L al acelorași tranzacții la mijloc, fără
    comision, spread și funding (net − funding + comision + spread traversat); după cost = contul de mai sus; după
    întârziere = același cont cu intrarea la T + o bară (ieșirea tot după h ore: aceeași durată de deținere), pentru
    „cu informația” și „fără informație”, cu diferența pe zi (interval pe zile întregi);
  • abținerile fără cohorte suprapuse: pe decizii (suprapuse, NU se adună), pe tranzacții distincte (instrument, oră de
    intrare, orizont, sens) și pe UN SINGUR capital („contul abținerilor”: aceleași reguli positions.py, la mărimea minimă);
  • tipul tranzacțiilor (primare / acoperiri / exerciții) și câte zile prospective mai lipsesc până la examen;
  • durata: indexuri în baza din memorie; controlul duplicării (2 conturi) o dată la CONTROL_ORE ore, reluat între timp."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time

import numpy as np
import pandas as pd

from .company import positions as P

VERSIUNE = "pereche-2"
H = 3_600_000
ZI = 24 * H
FEREASTRA_ZILE = {"replay": 7, "shadow_prospectiv": 30}   # reluarea: ultimele 7 zile (durata); prospectivul: tot
MARIME_MIN = 250.0                                           # mărimea minimă a politicii (capital × 10% × 0,25), pentru abțineri
INTARZIERE_BARE = 1                                          # U3: intrarea la T + o bară
CONTROL_ORE = 6                                              # controlul duplicării (08 §4) se recalculează la cel mult 6 ore
ZILE_EXAMEN = 14                                             # examenul prospectiv (protocolul: ≥ 14 zile)
NOTA = ("SIMULARE: conturi-umbră ale politicilor (pol_decizii) cu regulile contului firmei (positions.py): o poziție pe instrument, "
        "plafon 10% / 100%, bid / ask, comision, funding oficial; nicio legătură cu ordinele.")
SCHEMA = """
CREATE TABLE IF NOT EXISTS cont_pereche (ts INTEGER PRIMARY KEY, creat_la INTEGER, versiune TEXT, campion TEXT, candidat TEXT,
  durata_ms INTEGER, raport TEXT);
"""


def _exista(con, t) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone() is not None


def _r(x, n=2):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), n)


def moneda(cheie: str, symbol: str) -> int:
    """Sensul „fără informație”: o monedă deterministă, aceeași la fiecare rulare, fără nimic din piață."""
    return 1 if hashlib.sha256(f"{cheie}|{symbol}".encode()).digest()[0] % 2 == 0 else -1


# ------------------------------------------------------------------------------------------------ datele (numai citire)
def decizii(con, pol_id: str, prov: str, t0: int | None = None, t1: int | None = None) -> pd.DataFrame:
    q = ("SELECT cheie, symbol, h, ts_bara, emis_la, provenienta, p_miscare, p_sus, cost_pb, avantaj_pb, tinta, marime, veto, ts_intrare "
         "FROM pol_decizii WHERE pol_id = ? AND provenienta = ?")
    par = [pol_id, prov]
    if t0 is not None:                                  # pe bara declanșatorului (indexul pol_id, ts_bara); intrarea e la ts_bara + 1 h sau după
        q += " AND ts_bara >= ?"
        par.append(int(t0) - H)
    if t1 is not None:
        q += " AND ts_bara <= ?"
        par.append(int(t1))
    return pd.read_sql(q, con, params=par)


def propuneri(d: pd.DataFrame, agent: str = "pol", info: bool = True, sens_fara_informatie: bool = False, intarziere_bare: int = 0,
              abtineri: bool = False) -> dict:
    """{bara de intrare: [propuneri]} din deciziile LONG / SHORT (mărimea politicii / capitalul firmei).
    intarziere_bare: intrarea (și termenul) mutate cu atâtea bare (U3: T + o bară; aceeași durată de deținere).
    abtineri: în loc de LONG / SHORT, deciziile CASH, în sensul estimat de politică (p_sus ≥ 0,5 = sus), la MARIME_MIN."""
    out = {}
    k = int(intarziere_bare) * H
    sel = d[d["tinta"] == "CASH"] if abtineri else d[d["tinta"].isin(["LONG", "SHORT"])]
    for x in sel.itertuples(index=False):
        if int(x.ts_intrare) >= int(x.ts_bara) + H + int(x.h) * H:   # nicio cotație executabilă înaintea termenului: nimic de deschis
            continue
        if abtineri:
            ps = float(x.p_sus) if x.p_sus is not None and np.isfinite(x.p_sus) else 0.5
            s, marime = (1 if ps >= 0.5 else -1), MARIME_MIN
        else:
            s, marime = ((1 if x.tinta == "LONG" else -1) if not sens_fara_informatie else moneda(x.cheie, x.symbol)), float(x.marime)
        p = {"desk": f"{agent}:{x.cheie}", "symbol": x.symbol, "sens": s, "pondere": marime / P.CAPITAL, "sursa": "pol",
             "termen_ts": int(x.ts_bara) + H + int(x.h) * H + k}
        if info:
            p["info"] = f"{x.cheie}|{x.symbol}"
        out.setdefault(int(x.ts_intrare) + k, []).append(p)
    return out


def memorie(con, simboluri: list, t0: int, t1: int):
    """Baza în memorie: registrele pm_* goale + copia cotațiilor (spread_istoric) și a ratelor (funding, st_funding_oficial)
    pentru instrumentele și fereastra date. Registrele firmei nu se ating."""
    m = sqlite3.connect(":memory:")
    m.executescript(P.SCHEMA)
    m.executescript("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;"
                    "CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;"
                    "CREATE TABLE st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;"
                    # r27: numai viteză (aceleași rânduri, aceleași rezultate): cotațiile barei, ideile vii, ordinele active
                    "CREATE INDEX ix_m_spread_ts ON spread_istoric (ts);"
                    "CREATE INDEX ix_m_idei ON pm_idei (cont, stare);"
                    "CREATE INDEX ix_m_ordine ON pm_ordine (cont, symbol, stare);")
    if not simboluri:
        return m
    q = ",".join("?" * len(simboluri))
    if _exista(con, "spread_istoric"):
        m.executemany("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?)", con.execute(
            f"SELECT symbol, ts, bid, ask FROM spread_istoric WHERE symbol IN ({q}) AND ts >= ? AND ts <= ? AND bid > 0 AND ask >= bid",
            [*simboluri, int(t0) - 3 * H, int(t1)]).fetchall())
    for t, cols in (("funding", "symbol, ts, rate"), ("st_funding_oficial", "symbol, ts, absolut, relativ")):
        if _exista(con, t):
            m.executemany(f"INSERT OR REPLACE INTO {t} VALUES ({','.join('?' * len(cols.split(',')))})", con.execute(
                f"SELECT {cols} FROM {t} WHERE symbol IN ({q}) AND ts >= ? AND ts <= ?", [*simboluri, int(t0) - 2 * H, int(t1)]).fetchall())
    return m


def ruleaza(m, cont: str, prop: dict, bare: list, lim_stop: dict | None) -> dict:
    """Contul `cont` bară cu bară, cu regulile din positions.py: funding pe orele ținute, apoi decizia (intrări noi,
    ieșiri la termen, plafoane), apoi marcajul. Propunerile fără cotație la bara lor sunt respinse (scrise)."""
    n_prop = 0
    for T in bare:
        cot = {s: (b, a, T) for s, b, a in m.execute("SELECT symbol, bid, ask FROM spread_istoric WHERE ts = ?", (int(T),))}
        for s in P._pozitii(m, cont):
            if s not in cot:
                r = m.execute("SELECT bid, ask, ts FROM spread_istoric WHERE symbol = ? AND ts < ? ORDER BY ts DESC LIMIT 1", (s, int(T))).fetchone()
                if r:
                    cot[s] = (r[0], r[1], r[2])
        pr = prop.get(int(T), [])
        n_prop += len(pr)
        P.aplica_finantare(m, cont, int(T), cot)
        P.decide(m, cont, int(T), pr, cot, limite_stop=lim_stop)
    return {"propuneri": n_prop}


# ------------------------------------------------------------------------------------------------ socoteala contului
def tranzactii(m, cont: str) -> list:
    """Tranzacțiile economice: pe instrument, de la poziția 0 până înapoi la 0 (o trecere de sens = două tranzacții)."""
    ex = m.execute("SELECT symbol, ts, cantitate, pret, mijloc, comision_usd, pnl_realizat_usd FROM pm_executii WHERE cont = ? ORDER BY rowid",
                   (cont,)).fetchall()
    fin = {}
    for ts, s, v in m.execute("SELECT ts, symbol, suma_usd FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (cont,)):
        fin.setdefault(s, []).append((int(ts), float(v)))
    out, deschise = [], {}
    for s, ts, q, px, mid, com, pnl in ex:
        t = deschise.get(s)
        if t is None:
            t = deschise[s] = {"symbol": s, "deschis": int(ts), "sens": 1 if q > 0 else -1, "q": 0.0, "pnl": 0.0, "comision": 0.0,
                               "spread": 0.0, "executii": 0, "max_notional": 0.0}
        t["q"] += q
        t["pnl"] += float(pnl or 0.0)
        t["comision"] += float(com or 0.0)
        t["spread"] += abs(q) * abs(px - mid)
        t["executii"] += 1
        t["max_notional"] = max(t["max_notional"], abs(t["q"]) * mid)
        if abs(t["q"]) < 1e-9:
            t["inchis"] = int(ts)
            t["finantare"] = sum(v for x, v in fin.get(s, []) if t["deschis"] < x <= t["inchis"])
            t["net"] = t["pnl"] - t["comision"] + t["finantare"]
            out.append(t)
            del deschise[s]
    for s, t in deschise.items():
        t["inchis"] = None
        t["finantare"] = sum(v for x, v in fin.get(s, []) if t["deschis"] < x)
        out.append(t)
    return out


def socoteala(m, cont: str, n_oportunitati: int, capital: float = P.CAPITAL) -> dict:
    """Rezultatul contului: P&L net (realizat + nerealizat la mijloc), pe zi, scăderea maximă marcată la piață, costurile
    (comision, spread traversat), finanțarea reconciliată / nereconciliată, expunerea, tranzacțiile economice."""
    mk = pd.read_sql("SELECT ts, capital, brut, stare FROM pm_marcaje WHERE cont = ? ORDER BY ts", m, params=(cont,))
    out = {"cont": cont, "oportunitati": int(n_oportunitati), "bare": int(len(mk))}
    if mk.empty:
        out.update({"net_usd": 0.0, "mesaj": "nicio bară"})
        return out
    cun = mk[mk["capital"].notna()]
    out["bare_necunoscute"] = int(len(mk) - len(cun))
    cap = cun["capital"].to_numpy(float)
    out["capital_final"] = _r(cap[-1]) if len(cap) else None
    out["net_usd"] = _r(cap[-1] - capital) if len(cap) else None
    out["scadere_max_usd"] = _r(float(np.min(cap - np.maximum.accumulate(np.concatenate([[capital], cap]))[1:]))) if len(cap) else None
    zi = cun.assign(zi=cun["ts"] // ZI).groupby("zi")["capital"].last()
    prev = np.concatenate([[capital], zi.to_numpy(float)[:-1]])
    pe_zi = (zi.to_numpy(float) - prev)
    out["pe_zi"] = {str(int(z)): _r(v) for z, v in zip(zi.index, pe_zi)}
    br = mk["brut"].fillna(0.0).to_numpy(float)
    capm = mk["capital"].fillna(capital).to_numpy(float)
    out["expunere"] = {"bruta_max_usd": _r(br.max()), "bruta_medie_usd": _r(br.mean()), "ore_in_piata": int((br > 1e-9).sum()),
                       "multiplu_max_capital": _r(br.max() / capital, 3),
                       # controlul plafonului brut al CRO-ului (positions.LIMITE["brut"]) pe marcajul orar
                       "ore_peste_plafon_brut": int((br > capm * P.LIMITE["brut"] * 1.0001).sum())}
    j = dict(m.execute("SELECT tip, COALESCE(SUM(suma_usd), 0) FROM pm_jurnal WHERE cont = ? GROUP BY tip", (cont,)).fetchall())
    ofic = m.execute("SELECT COALESCE(SUM(j.suma_usd), 0), COUNT(*) FROM pm_jurnal j JOIN st_funding_oficial o ON o.symbol = j.symbol AND o.ts = j.ts - ? "
                     "AND o.absolut IS NOT NULL WHERE j.cont = ? AND j.tip = 'finantare'", (H, cont)).fetchone()
    n_fin = m.execute("SELECT COUNT(*) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (cont,)).fetchone()[0]
    spread = m.execute("SELECT COALESCE(SUM(ABS(cantitate) * ABS(pret - mijloc)), 0), COUNT(*) FROM pm_executii WHERE cont = ?", (cont,)).fetchone()
    fin_tot = float(j.get("finantare", 0.0))
    out["costuri"] = {"comision_usd": _r(-float(j.get("comision", 0.0))), "spread_traversat_usd": _r(spread[0]), "executii": int(spread[1])}
    out["finantare"] = {"total_usd": _r(fin_tot), "reconciliata_usd": _r(ofic[0]), "ore_reconciliate": int(ofic[1]),
                        "nereconciliata_usd": _r(fin_tot - float(ofic[0])), "ore_nereconciliate": int(n_fin - ofic[1])}
    out["net_fara_finantare_nereconciliata_usd"] = _r((cap[-1] - capital) - (fin_tot - float(ofic[0]))) if len(cap) else None
    # [CONT] r27 U3: brutul acelorași tranzacții = la mijloc, fără comision, spread și funding (pozițiile vii marcate la mijloc)
    out["brut_mijloc_usd"] = _r((cap[-1] - capital) - fin_tot - float(j.get("comision", 0.0)) + float(spread[0])) if len(cap) else None
    tr = tranzactii(m, cont)
    inch = [t for t in tr if t.get("inchis") is not None]
    cast = [t["net"] for t in inch if t["net"] > 0]
    pierd = [t["net"] for t in inch if t["net"] <= 0]
    zile = max(1, len({t["inchis"] // ZI for t in inch}))
    poz = sum(cast)
    out["tranzactii"] = {"economice": len(tr), "primare": len(tr), "acoperiri": 0, "exercitii": 0, "inchise": len(inch), "deschise": len(tr) - len(inch), "castigatoare": len(cast),
                         "procent_castigatoare": _r(len(cast) / len(inch) * 100, 1) if inch else None,
                         "castig_mediu_usd": _r(np.mean(cast)) if cast else None, "pierdere_medie_usd": _r(np.mean(pierd)) if pierd else None,
                         "castigatoare_pe_zi": _r(len(cast) / zile, 2), "castigatoare_la_100_oportunitati": _r(len(cast) / n_oportunitati * 100, 2) if n_oportunitati else None,
                         "cea_mai_mare_usd": _r(max(cast)) if cast else None, "pondere_cea_mai_mare_pct": _r(max(cast) / poz * 100, 1) if cast and poz > 0 else None}
    st = dict(m.execute("SELECT pr.stare, COUNT(*) FROM pm_propuneri pr JOIN pm_decizii d ON d.decizie_id = pr.decizie_id WHERE d.cont = ? "
                        "GROUP BY pr.stare", (cont,)).fetchall())
    out["propuneri"] = {k: int(v) for k, v in st.items()}
    return out


def _bare(m, t0: int, t1: int) -> list:
    return [int(r[0]) for r in m.execute("SELECT DISTINCT ts FROM spread_istoric WHERE ts >= ? AND ts <= ? ORDER BY ts", (int(t0), int(t1)))]


def abtineri(con, d: pd.DataFrame, pana_la: int) -> dict:
    """Oportunitățile fără tranzacție (CASH, cu sau fără veto): ce ar fi dat intrarea în sensul estimat de politică
    (p_sus), la mărimea minimă, intrare la `ts_intrare`, ieșire la T + h, cu costul politicii (contrafactual; fără funding)."""
    c = d[(d["tinta"] == "CASH") & ((d["ts_bara"] + H + d["h"] * H) <= int(pana_la))].copy()
    out = {"n": int(len(c)), "marime_usd": MARIME_MIN, "nota": "contrafactual: nimic din aceste sume nu e înregistrat"}
    if c.empty:
        return out
    c["fin"] = c["ts_bara"] + H + c["h"] * H
    simb = sorted(set(c["symbol"]))
    q = ",".join("?" * len(simb))
    px = pd.read_sql(f"SELECT symbol, ts, o, c FROM candles WHERE symbol IN ({q}) AND ts >= ? AND ts <= ?", con,
                     params=[*simb, int(c["ts_intrare"].min()), int(c["fin"].max())])
    po = px.rename(columns={"ts": "ts_intrare", "o": "p_in"})[["symbol", "ts_intrare", "p_in"]]
    pc = px.assign(fin=px["ts"] + H).rename(columns={"c": "p_out"})[["symbol", "fin", "p_out"]]
    c = c.merge(po, on=["symbol", "ts_intrare"], how="left").merge(pc, on=["symbol", "fin"], how="left")
    c = c[c["p_in"].notna() & c["p_out"].notna() & (c["p_in"] > 0)]
    s = np.where(c["p_sus"].fillna(0.5) >= 0.5, 1.0, -1.0)
    net = (s * (c["p_out"] / c["p_in"] - 1) * 1e4 - c["cost_pb"].fillna(16.0)) * 1e-4 * MARIME_MIN
    c = c.assign(net=net, veto_da=c["veto"].notna(), sens=s)
    for k, g in (("toate", c), ("cu_veto", c[c["veto_da"]]), ("fara_avantaj", c[~c["veto_da"]])):
        out[k] = {"evaluate": int(len(g)), "castiguri_ratate": int((g["net"] > 0).sum()), "castiguri_ratate_usd": _r(g.loc[g["net"] > 0, "net"].sum()),
                  "pierderi_evitate": int((g["net"] <= 0).sum()), "pierderi_evitate_usd": _r(-g.loc[g["net"] <= 0, "net"].sum())}
    out["toate"]["nota"] = "pe decizii: cohortele se suprapun (aceeași țintă din mai multe evenimente) — sumele NU se adună"
    # [CONT] r27 M5 (08 §4 „rezultatele pe cohorte suprapuse nu se adună”): o tranzacție ipotetică distinctă = (instrument,
    # ora de intrare, orizontul, sensul); mai multe evenimente care ar fi deschis-o sunt UNA. Costul = mediana deciziilor ei.
    u = c.groupby(["symbol", "ts_intrare", "h", "sens"], as_index=False).agg(net=("net", "median"), decizii=("net", "size"))
    out["distincte"] = {"tranzactii": int(len(u)), "decizii": int(u["decizii"].sum()), "castiguri_ratate": int((u["net"] > 0).sum()),
                        "castiguri_ratate_usd": _r(u.loc[u["net"] > 0, "net"].sum()), "pierderi_evitate": int((u["net"] <= 0).sum()),
                        "pierderi_evitate_usd": _r(-u.loc[u["net"] <= 0, "net"].sum()), "net_usd": _r(u["net"].sum()),
                        "nota": "pe tranzacții ipotetice distincte (instrument, oră de intrare, orizont, sens), fiecare la mărimea minimă; "
                                "se pot suprapune încă în timp pe același instrument — măsura pe un singur capital e «cont_unic»"}
    return out


def _punte(con, pol_id: str, prov: str, d: pd.DataFrame, net_cont: float | None) -> dict:
    """Suma pe oportunități (`pol_rezultate.net_usd`, fiecare decizie un pariu separat) față de contul unic."""
    if not _exista(con, "pol_rezultate") or d.empty:
        return {}
    r = con.execute("SELECT COUNT(*), COALESCE(SUM(net_usd), 0), COALESCE(SUM(cost_usd), 0), COALESCE(SUM(funding_pb * 1e-4 * d.marime * "
                    "CASE d.tinta WHEN 'LONG' THEN -1 ELSE 1 END), 0) FROM pol_rezultate r JOIN pol_decizii d USING (pol_id, cheie, symbol, h) "
                    "WHERE r.pol_id = ? AND d.provenienta = ? AND d.tinta <> 'CASH' AND r.net_usd IS NOT NULL AND d.ts_bara >= ? AND d.ts_bara <= ?",
                    (pol_id, prov, int(d["ts_bara"].min()), int(d["ts_bara"].max()))).fetchone()
    ls = d[d["tinta"] != "CASH"]
    grup = ls.groupby(["symbol", "ts_intrare", "tinta"]).size()
    return {"decizii_cu_rezultat": int(r[0]), "suma_pe_oportunitati_usd": _r(r[1]), "cost_pe_oportunitati_usd": _r(r[2]),
            "finantare_pe_oportunitati_usd": _r(r[3]), "net_cont_usd": _r(net_cont),
            "diferenta_usd": _r((net_cont or 0.0) - float(r[1])) if net_cont is not None else None,
            "decizii_lsh": int(len(ls)), "grupuri_instrument_ora_sens": int(len(grup)), "decizii_in_grupuri_multiple": int(grup[grup > 1].sum()),
            "nota": "suma pe oportunități tratează fiecare decizie ca pe un pariu separat (fără compensare, cu plafon 3× capitalul); "
                    "funding pe eticheta (t_in, fin] în pol_rezultate"}


def _pereche(a: dict, b: dict) -> dict:
    za, zb = a.get("pe_zi") or {}, b.get("pe_zi") or {}
    zile = sorted(set(za) | set(zb), key=int)
    dif = np.array([(zb.get(z) or 0.0) - (za.get(z) or 0.0) for z in zile], float)
    out = {"zile": len(zile), "diferenta_pe_zi_usd": {z: _r(v) for z, v in zip(zile, dif)}, "medie_usd": _r(dif.mean()) if len(dif) else None}
    if len(dif) >= 2:
        from .validare_urmeaza import _boot_zile
        bs = _boot_zile(np.arange(len(dif)), dif, seed=20261211, reps=2000)
        out.update({"interval_95": [bs["jos"], bs["sus"]], "p": bs["p"]})
    return out


def _cheie(r: dict) -> tuple:
    e = r.get("expunere") or {}
    return (r.get("tranzactii", {}).get("economice"), _r(e.get("bruta_max_usd"), 2), _r(r.get("net_usd"), 2))


def _cascada_un(a: dict, b: dict) -> dict:
    """a = contul cu intrarea la T, b = același cont cu intrarea la T + o bară."""
    g0, n0, g1, n1 = a.get("brut_mijloc_usd"), a.get("net_usd"), b.get("brut_mijloc_usd"), b.get("net_usd")
    ca, fa = a.get("costuri") or {}, a.get("finantare") or {}
    cost = -((ca.get("comision_usd") or 0.0) + (ca.get("spread_traversat_usd") or 0.0))
    out = {"brut_la_T_usd": g0, "costuri_usd": _r(cost), "finantare_usd": fa.get("total_usd"),
           "finantare_nereconciliata_usd": fa.get("nereconciliata_usd"), "net_la_T_usd": n0,
           "brut_la_T1_usd": g1, "cost_intarziere_usd": _r((g1 or 0.0) - (g0 or 0.0)) if g0 is not None and g1 is not None else None,
           "net_la_T1_usd": n1, "tranzactii_T": (a.get("tranzactii") or {}).get("economice"), "tranzactii_T1": (b.get("tranzactii") or {}).get("economice")}
    if g0 is not None and n1 is not None:
        out["ramane_din_brut_pct"] = _r(n1 / g0 * 100, 1) if g0 > 0 else None
        out["verdict"] = ("fără avantaj brut" if g0 <= 0 else
                          "avantajul brut rămâne după cost și întârziere" if n1 > 0 else "avantajul brut NU rămâne după cost și întârziere")
    return out


def cascada(conturi: dict) -> dict:
    """[CONT] r27 U3 (mandatul 05 §3, 07 §1): cât din avantajul brut rămâne după cost și întârziere, cu / fără informație."""
    c, f = conturi.get("campion") or {}, conturi.get("fara_informatie") or {}
    ci, fi = conturi.get("campion_intarziat") or {}, conturi.get("fara_informatie_intarziat") or {}
    a, b = _cascada_un(c, ci), _cascada_un(f, fi)
    d = lambda k: _r((a.get(k) or 0.0) - (b.get(k) or 0.0)) if a.get(k) is not None and b.get(k) is not None else None  # noqa: E731
    return {"cu_informatie": a, "fara_informatie": b,
            "valoarea_informatiei": {"bruta_usd": d("brut_la_T_usd"), "dupa_cost_usd": d("net_la_T_usd"),
                                     "dupa_cost_si_intarziere_usd": d("net_la_T1_usd"), "pe_zi_dupa_intarziere": _pereche(fi, ci)},
            "intarziere_bare": INTARZIERE_BARE,
            "nota": "brut = aceleași tranzacții la mijloc, fără comision, spread și funding; după cost = bid / ask + comision + funding; "
                    "după întârziere = intrarea la T + o bară, aceeași durată de deținere. SIMULARE; reluarea nu e dovadă."}


def _zile(c: dict, prov: str) -> dict:
    """Câte zile are proveniența și câte mai lipsesc până la examenul prospectiv (08 §4: „câte zile noi lipsesc”)."""
    z = len(c.get("pe_zi") or {})
    out = {"zile": z, "examen_zile": ZILE_EXAMEN}
    if prov == "shadow_prospectiv":
        out["lipsesc"] = max(0, ZILE_EXAMEN - z)
    else:
        out["nota"] = "reluare: nu intră în examen, oricâte zile are"
    return out


# ------------------------------------------------------------------------------------------------ raportul
def raport(con, acum_ms: int | None = None, campion: str | None = None, candidat: str | None = None, lim_stop: dict | None = None,
           ferestre: dict | None = None, control: bool = True, control_anterior: dict | None = None) -> dict:
    """control: recalculează controlul duplicării (2 conturi); altfel îl reia din `control_anterior` ({proveniență: bloc})."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t_start = time.time()
    out = {"versiune": VERSIUNE, "as_of": acum, "nota": NOTA, "provenienta": {}}
    if not _exista(con, "pol_decizii") or not _exista(con, "pol_versiuni"):
        out["mesaj"] = "Politicile (pol_*) nu există încă."
        return out
    if campion is None:
        r = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'campion'").fetchone()
        campion = r[0] if r else None
    if candidat is None:
        r = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'candidat'").fetchone()
        candidat = r[0] if r else None
    out.update({"campion": campion, "candidat": candidat})
    if campion is None:
        out["mesaj"] = "Nu există campion."
        return out
    if lim_stop is None:
        try:
            from .contabilitate_stop_firma import limite
            lim_stop = limite(con=con)
        except Exception:                                    # noqa: BLE001
            lim_stop = None
    ultima_cot = con.execute("SELECT MAX(ts) FROM spread_istoric").fetchone()[0] if _exista(con, "spread_istoric") else None
    if ultima_cot is None:
        out["mesaj"] = "Lipsesc cotațiile (spread_istoric)."
        return out
    fer = ferestre or FEREASTRA_ZILE
    for prov, zile in fer.items():
        t1 = int(ultima_cot)
        t0 = t1 - int(zile) * ZI
        dA = decizii(con, campion, prov, t0, t1)
        bloc = {"fereastra": [t0, t1], "pana_la_cotatia": t1, "decizii": int(len(dA)), "decizii_lsh": int((dA["tinta"] != "CASH").sum()) if len(dA) else 0}
        if dA.empty:
            bloc["mesaj"] = "nicio decizie a campionului în fereastră"
            out["provenienta"][prov] = bloc
            continue
        dC = decizii(con, candidat, prov, t0, t1) if candidat else pd.DataFrame()
        simb = sorted(set(dA["symbol"]) | (set(dC["symbol"]) if len(dC) else set()))
        t_fin = int((dA["ts_bara"] + H + dA["h"] * H).max())
        m = memorie(con, simb, t0, t1)
        pA = propuneri(dA)
        pC = propuneri(dC) if len(dC) else {}
        # barele: toate orele cu cotații din fereastră + orele de intrare ale propunerilor (o propunere fără cotație la bara
        # ei e respinsă și scrisă, nu pierdută în tăcere)
        bare = sorted(set(_bare(m, int(dA["ts_intrare"].min()), min(t1, t_fin + H))) | {t for t in list(pA) + list(pC) if t <= t1})
        conturi = {}
        ruleaza(m, "campion", pA, bare, lim_stop)
        conturi["campion"] = socoteala(m, "campion", len(dA))
        # controlul multiplicării: fiecare propunere de la doi agenți (aceeași informație) — și martorul fără identitate
        ant = ((control_anterior or {}).get(prov) or {}) if control_anterior else {}
        if control or not ant:
            dup = {t: v + [dict(p, desk="dublura:" + p["desk"].split(":", 1)[1]) for p in v] for t, v in pA.items()}
            ruleaza(m, "dublura", dup, bare, lim_stop)
            conturi["dublura"] = socoteala(m, "dublura", len(dA))
            dup0 = {t: [{k: x for k, x in p.items() if k != "info"} for p in v] for t, v in dup.items()}
            ruleaza(m, "dublura_fara_info", dup0, bare, lim_stop)
            conturi["dublura_fara_info"] = socoteala(m, "dublura_fara_info", len(dA))
            ca, cd, c0 = _cheie(conturi["campion"]), _cheie(conturi["dublura"]), _cheie(conturi["dublura_fara_info"])
            bloc["control_multiplicare"] = {
                "trece": ca == cd, "campion": {"tranzactii": ca[0], "expunere_max_usd": ca[1], "net_usd": ca[2]},
                "dublura": {"tranzactii": cd[0], "expunere_max_usd": cd[1], "net_usd": cd[2]},
                "fara_identitatea_informatiei": {"tranzactii": c0[0], "expunere_max_usd": c0[1], "net_usd": c0[2], "trece": ca == c0},
                "regula": "aceeași informație multiplicată = aceeași expunere, același număr de tranzacții, același P&L",
                "calculat_la_cotatia": t1, "reluat": False}
        else:                                           # r27: între două calcule (CONTROL_ORE) se reia ultimul, cu ora lui
            bloc["control_multiplicare"] = dict(ant, reluat=True)
        ruleaza(m, "fara_informatie", propuneri(dA, sens_fara_informatie=True), bare, lim_stop)
        conturi["fara_informatie"] = socoteala(m, "fara_informatie", len(dA))
        # [CONT] r27 U3 / M3: aceleași conturi cu intrarea la T + o bară (aceeași durată de deținere), apoi cascada
        k = INTARZIERE_BARE
        pAi = propuneri(dA, intarziere_bare=k)
        pFi = propuneri(dA, sens_fara_informatie=True, intarziere_bare=k)
        bare_i = sorted(set(bare) | set(_bare(m, int(dA["ts_intrare"].min()) + k * H, min(t1, t_fin + (k + 1) * H)))
                        | {t for t in list(pAi) + list(pFi) if t <= t1})
        ruleaza(m, "campion_intarziat", pAi, bare_i, lim_stop)
        conturi["campion_intarziat"] = socoteala(m, "campion_intarziat", len(dA))
        ruleaza(m, "fara_informatie_intarziat", pFi, bare_i, lim_stop)
        conturi["fara_informatie_intarziat"] = socoteala(m, "fara_informatie_intarziat", len(dA))
        bloc["cascada"] = cascada(conturi)
        bloc["informatie"] = {"cu_informatie_usd": conturi["campion"].get("net_usd"), "fara_informatie_usd": conturi["fara_informatie"].get("net_usd"),
                              "valoarea_informatiei_usd": _r((conturi["campion"].get("net_usd") or 0) - (conturi["fara_informatie"].get("net_usd") or 0)),
                              "pe_zi": _pereche(conturi["fara_informatie"], conturi["campion"]),
                              "nota": "„fără informație” = aceleași momente, mărimi și execuție, sensul dat de o monedă deterministă"}
        dl = dA[dA["tinta"] != "CASH"]
        intarz = dl[dl["ts_intrare"] > dl["ts_bara"] + H]
        bloc["executie"] = {"decizii_lsh": int(len(dl)), "intrare_dupa_T": int(len(intarz)), "intrare_la_T": int(len(dl) - len(intarz)),
                            "nota": "intrarea = prima cotație executabilă după emitere (T = închiderea barei declanșatorului); în reluare "
                                    "intrarea e la T prin construcție (întârziere 0, optimist)"}
        bloc["abtineri"] = abtineri(con, dA, t1)
        # [CONT] r27 M5: abținerile pe UN SINGUR capital (aceleași reguli; cohortele suprapuse devin o singură poziție)
        pB = propuneri(dA, abtineri=True)
        if pB:
            bare_b = sorted(set(bare) | set(_bare(m, min(pB), t1)) | {t for t in pB if t <= t1})
            ruleaza(m, "abtineri", pB, bare_b, lim_stop)
            cb = socoteala(m, "abtineri", int((dA["tinta"] == "CASH").sum()))
            bloc["abtineri"]["cont_unic"] = {"net_usd": cb.get("net_usd"), "brut_mijloc_usd": cb.get("brut_mijloc_usd"),
                                             "tranzactii": cb.get("tranzactii"), "pe_zi": cb.get("pe_zi"), "scadere_max_usd": cb.get("scadere_max_usd"),
                                             "expunere": cb.get("expunere"), "costuri": cb.get("costuri"), "finantare": cb.get("finantare"),
                                             "propuneri": cb.get("propuneri"),
                                             "nota": "contrafactual pe un singur capital: toate abținerile la mărimea minimă, în sensul estimat de "
                                                     "politică, prin regulile contului firmei — o tranzacție economică numărată o dată; NU e înregistrat"}
        bloc["zile"] = _zile(conturi["campion"], prov)
        bloc["punte"] = _punte(con, campion, prov, dA, conturi["campion"].get("net_usd"))
        if len(dC):
            comune = dC[["cheie", "symbol", "h"]].merge(dA[["cheie", "symbol", "h"]], on=["cheie", "symbol", "h"])
            dA2 = dA.merge(comune, on=["cheie", "symbol", "h"])
            dC2 = dC.merge(comune, on=["cheie", "symbol", "h"])
            ruleaza(m, "campion_comune", propuneri(dA2), bare, lim_stop)
            ruleaza(m, "candidat", propuneri(dC2), bare, lim_stop)
            conturi["campion_comune"] = socoteala(m, "campion_comune", len(dA2))
            conturi["candidat"] = socoteala(m, "candidat", len(dC2))
            bloc["pereche"] = {"oportunitati_comune": int(len(comune)), "dezacorduri": int((dA2.sort_values(["cheie", "symbol"])["tinta"].to_numpy()
                                                                                          != dC2.sort_values(["cheie", "symbol"])["tinta"].to_numpy()).sum()),
                               "diferenta": _pereche(conturi["campion_comune"], conturi["candidat"])}
        else:
            bloc["pereche"] = {"oportunitati_comune": 0, "mesaj": "candidatul nu are încă decizii în această proveniență"}
        bloc["conturi"] = conturi
        m.close()
        out["provenienta"][prov] = bloc
    out["durata_ms"] = int((time.time() - t_start) * 1000)
    return out


def pas(con, acum: int, emis: int) -> dict | None:
    """O dată pe oră (pe ultima cotație nouă): raportul în `cont_pereche` (append-only, o linie pe oră)."""
    con.executescript(SCHEMA)
    if not _exista(con, "pol_decizii") or not _exista(con, "spread_istoric"):
        return None
    u = con.execute("SELECT MAX(ts) FROM spread_istoric").fetchone()[0]
    if u is None or con.execute("SELECT 1 FROM cont_pereche WHERE ts = ?", (int(u),)).fetchone():
        return None
    ant = ultimul(con)
    ctl_ant = {p: b.get("control_multiplicare") for p, b in ((ant or {}).get("provenienta") or {}).items() if b.get("control_multiplicare")}
    t_ctl = [b.get("calculat_la_cotatia") for b in ctl_ant.values() if b.get("calculat_la_cotatia") is not None]
    control = (ant or {}).get("versiune") != VERSIUNE or not t_ctl or int(u) - int(min(t_ctl)) >= CONTROL_ORE * H \
        or (ant or {}).get("campion") != _rol(con, "campion")
    r = raport(con, acum_ms=emis, control=control, control_anterior=ctl_ant)
    con.execute("INSERT OR IGNORE INTO cont_pereche VALUES (?,?,?,?,?,?,?)", (int(u), int(emis), VERSIUNE, r.get("campion"), r.get("candidat"),
                                                                            int(r.get("durata_ms") or 0), json.dumps(r, default=str, ensure_ascii=False)))
    con.commit()
    return r


def _rol(con, rol: str):
    r = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = ?", (rol,)).fetchone() if _exista(con, "pol_versiuni") else None
    return r[0] if r else None


def ultimul(con) -> dict | None:
    if not _exista(con, "cont_pereche"):
        return None
    r = con.execute("SELECT raport FROM cont_pereche ORDER BY ts DESC LIMIT 1").fetchone()
    return json.loads(r[0]) if r else None


def text_scurt(r: dict | None) -> str:
    if not r or not r.get("provenienta"):
        return "Conturile pereche: încă nimic."
    parti = []
    for prov, b in r["provenienta"].items():
        c = (b.get("conturi") or {}).get("campion")
        if not c:
            continue
        cm = b.get("control_multiplicare", {})
        cc = (b.get("cascada") or {}).get("cu_informatie") or {}
        parti.append(f"{prov}: campionul {c.get('net_usd'):+.2f} USD, {c['tranzactii']['economice']} tranzacții economice "
                     f"(din {b['decizii_lsh']} decizii L/S), duplicarea {'trece' if cm.get('trece') else 'PICĂ'}"
                     + (f"; brut {cc.get('brut_la_T_usd'):+.2f} → după cost {cc.get('net_la_T_usd'):+.2f} → la T + 1 bară "
                        f"{cc.get('net_la_T1_usd'):+.2f} USD" if cc.get("brut_la_T_usd") is not None and cc.get("net_la_T1_usd") is not None else ""))
    return "; ".join(parti) or "Conturile pereche: încă nimic."
