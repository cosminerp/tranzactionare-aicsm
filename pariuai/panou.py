"""Datele pentru panou (ca la Radar BVB): fiecare piață legată de știrile ei și de indicatorii ei, „beculețe” verzi/roșii,
evoluția capitalului pe ore și pe zile, de ce tranzacționează sau nu, și cât de des a nimerit AI-ul după câte beculețe
erau aprinse.

Beculețele NU iau decizia: decizia rămâne a AI-ului (semnalul învățat). Ele explică ce vede AI-ul și adaugă informații
pe care le studiem (lichiditate, suport/rezistență, volum, finanțare, interes deschis, tonul știrilor). Fiecare bară,
beculețele se salvează (tabelul beculete), iar după 6 ore se verifică dacă direcția lor a fost cea bună."""
import json
import re as _re
import time

import numpy as np
import pandas as pd

H = 3_600_000
ORIZONT = 6

VOCI_NUME = {
    "trend": ("Trend", "prețul merge constant într-o direcție (ore și zile)"),
    "revenire": ("Revenire", "prețul a mers prea departe și tinde să se întoarcă"),
    "relatii": ("Relații", "piețele care se mișcă înaintea ei (ex. BTC) arată direcția"),
    "stiri": ("Știri (AI)", "ce au făcut prețurile după știri asemănătoare"),
    "maestri": ("Maeștri", "metodele Turtles, Paul Tudor Jones, AQR: canale, media de 200, momentum"),
    "ml": ("Model complet", "toți indicatorii de preț la un loc"),
    "kronos": ("Kronos", "model AI pre-antrenat pe milioane de grafice"),
    "istoric": ("15 ani", "ce a urmat în situații asemănătoare din 2011 încoace"),
}
NOI_NUME = {
    "sr": "Suport / rezistență",
    "volum": "Volum",
    "funding": "Finanțare (funding)",
    "oi": "Interes deschis",
    "stiri24": "Ton știri 24 h",
}


def _f(x, d=0.0):
    try:
        x = float(x)
        return x if x == x else d
    except Exception:
        return d


def _nume(sym: str) -> str:
    return str(sym).split("/")[0]


# ======================= opinii din știri =======================

_BULL = _re.compile(r"\b(bullish|will (rise|rally|surge|soar|climb|hit|reach|double)|to (rise|rally|surge|soar|climb|hit|reach|double)|"
                    r"could (rise|rally|surge|soar|hit|reach|double)|upgraded?s? (\w+ ){0,3}to (buy|outperform|overweight)|"
                    r"buy rating|outperform|overweight|raises? (price )?target|"
                    r"price target (raised|hiked)|poised to|set to (soar|rally|surge)|bottom(ed)? (is )?in|buy the dip)\b", _re.I)
# „warns” singur nu e o părere despre preț („CEO-ul avertizează că Germania rămâne în urmă”), deci nu contează
_BEAR = _re.compile(r"\b(bearish|will (fall|drop|crash|plunge|tumble|sink|decline)|to (fall|drop|crash|plunge|tumble|sink|decline)|"
                    r"could (fall|drop|crash|plunge|tumble|sink)|downgraded?s? (\w+ ){0,3}to (sell|underperform|underweight|neutral)|"
                    r"sell rating|underperform|underweight|cuts? (price )?target|price target (cut|lowered)|to sell|"
                    r"sell\s*-?\s*off|bubble|top (is )?in)\b", _re.I)
_OPINIE = _re.compile(r"\b(says?|said|predicts?|forecasts?|expects?|sees|thinks|believes|warns?|calls? for|analysts?|strategists?|"
                      r"targets?|outlook|bets?|upgrades?d?|downgrades?d?|ratings?|bullish|bearish|according to)\b", _re.I)
_CINE = _re.compile(r"^(.{3,70}?)\s+(says|said|predicts|forecasts|expects|sees|thinks|believes|warns|calls for|bets|upgrades|downgrades|turns|turned)\b",
                    _re.I)


def opinie(titlu: str):
    """Dacă titlul e o părere despre direcție („X spune că BTC va crește”): (direcție +1/-1, cine) — altfel None."""
    t = str(titlu or "")
    if not _OPINIE.search(t):
        return None
    d = len(_BULL.findall(t)) - len(_BEAR.findall(t))
    if d == 0:
        return None
    m = _CINE.search(t)
    cine = _re.split(r"[:|]| after | as ", m.group(1), flags=_re.I)[-1].strip(" -\u2014'\"") if m else ""
    return (1 if d > 0 else -1), cine[:70]


def _opinions(store, since_ms: int) -> dict:
    try:
        d = store.df("SELECT avail_ts, title, source, symbols FROM news WHERE avail_ts >= ?", (since_ms,))
    except Exception:
        return {}
    acc = {}
    for ts, title, src, syms in d.itertuples(index=False):
        o = opinie(title)
        if not o:
            continue
        for s in str(syms or "").split(","):
            if s and s != "MACRO":
                acc.setdefault(s, []).append({"directie": o[0], "cine": o[1] or src, "titlu": title, "ts": int(ts)})
    return acc


