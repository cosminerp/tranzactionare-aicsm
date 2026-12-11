"""Calendarul de sesiune al acțiunilor americane pe bara orară (mandatul 05 U5, culoarul [AI], 11.12.2026). Versiunea `ses-1`.

De ce: acțiunile tokenizate (xStocks: NVDAX, AAPLX, SPYX…) se tranzacționează pe Kraken și noaptea și în weekend, dar
prețul activului de bază se formează la bursa americană. O „mișcare mare” la bara care conține deschiderea (9:30 ET)
e de cele mai multe ori golul de peste noapte, nu un șoc nou. De aceea familia acțiunilor tokenizate intră în pilotul
„Cine urmează?” NUMAI după ce calendarul (deschis / închis pe bară) e VERIFICAT pe datele aplicației.

Calendarul (ora Americii de Est, ET; ora de vară după regula SUA din 2007, calculată aici, fără baza de fusuri a
sistemului — pe Windows `zoneinfo` cere pachetul tzdata, care poate lipsi):
  regular     9:30–16:00 ET (13:00 ET în zilele cu închidere devreme), luni–vineri, fără sărbătorile NYSE;
  extins      4:00–9:30 și 16:00–20:00 ET (după o închidere devreme: 13:00–17:00 ET), în aceleași zile;
  inchis      restul (noaptea 20:00–4:00 ET, weekend, sărbători).
Starea unei bare orare [t, t + 1 h) UTC: „deschidere” dacă bara conține 9:30 ET, „regular” dacă e toată în sesiunea
regulară, „extins” dacă are minute în sesiunea extinsă (și < 30 de minute regulare), altfel „inchis”.
Sărbătorile și închiderile devreme: calendarul publicat de NYSE (nyse.com/markets/hours-calendars), 2025–2028.

Încadrarea: `aplicabil(simbol)` = „bursa_sua” pentru tokenurile unei acțiuni listate (baza fără „X” din ECHITATI),
„fara_bursa” pentru tokenurile pre-IPO (SPCXX = SpaceX, OPENAIX = OpenAI: nu există o sesiune oficială), None altfel.

Verificarea (`verifica`, criterii fixate ÎNAINTE de rezultat, în CRITERII): pe tokenurile „bursa_sua”, volumul pe bară
normalizat cu mediana simbolului. (1) volumul median pe barele „regular” ≥ 2 × cel de pe barele „inchis” din zilele de
lucru; (2) în ≥ 80% din săptămânile cu ≥ 3 zile de bursă (și în majoritatea săptămânilor fiecărui regim de oră, vară /
iarnă, cu ≥ 10 zile), ora cu volumul median maxim este bara deschiderii calculată de calendar; (3) în fiecare sărbătoare din fereastră, volumul median al barelor care ar fi fost regulare
≤ 0,5 × cel al barelor regulare din zilele obișnuite. Verdict „verificat” numai dacă toate criteriile aplicabile trec, cu
≥ 5 simboluri și ≥ 10 zile de bursă. Numai citire; o singură fotografie în `uf_puls` (cheia `sesiune_calendar`).
Nu schimbă nicio decizie, prognoză, relație, tranzacție, poziție, mărime, limită sau setare."""
from __future__ import annotations

import datetime as _dt
import json
import time

import numpy as np
import pandas as pd

VERSIUNE = "ses-1"
H = 3_600_000
D = _dt.date
SARBATORI = {
    D(2025, 1, 1), D(2025, 1, 9), D(2025, 1, 20), D(2025, 2, 17), D(2025, 4, 18), D(2025, 5, 26), D(2025, 6, 19), D(2025, 7, 4),
    D(2025, 9, 1), D(2025, 11, 27), D(2025, 12, 25),
    D(2026, 1, 1), D(2026, 1, 19), D(2026, 2, 16), D(2026, 4, 3), D(2026, 5, 25), D(2026, 6, 19), D(2026, 7, 3), D(2026, 9, 7),
    D(2026, 11, 26), D(2026, 12, 25),
    D(2027, 1, 1), D(2027, 1, 18), D(2027, 2, 15), D(2027, 3, 26), D(2027, 5, 31), D(2027, 6, 18), D(2027, 7, 5), D(2027, 9, 6),
    D(2027, 11, 25), D(2027, 12, 24),
    D(2028, 1, 17), D(2028, 2, 21), D(2028, 4, 14), D(2028, 5, 29), D(2028, 6, 19), D(2028, 7, 4), D(2028, 9, 4), D(2028, 11, 23),
    D(2028, 12, 25),
}
INCHIDERE_DEVREME = {D(2025, 7, 3), D(2025, 11, 28), D(2025, 12, 24), D(2026, 11, 27), D(2026, 12, 24), D(2027, 11, 26),
                     D(2028, 7, 3), D(2028, 11, 24)}
