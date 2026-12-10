"""CRO: control de risc INDEPENDENT de CIO și de birouri. Recalculează singur limitele; poate reduce sau bloca.

Fail-closed: date lipsă sau vechi = fără intrări. Limitele relaxate de proprietar pe DEMO-ul de explorare
(stop zilnic / total la 100%) nu se folosesc aici: compania în umbră e judecată la limitele certificate.

K2 ([CONT], 10.12): stopul zilnic și cel total se calculează din equity-ul companiei (registrul CFO, `company.finance`),
doar din ce era realizat la momentul deciziei; până acum CRO primea mereu 0 (stopul nu putea acționa). Starea CRO la
fiecare bară (equity, pierderi, expunerea deschisă, stresul comun BTC ±10% cu β din trecut) intră în `comp_risc`.
Limitele efective = cele certificate sau ale proprietarului, care sunt mai STRICTE; cele relaxate nu intră."""
from __future__ import annotations

import hashlib
import json
import time

import numpy as np
import pandas as pd

from .contracts import PortfolioIntent, RiskVerdict
from . import registry

LIMITE = {"pozitie": 0.10, "brut": 1.00, "birou": 0.35, "clasa_sens": 0.60, "spread_max": 0.01, "varsta_max_ms": 2 * 3_600_000,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0}


def versiune_limite(efective: dict | None = None) -> str:
    """Amprenta setului de limite EFECTIV aplicat unui verdict: plafoanele + stopurile (cele certificate sau ale
    proprietarului, dacă sunt mai stricte). Două seturi diferite de stopuri dau versiuni diferite (mandatul 04, §3)."""
    baza = dict(LIMITE)
    if efective:
        baza["stop_zilnic_pct"], baza["stop_total_pct"] = efective.get("stop_zilnic_pct"), efective.get("stop_total_pct")
    return hashlib.sha1(json.dumps(baza, sort_keys=True).encode()).hexdigest()[:10]


def evalueaza(intent: PortfolioIntent, spreaduri: dict, acum_ms: int, pierdere_zi_pct: float = 0.0,
              pierdere_totala_pct: float = 0.0, limite: dict | None = None, stare_necunoscuta: bool = False) -> RiskVerdict:
    """`stare_necunoscuta=True`: pierderile contului nu au putut fi citite. Necunoscut NU înseamnă zero: nicio creștere
    de expunere nu se aprobă (fiecare intenție e expunere nouă; pozițiile deja deschise ies la maturitatea lor, deci
    riscul existent scade singur, fără ordine noi)."""
    motive, aprobat = [], {}
    lim = limite_efective(limite)
    ver = versiune_limite(lim)
    if acum_ms - intent.decision_ts > LIMITE["varsta_max_ms"]:
        return RiskVerdict(intent.decision_ts, "veto", {}, ["decizie mai veche de 2 h: date vechi, nicio intrare"], ver)
    if stare_necunoscuta:
        return RiskVerdict(intent.decision_ts, "veto", {}, ["starea de risc a contului e necunoscută (registrul nu a putut fi citit): "
                                                            "nicio creștere de expunere; pozițiile existente ies la termenul lor"], ver)
    if pierdere_zi_pct <= -lim["stop_zilnic_pct"] or pierdere_totala_pct <= -lim["stop_total_pct"]:
        return RiskVerdict(intent.decision_ts, "veto", {}, [f"stopul companiei e atins: ziua {pierdere_zi_pct:+.2f}% "
                                                            f"(limita -{lim['stop_zilnic_pct']:g}%), total {pierdere_totala_pct:+.2f}% "
                                                            f"(limita -{lim['stop_total_pct']:g}%)"], ver)
    brut, pe_birou, pe_clasa = 0.0, {}, {}
    for k, w in sorted(intent.weights.items(), key=lambda kv: -kv[1]):
        sym, sens = k
        sp = spreaduri.get(sym)
        if sp is None or not (sp == sp):
            motive.append(f"{sym}: fără cotație bid/ask -> blocat"); continue
        if sp >= LIMITE["spread_max"]:
            motive.append(f"{sym}: spread {sp * 1e4:.0f} pb peste limită -> blocat"); continue
        d = intent.desks.get(k, "?")
        cl = (registry.clasa(d), sens)
        x = min(w, LIMITE["pozitie"], LIMITE["brut"] - brut, LIMITE["birou"] - pe_birou.get(d, 0.0),
                LIMITE["clasa_sens"] - pe_clasa.get(cl, 0.0))
        if x <= 1e-4:
            motive.append(f"{sym}: plafon atins (brut / birou / clasă) -> blocat"); continue
        if x < w - 1e-9:
            motive.append(f"{sym}: redus de la {w:.3f} la {x:.3f}")
        aprobat[k] = x
        brut += x
        pe_birou[d] = pe_birou.get(d, 0.0) + x
        pe_clasa[cl] = pe_clasa.get(cl, 0.0) + x
    if not intent.weights:
        stare = "approved"
    elif not aprobat:
        stare = "veto"
    else:
        stare = "reduced" if motive else "approved"
    return RiskVerdict(intent.decision_ts, stare, aprobat, motive, ver)