# ======================= beculețele =======================
def _news_tone(store, since_ms: int) -> dict:
    """Tonul mediu (ponderat cu importanța) al știrilor din ultimele 24 h, pe fiecare piață."""
    try:
        d = store.df("SELECT symbols, sentiment, importance FROM news WHERE avail_ts >= ?", (since_ms,))
    except Exception:
        return {}
    acc = {}
    for syms, sent, imp in d.itertuples(index=False):
        w = max(_f(imp, 0.3), 0.05)
        for s in str(syms or "").split(","):
            if s and s != "MACRO":
                a = acc.setdefault(s, [0.0, 0.0, 0])
                a[0] += _f(sent) * w; a[1] += w; a[2] += 1
    return {s: (a[0] / a[1] if a[1] else 0.0, a[2]) for s, a in acc.items()}


def _oi_change(store, ts: int) -> dict:
    try:
        d = store.df("SELECT ts, symbol, oi FROM inregistrari WHERE ts >= ? AND ts <= ?", (ts - 25 * H, ts))
    except Exception:
        return {}
    if d.empty:
        return {}
    last = d.sort_values("ts").groupby("symbol").tail(1).set_index("symbol")["oi"]
    first = d[d["ts"] <= d["ts"].max() - 20 * H].sort_values("ts").groupby("symbol").tail(1).set_index("symbol")["oi"]
    ch = (last / first.replace(0, np.nan) - 1).dropna()
    return ch.to_dict()


