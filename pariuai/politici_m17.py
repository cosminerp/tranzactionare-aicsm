"""Mandatul 17 §3 — portofoliile paralele de politică: aceeași succesiune de evenimente (aceeași bară, aceleași decizii ale AI-ului,
aceleași cotații bid / ask, aceeași finanțare), registre INDEPENDENTE de contul principal (care rămâne contul de învățare cu
10–100 de poziții, neatins). Nicio poziție de aici nu trece prin broker, jurnalul contabil sau execuțiile contului principal.

Politicile (fiecare cu 10.000 USD virtuali, același buget de risc simultan de 1,2% ca portofoliul principal):
- m16_inghetat      — referința de dinainte de intervenție: alocarea veche (surplusul împărțit după scor, respingere integrală la
                      grupul corelat) și reevaluarea veche (scenariile centrate pe scorul orientat — semnul aplicat de două ori);
- corectat          — aceeași politică, cu corecțiile de calcul M17 (semnul și finanțarea la reevaluare, lotul fezabil în loc de
                      respingere, ponderarea moderată plafonată);
- selectiv          — învățare selectivă 10–100: până la 10 inclusiv loturi minime; locurile 11–100 numai cu avantaj estimat după
                      costuri și incertitudine (scorul acoperă și costul +50%; plus modelul economic, când e valid);
- economic          — selecția economică fără minim (0–100 de poziții): numai intrările pe care modelul economic VALID le estimează
                      profitabile la costul +50%; fără model valid, se abține (izolează costul obligației de a ține zece poziții);
- aleator_risc_egal — aceleași piețe ca „corectat” la aceeași bară, același risc pe poziție, direcția aleatoare (separă valoarea
                      selecției, a sensului și a mărimii);
- stiri             — (13.12, cercetarea pe 26.110 scenarii 6–12.12) singura voce cu avantaj brut peste cost în zecila de sus:
                      |știri| ≥ PRAG_STIRI (zecila 90%, fixată înainte de evaluare) → brut +86 pb, net +45 pb la 6 h; în rest
                      brutul tuturor vocilor ≈ 0 față de un cost dus-întors de ~39 pb. Intră numai acolo, în sensul știrii,
                      numai pe piețe cu spread ≤ SPREAD_STIRI, risc egal (baza); fără minim de poziții. Ipoteză de verificat
                      prospectiv (pe 2 zile cu date suficiente: 1 pozitivă), nu un avantaj confirmat;
- m18               — (Mandatul 18) aceeași selecție și mărime ca „corectat”, cu execuția corectată: la orizontul de 6 h
                      predicția se încheie (rezultatul virtual se arhivează), dar poziția continuă FĂRĂ nicio execuție dacă
                      decizia proaspătă a barei o alege din nou în același sens (vârsta, stopul și riscul nu se resetează;
                      limita absolută `tinere_max_bare`); inversarea închide și abia bara următoare poate decide noul sens;
                      nu intră acolo unde propriul evaluator de ieșire ar închide poziția imediat (conflict înregistrat);
                      după stop / invalidare / durata maximă, reintrarea în același sens e blocată pe bara curentă și următoarea;
- proportional      — (M18 §6) fără minim de poziții: intră numai unde avantajul net CONSERVATOR (E_net − 50% din cost) e
                      pozitiv; riscul ∝ avantajul conservator raportat la o referință FIXĂ (REF_AVANTAJ_PB), plafonat 0,25–2× baza,
                      în același buget total de 1,2% și cu aceleași plafoane de grup și lichiditate; altfel numerar (nu împarte
                      bugetul la puținele poziții rămase, nu mărește levierul);
- vol_simplu        — martor M18: regula simplă de volatilitate (cele mai volatile 10 piețe eligibile, în sensul ultimelor 6 h,
                      risc egal), ca reper pentru orice selecție „inteligentă”;
- numerar           — reperul abținerii: 0 USD (nu are registru).
Execuția: intrarea la ask (LONG) / bid (SHORT) = mijlocul × (1 ± (½ spread + alunecare)), ieșirea invers, comision 5 pb pe fiecare
latură, finanțarea orară cu semnul brokerului (LONG plătește rata pozitivă). Ieșiri: stopul de siguranță (independent de orice
reevaluare), orizontul de 6 bare, reevaluarea „închide” a politicii. Verdictul economic e strict (§5): net pozitiv după toate
costurile ȘI superior martorilor pe zile, cu corecție Holm; altfel „fără avantaj confirmat”."""
from __future__ import annotations

import json
import math
import time
import zlib

import numpy as np
import pandas as pd

VERSIUNE = "politici-m18-1"
POLITICI = ("m16_inghetat", "corectat", "selectiv", "economic", "aleator_risc_egal", "stiri", "m18", "vol_simplu", "proportional")
CANDIDATE = ("corectat", "selectiv", "economic", "stiri", "m18", "proportional")
REF_AVANTAJ_PB = 20.0          # referința fixă a alocării proporționale (înghețată înaintea evaluării)       # politicile evaluate (Holm pe toate)
MARTORI = ("numerar", "m16_inghetat", "aleator_risc_egal", "vol_simplu")
BLOC_BARE = 2                 # reintrarea în același sens, după stop / invalidare / durata maximă: blocată bara curentă + următoarea
VOL_SIMPLU_N = 10
LACUNE_MAX = 0.10             # peste 10% zile incomplete: fără verdict
PRAG_STIRI = 0.2422           # |vocea știri|, zecila 90% din deciziile laboratorului 6–12.12 (fixat înainte de evaluarea prospectivă)
SPREAD_STIRI = 0.0010         # 10 pb: costul dus-întors rămâne sub avantajul brut măsurat
CAPITAL0 = 10_000.0
BUGET_PCT = 1.2
MINIM, PLAFON = 10, 100
EXPLORARE_FRACTIE = 0.40
GRUP_FRACTIE = 0.25
FEE, SLIP = 0.0005, 0.0003
SPREAD_MAX, VOL_MIN = 0.01, 250_000.0
LICHIDITATE_FRACTIE = 0.001
REZERVA_SALT = 0.002
# verdictul (înghețat înaintea evaluării prospective)
VERDICT_MIN_ZILE = 7
VERDICT_MIN_INCHISE = 30
BOOT = 2000