# ---------------------------------------------------------------------------------------------------------------------
# K2 — starea de risc a companiei, din registrul CFO (company.finance), cunoscută la momentul deciziei
# ---------------------------------------------------------------------------------------------------------------------
H = 3_600_000
SOC_BTC = 0.10                # stresul comun: BTC ±10% într-o mișcare (β din ultimele 14 zile, fără viitor)
FEREASTRA_BETA_ORE = 336
MIN_OBS_BETA = 48
BTC = "BTC/USD:USD"
SCHEMA_RISC = """
CREATE TABLE IF NOT EXISTS comp_risc (ts INTEGER PRIMARY KEY, equity REAL, varf REAL, pierdere_zi_pct REAL,
  pierdere_totala_pct REAL, expunere_deschisa REAL, expunere_noua REAL, beta_net REAL, stres_btc_jos_pct REAL,
  stres_btc_sus_pct REAL, stop_zi INTEGER, stop_total INTEGER, stop_zilnic_pct REAL, stop_total_pct REAL,
  pozitii_vii INTEGER, cicluri_maturizate INTEGER, cicluri_inregistrate INTEGER, limite TEXT, scris_la INTEGER);
"""


def limite_efective(setari: dict | None = None) -> dict:
    """Stopurile companiei: cele certificate (3% / 10%) sau ale proprietarului, dacă sunt MAI STRICTE.
    Valorile relaxate de pe demo (ex. 100%) nu pot slăbi limitele certificate."""
    out = {"stop_zilnic_pct": LIMITE["stop_zilnic_pct"], "stop_total_pct": LIMITE["stop_total_pct"]}
    for k in out:
        try:
            v = float((setari or {}).get(k))
            if 0 < v < out[k]:
                out[k] = v
        except (TypeError, ValueError):
            pass
    return out


def limite_proprietar() -> dict:
    """Citește DOAR cele două stopuri din setari.json (fără config.load: fără seif, fără chei)."""
    try:
        from ..config import SETTINGS_FILE
        raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return {k: raw.get(k) for k in ("stop_zilnic_pct", "stop_total_pct")}
    except Exception:          # noqa: BLE001
        return {}


def stare_cont(con, T: int, setari: dict | None = None) -> dict:
    """Ce știe CRO la decizia T despre contul companiei: equity din pozițiile REALIZATE până la T (ts + 6 h ≤ T),
    pierderea zilei (față de equity-ul de la începutul zilei UTC) și cea totală (față de vârf, ca stopul contului demo)."""
    from . import finance
    T = int(T)
    lim = limite_efective(setari)
    e = finance.equity(con, T)
    eq = float(e["equity"].iloc[-1]) if len(e) else finance.CAPITAL
    varf = float(e["varf"].iloc[-1]) if len(e) else finance.CAPITAL
    zi0 = T // (24 * H) * (24 * H)
    inainte = e[e["ts_realizare"] < zi0]
    eq0 = float(inainte["equity"].iloc[-1]) if len(inainte) else finance.CAPITAL
    pz = (eq / eq0 - 1.0) * 100 if eq0 > 0 else 0.0
    pt = (eq / varf - 1.0) * 100 if varf > 0 else 0.0
    try:
        mat = con.execute("SELECT COUNT(*) FROM comp_cicluri WHERE ts <= ? AND brut_cro > 0",
                          (T - finance.ORIZONT * H,)).fetchone()[0]
        inr = con.execute("SELECT COUNT(DISTINCT ts) FROM comp_registru WHERE ts_realizare <= ?", (T,)).fetchone()[0]
    except Exception:          # noqa: BLE001
        mat = inr = None
    return {"ts": T, "equity": eq, "varf": varf, "pierdere_zi_pct": pz, "pierdere_totala_pct": pt,
            "stop_zi": bool(pz <= -lim["stop_zilnic_pct"]), "stop_total": bool(pt <= -lim["stop_total_pct"]),
            "expunere_deschisa": finance.expunere_deschisa(con, T), "cicluri_maturizate": mat, "cicluri_inregistrate": inr,
            **lim}