AN_ACOPERIT = (2025, 2028)
REGULAR = (9 * 60 + 30, 16 * 60)            # minute ET
REGULAR_DEVREME = (9 * 60 + 30, 13 * 60)
EXTINS = (4 * 60, 20 * 60)
EXTINS_DEVREME = (4 * 60, 17 * 60)
PRE_IPO = {"SPCX", "OPENAI", "ANTHROPIC"}   # tokenuri pre-IPO: fără sesiune oficială (la fel ca stiri_surse.FARA_YAHOO)
CRITERII = {"raport_regular_inchis_min": 2.0, "sarbatoare_max": 0.5, "min_simboluri": 5, "min_zile_bursa": 10,
            "cota_saptamani_deschidere": 0.8,
            "min_zile_regim": 10, "fereastra_zile": 60, "reimprospatare_ms": 6 * H}
STARI = ("inchis", "extins", "deschidere", "regular")


# ------------------------------------------------------------------------------------------------ calendarul
def _a_doua_duminica_martie(an: int) -> _dt.date:
    d = _dt.date(an, 3, 1)
    return d + _dt.timedelta(days=(6 - d.weekday()) % 7 + 7)


def _prima_duminica_noiembrie(an: int) -> _dt.date:
    d = _dt.date(an, 11, 1)
    return d + _dt.timedelta(days=(6 - d.weekday()) % 7)


def ora_de_vara(ts_ms: int) -> bool:
    """Ora de vară în SUA: de la a doua duminică din martie, 2:00 EST (= 7:00 UTC), până la prima duminică din
    noiembrie, 2:00 EDT (= 6:00 UTC)."""
    t = _dt.datetime.fromtimestamp(int(ts_ms) / 1000, tz=_dt.timezone.utc).replace(tzinfo=None)
    inc = _dt.datetime.combine(_a_doua_duminica_martie(t.year), _dt.time(7))
    sf = _dt.datetime.combine(_prima_duminica_noiembrie(t.year), _dt.time(6))
    return inc <= t < sf


def ora_et(ts_ms: int) -> _dt.datetime:
    """Momentul în ora Americii de Est (fără fus atașat)."""
    dec = -4 if ora_de_vara(ts_ms) else -5
    return _dt.datetime.fromtimestamp(int(ts_ms) / 1000, tz=_dt.timezone.utc).replace(tzinfo=None) + _dt.timedelta(hours=dec)


def zi_de_bursa(d: _dt.date) -> bool:
    return d.weekday() < 5 and d not in SARBATORI


def _intervale(d: _dt.date):
    if not zi_de_bursa(d):
        return None, None
    if d in INCHIDERE_DEVREME:
        return REGULAR_DEVREME, EXTINS_DEVREME
    return REGULAR, EXTINS


def minute_bara(ts_ms: int) -> tuple[int, int]:
    """(minute în sesiunea regulară, minute în sesiunea extinsă, fără cele regulare) ale barei orare [t, t + 1 h) UTC.
    Bara orară UTC cade întreagă într-o singură oră ET (decalajul e un număr întreg de ore)."""
    t = ora_et(ts_ms)
    reg, ext = _intervale(t.date())
    if reg is None:
        return 0, 0
    a = t.hour * 60 + t.minute
    b = a + 60
    m_reg = max(0, min(b, reg[1]) - max(a, reg[0]))
    m_ext = max(0, min(b, ext[1]) - max(a, ext[0])) - m_reg
    return int(m_reg), int(max(0, m_ext))