def compute_lights(engine) -> pd.DataFrame:
    """Un rând pe piață: semnalul AI, vocile, beculețele noi și verdictul confluenței."""
    dec = getattr(engine, "decisions", None)
    if dec is None or dec.empty:
        return pd.DataFrame()
    cache = getattr(engine, "_cache", None) or {}
    candles = cache.get("candles") if isinstance(cache, dict) else None
    tick = getattr(engine, "tickers", {}) or {}
    ts_now = int(dec["ts"].max()) if "ts" in dec else int(time.time() * 1000)
    tone = _news_tone(engine.store, ts_now + H - 24 * H)
    oich = _oi_change(engine.store, ts_now)
    opin = _opinions(engine.store, ts_now + H - 72 * H)
    harta = {}
    for h in (getattr(engine, "harta", []) or []):
        harta.setdefault(h.get("urmator"), []).append(h)
    lead_ret = {}
    stats = {}
    if candles is not None and not candles.empty:
        c = candles[candles["ts"] >= candles["ts"].max() - 175 * H].sort_values("ts")
        for sym, g in c.groupby("symbol"):
            cl, hi, lo, vo = (g[k].to_numpy(dtype=float) for k in ("c", "h", "l", "v"))
            if len(cl) < 30:
                continue
            last = cl[-1]
            st = {"ch24": last / cl[-25] - 1 if len(cl) > 25 and cl[-25] else 0.0,
                  "ch6": last / cl[-7] - 1 if cl[-7] else 0.0,
                  "rez": float(np.max(hi[-169:-1])), "sup": float(np.min(lo[-169:-1]))}
            v6 = vo[-6:].sum()
            base = vo[:-6]
            avg6 = base.mean() * 6 if len(base) else 0.0
            st["vol_ratio"] = v6 / avg6 if avg6 > 0 else 1.0
            stats[sym] = st
            lead_ret[sym] = float(np.log(cl[-1] / cl[-2])) if len(cl) > 1 and cl[-2] > 0 else 0.0
    try:  # piețele de studiu (dolar, EUR/USD, S&P 500, aur...) ca posibili lideri
        if harta and candles is not None and not candles.empty:
            idx = pd.Index(np.sort(candles["ts"].unique())[-3:])
            ex = engine.universe.returns(idx)
            for col in ex.columns:
                v = ex[col].dropna()
                if len(v):
                    lead_ret[col] = float(v.iloc[-1])
    except Exception:
        pass
    rows = []
    for r in dec.to_dict("records"):
        sym = r["symbol"]
        t = tick.get(sym, {}) or {}
        atr = max(_f(r.get("atr_pct"), 0.01), 0.002)
        px = _f(r.get("c"), _f(t.get("last")))
        L = []
        for v, (nm, expl) in VOCI_NUME.items():
            val = _f(r.get(v))
            if val == 0 and v in ("kronos", "istoric", "stiri"):
                L.append({"k": v, "nume": nm, "v": 0, "val": 0.0, "text": f"{expl} — tace pe această piață acum"})
                continue
            sgn = 1 if val > 0.1 else -1 if val < -0.1 else 0
            L.append({"k": v, "nume": nm, "v": sgn, "val": round(val, 3),
                      "text": f"{expl}: {'arată creștere' if sgn > 0 else 'arată scădere' if sgn < 0 else 'neutru'} ({val:+.2f})"})
        st = stats.get(sym)
        # suport / rezistență pe 7 zile
        if st and px:
            rez, sup = st["rez"], st["sup"]
            if px > rez:
                sv, txt = 1, f"a spart rezistența de 7 zile ({rez:.6g}): drum liber în sus"
            elif px < sup:
                sv, txt = -1, f"a spart suportul de 7 zile ({sup:.6g}): drum liber în jos"
            elif (rez - px) / px <= atr:
                sv, txt = -1, f"lângă rezistența de 7 zile ({rez:.6g}, la {100 * (rez - px) / px:.2f}%): de obicei se oprește aici"
            elif (px - sup) / px <= atr:
                sv, txt = 1, f"lângă suportul de 7 zile ({sup:.6g}, la {100 * (px - sup) / px:.2f}%): de obicei ricoșează"
            else:
                sv, txt = 0, f"între suport {sup:.6g} și rezistență {rez:.6g}"
            L.append({"k": "sr", "nume": NOI_NUME["sr"], "v": sv, "val": round(100 * (px - sup) / max(rez - sup, 1e-12), 1),
                      "text": txt, "suport": sup, "rezistenta": rez})
            vr, c6 = st["vol_ratio"], st["ch6"]
            vv = (1 if c6 > 0 else -1) if vr >= 1.5 and abs(c6) > 0.002 else 0
            L.append({"k": "volum", "nume": NOI_NUME["volum"], "v": vv, "val": round(vr, 2),
                      "text": f"volumul pe 6 h e {vr:.1f}× media" + (f" și confirmă mișcarea de {100 * c6:+.2f}%" if vv else
                                                                     " — nu confirmă nicio direcție")})
        else:
            L.append({"k": "sr", "nume": NOI_NUME["sr"], "v": 0, "val": 0.0, "text": "istoric prea scurt"})
            L.append({"k": "volum", "nume": NOI_NUME["volum"], "v": 0, "val": 0.0, "text": "istoric prea scurt"})
        fr = _f(t.get("funding"))
        fv = -1 if fr > 5e-5 else 1 if fr < -5e-5 else 0
        L.append({"k": "funding", "nume": NOI_NUME["funding"], "v": fv, "val": round(fr * 100, 4),
                  "text": (f"{fr * 100:+.4f}%/h: " + ("cei pe creștere plătesc mult, piața e aglomerată pe LONG (risc de scădere)" if fv < 0
                           else "cei pe scădere plătesc mult, piața e aglomerată pe SHORT (risc de urcare bruscă)" if fv > 0
                           else "echilibrat"))})
        oc = oich.get(sym)
        ch24 = st["ch24"] if st else _f(t.get("change24")) / 100
        if oc is None:
            L.append({"k": "oi", "nume": NOI_NUME["oi"], "v": 0, "val": 0.0, "text": "se adună date"})
        else:
            ov = (1 if ch24 > 0 else -1) if oc > 0.03 and abs(ch24) > 0.005 else 0
            L.append({"k": "oi", "nume": NOI_NUME["oi"], "v": ov, "val": round(100 * oc, 1),
                      "text": f"pozițiile deschise {100 * oc:+.1f}% în 24 h, prețul {100 * ch24:+.2f}%: " +
                              ("bani noi intră în direcția mișcării" if ov else "fără bani noi care să confirme")})
        hs = harta.get(sym, [])
        if hs:
            sc = sum(_f(h.get("corelatie")) * lead_ret.get(h.get("lider"), 0.0) for h in hs)
            mv_l = [f"{_nume(str(h.get('lider')).replace('studiu:', ''))} {100 * lead_ret.get(h.get('lider'), 0.0):+.2f}%"
                    for h in hs[:4]]
            lv = 1 if sc > 0.0005 else -1 if sc < -0.0005 else 0
            L.append({"k": "lideri", "nume": "Piețe-lider", "v": lv, "val": round(100 * sc, 3),
                      "text": "se mișcă după: " + ", ".join(mv_l) + (" — trag în sus" if lv > 0 else " — trag în jos" if lv < 0
                                                                       else " — fără impuls acum")})
        else:
            L.append({"k": "lideri", "nume": "Piețe-lider", "v": 0, "val": 0.0,
                      "text": "AI-ul nu a găsit (încă) o piață care să se miște sigur înaintea ei"})
        op = opin.get(sym, [])
        if op:
            sop = sum(o["directie"] for o in op)
            L.append({"k": "opinii", "nume": "Opinii (analiști, oameni)", "v": 1 if sop > 0 else -1 if sop < 0 else 0,
                      "val": float(sop), "text": f"{sum(1 for o in op if o['directie'] > 0)} spun că urcă, "
                                                 f"{sum(1 for o in op if o['directie'] < 0)} că scade (3 zile): " +
                                                 "; ".join(f"{o['cine']}: {'↑' if o['directie'] > 0 else '↓'}" for o in op[-3:]),
                      "lista": op[-8:]})
        else:
            L.append({"k": "opinii", "nume": "Opinii (analiști, oameni)", "v": 0, "val": 0.0,
                      "text": "nicio părere publicată despre direcție în ultimele 3 zile"})
        tn, nn = tone.get(sym, (0.0, 0))
        tv = 1 if tn > 0.15 else -1 if tn < -0.15 else 0
        L.append({"k": "stiri24", "nume": NOI_NUME["stiri24"], "v": tv, "val": round(tn, 2),
                  "text": f"{nn} știri în 24 h, ton mediu {tn:+.2f}" if nn else "nicio știre despre ea în 24 h"})
        verzi = sum(1 for x in L if x["v"] > 0)
        rosii = sum(1 for x in L if x["v"] < 0)
        vol24, spread = _f(t.get("vol24")), _f(t.get("spread"), 0.0005)
        liq = "bună" if vol24 >= 1e6 and spread <= 0.002 else "slabă" if (vol24 < 1e5 or spread > 0.005) else "medie"
        sem = _f(r.get("semnal"))
        rows.append({"simbol": sym, "nume": _nume(sym), "clasa": r.get("clasa", ""), "ts": int(r.get("ts", ts_now)),
                     "pret": px, "var24_pct": round(100 * ch24, 2), "semnal": round(sem, 3),
                     "consens": int(_f(r.get("consens"))), "miscare_pct": round(100 * _f(r.get("miscare_asteptata")) * np.sign(sem), 2),
                     "verzi": verzi, "rosii": rosii, "lichiditate": liq, "vol24": vol24, "spread_pct": round(100 * spread, 3),
                     "funding_pct_h": round(100 * fr, 4), "stiri24": nn, "beculete": L})
    return pd.DataFrame(rows)