def betas(con, T: int, simboluri) -> dict:
    """β față de BTC pe randamentele la mijloc de 1 h (`lab_scenarii`, h = 1) din cele 336 h încheiate înainte de T.
    Sub 48 de observații: β = 1 pentru crypto, 0 în rest (marcat ca estimare în comp_risc prin beta_net)."""
    from .registry import birou, clasa
    simboluri = sorted(set(simboluri) | {BTC})
    T = int(T)
    try:
        q = pd.read_sql("SELECT ts, symbol, brut_pb FROM lab_scenarii WHERE h = 1 AND ts >= ? AND ts + ? <= ? AND symbol IN (%s)"
                        % ",".join("?" * len(simboluri)), con,
                        params=(T - FEREASTRA_BETA_ORE * H, H, T, *simboluri))
    except Exception:          # noqa: BLE001
        q = pd.DataFrame(columns=["ts", "symbol", "brut_pb"])
    out = {}
    piv = q.pivot_table(index="ts", columns="symbol", values="brut_pb", aggfunc="last") if len(q) else pd.DataFrame()
    b = piv[BTC] if BTC in piv else None
    for s in simboluri:
        prior = 1.0 if clasa(birou(s) or "C04") == "crypto" else 0.0
        if s == BTC:
            out[s] = 1.0
            continue
        if b is None or s not in piv:
            out[s] = prior
            continue
        m = pd.concat([piv[s], b], axis=1).dropna()
        if len(m) < MIN_OBS_BETA or float(m.iloc[:, 1].var()) <= 0:
            out[s] = prior
            continue
        out[s] = float(np.cov(m.iloc[:, 0], m.iloc[:, 1])[0, 1] / m.iloc[:, 1].var())
    return out


def stres_comun(pozitii: list, beta: dict, equity: float, soc: float = SOC_BTC) -> dict:
    """Pierderea simultană la un șoc BTC de ±soc: Σ noțional × latură × β × șoc, în % din equity (negativ = pierdere).
    pozitii: [(symbol, sens, notional_usd)]."""
    expo = sum(float(n) * (1 if s > 0 else -1) * float(beta.get(sym, 0.0)) for sym, s, n in pozitii)
    eq = float(equity) if equity else 1.0
    return {"beta_net_usd": expo, "beta_net": expo / eq, "jos_pct": -soc * expo / eq * 100, "sus_pct": soc * expo / eq * 100}


def scrie_risc(con, T: int, stare: dict, intent_aprobat: dict, acum_ms: int | None = None) -> dict:
    """Registrul CRO pe bară (INSERT OR IGNORE): starea contului, cartea vie + intenția aprobată, stresul BTC ±10%."""
    from . import finance
    con.executescript(SCHEMA_RISC)
    T = int(T)
    vii = con.execute("SELECT symbol, sens, w_cro FROM comp_portofoliu WHERE ts > ? AND ts < ? AND w_cro > 0",
                      (T - finance.ORIZONT * H, T)).fetchall()
    poz = [(s, z, finance.transa() * float(w)) for s, z, w in vii]
    poz += [(k[0], k[1], finance.transa() * float(w)) for k, w in (intent_aprobat or {}).items() if w > 0]
    st = stres_comun(poz, betas(con, T, [p[0] for p in poz]), stare["equity"]) if poz else \
        {"beta_net": 0.0, "jos_pct": 0.0, "sus_pct": 0.0}
    noua = float(sum((intent_aprobat or {}).values())) / finance.ORIZONT
    con.execute("INSERT OR IGNORE INTO comp_risc VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (T, stare["equity"], stare["varf"], stare["pierdere_zi_pct"], stare["pierdere_totala_pct"],
                 stare["expunere_deschisa"], noua, st["beta_net"], st["jos_pct"], st["sus_pct"], int(stare["stop_zi"]),
                 int(stare["stop_total"]), stare["stop_zilnic_pct"], stare["stop_total_pct"], len(poz),
                 stare.get("cicluri_maturizate"), stare.get("cicluri_inregistrate"), versiune_limite(),
                 int(acum_ms if acum_ms is not None else time.time() * 1000)))
    return st