SCHEMA = """
CREATE TABLE IF NOT EXISTS m17_cont (politica TEXT PRIMARY KEY, capital0 REAL, numerar REAL, creat INTEGER, versiune TEXT);
CREATE TABLE IF NOT EXISTS m17_poz (politica TEXT, simbol TEXT, sens INTEGER, cant REAL, px_intrare REAL, mid_intrare REAL, stop REAL,
  ts INTEGER, bara_ts INTEGER, risc REAL, notional REAL, tip TEXT, e_net_pb REAL, finantare REAL, fin_ts INTEGER, comision_intrare REAL,
  PRIMARY KEY (politica, simbol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m17_inchise (id INTEGER PRIMARY KEY AUTOINCREMENT, politica TEXT, simbol TEXT, sens INTEGER, cant REAL, ts0 INTEGER,
  ts1 INTEGER, px0 REAL, px1 REAL, brut REAL, comisioane REAL, finantare REAL, net REAL, motiv TEXT, tip TEXT, e_net_pb REAL, risc REAL,
  notional REAL, bara_ts INTEGER);
CREATE INDEX IF NOT EXISTS ix_m17_inchise ON m17_inchise(politica, ts1);
CREATE TABLE IF NOT EXISTS m17_capital (politica TEXT, ts INTEGER, capital REAL, deschise INTEGER, intrari INTEGER, iesiri INTEGER,
  PRIMARY KEY (politica, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m17_verdict (ts INTEGER PRIMARY KEY, stare TEXT, raport TEXT);
CREATE TABLE IF NOT EXISTS m18_blocari (politica TEXT, simbol TEXT, sens INTEGER, pana_la INTEGER, motiv TEXT, dovada TEXT,
  PRIMARY KEY (politica, simbol, sens)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m18_predictii (politica TEXT, simbol TEXT, sens INTEGER, ts0 INTEGER, mid0 REAL, ts_h INTEGER, mid_h REAL,
  rezultat_pb REAL, decizie TEXT, PRIMARY KEY (politica, simbol, ts0, ts_h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m18_capital (politica TEXT, ts INTEGER, capital_lichidare REAL, complet INTEGER, deschise INTEGER,
  numerar REAL, PRIMARY KEY (politica, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m18_evenimente (ts INTEGER, politica TEXT, simbol TEXT, tip TEXT, detaliu TEXT);
CREATE INDEX IF NOT EXISTS ix_m18_ev ON m18_evenimente(politica, ts);
"""


def migreaza(con):
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(m17_inchise)")}
    for c in ("mid0", "mid1"):                     # M18: costul execuției (spread + alunecare) pe ambele laturi, din registru
        if c not in cols:
            con.execute(f"ALTER TABLE m17_inchise ADD COLUMN {c} REAL")


def _t(con, n) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def initializeaza(con, acum_ms: int):
    migreaza(con)
    for p in POLITICI:
        con.execute("INSERT OR IGNORE INTO m17_cont VALUES (?,?,?,?,?)", (p, CAPITAL0, CAPITAL0, int(acum_ms), VERSIUNE))
    con.commit()


# ---------------------------------------------------------------- execuția virtuală
def px_intrare(mid, s, sp):
    return mid * (1 + s * (sp / 2 + SLIP))


def px_iesire(mid, s, sp):
    return mid * (1 - s * (sp / 2 + SLIP))


def _poz(con, pol) -> dict:
    cols = ["politica", "simbol", "sens", "cant", "px_intrare", "mid_intrare", "stop", "ts", "bara_ts", "risc", "notional", "tip", "e_net_pb",
            "finantare", "fin_ts", "comision_intrare"]
    return {r[1]: dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM m17_poz WHERE politica = ?", (pol,)).fetchall()}


def _numerar(con, pol) -> float:
    r = con.execute("SELECT numerar FROM m17_cont WHERE politica = ?", (pol,)).fetchone()
    return float(r[0]) if r else CAPITAL0


def deschide(con, pol, sym, s, cant, mid, sp, stop, acum_ms, bara_ts, risc, tip, e_net) -> bool:
    """M18: o singură dată. Un INSERT ignorat (poziția există deja) înseamnă debit zero."""
    px = px_intrare(mid, s, sp)
    com = cant * px * FEE
    cur = con.execute("INSERT OR IGNORE INTO m17_poz VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (pol, sym, int(s), float(cant), px, float(mid), float(stop), int(acum_ms), int(bara_ts), float(risc), float(cant * mid), tip,
                       float(e_net), 0.0, int(acum_ms), com))
    if cur.rowcount != 1:
        return False
    con.execute("UPDATE m17_cont SET numerar = numerar - ? WHERE politica = ?", (com, pol))
    return True


def inchide(con, pol, p: dict, mid, sp, acum_ms, motiv) -> float | None:
    """M18: închide numai copia încă activă (politică, simbol, ora intrării); o a doua închidere a aceleiași copii, sau a unei copii
    înlocuite între timp de o poziție nouă pe același simbol, nu face nimic (întoarce None)."""
    cur = con.execute("DELETE FROM m17_poz WHERE politica = ? AND simbol = ? AND ts = ?", (pol, p["simbol"], int(p["ts"])))
    if cur.rowcount != 1:
        return None
    s, q = int(p["sens"]), float(p["cant"])
    px1 = px_iesire(mid, s, sp)
    brut = s * q * (px1 - float(p["px_intrare"]))
    com1 = q * px1 * FEE
    com = float(p["comision_intrare"]) + com1
    fin = float(p["finantare"])
    net = brut - com + fin
    con.execute("INSERT INTO m17_inchise (politica, simbol, sens, cant, ts0, ts1, px0, px1, brut, comisioane, finantare, net, motiv, tip, e_net_pb, "
                "risc, notional, bara_ts, mid0, mid1) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pol, p["simbol"], s, q, int(p["ts"]), int(acum_ms), float(p["px_intrare"]), px1, brut, -com, fin, net, motiv, p["tip"],
                 float(p["e_net_pb"] or 0), float(p["risc"]), float(p["notional"]), int(p["bara_ts"] or 0), float(p["mid_intrare"]), float(mid)))
    # numerarul a plătit deja comisionul de intrare; finanțarea a fost acumulată în poziție, nu în numerar
    con.execute("UPDATE m17_cont SET numerar = numerar + ? WHERE politica = ?", (brut - com1 + fin, pol))
    return net


def valoare(con, pol, mids: dict) -> float:
    """Capitalul politicii: numerarul + rezultatul latent al pozițiilor deschise la mijloc (fără costul ieșirii) + finanțarea acumulată."""
    v = _numerar(con, pol)
    for p in _poz(con, pol).values():
        m = mids.get(p["simbol"], p["mid_intrare"])
        v += int(p["sens"]) * float(p["cant"]) * (float(m) - float(p["px_intrare"])) + float(p["finantare"])
    return v


def valoare_lichidare(con, pol, tickers: dict) -> tuple[float, bool]:
    """M18 §3: capitalul net dacă s-ar lichida acum: numerarul (după toate execuțiile) + fiecare poziție închisă la bid (LONG) /
    ask (SHORT) cu alunecarea și comisionul de ieșire + finanțarea acumulată nedecontată. Fiecare componentă o singură dată.
    `complet` = False dacă lipsește cotația unei poziții (nu se maschează la prețul de intrare)."""
    v = _numerar(con, pol)
    complet = True
    for p in _poz(con, pol).values():
        t = tickers.get(p["simbol"]) or {}
        bid, ask = t.get("bid"), t.get("ask")
        s, q = int(p["sens"]), float(p["cant"])
        if not (bid and ask):
            complet = False
            continue
        px1 = float(bid) * (1 - SLIP) if s > 0 else float(ask) * (1 + SLIP)
        v += s * q * (px1 - float(p["px_intrare"])) - q * px1 * FEE + float(p["finantare"])
    return v, complet