def stare(ts_ms: int) -> str:
    """Starea barei orare care începe la ts_ms (UTC): inchis / extins / deschidere / regular."""
    t = ora_et(ts_ms)
    reg, _ = _intervale(t.date())
    m_reg, m_ext = minute_bara(ts_ms)
    if reg is not None and m_reg > 0:
        a = t.hour * 60 + t.minute
        if a <= reg[0] < a + 60:
            return "deschidere"
        if m_reg >= 30:
            return "regular"
    if m_ext > 0 or m_reg > 0:
        return "extins"
    return "inchis"


def stari(ts_ms) -> np.ndarray:
    """Starea fiecărei bare (vector de ts în ms); memorat pe oră."""
    cache = {}
    out = []
    for x in np.asarray(ts_ms, dtype="int64").tolist():
        k = (x // H) * H
        if k not in cache:
            cache[k] = stare(k)
        out.append(cache[k])
    return np.array(out, dtype=object)


def acoperit(ts_ms: int) -> bool:
    """Calendarul de sărbători e cunoscut numai pentru anii din AN_ACOPERIT."""
    return AN_ACOPERIT[0] <= ora_et(ts_ms).year <= AN_ACOPERIT[1]


# ------------------------------------------------------------------------------------------------ încadrarea
def _baza(symbol: str) -> str:
    return (symbol or "").split("/")[0].upper()


def aplicabil(symbol: str):
    """„bursa_sua” (token al unei acțiuni / ETF listat), „fara_bursa” (token pre-IPO), None (crypto, mărfuri, indici, FX)."""
    from .exchange import ECHITATI
    b = _baza(symbol)
    if b.endswith("X") and b[:-1] in PRE_IPO:
        return "fara_bursa"
    if b.endswith("X") and b[:-1] in ECHITATI:
        return "bursa_sua"
    return None


def incadrare(simboluri) -> list:
    """Pentru fiecare token de acțiune (listată sau pre-IPO): biroul de acum, clasa din `exchange.asset_class` și dacă e în
    pilotul crypto al „Cine urmează?”. Răspunsul la întrebarea din U5 („de ce SPCXX e într-un birou crypto?”)."""
    from .company import registry
    from .exchange import asset_class
    out = []
    for s in sorted(set(simboluri)):
        ap = aplicabil(s)
        if ap is None:
            continue
        b = _baza(s)
        dk = registry.birou(s)
        out.append({"simbol": b, "tip": ap, "birou": dk, "clasa_asset": asset_class(b),
                    "in_pilot_crypto": bool(dk and dk[:1] == "C"),
                    "motiv": ("token pre-IPO: fără sesiune oficială și fără cotație la bursă; birou de acțiuni din registry.PRE_IPO"
                              if ap == "fara_bursa" else "token al unei acțiuni listate: sesiunea NYSE/Nasdaq")})
    return out


# ------------------------------------------------------------------------------------------------ verificarea pe date
def _mw(a, b) -> float:
    """P(o bară din a are volum mai mare decât una din b) (AUC Mann–Whitney, cu egalitățile la jumătate)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) == 0 or len(b) == 0:
        return float("nan")
    r = pd.Series(np.concatenate([a, b])).rank().to_numpy()
    return float((r[:len(a)].sum() - len(a) * (len(a) + 1) / 2) / (len(a) * len(b)))


def verifica(con, acum_ms: int, zile: int | None = None) -> dict:
    """Verifică calendarul pe lumânările aplicației (numai trecutul: lumânări închise până la acum_ms). Criteriile sunt
    cele din CRITERII, fixate înainte de rezultat."""
    C = CRITERII
    zile = int(zile or C["fereastra_zile"])
    t1 = (int(acum_ms) // H) * H
    t0 = t1 - zile * 24 * H
    rez = {"versiune": VERSIUNE, "as_of": int(acum_ms), "fereastra_zile": zile, "criterii": C, "verdict": "neverificat",
           "motiv": None, "calculat_la": int(time.time() * 1000)}
    if con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'candles'").fetchone() is None:
        rez["motiv"] = "fără tabela candles"
        return rez
    c = pd.read_sql("SELECT symbol, ts, h, l, v FROM candles WHERE ts >= ? AND ts + ? <= ?", con, params=(t0, H, int(acum_ms)))
    if c.empty:
        rez["motiv"] = "fără lumânări în fereastră"
        return rez
    c["tip"] = c["symbol"].map(aplicabil)
    rez["incadrare"] = incadrare(c["symbol"].unique())
    c = c[c["tip"].notna()].copy()
    if c.empty:
        rez["motiv"] = "niciun token de acțiune în date"
        return rez
    c["stare"] = stari(c["ts"].to_numpy())
    et = [ora_et(x) for x in c["ts"].astype("int64").tolist()]
    c["zi_et"] = [x.date() for x in et]
    c["bursa"] = [zi_de_bursa(d) for d in c["zi_et"]]
    c["sarbatoare"] = [d in SARBATORI and d.weekday() < 5 for d in c["zi_et"]]
    c["vara"] = [ora_de_vara(x) for x in c["ts"].astype("int64").tolist()]
    c["ora"] = (c["ts"] // H) % 24
    med = c.groupby("symbol")["v"].transform("median")
    c["vn"] = np.where(med > 0, c["v"] / med.where(med > 0, 1.0), np.nan)
    c["rng_pb"] = np.log(c["h"] / c["l"]).replace([np.inf, -np.inf], np.nan) * 1e4

    def profil(x):
        out = {}
        for s in STARI:
            y = x[x["stare"] == s]
            out[s] = {"bare": int(len(y)), "volum_median": None if y.empty else round(float(y["vn"].median()), 3),
                      "interval_median_pb": None if y.empty else round(float(y["rng_pb"].median()), 1)}
        y = x[(x["stare"] == "inchis") & ~x["bursa"] & ~x["sarbatoare"]]
        out["weekend"] = {"bare": int(len(y)), "volum_median": None if y.empty else round(float(y["vn"].median()), 3)}
        return out

    L = c[(c["tip"] == "bursa_sua") & c["vn"].notna()]
    rez["simboluri"] = sorted(L["symbol"].map(_baza).unique().tolist())
    rez["profil"] = profil(L)
    rez["pre_ipo"] = {_baza(s): profil(g) for s, g in c[(c["tip"] == "fara_bursa") & c["vn"].notna()].groupby("symbol")}
    zile_bursa = sorted({d for d, b in zip(L["zi_et"], L["bursa"]) if b})
    rez["zile_bursa"] = len(zile_bursa)
    crit = {}
    # (1) regulat vs închis în zilele de lucru
    reg = L[L["stare"] == "regular"]["vn"]
    inc = L[(L["stare"] == "inchis") & L["bursa"]]["vn"]
    if len(reg) and len(inc) and inc.median() > 0:
        raport = float(reg.median() / inc.median())
        crit["regular_vs_inchis"] = {"raport": round(raport, 2), "prag": C["raport_regular_inchis_min"],
                                     "auc": round(_mw(reg, inc), 3), "trece": raport >= C["raport_regular_inchis_min"]}
    # (2) ora deschiderii: în fiecare săptămână cu ≥ 3 zile de bursă, ora cu volumul median maxim (zilele de bursă) trebuie
    #     să fie bara deschiderii calculată de calendar; criteriul trece dacă ≥ 80% din săptămâni se potrivesc și fiecare
    #     regim de oră (vară / iarnă) cu ≥ 10 zile are majoritatea săptămânilor potrivite. Un calendar fără ora de vară pică.
    x = L[L["bursa"]].copy()
    x["sapt"] = [d.isocalendar()[0] * 100 + d.isocalendar()[1] for d in x["zi_et"]]
    sapt = []
    for w, g in x.groupby("sapt"):
        if g["zi_et"].nunique() < 3:
            continue
        pe_ora = g.groupby("ora")["vn"].median()
        o_max = int(pe_ora.idxmax())
        dz = g[g["stare"] == "deschidere"]
        o_desch = int(dz["ora"].mode().iloc[0]) if not dz.empty else None
        sapt.append({"saptamana": int(w), "vara": bool(g["vara"].mean() >= 0.5), "zile": int(g["zi_et"].nunique()),
                     "ora_volum_maxim_utc": o_max, "ora_deschiderii_utc": o_desch, "potrivit": o_desch is not None and o_max == o_desch})
    reg_ore = []
    for vara, nume in ((True, "vara (EDT)"), (False, "iarna (EST)")):
        y = [w for w in sapt if w["vara"] == vara]
        nz = int(x[x["vara"] == vara]["zi_et"].nunique())
        if nz < C["min_zile_regim"] or not y:
            continue
        od = [w["ora_deschiderii_utc"] for w in y if w["ora_deschiderii_utc"] is not None]
        reg_ore.append({"regim": nume, "zile": nz, "saptamani": len(y), "potrivite": int(sum(w["potrivit"] for w in y)),
                        "ora_deschiderii_utc": max(set(od), key=od.count) if od else None,
                        "trece": sum(w["potrivit"] for w in y) > len(y) / 2})
    if sapt and reg_ore:
        cota = sum(w["potrivit"] for w in sapt) / len(sapt)
        crit["deschiderea"] = {"saptamani": len(sapt), "potrivite": int(sum(w["potrivit"] for w in sapt)), "cota": round(cota, 3),
                               "prag": C["cota_saptamani_deschidere"], "regimuri": reg_ore, "detalii": sapt,
                               "trece": cota >= C["cota_saptamani_deschidere"] and all(r["trece"] for r in reg_ore)}
    # (3) sărbătorile: barele care ar fi fost regulare
    norm = float(reg.median()) if len(reg) else float("nan")
    sarb = []
    for d in sorted(set(L.loc[L["sarbatoare"], "zi_et"])):
        x = L[(L["zi_et"] == d)]
        ore_et = np.array([ora_et(t).hour for t in x["ts"].astype("int64").tolist()])
        y = x[(ore_et >= 10) & (ore_et < 16)]
        if y.empty or not np.isfinite(norm) or norm <= 0:
            continue
        r = float(y["vn"].median() / norm)
        sarb.append({"zi": d.isoformat(), "raport": round(r, 3), "trece": r <= C["sarbatoare_max"]})
    if sarb:
        crit["sarbatori"] = {"zile": sarb, "prag": C["sarbatoare_max"], "trece": all(s["trece"] for s in sarb)}
    rez["criterii_rezultat"] = crit
    if len(rez["simboluri"]) < C["min_simboluri"]:
        rez["motiv"] = f"prea puține simboluri ({len(rez['simboluri'])} < {C['min_simboluri']})"
    elif rez["zile_bursa"] < C["min_zile_bursa"]:
        rez["motiv"] = f"prea puține zile de bursă ({rez['zile_bursa']} < {C['min_zile_bursa']})"
    elif "regular_vs_inchis" not in crit or "deschiderea" not in crit:
        rez["motiv"] = "criteriile 1–2 nu se pot calcula"
    elif not acoperit(acum_ms):
        rez["motiv"] = "anul nu e în calendarul de sărbători (AN_ACOPERIT)"
    else:
        picate = [k for k, v in crit.items() if not v["trece"]]
        if picate:
            rez["motiv"] = "nu trec: " + ", ".join(picate)
        else:
            rez["verdict"], rez["motiv"] = "verificat", "toate criteriile aplicabile trec"
    return rez


def pas(con, acum_ms: int, emis: int) -> dict | None:
    """Recalculează verificarea cel mult o dată la 6 ore; o fotografie în `uf_puls` (cheia `sesiune_calendar`)."""
    con.execute("CREATE TABLE IF NOT EXISTS uf_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER)")
    r = con.execute("SELECT valoare, scris_la FROM uf_puls WHERE cheie = 'sesiune_calendar'").fetchone()
    if r is not None:
        try:
            v = json.loads(r[0])
        except Exception:                                # noqa: BLE001
            v = {}
        if v.get("versiune") == VERSIUNE and int(acum_ms) - int(v.get("as_of") or 0) < CRITERII["reimprospatare_ms"]:
            return None
    rez = verifica(con, acum_ms)
    con.execute("INSERT OR REPLACE INTO uf_puls VALUES ('sesiune_calendar', ?, ?)", (json.dumps(rez, ensure_ascii=False, default=str), int(emis)))
    con.commit()
    return rez


def citeste(con) -> dict:
    try:
        r = con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'sesiune_calendar'").fetchone()
    except Exception:                                    # noqa: BLE001
        return {}
    return json.loads(r[0]) if r else {}