def _verdict(sem, prag):
    if abs(sem) >= prag:
        return "CUMPĂRARE" if sem > 0 else "VÂNZARE"
    if abs(sem) >= prag * 0.6:
        return "înclină în sus" if sem > 0 else "înclină în jos"
    return "neutru"


def record_lights(engine, ts: int):
    """La fiecare bară nouă: calculează beculețele, le ține pentru panou și le salvează pentru verificarea de peste 6 ore."""
    df = compute_lights(engine)
    engine._lights = (time.time(), df)
    if df.empty:
        return df
    st = engine.store
    st.execute("""CREATE TABLE IF NOT EXISTS beculete (ts INTEGER, symbol TEXT, semnal REAL, verzi INTEGER, rosii INTEGER,
                  lumini TEXT, pret REAL, spread REAL, PRIMARY KEY (ts, symbol))""")
    rows = [(int(ts), r.simbol, float(r.semnal), int(r.verzi), int(r.rosii),
             json.dumps({b["k"]: b["v"] for b in r.beculete}), float(r.pret or 0), float(r.spread_pct) / 100)
            for r in df.itertuples(index=False)]
    st.executemany("INSERT OR IGNORE INTO beculete VALUES (?,?,?,?,?,?,?,?)", rows)
    st.execute("DELETE FROM beculete WHERE ts < ?", (int(ts) - 120 * 86400_000,))
    return df


def lights(engine, max_age_s=120) -> pd.DataFrame:
    t, df = getattr(engine, "_lights", (0.0, None))
    if df is None or time.time() - t > max_age_s:
        df = compute_lights(engine)
        engine._lights = (time.time(), df)
    return df