def _blocat(con, pol, sym, sens, bara_ts, dovada=None) -> bool:
    r = con.execute("SELECT pana_la, dovada FROM m18_blocari WHERE politica = ? AND simbol = ? AND sens = ?", (pol, sym, int(sens))).fetchone()
    if not r:
        return False
    if dovada is not None and r[1] is not None:       # aceeași dovadă (aceeași știre) rămâne blocată până se schimbă
        return str(dovada) == str(r[1]) or int(bara_ts) < int(r[0])
    return int(bara_ts) < int(r[0])


def _blocheaza(con, pol, sym, sens, pana_la, motiv, dovada=None):
    con.execute("INSERT OR REPLACE INTO m18_blocari VALUES (?,?,?,?,?,?)", (pol, sym, int(sens), int(pana_la), motiv,
                                                                          None if dovada is None else str(dovada)))


def _eveniment(con, acum_ms, pol, sym, tip, detaliu=""):
    con.execute("INSERT INTO m18_evenimente VALUES (?,?,?,?,?)", (int(acum_ms), pol, sym, tip, str(detaliu)[:300]))


def _dovada_stiri(x) -> str:
    return f"{float(x):+.3f}"


# ---------------------------------------------------------------- candidații comuni (aceleași filtre ca portofoliul principal)
def candidati(decided: pd.DataFrame, tickers: dict, in_sesiune=None, acum_s: float | None = None) -> pd.DataFrame:
    from .portofoliu_m15 import activ_economic, COT_MAX_S
    if decided is None or decided.empty:
        return pd.DataFrame()
    acum_s = float(acum_s if acum_s is not None else time.time())
    rows = []
    for r in decided.itertuples(index=False):
        sym = r.symbol
        t = tickers.get(sym) or {}
        bid, ask = t.get("bid"), t.get("ask")
        if not (bid and ask and float(ask) >= float(bid) > 0):
            continue
        if t.get("ts") and acum_s - float(t["ts"]) > COT_MAX_S:
            continue
        if in_sesiune is not None and not in_sesiune(sym):
            continue
        mid = (float(bid) + float(ask)) / 2
        sp = (float(ask) - float(bid)) / mid
        if sp >= SPREAD_MAX or float(t.get("vol24") or 0) < VOL_MIN:
            continue
        el, es = getattr(r, "e_long_pb", None), getattr(r, "e_short_pb", None)
        if el is None or es is None or not (np.isfinite(el) and np.isfinite(es)):
            continue
        from .portofoliu_m15 import alege_sens, sens_echilibrat
        side, enet, et = alege_sens(float(el), float(es))
        if et == "neutru":                                 # M19: egalitate → sens reproductibil, nu LONG implicit
            side = sens_echilibrat(0.0, sym, int(getattr(r, "ts", 0) or 0))
            enet = float(el) if side > 0 else float(es)
        rows.append({"symbol": sym, "side": side, "e_net_pb": enet, "eticheta": et, "e_long_pb": float(el), "e_short_pb": float(es), "spread": sp, "mid": mid,
                     "vol24_usd": float(t.get("vol24") or 0), "funding": float(t.get("funding") or 0.0),
                     "atr_pct": float(getattr(r, "atr_pct", 0.01) or 0.01), "volatilitate": float(getattr(r, "vol24", 0) or 0) or None,
                     "cost_pb": float(getattr(r, "cost_pb", np.nan)) if getattr(r, "cost_pb", None) is not None else np.nan,
                     "activ": activ_economic(sym), "bara_ts": int(getattr(r, "ts", 0) or 0),
                     "stiri": float(getattr(r, "stiri", 0.0) or 0.0) if np.isfinite(float(getattr(r, "stiri", 0.0) or 0.0)) else 0.0})
    if not rows:
        return pd.DataFrame()
    c = pd.DataFrame(rows).sort_values(["e_net_pb", "symbol"], ascending=[False, True]).drop_duplicates("activ", keep="first")
    return c.reset_index(drop=True)


# ---------------------------------------------------------------- reevaluarea (veche vs corectată), numai „închide”
def reevaluare(metoda: str, p: dict, r, rets: np.ndarray, H: int, ore: float, funding: float, sp: float, px: float) -> str | None:
    from . import reevaluare_m16 as rm
    sens = int(p["sens"])
    cost_lat = FEE + SLIP + sp / 2
    vol = float(getattr(r, "vol24", 0) or 0) * math.sqrt(H) or None
    e_net = getattr(r, "e_long_pb" if sens > 0 else "e_short_pb", None)
    if metoda == "veche":                                         # M16 inițial: scorul orientat folosit drept mișcarea pieței
        try:
            sc = rm.scenarii(rets, vol, float(e_net) / 1e4 + 2 * cost_lat)
        except (TypeError, ValueError):
            sc = np.array([])
    else:
        sc = rm.scenarii_din_scor(rets, vol, sens, e_net, getattr(r, "cost_pb", None), getattr(r, "funding_scor_ora", funding),
                                  float(getattr(r, "ore_scor", ore) or ore))
    ev = rm.evalueaza(sens, float(p["cant"]), px, sc, cost_lat, funding, ore)
    act, _ = rm.decide(ev, protejata_net=False, pe_pierdere=False, dovada_noua=False, date_valide=True, plafon_ok=False)
    return "închisă de reevaluare" if act == "inchide" else None