# ======================= de ce (nu) tranzacționează =======================
def de_ce(engine, L: pd.DataFrame = None) -> dict:
    s = engine.s
    prag, cmin, cx = float(s.get("prag_semnal", 0.35)), int(s.get("consens_min", 2)), float(s.get("cost_x", 2.0))
    F = dict(getattr(engine, "funnel", {}) or {})
    out = {"prag": prag, "palnie": F, "motive": [], "rezumat": ""}
    if F.get("blocat"):
        out["rezumat"] = f"Nu deschide poziții: {F['blocat']}."
    dec = getattr(engine, "decisions", None)
    if dec is None or dec.empty:
        out["rezumat"] = out["rezumat"] or "Se pregătește prima analiză."
        return out
    tick = getattr(engine, "tickers", {}) or {}
    open_ = set(getattr(engine.broker, "positions", {}) or {})
    top = dec.reindex(dec["semnal"].abs().sort_values(ascending=False).index).head(8)
    for r in top.to_dict("records"):
        sym, sem = r["symbol"], _f(r.get("semnal"))
        cost = 0.001 + _f(tick.get(sym, {}).get("spread"), 0.0005)
        mv = _f(r.get("miscare_asteptata"))
        if sym in open_:
            why = "are deja poziție deschisă"
        elif abs(sem) < prag:
            why = f"semnal {abs(sem):.2f} sub pragul {prag:.2f}"
        elif int(_f(r.get("consens"))) < cmin:
            why = f"doar {int(_f(r.get('consens')))} voci de acord (minim {cmin})"
        elif mv < cx * cost:
            why = f"mișcarea așteptată {100 * mv:.2f}% nu acoperă de {cx:g}× costurile ({100 * cost:.2f}%)"
        else:
            why = "trece de filtre (riscul zilei, corelații și al doilea creier decid mărimea)"
        out["motive"].append({"simbol": sym, "nume": _nume(sym), "semnal": round(sem, 3), "motiv": why})
    best = next((m for m in out["motive"] if not m["nume"].startswith(("USDC", "USDT", "DAI", "PYUSD", "FDUSD"))),
                out["motive"][0] if out["motive"] else None)
    if not out["rezumat"]:
        if F.get("deschise"):
            out["rezumat"] = f"A deschis {F['deschise']} poziții la ultima analiză."
        elif best:
            out["rezumat"] = (f"Cel mai puternic semnal acum: {best['nume']} {abs(best['semnal']):.2f} "
                              f"(pragul de intrare: {prag:.2f}). AI-ul nu vede încă nimic care să merite riscul; "
                              "continuă să învețe din pozițiile de studiu.")
    try:
        lab = engine.lab
        since = int(time.time() * 1000) - 86400_000
        out["invatare"] = {
            "studiu_deschise": len(lab.state.get("_studiu", {}).get("pos", {})),
            "studiu_inchise_24h": int(engine.store.query("SELECT COUNT(*) FROM studiu_pozitii WHERE t1 >= ?", (since,))[0][0]),
            "predictii_verificate_24h": int(engine.store.query(
                "SELECT COUNT(*) FROM predictions WHERE evaluated=1 AND ts >= ?", (since - ORIZONT * H,))[0][0]),
        }
    except Exception:
        out["invatare"] = {}
    return out


# ======================= cât de des a nimerit, după beculețe =======================
def confluence(engine, days: int = 30) -> dict:
    """Probabilitatea reală (măsurată, nu presupusă): cât de des a avut dreptate direcția, după câte beculețe erau
    aprinse în aceeași direcție, și după tăria semnalului AI. Cu costuri: comision dus-întors + spread."""
    st = engine.store
    since = int(time.time() * 1000) - days * 86400_000
    out = {"zile": days}
    try:
        j = st.df("SELECT * FROM jurnal_ai WHERE evaluated=1 AND realized IS NOT NULL AND ts >= ?", (since,))
    except Exception:
        j = pd.DataFrame()
    voci = [v for v in VOCI_NUME if v in j.columns]
    if len(j) >= 30:
        j = j[(j["spread"] < 0.01)]
        cost = 0.001 + j["spread"]
        mv = float(j["realized"].abs().mean())
        out["miscare_medie_pct"] = round(100 * mv, 2)
        out["cost_mediu_pct"] = round(100 * float(cost.mean()), 3)
        out["prag_profit_pct"] = round(100 * (0.5 + float(cost.mean()) / (2 * mv)), 1) if mv > 0 else None
        verzi = sum((j[v] > 0.1).astype(int) for v in voci)
        rosii = sum((j[v] < -0.1).astype(int) for v in voci)
        net = verzi - rosii
        d = np.sign(net)
        ok = (net != 0) & (j["realized"] != 0)
        hit = (np.sign(j["realized"]) == d)
        ret = d * j["realized"] - cost
        tab = []
        for lo, hi, nm in ((1, 1, "1"), (2, 2, "2"), (3, 3, "3"), (4, 4, "4"), (5, 5, "5"), (6, 99, "6 sau mai multe")):
            m = ok & (net.abs() >= lo) & (net.abs() <= hi)
            if m.sum():
                tab.append({"beculete": nm, "n": int(m.sum()), "nimerit_pct": round(100 * float(hit[m].mean()), 1),
                            "castig_net_pct": round(100 * float(ret[m].mean()), 3)})
        out["dupa_voci"] = tab
        sem = j["semnal"].abs()
        hs = np.sign(j["realized"]) == np.sign(j["semnal"])
        rs = np.sign(j["semnal"]) * j["realized"] - cost
        tab2 = []
        for lo, hi in ((0.0, 0.1), (0.1, 0.2), (0.2, 0.3), (0.3, 0.45), (0.45, 1.01)):
            m = (sem >= lo) & (sem < hi) & (j["realized"] != 0)
            if m.sum():
                tab2.append({"semnal": f"{lo:.2f}–{min(hi, 1):.2f}", "n": int(m.sum()), "nimerit_pct": round(100 * float(hs[m].mean()), 1),
                             "castig_net_pct": round(100 * float(rs[m].mean()), 3)})
        out["dupa_semnal"] = tab2
        out["n"] = int(len(j))
    # toate beculețele (inclusiv cele noi), verificate după 6 ore
    try:
        b = st.df(f"""SELECT b.ts, b.symbol, b.verzi, b.rosii, b.spread, c0.c AS p0, c1.c AS p1 FROM beculete b
                      JOIN candles c0 ON c0.symbol=b.symbol AND c0.ts=b.ts
                      JOIN candles c1 ON c1.symbol=b.symbol AND c1.ts=b.ts + {ORIZONT * H}
                      WHERE b.ts >= ?""", (since,))
    except Exception:
        b = pd.DataFrame()
    out["toate_n"] = int(len(b))
    if len(b) >= 30:
        b = b[(b["spread"] < 0.01) & (b["p0"] > 0)]
        r = np.log(b["p1"] / b["p0"])
        net = b["verzi"] - b["rosii"]
        d = np.sign(net)
        m0 = (net != 0) & (r != 0)
        tab = []
        for lo, hi, nm in ((1, 1, "1"), (2, 2, "2"), (3, 3, "3"), (4, 4, "4"), (5, 6, "5–6"), (7, 99, "7 sau mai multe")):
            m = m0 & (net.abs() >= lo) & (net.abs() <= hi)
            if m.sum():
                tab.append({"beculete": nm, "n": int(m.sum()), "nimerit_pct": round(100 * float((np.sign(r[m]) == d[m]).mean()), 1),
                            "castig_net_pct": round(100 * float((d[m] * r[m] - 0.001 - b["spread"][m]).mean()), 3)})
        out["dupa_toate"] = tab
    return out


# ======================= capitalul pe ore și pe zile =======================
def capital(engine) -> dict:
    st = engine.store
    mode = engine.broker.mode
    eq = st.df("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts", (mode,))
    out = {"ore": [], "zile": [], "tranzactii": [], "stiri": [], "evenimente": [],
           "start": float(engine.s.get("capital_simulare", 10000.0)) if mode == "simulare" else None}
    if not eq.empty:
        eq["h"] = (eq["ts"] // 3600) * 3600
        g = eq.groupby("h")["equity"]
        hr = pd.DataFrame({"o": g.first(), "hi": g.max(), "lo": g.min(), "c": g.last()}).reset_index()
        out["ore"] = [[int(a), round(float(o), 2), round(float(hi), 2), round(float(lo), 2), round(float(c), 2)]
                      for a, o, hi, lo, c in hr[["h", "o", "hi", "lo", "c"]].itertuples(index=False)]
        eq["zi"] = pd.to_datetime(eq["ts"], unit="s").dt.strftime("%Y-%m-%d")
        gz = eq.groupby("zi")["equity"]
        z = pd.DataFrame({"sfarsit": gz.last(), "maxim": gz.max(), "minim": gz.min()})
        z["inceput"] = z["sfarsit"].shift(1).fillna(gz.first())
        tr_day = st.df("SELECT exit_ts, pnl FROM trades WHERE exit_ts IS NOT NULL AND mode=?", (mode,))
        if not tr_day.empty:
            tr_day["zi"] = pd.to_datetime(tr_day["exit_ts"], unit="ms").dt.strftime("%Y-%m-%d")
            tg = tr_day.groupby("zi")["pnl"].agg(["count", lambda x: int((x > 0).sum())])
            tg.columns = ["n", "castigatoare"]
        else:
            tg = pd.DataFrame(columns=["n", "castigatoare"])
        for zi, r in z.iterrows():
            pnl = r["sfarsit"] - r["inceput"]
            out["zile"].append({"zi": zi, "inceput": round(r["inceput"], 2), "sfarsit": round(r["sfarsit"], 2),
                                "pnl": round(pnl, 2), "pnl_pct": round(100 * pnl / r["inceput"], 2) if r["inceput"] else 0.0,
                                "maxim": round(r["maxim"], 2), "minim": round(r["minim"], 2),
                                "tranzactii": int(tg.loc[zi, "n"]) if zi in tg.index else 0,
                                "castigatoare": int(tg.loc[zi, "castigatoare"]) if zi in tg.index else 0})
    t = st.df("SELECT symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, why FROM trades "
              "WHERE mode=? ORDER BY entry_ts", (mode,))
    for r in t.to_dict("records"):
        out["tranzactii"].append({"simbol": r["symbol"], "nume": _nume(r["symbol"]), "directie": str(r["side"]).upper(),
                                  "intrare_ts": int(r["entry_ts"] or 0), "iesire_ts": int(r["exit_ts"]) if r["exit_ts"] == r["exit_ts"] and r["exit_ts"] else None,
                                  "intrare": r["entry"], "iesire": r["exit"], "stop": r["stop"], "pnl": r["pnl"],
                                  "motiv_iesire": r["reason"], "de_ce": r["why"]})
    t0 = int(eq["ts"].iloc[0] * 1000) if not eq.empty else int(time.time() * 1000) - 86400_000
    n = st.df("SELECT avail_ts, title, symbols, sentiment, category, importance FROM news WHERE avail_ts >= ? "
              "AND importance >= 0.8 ORDER BY avail_ts", (t0,))
    out["stiri"] = [{"ts": int(r.avail_ts), "titlu": r.title, "piete": [_nume(x) for x in str(r.symbols or "").split(",") if x],
                     "ton": round(_f(r.sentiment), 2), "categorie": r.category} for r in n.itertuples(index=False)][-300:]
    lg = st.df("SELECT ts, level, msg FROM log WHERE ts >= ? AND (level='warn' OR msg LIKE 'Deschis%' OR msg LIKE 'Stop atins%' "
               "OR msg LIKE 'Închis%' OR msg LIKE 'Creier%' OR msg LIKE 'Antrenez%') ORDER BY ts", (t0 // 1000 - 3600,))
    out["evenimente"] = [{"ts": int(r.ts), "nivel": r.level, "text": r.msg} for r in lg.itertuples(index=False)][-300:]
    return out


# ======================= o piață, în detaliu =======================
def piata(engine, sym: str) -> dict:
    st = engine.store
    now = int(time.time() * 1000)
    c = st.df("SELECT ts, o, h, l, c, v FROM candles WHERE symbol=? AND ts >= ? ORDER BY ts", (sym, now - 21 * 86400_000))
    out = {"simbol": sym, "nume": _nume(sym), "lumanari": c.values.tolist() if not c.empty else []}
    L = lights(engine)
    row = L[L["simbol"] == sym] if not L.empty else L
    out["radar"] = row.iloc[0].to_dict() if len(row) else None
    if out["radar"]:
        out["radar"]["verdict"] = _verdict(out["radar"]["semnal"], float(engine.s.get("prag_semnal", 0.35)))
    out["ticker"] = {k: v for k, v in ((getattr(engine, "tickers", {}) or {}).get(sym, {}) or {}).items()}
    # știrile legate de piață: ce a citit AI-ul și ce a făcut prețul după
    ser = c.set_index("ts")["c"] if not c.empty else pd.Series(dtype=float)
    allc = st.df("SELECT ts, c FROM candles WHERE symbol=? AND ts >= ? ORDER BY ts", (sym, now - 100 * 86400_000)).set_index("ts")["c"]
    like = f"%{sym}%"
    n = st.df("SELECT id, avail_ts, title, source, url, symbols, sentiment, category, importance FROM news "
              "WHERE symbols LIKE ? ORDER BY avail_ts DESC LIMIT 80", (like,))
    try:
        stats = engine.news.reaction_stats()
    except Exception:
        stats = pd.DataFrame()
    clasa = out["radar"]["clasa"] if out["radar"] else "crypto"
    stiri = []
    for r in n.itertuples(index=False):
        b0 = (int(r.avail_ts) // H) * H
        p0 = allc.get(b0 - H)
        p1, p24 = allc.get(b0), allc.get(b0 + 23 * H)
        sim = None
        if not stats.empty:
            m = stats[(stats["category"] == r.category) & (stats["sent_sign"] == int(np.sign(_f(r.sentiment))))
                      & (stats["asset_class"] == clasa)]
            if not m.empty:
                sim = {"medie_24h_pct": round(100 * float(m["mean"].iloc[0]), 2), "cazuri": int(m["count"].iloc[0])}
        stiri.append({"ts": int(r.avail_ts), "titlu": r.title, "sursa": r.source, "url": r.url, "ton": round(_f(r.sentiment), 2),
                      "categorie": r.category, "importanta": round(_f(r.importance), 2),
                      "piete": [_nume(x) for x in str(r.symbols or "").split(",") if x],
                      "dupa_1h_pct": round(100 * (p1 / p0 - 1), 2) if p0 and p1 else None,
                      "dupa_24h_pct": round(100 * (p24 / p0 - 1), 2) if p0 and p24 else None,
                      "asemanatoare": sim, "opinie": (lambda o: {"directie": o[0], "cine": o[1]} if o else None)(opinie(r.title))})
    out["stiri"] = stiri
    # istoricul semnalului AI pe piață și dacă a avut dreptate
    j = st.df("SELECT * FROM jurnal_ai WHERE symbol=? AND ts >= ? ORDER BY ts", (sym, now - 21 * 86400_000))
    out["semnale"] = [[int(r["ts"]), round(_f(r["semnal"]), 3), None if r["realized"] != r["realized"] or r["realized"] is None
                       else round(100 * _f(r["realized"]), 2)] for r in j.to_dict("records")]
    p = st.df("SELECT voice, signal, realized FROM predictions WHERE symbol=? AND evaluated=1 AND realized IS NOT NULL", (sym,))
    acc = []
    if not p.empty:
        p = p[(p["realized"] != 0) & (p["signal"].abs() > 0.1)]
        for v, g in p.groupby("voice"):
            nm = VOCI_NUME.get(v, ("AI (decizia finală)" if v == "ansamblu" else v, ""))[0]
            acc.append({"voce": nm, "n": int(len(g)), "nimerit_pct": round(100 * float((np.sign(g["signal"]) == np.sign(g["realized"])).mean()), 1)})
    out["precizie"] = sorted(acc, key=lambda x: -x["n"])
    sp = st.df("SELECT side, t0, t1, ret, motiv, semnal FROM studiu_pozitii WHERE symbol=? ORDER BY t1 DESC LIMIT 40", (sym,))
    out["studiu"] = [{"directie": "LONG" if r.side > 0 else "SHORT", "t0": int(r.t0), "t1": int(r.t1), "ret_pct": round(100 * _f(r.ret), 2),
                      "motiv": r.motiv, "semnal": round(_f(r.semnal), 2)} for r in sp.itertuples(index=False)]
    try:
        op = engine.lab.state.get("_studiu", {}).get("pos", {}).get(sym)
        out["studiu_deschisa"] = None if not op else {"directie": "LONG" if op["side"] > 0 else "SHORT", "intrare": op["entry"],
                                                       "stop": op["stop"], "t0": int(op["t0"])}
    except Exception:
        out["studiu_deschisa"] = None
    t = st.df("SELECT side, entry_ts, entry, exit_ts, exit, pnl, reason, why FROM trades WHERE symbol=? ORDER BY entry_ts DESC", (sym,))
    out["tranzactii"] = [{"directie": str(r["side"]).upper(), "intrare_ts": int(r["entry_ts"] or 0), "intrare": r["entry"],
                          "iesire_ts": int(r["exit_ts"]) if r["exit_ts"] == r["exit_ts"] and r["exit_ts"] else None,
                          "iesire": r["exit"], "pnl": r["pnl"], "motiv_iesire": r["reason"], "de_ce": r["why"]}
                         for r in t.to_dict("records")]
    out["lideri"] = [{"lider": _nume(h.get("lider", "")), "corelatie": h.get("corelatie")}
                     for h in (getattr(engine, "harta", []) or []) if h.get("urmator") == sym][:6]
    return out


# ======================= știrile, indexate =======================
def stiri(engine, q: str = "", sym: str = "", limit: int = 120) -> dict:
    st = engine.store
    where, par = [], []
    if q:
        for w in str(q).split()[:5]:
            where.append("(title LIKE ? OR symbols LIKE ? OR category LIKE ?)")
            par += [f"%{w}%", f"%{w.upper()}%", f"%{w.lower()}%"]
    if sym:
        where.append("symbols LIKE ?"); par.append(f"%{sym}%")
    sql = "SELECT id, avail_ts, title, source, url, symbols, sentiment, category, importance FROM news"
    if where:
        sql += " WHERE " + " AND ".join(where)
    n = st.df(sql + " ORDER BY avail_ts DESC LIMIT ?", (*par, int(limit)))
    try:
        stats = engine.news.reaction_stats()
    except Exception:
        stats = pd.DataFrame()
    reac = {}
    if not n.empty:
        ids = list(n["id"])
        qm = ",".join("?" * len(ids))
        for nid, s, r24 in st.query(f"SELECT news_id, symbol, r24 FROM reactions WHERE news_id IN ({qm})", ids):
            reac.setdefault(nid, []).append({"piata": _nume(s), "dupa_24h_pct": None if r24 is None else round(100 * r24, 2)})
    out = []
    for r in n.itertuples(index=False):
        exp = None
        if not stats.empty:
            m = stats[(stats["category"] == r.category) & (stats["sent_sign"] == int(np.sign(_f(r.sentiment))))]
            if not m.empty and m["count"].sum():
                exp = round(100 * float((m["shrunk"] * m["count"]).sum() / m["count"].sum()), 2)
        syms = [x for x in str(r.symbols or "").split(",") if x]
        out.append({"ts": int(r.avail_ts), "titlu": r.title, "sursa": r.source, "url": r.url, "ton": round(_f(r.sentiment), 2),
                    "categorie": r.category, "importanta": round(_f(r.importance), 2),
                    "piete": [{"simbol": x, "nume": _nume(x)} for x in syms], "impact_istoric_24h_pct": exp,
                    "reactii": reac.get(r.id, [])[:6],
                    "opinie": (lambda o: {"directie": o[0], "cine": o[1]} if o else None)(opinie(r.title))})
    tot = st.query("SELECT COUNT(*), SUM(symbols != '' AND symbols IS NOT NULL) FROM news")[0]
    cats = st.query("SELECT category, COUNT(*) FROM news GROUP BY category ORDER BY 2 DESC")
    return {"stiri": out, "total": int(tot[0] or 0), "legate_de_piete": int(tot[1] or 0),
            "categorii": [{"categorie": c, "n": int(k)} for c, k in cats]}


def radar(engine) -> dict:
    L = lights(engine)
    prag = float(engine.s.get("prag_semnal", 0.35))
    rows = []
    if not L.empty:
        for r in L.to_dict("records"):
            r["verdict"] = _verdict(r["semnal"], prag)
            r["beculete"] = [{"k": b["k"], "nume": b["nume"], "v": b["v"], "text": b["text"]} for b in r["beculete"]]
            rows.append(r)
        rows.sort(key=lambda r: -abs(r["semnal"]))
    return {"piete": rows, "de_ce": de_ce(engine, L), "prag": prag}