# ---------------------------------------------------------------- pasul pe bară
def _seed(bara_ts: int, sym: str) -> int:
    return (int(bara_ts) // 1000 + zlib.crc32(sym.encode())) % (2**32)


def pas(con, **kw) -> dict:
    """13.12 (M18): o eroare la mijlocul pasului nu mai lasă tranzacția de scriere deschisă (lacătul bazei ținut la nesfârșit)."""
    try:
        return _pas(con, **kw)
    except BaseException:
        try:
            con.rollback()
        except Exception:  # noqa: BLE001
            pass
        raise


def _pas(con, *, acum_ms: int, bara_ts: int, decided: pd.DataFrame, candles: pd.DataFrame, tickers: dict, markets: list, s: dict,
        bar_ms: int = 3_600_000, model_pred: pd.DataFrame | None = None, in_sesiune=None) -> dict:
    """Un pas pe bara închisă, pentru toate politicile. Întoarce intrările / ieșirile pe politică."""
    from .portofoliu_m15 import dimensioneaza, risc_minim_viabil, risc_tinta
    from .risk import stop_distance, corelatii_pentru_dimensionare
    initializeaza(con, acum_ms)
    H = int(s.get("orizont_bare", 6))
    ore_bara = bar_ms / 3_600_000
    ore = H * ore_bara
    mids = {k: float(v.get("mid") or ((float(v["bid"]) + float(v["ask"])) / 2 if v.get("bid") and v.get("ask") else v.get("last") or 0))
            for k, v in tickers.items() if v}
    sps = {k: float(v.get("spread") or 0.0005) for k, v in tickers.items() if v}
    dmap = decided.set_index("symbol") if decided is not None and len(decided) else None
    out = {}
    # randamentele pe orizont, o singură dată pe simbol
    rets_c = {}

    def rets(sym):
        if sym not in rets_c:
            c = candles[candles["symbol"] == sym]["c"].to_numpy(float) if candles is not None and len(candles) else np.array([])
            rets_c[sym] = np.log(c[H::H] / c[:-H:H][: len(c[H::H])]) if c.size > 4 * H else np.array([])
        return rets_c[sym]
    C = candidati(decided, tickers, in_sesiune, acum_ms / 1000)
    pred = {}
    if model_pred is not None and len(model_pred):
        pred = {r.symbol: r for r in model_pred.itertuples(index=False)}
    # corelațiile: o singură matrice pentru toți candidații și toate pozițiile tuturor politicilor
    toate_poz = {r[0] for r in con.execute("SELECT DISTINCT simbol FROM m17_poz").fetchall()}
    corr = pd.DataFrame()
    if len(C):
        try:
            corr = corelatii_pentru_dimensionare(candles, list(C["symbol"]), {k: {} for k in toate_poz})
        except Exception:  # noqa: BLE001
            corr = pd.DataFrame()
    intrari_corectat = []
    tinere_max = int(s.get("tinere_max_bare", 24))
    ret6 = {}
    if candles is not None and len(candles):
        for sym, g in candles.groupby("symbol"):
            c = g["c"].to_numpy(float)
            if c.size > 7 and c[-7] > 0:
                ret6[sym] = math.log(c[-1] / c[-7])
    for pol in POLITICI:
        P = _poz(con, pol)
        n_iesiri = 0
        la_orizont: dict = {}
        pastrate = conflicte = 0
        # 1) finanțarea acumulată de la ultima evaluare, apoi ieșirile: stop, orizont, reevaluarea politicii
        for sym, p in list(P.items()):
            m = mids.get(sym)
            if not m:
                continue
            rate = float((tickers.get(sym) or {}).get("funding") or 0.0)
            h_fin = max(0.0, (acum_ms - int(p["fin_ts"])) / 3_600_000)
            fin = -int(p["sens"]) * rate * float(p["cant"]) * m * h_fin
            con.execute("UPDATE m17_poz SET finantare = finantare + ?, fin_ts = ? WHERE politica = ? AND simbol = ?", (fin, int(acum_ms), pol, sym))
            p["finantare"] = float(p["finantare"]) + fin
            sens = int(p["sens"])
            motiv = None
            varsta = acum_ms - int(p["ts"])
            r = None
            if dmap is not None and sym in dmap.index:
                r = dmap.loc[sym]
                if isinstance(r, pd.DataFrame):
                    r = r.iloc[0]
            if sens * (m - float(p["stop"])) <= 0:
                motiv = "stop"
            elif pol == "m18" and varsta >= tinere_max * bar_ms - 60_000:
                motiv = "durata maximă"                     # limita absolută: închide și interzice reintrarea artificială
            elif varsta >= H * bar_ms - 60_000:
                if pol == "m18":                           # predicția se încheie; continuarea se decide la selecție (fără execuție)
                    la_orizont[sym] = p
                    con.execute("INSERT OR IGNORE INTO m18_predictii VALUES (?,?,?,?,?,?,?,?,?)",
                                (pol, sym, sens, int(p["ts"]), float(p["mid_intrare"]), int(acum_ms), float(m),
                                 sens * math.log(m / float(p["mid_intrare"])) * 1e4, None))
                    continue
                motiv = "orizont"
            elif pol == "stiri":
                # M18: teza știrii se invalidează numai de știre (sens schimbat sau slăbită sub jumătatea pragului),
                # nu de un scor general în dezacord (care ar închide și ar redeschide aceeași teză)
                st = float(getattr(r, "stiri", 0.0) or 0.0) if r is not None else None
                if st is not None and np.isfinite(st) and (st * sens < 0 or abs(st) < PRAG_STIRI / 2):
                    motiv = "invalidare știre"
            elif r is not None and pol not in ("aleator_risc_egal", "vol_simplu"):
                try:
                    motiv = reevaluare("veche" if pol == "m16_inghetat" else "noua", p, r, rets(sym), H, ore, rate, sps.get(sym, 0.0005), m)
                except Exception:  # noqa: BLE001 — o reevaluare eșuată lasă poziția cu stopul ei
                    motiv = None
            if motiv:
                if inchide(con, pol, p, m, sps.get(sym, 0.0005), acum_ms, motiv) is not None:
                    n_iesiri += 1
                    if pol == "m18" and motiv != "orizont":
                        _blocheaza(con, pol, sym, sens, int(bara_ts) + BLOC_BARE * bar_ms, motiv)
                        _eveniment(con, acum_ms, pol, sym, "blocare reintrare", motiv)
                    elif pol == "stiri":                   # aceeași știre nu redeschide teza pe care tocmai a închis-o
                        st = float(getattr(r, "stiri", 0.0) or 0.0) if r is not None else 0.0
                        _blocheaza(con, pol, sym, sens, int(bara_ts) + BLOC_BARE * bar_ms, motiv, _dovada_stiri(st if np.isfinite(st) else 0.0))
                        _eveniment(con, acum_ms, pol, sym, "blocare reintrare", motiv)
                del P[sym]
        for sym in la_orizont:                              # M18: candidate la continuare, în afara bugetului până la decizie
            P.pop(sym, None)
        # 2) intrările
        eq = valoare(con, pol, mids)
        B = eq * BUGET_PCT / 100.0
        risc_port = float(sum(float(p["risc"]) for p in P.values()))
        ramas = max(0.0, B - risc_port)
        baza = B / 100.0
        locuri = max(0, PLAFON - len(P))
        cand = C[~C["symbol"].isin(list(P))] if len(C) else C
        if pol == "aleator_risc_egal":
            cand = cand[cand["symbol"].isin(intrari_corectat)] if len(cand) else cand
        elif pol == "vol_simplu" and len(cand):                 # martorul: cele mai volatile, în sensul ultimelor 6 h
            cand = cand[cand["symbol"].isin(list(ret6))].copy()
            cand = cand.sort_values(["volatilitate", "symbol"], ascending=[False, True], na_position="last").head(max(0, VOL_SIMPLU_N - len(P)))
        nou = intrate = 0
        if locuri > 0 and len(cand):
            explorare = B * EXPLORARE_FRACTIE - sum(float(p["risc"]) for p in P.values() if p["tip"] != "avantaj")
            poz_ = [(v["simbol"], int(v["sens"]), float(v["risc"])) for v in P.values()]
            avantaj = cand[cand["e_net_pb"] > 0]
            de_umplut = min(locuri, len(cand))
            top = avantaj.head(de_umplut)
            medie = float(top["e_net_pb"].mean()) if len(top) else 0.0
            baza_poz = min(baza, ramas / max(1, len(top)))
            surplus_vechi = max(0.0, ramas - baza * de_umplut)
            scor_total_vechi = float(avantaj["e_net_pb"].sum()) or 1.0
            for r in cand.itertuples(index=False):
                if nou >= de_umplut:
                    break
                n_acum = len(P) + nou
                m = r.mid
                sd = stop_distance(r.atr_pct, r.volatilitate, H, s.get("stop_mult", 1.0))
                cost_rt = 2 * (FEE + SLIP) + r.spread
                side, e_net = int(r.side), float(r.e_net_pb)
                tip = "avantaj" if e_net > 0 else ("învățare impusă" if n_acum < MINIM else "explorare")
                mk = next((x for x in (markets or []) if x.get("symbol") == r.symbol), {})
                pas_q = float(mk.get("pas_cantitate") or 0.0001)
                cmin = float(mk.get("min_cantitate") or 0.0)
                contract = float(mk.get("contract") or 1.0)
                if pol == "m18" and r.symbol in la_orizont:
                    pz = la_orizont.pop(r.symbol)
                    if int(pz["sens"]) == side:                 # aceeași decizie, același sens: zero execuții (q_țintă = q_curent)
                        P[r.symbol] = pz
                        poz_.append((r.symbol, side, float(pz["risc"])))
                        ramas -= float(pz["risc"])
                        nou += 1
                        pastrate += 1
                        con.execute("UPDATE m18_predictii SET decizie = 'continuă' WHERE politica = ? AND simbol = ? AND ts0 = ? AND ts_h = ?",
                                    (pol, r.symbol, int(pz["ts"]), int(acum_ms)))
                        _eveniment(con, acum_ms, pol, r.symbol, "continuare fără execuție", f"e_net {e_net:+.1f} pb")
                    else:                                       # inversare: închidere confirmată; noul sens abia la bara următoare
                        if inchide(con, pol, pz, m, r.spread, acum_ms, "inversare") is not None:
                            n_iesiri += 1
                        con.execute("UPDATE m18_predictii SET decizie = 'inversare' WHERE politica = ? AND simbol = ? AND ts0 = ? AND ts_h = ?",
                                    (pol, r.symbol, int(pz["ts"]), int(acum_ms)))
                    continue
                if pol in ("m18", "stiri"):
                    sens_vrut = side if pol == "m18" else (1 if float(getattr(r, "stiri", 0.0) or 0.0) > 0 else -1)
                    dov = _dovada_stiri(float(getattr(r, "stiri", 0.0) or 0.0)) if pol == "stiri" else None
                    if _blocat(con, pol, r.symbol, sens_vrut, bara_ts, dov):
                        continue
                if pol == "proportional":
                    cpb = r.cost_pb if np.isfinite(r.cost_pb) else (2 * (FEE + SLIP) + r.spread) * 1e4
                    cons = e_net - 0.5 * cpb
                    if not (e_net > 0 and cons > 0) or getattr(r, "eticheta", "") == "neutru":
                        continue
                    tip = "avantaj"
                if pol == "vol_simplu":
                    side, tip = (1 if ret6.get(r.symbol, 0.0) >= 0 else -1), "martor"
                    e_net = float(r.e_long_pb if side > 0 else r.e_short_pb)
                elif pol == "economic":
                    x = pred.get(r.symbol)
                    if x is None or not np.isfinite(x.net_robust_pb) or x.net_robust_pb <= 0:
                        continue
                    side, e_net, tip = int(x.sens), float(x.net_est_pb), "avantaj"
                elif pol == "selectiv" and n_acum >= MINIM:
                    cpb = r.cost_pb if np.isfinite(r.cost_pb) else cost_rt * 1e4
                    if not (e_net > 0 and e_net - 0.5 * cpb > 0):
                        continue
                    x = pred.get(r.symbol)
                    if pred and (x is None or x.net_robust_pb <= 0 or int(x.sens) != side):
                        continue
                elif pol == "aleator_risc_egal":
                    side = 1 if np.random.default_rng(_seed(bara_ts, r.symbol)).random() < 0.5 else -1
                    tip = "aleator"
                elif pol == "stiri":
                    st = float(getattr(r, "stiri", 0.0) or 0.0)
                    if abs(st) < PRAG_STIRI or r.spread > SPREAD_STIRI:
                        continue
                    side, tip = (1 if st > 0 else -1), "stiri"
                    e_net = float(r.e_long_pb if side > 0 else r.e_short_pb)
                fin_adv = max(0.0, side * r.funding) * ore
                rmin = risc_minim_viabil(m, sd, cost_rt, REZERVA_SALT, fin_adv, pas_q, cmin, contract)
                # riscul țintă
                if pol == "m16_inghetat":
                    risc = baza if tip != "avantaj" else baza + surplus_vechi * e_net / scor_total_vechi
                    if tip == "învățare impusă":
                        risc = rmin
                elif pol in ("aleator_risc_egal", "stiri", "vol_simplu"):
                    risc = baza
                elif pol == "proportional":
                    risc = max(rmin, baza * min(2.0, max(0.25, cons / REF_AVANTAJ_PB)))
                elif pol == "economic":
                    x = pred[r.symbol]
                    med = float(np.mean([v.net_robust_pb for v in pred.values() if v.net_robust_pb > 0]) or 1.0)
                    risc = max(rmin, baza * min(2.0, 0.5 + 0.5 * float(x.net_robust_pb) / med))
                else:
                    risc = risc_tinta(tip, e_net, medie, baza, baza_poz, rmin)
                if tip in ("explorare",) and pol not in ("economic",):
                    if explorare < rmin and n_acum >= MINIM:
                        continue
                    risc = max(rmin, min(risc, explorare))
                risc = min(risc, ramas)
                # grupul corelat
                g = 0.0
                for (k2, s2, rr) in poz_:
                    cc = corr.loc[r.symbol, k2] if (not corr.empty and r.symbol in corr.columns and k2 in corr.columns) else None
                    if cc is None or not np.isfinite(cc):
                        g += rr * 0.5 if s2 == side else 0.0
                    elif (cc > 0.7 and s2 == side) or (cc < -0.7 and s2 != side):
                        g += rr
                loc_grup = max(0.0, B * GRUP_FRACTIE - g)
                if pol == "m16_inghetat":
                    if g + risc > B * GRUP_FRACTIE:              # vechea regulă: respingere integrală
                        continue
                else:
                    limita = eq * float(s.get("risc_pe_tranzactie_pct", 1.0)) / 100
                    risc = min(risc, loc_grup, limita)          # corecția: lotul fezabil
                if risc < rmin:
                    continue
                cap = min(eq * float(s.get("levier_global", 1)) * 0.35, max(10.0, r.vol24_usd * LICHIDITATE_FRACTIE))
                dz = dimensioneaza(risc, m, sd, cost_rt, REZERVA_SALT, fin_adv, pas_q, cmin, cap, contract)
                if dz is None:
                    continue
                stop = m * (1 - side * sd)
                if pol == "m18" and dmap is not None and r.symbol in dmap.index:
                    # M18 §2.4: dacă evaluatorul de ieșire ar închide poziția chiar acum, intrarea e un conflict: abținere
                    rr0 = dmap.loc[r.symbol]
                    rr0 = rr0.iloc[0] if isinstance(rr0, pd.DataFrame) else rr0
                    pz0 = {"sens": side, "cant": dz["cantitate"]}
                    try:
                        conflict = reevaluare("noua", pz0, rr0, rets(r.symbol), H, ore, float(r.funding), r.spread, m) is not None
                    except Exception:  # noqa: BLE001
                        conflict = False
                    if conflict:
                        conflicte += 1
                        _eveniment(con, acum_ms, pol, r.symbol, "conflict intrare-ieșire: abținere", f"e_net {e_net:+.1f} pb")
                        continue
                if not deschide(con, pol, r.symbol, side, dz["cantitate"], m, r.spread, stop, acum_ms, r.bara_ts or bara_ts, dz["risc"], tip, e_net):
                    continue
                intrate += 1
                poz_.append((r.symbol, side, dz["risc"]))
                ramas -= dz["risc"]
                if tip != "avantaj":
                    explorare -= dz["risc"]
                nou += 1
                if pol == "corectat":
                    intrari_corectat.append(r.symbol)
        for sym, pz in la_orizont.items():                   # nealese din nou: predicția s-a încheiat și poziția se închide
            mm = mids.get(sym) or float(pz["mid_intrare"])
            if inchide(con, pol, pz, mm, sps.get(sym, 0.0005), acum_ms, "orizont") is not None:
                n_iesiri += 1
            con.execute("UPDATE m18_predictii SET decizie = 'închide' WHERE politica = ? AND simbol = ? AND ts0 = ? AND ts_h = ?",
                        (pol, sym, int(pz["ts"]), int(acum_ms)))
        cap_acum = valoare(con, pol, mids)
        cap_lich, complet = valoare_lichidare(con, pol, tickers)
        n_desc = len(_poz(con, pol))
        con.execute("INSERT OR REPLACE INTO m17_capital VALUES (?,?,?,?,?,?)", (pol, int(bara_ts), cap_acum, n_desc, intrate, n_iesiri))
        con.execute("INSERT OR REPLACE INTO m18_capital VALUES (?,?,?,?,?,?)", (pol, int(bara_ts), cap_lich, int(complet), n_desc, _numerar(con, pol)))
        out[pol] = {"intrari": intrate, "iesiri": n_iesiri, "deschise": n_desc, "capital": round(cap_acum, 2),
                    "capital_lichidare": round(cap_lich, 2), "pastrate_fara_executie": pastrate, "conflicte_abtinute": conflicte}
        con.commit()                  # 13.12: o tranzacție scurtă pe politică (nu ține lacătul bazei pe tot pasul celor 8 politici)
    con.commit()
    return out


_MIGRAT: set = set()


def pas_tick(con, tickers: dict, acum_ms: int) -> int:
    """13.12 (M18): schema la zi înainte de orice scriere (după o actualizare, tabelele / coloanele noi lipseau până la primul
    pas pe bară: DELETE reușit, INSERT eșuat → tranzacție deschisă → „database is locked” pentru tot motorul) și rollback la
    orice eroare."""
    try:
        if not _t(con, "m17_poz"):
            return 0
        if id(con) not in _MIGRAT:
            migreaza(con)
            _MIGRAT.add(id(con))
        return _pas_tick(con, tickers, acum_ms)
    except BaseException:
        try:
            con.rollback()
        except Exception:  # noqa: BLE001
            pass
        raise


def _pas_tick(con, tickers: dict, acum_ms: int) -> int:
    """Între bare: numai stopurile de siguranță (la mijlocul cotației de acum), ca în contul principal."""
    n = 0
    for pol, sym, sens, stop in con.execute("SELECT politica, simbol, sens, stop FROM m17_poz").fetchall():
        t = tickers.get(sym) or {}
        if not (t.get("bid") and t.get("ask")):
            continue
        m = (float(t["bid"]) + float(t["ask"])) / 2
        if int(sens) * (m - float(stop)) <= 0:
            p = _poz(con, pol).get(sym)
            if p:
                # M18: finanțarea integrată până la stop (nu numai până la ultima bară), cu semnul brokerului
                rate = float(t.get("funding") or 0.0)
                h_fin = max(0.0, (acum_ms - int(p["fin_ts"])) / 3_600_000)
                p["finantare"] = float(p["finantare"]) - int(p["sens"]) * rate * float(p["cant"]) * m * h_fin
                if inchide(con, pol, p, m, float(t.get("spread") or (float(t["ask"]) - float(t["bid"])) / m), acum_ms, "stop") is not None:
                    n += 1
                    if pol in ("m18", "stiri"):
                        _blocheaza(con, pol, sym, int(sens), int(acum_ms // 3_600_000 * 3_600_000) + BLOC_BARE * 3_600_000, "stop")
    if n:
        con.commit()
    return n


# ---------------------------------------------------------------- raportul și verdictul
def _zilnic(con, pol) -> pd.Series:
    I = pd.read_sql("SELECT ts1, net FROM m17_inchise WHERE politica = ?", con, params=(pol,))
    if I.empty:
        return pd.Series(dtype=float)
    return I.groupby(pd.to_datetime(I["ts1"], unit="ms").dt.date)["net"].sum()


def _diferenta_ci(a: pd.Series, b: pd.Series, seed=17) -> dict:
    zile = sorted(set(a.index) | set(b.index))
    if not zile:
        return {"zile": 0}
    d = np.array([float(a.get(z, 0.0)) - float(b.get(z, 0.0)) for z in zile])
    rng = np.random.default_rng(seed)
    bs = [d[rng.integers(0, len(d), len(d))].sum() for _ in range(BOOT)]
    p = float((np.array(bs) <= 0).mean())
    return {"zile": len(zile), "diferenta_usd": round(float(d.sum()), 2), "ic95": [round(float(np.percentile(bs, 2.5)), 2),
            round(float(np.percentile(bs, 97.5)), 2)], "p_unilateral": round(p, 4)}


def raport(con, mids: dict | None = None) -> dict:
    if not _t(con, "m17_cont"):
        return {"versiune": VERSIUNE, "stare": "încă nicio rulare"}
    mids = mids or {}
    out = {"versiune": VERSIUNE, "politici": {}, "numerar": {"net_usd": 0.0, "nota": "reperul abținerii"}}
    zil = {}
    for pol, cap0, creat in con.execute("SELECT politica, capital0, creat FROM m17_cont").fetchall():
        I = pd.read_sql("SELECT net, brut, comisioane, finantare, risc, notional, sens, tip FROM m17_inchise WHERE politica = ?", con, params=(pol,))
        deschise = con.execute("SELECT COUNT(*), COALESCE(SUM(risc), 0), COALESCE(SUM(notional), 0) FROM m17_poz WHERE politica = ?", (pol,)).fetchone()
        cap = valoare(con, pol, mids) if mids else None
        r = {"de_la": creat, "inchise": int(len(I)), "deschise": int(deschise[0]), "risc_deschis_usd": round(float(deschise[1]), 2),
             "net_inchise_usd": round(float(I["net"].sum()), 2) if len(I) else 0.0,
             "brut_usd": round(float(I["brut"].sum()), 2) if len(I) else 0.0,
             "comisioane_usd": round(float(I["comisioane"].sum()), 2) if len(I) else 0.0,
             "finantare_usd": round(float(I["finantare"].sum()), 2) if len(I) else 0.0,
             "rata_castig_pct": round(float((I["net"] > 0).mean() * 100), 1) if len(I) else None,
             "net_pe_risc": round(float(I["net"].sum() / I["risc"].sum()), 4) if len(I) and I["risc"].sum() > 0 else None,
             "net_pe_notional_pb": round(float(I["net"].sum() / I["notional"].sum() * 1e4), 2) if len(I) and I["notional"].sum() > 0 else None,
             "long_usd": round(float(I.loc[I["sens"] > 0, "net"].sum()), 2) if len(I) else 0.0,
             "short_usd": round(float(I.loc[I["sens"] < 0, "net"].sum()), 2) if len(I) else 0.0}
        if cap is not None:
            r["capital_usd"] = round(cap, 2)
            r["variatie_capital_usd"] = round(cap - float(cap0), 2)
        out["politici"][pol] = r
        zil[pol] = _zilnic(con, pol)
    # comparațiile (pe zile) față de referința veche și de martorul aleator; corecție Holm pe cele 4 politici candidate
    comp = {}
    for pol in CANDIDATE:
        if pol in zil:
            comp[pol] = {"fata_de_m16_inghetat": _diferenta_ci(zil[pol], zil.get("m16_inghetat", pd.Series(dtype=float))),
                         "fata_de_aleator": _diferenta_ci(zil[pol], zil.get("aleator_risc_egal", pd.Series(dtype=float))),
                         "fata_de_numerar": _diferenta_ci(zil[pol], pd.Series(dtype=float))}
    pv = sorted(((max(c["fata_de_m16_inghetat"].get("p_unilateral", 1), c["fata_de_aleator"].get("p_unilateral", 1),
                      c["fata_de_numerar"].get("p_unilateral", 1)), k) for k, c in comp.items()))
    holm = {}
    m = len(pv)
    respins = True
    for i, (p, k) in enumerate(pv):
        prag = 0.05 / max(1, m - i)
        respins = respins and p <= prag
        holm[k] = {"p_max": p, "prag_holm": round(prag, 4), "trece": bool(respins)}
    out["comparatii"] = comp
    out["holm"] = holm
    confirmate = []
    for k, h in holm.items():
        pr = out["politici"].get(k, {})
        if h["trece"] and pr.get("inchise", 0) >= VERDICT_MIN_INCHISE and comp[k]["fata_de_numerar"].get("zile", 0) >= VERDICT_MIN_ZILE \
                and pr.get("net_inchise_usd", 0) > 0:
            confirmate.append(k)
    # M18 §3: verdictul vechi (numai închiderile) rămâne doar informativ; verdictul care contează e cel pe capitalul la lichidare
    out["verdict_inchise_informativ"] = {"stare": "avantaj aparent pe închideri: " + ", ".join(confirmate) if confirmate else "fără avantaj pe închideri",
                                         "nota": "nu decide nimic: ignoră pozițiile deschise (M18 §3)"}
    for pol, x in out["politici"].items():
        x.update(statistici_inchise(con, pol))
    out["verdict"] = verdict_capital(con)
    return out


# ---------------------------------------------------------------- M18 §3: verdictul pe capitalul întreg, la lichidare
def serie_zilnica(con, pol, de_la_ms: int) -> tuple[pd.Series, dict]:
    """Capitalul la lichidare la sfârșitul fiecărei zile UTC complete de la `de_la_ms` (prima zi completă după lansare).
    O zi e validă dacă are cel puțin 20 de bare înregistrate și toate cu cotații complete; altfel e marcată lacună (nu se
    maschează). Zilele fără poziții sunt valide (capitalul rămâne numerarul)."""
    if not _t(con, "m18_capital"):
        return pd.Series(dtype=float), {"lacune": [], "zile_valide": 0}
    X = pd.read_sql("SELECT ts, capital_lichidare, complet FROM m18_capital WHERE politica = ? AND ts >= ? ORDER BY ts", con,
                    params=(pol, int(de_la_ms)))
    if X.empty:
        return pd.Series(dtype=float), {"lacune": [], "zile_valide": 0}
    X["zi"] = pd.to_datetime(X["ts"], unit="ms").dt.date
    azi = pd.Timestamp.utcnow().date()
    zile, lac = {}, []
    for z, G in X.groupby("zi"):
        if z >= azi:
            continue                                     # ziua curentă nu e completă
        if len(G) < 20 or not G["complet"].all():
            lac.append(str(z))
            continue
        zile[z] = float(G["capital_lichidare"].iloc[-1])
    return pd.Series(zile, dtype=float).sort_index(), {"lacune": lac, "zile_valide": len(zile)}


def _test_pereche(d: np.ndarray, seed=18, bloc=2, n=4000) -> dict:
    """Media diferențelor zilnice pereche; p unilateral dintr-un bootstrap pe blocuri CENTRAT sub ipoteza nulă (media 0):
    p = P(media* ≥ media observată | media adevărată 0). Nu frecvența bootstrap sub zero."""
    d = np.asarray(d, float)
    if d.size < 2:
        return {"zile": int(d.size), "p_unilateral": 1.0}
    obs = float(d.mean())
    d0 = d - obs
    rng = np.random.default_rng(seed)
    k = int(math.ceil(d.size / bloc))
    bs = np.empty(n)
    for i in range(n):
        st = rng.integers(0, max(1, d.size - bloc + 1), k)
        idx = np.concatenate([np.arange(a, min(a + bloc, d.size)) for a in st])[: d.size]
        bs[i] = d0[idx].mean()
    return {"zile": int(d.size), "medie_zilnica_usd": round(obs, 4), "total_usd": round(float(d.sum()), 2),
            "p_unilateral": round(float((bs >= obs).mean()), 4), "test": f"bootstrap pe blocuri de {bloc} zile, centrat (H0: media 0)"}


def _costuri_executie(con, pol) -> float:
    r = con.execute("SELECT COALESCE(SUM(-comisioane), 0), COALESCE(SUM(cant * (ABS(px0 - mid0) + ABS(px1 - mid1))), 0) FROM m17_inchise "
                    "WHERE politica = ? AND mid0 IS NOT NULL AND mid1 IS NOT NULL", (pol,)).fetchone()
    return float(r[0] or 0) + float(r[1] or 0)


def verdict_capital(con) -> dict:
    """Candidatul trece numai dacă: variația capitalului la lichidare > 0 ȘI > 0 și la costuri +50% (net_cost_plus50), peste
    fiecare martor (numerar, M17 înghețat, aleator, volatilitate simplă) pe aceleași zile complete de la lansarea comună,
    cu Holm 5% pe toate comparațiile; cel puțin VERDICT_MIN_ZILE zile valide; lacune ≤ 10%; altfel „fără verdict” sau
    „fără avantaj confirmat”."""
    if not _t(con, "m18_capital"):
        return {"stare": "fără verdict: încă nicio bară cu capitalul la lichidare"}
    creat = dict(con.execute("SELECT politica, creat FROM m17_cont").fetchall())
    cap0 = dict(con.execute("SELECT politica, capital0 FROM m17_cont").fetchall())
    pol_toate = [p for p in CANDIDATE + MARTORI if p in creat or p == "numerar"]
    lansare = max(int(creat[p]) for p in pol_toate if p in creat)
    start = (lansare // 86_400_000 + 1) * 86_400_000        # prima zi UTC completă după lansarea comună
    serii, info = {}, {}
    for p in pol_toate:
        if p == "numerar":
            continue
        serii[p], info[p] = serie_zilnica(con, p, start - 3_600_000)
    zile = None
    for p, sr in serii.items():
        zile = set(sr.index) if zile is None else zile & set(sr.index)
    zile = sorted(zile or [])
    lacune = sorted({z for v in info.values() for z in v["lacune"]})
    total_zile = len(zile) + len(lacune)
    rez = {"de_la_zi": str(pd.to_datetime(start, unit="ms").date()), "zile_comune": len(zile), "lacune": lacune,
           "criterii": {"min_zile": VERDICT_MIN_ZILE, "lacune_max": LACUNE_MAX, "martori": list(MARTORI), "candidati": list(CANDIDATE),
                        "test": "diferențe zilnice pereche ale capitalului la lichidare, bootstrap pe blocuri centrat, Holm 5%",
                        "stres_cost": "net_cost_plus50 > 0 (costurile de execuție +50%)"}}
    if len(zile) < 2:
        rez["stare"] = f"fără verdict: {len(zile)} zile complete comune (minim {VERDICT_MIN_ZILE})"
        return rez
    dz = {p: np.diff(np.array([serii[p][z] for z in zile])) for p in serii}
    dz["numerar"] = np.zeros(len(zile) - 1)
    comp, pv = {}, []
    for c in CANDIDATE:
        if c not in dz:
            continue
        comp[c] = {"variatie_usd": round(float(dz[c].sum()), 2)}
        cost = _costuri_executie(con, c)
        comp[c]["net_cost_plus50_usd"] = round(float(dz[c].sum()) - 0.5 * cost, 2)
        for mt in MARTORI:
            if mt in dz:
                t = _test_pereche(dz[c] - dz[mt])
                comp[c]["fata_de_" + mt] = t
                pv.append((t["p_unilateral"], c, mt))
    pv.sort()
    m = len(pv)
    trece = {}
    respins = True
    for i, (p, c, mt) in enumerate(pv):
        prag = 0.05 / max(1, m - i)
        respins = respins and p <= prag
        trece[(c, mt)] = respins
    confirmate = []
    for c, x in comp.items():
        bate = all(trece.get((c, mt), False) for mt in MARTORI if mt in dz)
        x["bate_toti_martorii_holm"] = bool(bate)
        if bate and x["variatie_usd"] > 0 and x["net_cost_plus50_usd"] > 0 and len(zile) - 1 >= VERDICT_MIN_ZILE:
            confirmate.append(c)
    rez["comparatii"] = comp
    if total_zile and len(lacune) / total_zile > LACUNE_MAX:
        rez["stare"] = f"fără verdict: {len(lacune)} zile cu lacune din {total_zile}"
    elif len(zile) - 1 < VERDICT_MIN_ZILE:
        rez["stare"] = f"fără verdict: {len(zile) - 1} zile comune evaluate (minim {VERDICT_MIN_ZILE})"
    else:
        rez["stare"] = ("avantaj confirmat: " + ", ".join(confirmate)) if confirmate else "fără avantaj confirmat"
    return rez


def statistici_inchise(con, pol) -> dict:
    """M18 §8: câștig median și mediu, pierdere medie, raport câștig/pierdere, profit factor, rezultat pe risc inițial, ponderea
    celor mai bune 5 și netul fără ele; reintrările în același sens (60 s / aceeași bară / bara următoare) și costul lor."""
    I = pd.read_sql("SELECT simbol, sens, ts0, ts1, net, risc, motiv FROM m17_inchise WHERE politica = ? ORDER BY ts0", con, params=(pol,))
    o = {}
    if I.empty:
        return {"statistici": None}
    w, l = I.loc[I.net > 0, "net"], I.loc[I.net < 0, "net"]
    top5 = I["net"].nlargest(5)
    o["castig_median_usd"] = round(float(w.median()), 4) if len(w) else None
    o["castig_mediu_usd"] = round(float(w.mean()), 4) if len(w) else None
    o["pierdere_medie_usd"] = round(float(l.mean()), 4) if len(l) else None
    o["raport_castig_pierdere"] = round(float(w.mean() / -l.mean()), 3) if len(w) and len(l) else None
    o["profit_factor"] = round(float(w.sum() / -l.sum()), 3) if len(l) and l.sum() < 0 else None
    o["net_pe_risc_initial_R"] = round(float(I.net.sum() / I.risc.sum()), 4) if I.risc.sum() > 0 else None
    o["pondere_top5"] = round(float(top5.sum() / I.net.sum()), 3) if I.net.sum() else None
    o["net_fara_top5_usd"] = round(float(I.net.sum() - top5.sum()), 2)
    re60 = re_bara = re_urm = 0
    cost_re = 0.0
    for sym, G in I.groupby("simbol"):
        G = G.sort_values("ts0")
        prev = None
        for row in G.itertuples(index=False):
            if prev is not None and prev.sens == row.sens and prev.ts1 is not None:
                dt = row.ts0 - prev.ts1
                if 0 <= dt <= 60_000:
                    re60 += 1
                if int(prev.ts1 // 3_600_000) == int(row.ts0 // 3_600_000):
                    re_bara += 1
                elif int(row.ts0 // 3_600_000) - int(prev.ts1 // 3_600_000) == 1:
                    re_urm += 1
                if dt <= 3_600_000 and prev.motiv in ("orizont", "închisă de reevaluare"):
                    cost_re += 1
            prev = row
    o["reintrari_acelasi_sens"] = {"in_60s": re60, "aceeasi_bara": re_bara, "bara_urmatoare": re_urm, "dupa_orizont_sau_reevaluare": int(cost_re)}
    if _t(con, "m18_predictii"):
        r = con.execute("SELECT decizie, COUNT(*), AVG(rezultat_pb) FROM m18_predictii WHERE politica = ? GROUP BY decizie", (pol,)).fetchall()
        if r:
            o["predictii_la_orizont"] = {str(k): {"n": int(n), "rezultat_mediu_pb": round(float(a or 0), 2)} for k, n, a in r}
        r = con.execute("SELECT tip, COUNT(*) FROM m18_evenimente WHERE politica = ? GROUP BY tip", (pol,)).fetchall()
        if r:
            o["evenimente_m18"] = {k: int(n) for k, n in r}
    return o


def salveaza_verdict(con, acum_ms: int, mids: dict | None = None) -> dict:
    r = raport(con, mids)
    con.execute("INSERT OR REPLACE INTO m17_verdict VALUES (?,?,?)", (int(acum_ms), r.get("verdict", {}).get("stare"),
                                                                     json.dumps(r, ensure_ascii=False, default=str)))
    con.commit()
    return r
