"""Radarul fiecărei piețe după protocol (PROTOCOL_CERCETARE.md, „C. Radarul fiecărei piețe”).

Șapte familii pe fiecare piață: preț relativ, poziționare, flux observat, piață comună, știri, execuție, decizie și risc.
Culoarea NU e un vot: e contribuția familiei la randamentul LONG pe orizont, în puncte de bază (1 pb = 0,01%):
    verde > +2 pb, roșu < −2 pb, neutru între ele, gri dacă valoarea lipsește (sau familia nu are încă un model).
Execuția are legenda ei: executabil / limitat / date insuficiente (nu e o direcție).

De unde vin cifrele (aceleași operații ca decizia, nimic inventat):
    semnalul AI = media ponderată a vocilor (brain._combina, cu ponderile salvate la decizia barei);
    mișcarea așteptată (pb, cu semn) = |semnal| × mărime × vol × √h × 0,5 × calibrare = K × semnal;
    contribuția vocii v = K × w_v × s_v / Σw  → suma contribuțiilor = exact mișcarea așteptată (aditiv, model liniar);
    E_net LONG = mișcarea − cost + funding pe LONG; E_net SHORT = −mișcarea − cost − funding pe LONG (cost.py).
Nu schimbă nicio decizie, tranzacție sau poziție de studiu: doar citește ce a decis aplicația."""
import math
import time

import numpy as np
import pandas as pd

H = 3_600_000
PRAG_PB = 2.0                     # pragul vizual din protocol (doar pentru afișaj)
VOCI_PRET = ("trend", "revenire", "maestri", "ml", "kronos")   # o singură familie de preț (protocol C.4)
VOCI_COMUN = ("relatii",)          # piețele-lider (BTC/ETH, QQQ): direcția comună
VOCI_STIRI = ("stiri",)
NUME_VOCI = {"trend": "Trend", "revenire": "Revenire", "maestri": "Maeștri", "ml": "Model complet", "kronos": "Kronos",
             "relatii": "Relații", "stiri": "Știri (AI)", "istoric": "15 ani"}
FAMILII = (("pret", "Preț relativ", "PREȚ"), ("pozitionare", "Poziționare", "POZ"), ("flux", "Flux observat", "FLUX"),
           ("comun", "Piață comună", "COM"), ("stiri", "Știri", "ȘTIRI"), ("executie", "Execuție", "EXEC"),
           ("decizie", "Decizie și risc", "DEC"))
EXEC_STARI = ("executabil", "limitat", "date insuficiente")


def _f(x, d=None):
    try:
        x = float(x)
        return x if math.isfinite(x) else d
    except Exception:
        return d


def culoare(pb):
    """+1 verde (> +2 pb), −1 roșu (< −2 pb), 0 neutru, None gri (lipsește)."""
    pb = _f(pb)
    if pb is None:
        return None
    return 1 if pb > PRAG_PB else -1 if pb < -PRAG_PB else 0


def _pb(x):
    return "—" if x is None else f"{_z(x):+.1f} pb"


def _z(x):
    """Fără „-0.0” în texte."""
    x = float(x)
    return 0.0 if abs(x) < 0.05 else x


def _op(x):
    """„+ 0.3” / „− 0.3” pentru ecuația deciziei."""
    x = _z(x)
    return f"{'−' if x < 0 else '+'} {abs(x):.1f}"


def _voci_brain():
    try:
        from .brain import VOCI, TAC_LA_ZERO
        return list(VOCI), tuple(TAC_LA_ZERO)
    except Exception:
        return ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"], ("stiri", "kronos", "istoric")


def _ponderi(engine, dec: pd.DataFrame):
    """Ponderile cu care s-a făcut media: cele salvate la decizia completă a barei; altfel cele de acum."""
    br = getattr(engine, "brain", None)
    voci, _ = _voci_brain()
    pb = getattr(br, "_ponderi_bara", None) if br is not None else None
    try:
        ts = int(pd.to_numeric(dec["ts"], errors="coerce").max())
    except Exception:
        ts = None
    if isinstance(pb, dict) and pb.get("ts") is not None and ts is not None and int(pb["ts"]) == ts and pb.get("ponderi"):
        return {v: float(pb["ponderi"].get(v, 0.0)) for v in voci}, "salvate la decizia barei"
    try:
        return {v: float(x) for v, x in br.current_weights(getattr(engine, "regime_now", None)).items()}, "de acum"
    except Exception:
        return {v: 1.0 for v in voci}, "egale"


def contributii(engine, dec: pd.DataFrame = None) -> pd.DataFrame:
    """Un rând pe piață: contribuția fiecărei voci (pb, pentru LONG), mișcarea așteptată (pb), cost, E_net LONG/SHORT,
    funding pe LONG pe orizont. Indexat după simbol."""
    dec = getattr(engine, "decisions", None) if dec is None else dec
    if dec is None or len(dec) == 0:
        return pd.DataFrame()
    voci, tac = _voci_brain()
    d = dec.reset_index(drop=True).copy()
    for v in voci:
        d[v] = pd.to_numeric(d[v], errors="coerce").fillna(0.0) if v in d else 0.0
    w, sursa = _ponderi(engine, d)
    wv = {}
    for v in voci:
        col = pd.Series(float(w.get(v, 0.0)), index=d.index)
        if v in tac:
            col = col.where(d[v] != 0, 0.0)
        wv[v] = col
    tot = sum(wv.values()).replace(0.0, 1.0)
    comb = sum(d[v] * wv[v] for v in voci) / tot
    sem = pd.to_numeric(d.get("semnal", comb), errors="coerce").fillna(0.0)
    mis = pd.to_numeric(d["miscare_asteptata"], errors="coerce").fillna(0.0) if "miscare_asteptata" in d \
        else pd.Series(0.0, index=d.index)
    mu = np.sign(sem) * mis.abs() * 1e4                       # mișcarea așteptată, cu semn, în pb (ca în cost.py)
    h = int(_f((getattr(engine, "s", {}) or {}).get("orizont_bare", 6), 6))
    calib = _f(getattr(getattr(engine, "brain", None), "calib", 1.0), 1.0)
    mag = pd.to_numeric(d["mag"], errors="coerce").fillna(1.0) if "mag" in d else 1.0
    vol = pd.to_numeric(d["vol24"], errors="coerce").fillna(0.01) if "vol24" in d else 0.01
    # mișcarea se calculează în brain.decide înainte de înjumătățirea semnalului („în dificultate”), deci K = mu / media
    k_direct = mag * vol * math.sqrt(h) * 0.5 * calib * 1e4
    K =pd.Series(np.where(comb.abs() > 1e-9, mu / comb.where(comb.abs() > 1e-9, 1.0), k_direct), index=d.index)
    out = pd.DataFrame({"symbol": d["symbol"].values})
    for v in voci:
        out["c_" + v] = (K * wv[v] * d[v] / tot).values
    out["mu_pb"] = mu.values
    if "cost_pb" in d:
        out["cost_pb"] = pd.to_numeric(d["cost_pb"], errors="coerce").values
    else:
        tick = getattr(engine, "tickers", {}) or {}
        out["cost_pb"] = [16.0 + 1e4 * (_f((tick.get(s) or {}).get("spread"), 0.0005)) for s in d["symbol"]]
    for col in ("e_long_pb", "e_short_pb"):
        out[col] = pd.to_numeric(d[col], errors="coerce").values if col in d else np.nan
    # fundingul pe LONG pe orizont, exact cel din E_net (E_long = mișcare − cost + funding)
    out["fund_long_pb"] = out["e_long_pb"] - out["mu_pb"] + out["cost_pb"]
    out["ponderi"] = sursa
    return out.set_index("symbol")


def _piata_comuna(engine):
    """Mișcările de preț pentru rang, șoc rezidual, BTC și lărgimea pieței (doar bare închise, din cache-ul deciziei)."""
    cache = getattr(engine, "_cache", None) or {}
    c = cache.get("candles") if isinstance(cache, dict) else None
    res = {"r24": {}, "r3": {}, "r6": {}, "btc": None, "latime_pct": None, "rang": {}}
    if c is None or len(c) == 0:
        return res
    t = c[c["ts"] >= c["ts"].max() - 26 * H].sort_values("ts")
    for sym, g in t.groupby("symbol"):
        cl = g["c"].to_numpy(dtype=float)
        if len(cl) < 7 or not cl[-1] > 0:
            continue
        res["r6"][sym] = cl[-1] / cl[-7] - 1 if cl[-7] > 0 else None
        res["r3"][sym] = cl[-1] / cl[-4] - 1 if cl[-4] > 0 else None
        res["r24"][sym] = cl[-1] / cl[-25] - 1 if len(cl) >= 25 and cl[-25] > 0 else None
    r24 = pd.Series({k: v for k, v in res["r24"].items() if v is not None}, dtype=float)
    if len(r24):
        res["rang"] = (r24.rank(ascending=False, method="min").astype(int)).to_dict()
        res["n_rang"] = int(len(r24))
    r6 = [v for v in res["r6"].values() if v is not None]
    if r6:
        res["latime_pct"] = round(100.0 * sum(1 for v in r6 if v > 0) / len(r6))
    try:
        res["btc"] = engine._btc()
    except Exception:
        res["btc"] = None
    return res


def _stiri_piete(engine, ts_now: int) -> dict:
    """Pe fiecare piață: câte știri în 24 h, tonul mediu și ultima știre (titlu, sursă, oră)."""
    out = {}
    try:
        n = engine.store.df("SELECT avail_ts, title, source, symbols, sentiment, category FROM news WHERE avail_ts >= ? "
                            "ORDER BY avail_ts DESC", (int(ts_now) + H - 24 * H,))
    except Exception:
        return out
    for ts, title, src, syms, sent, cat in n.itertuples(index=False):
        for s in str(syms or "").split(","):
            if not s or s == "MACRO":
                continue
            a = out.setdefault(s, {"n": 0, "ton": 0.0, "ultima": {"ts": int(ts), "titlu": title, "sursa": src,
                                                                    "categorie": cat}})
            a["n"] += 1
            a["ton"] += _f(sent, 0.0)
    for a in out.values():
        a["ton"] = round(a["ton"] / a["n"], 2) if a["n"] else 0.0
    return out


def _executie(t: dict, cost_pb):
    spread = _f((t or {}).get("spread"))
    vol24 = _f((t or {}).get("vol24"))
    if spread is None or vol24 is None or cost_pb is None:
        return "date insuficiente", "lipsesc cotația bid/ask sau volumul: costul nu se poate estima"
    sp_pb = spread * 1e4
    if spread <= 0.002 and vol24 >= 1e6:
        st = "executabil"
    else:
        st = "limitat"
    why = f"cost dus-întors {cost_pb:.1f} pb (comision 10 + alunecare 6 + spread {sp_pb:.1f}) · volum 24 h " \
          f"{vol24 / 1e6:.2f} mil. $"
    if st == "limitat":
        why += " · " + ("spread peste 0,2%" if spread > 0.002 else "volum sub 1 mil. $/zi")
    return st, why


def _motiv(engine, r: dict, t: dict, open_: set) -> str:
    """Același filtru ca la intrare (engine.trade), în cuvinte."""
    s = getattr(engine, "s", {}) or {}
    prag, cmin, cx = _f(s.get("prag_semnal"), 0.35), int(_f(s.get("consens_min"), 2)), _f(s.get("cost_x"), 2.0)
    sem = _f(r.get("semnal"), 0.0)
    cost = 0.001 + _f((t or {}).get("spread"), 0.0005)
    mv = _f(r.get("miscare_asteptata"), 0.0)
    if r.get("symbol") in open_:
        return "are deja poziție deschisă"
    if abs(sem) < prag:
        return f"semnal {abs(sem):.2f} sub pragul {prag:.2f}"
    if int(_f(r.get("consens"), 0)) < cmin:
        return f"doar {int(_f(r.get('consens'), 0))} voci de acord (minim {cmin})"
    if mv < cx * cost:
        return f"mișcarea așteptată {100 * mv:.2f}% nu acoperă de {cx:g}× costurile ({100 * cost:.2f}%)"
    return "trece de filtre: riscul zilei, corelațiile și al doilea creier decid mărimea"


def familii(engine) -> dict:
    """{simbol: {"familii": [...7 familii...], "mu_pb", "cost_pb", "e_long_pb", "e_short_pb", "explicatie"}}."""
    dec = getattr(engine, "decisions", None)
    if dec is None or len(dec) == 0:
        return {}
    C = contributii(engine, dec)
    if C.empty:
        return {}
    voci, _ = _voci_brain()
    tick = getattr(engine, "tickers", {}) or {}
    s = getattr(engine, "s", {}) or {}
    h = int(_f(s.get("orizont_bare", 6), 6))
    try:
        ts_now = int(pd.to_numeric(dec["ts"], errors="coerce").max())
    except Exception:
        ts_now = int(time.time() * 1000)
    pc = _piata_comuna(engine)
    news = _stiri_piete(engine, ts_now)
    try:
        from .panou import _oi_change
        oich = _oi_change(engine.store, ts_now)
    except Exception:
        oich = {}
    betas = getattr(engine, "betas", {}) or {}
    btc = pc.get("btc")
    r3_btc = pc["r3"].get(btc) if btc else None
    r6_btc = pc["r6"].get(btc) if btc else None
    try:
        stres = round(100 * float(engine.longmem.stress))
    except Exception:
        stres = None
    try:
        open_ = set(getattr(engine.broker, "positions", {}) or {})
    except Exception:
        open_ = set()
    out = {}
    for r in dec.to_dict("records"):
        sym = r.get("symbol")
        if sym not in C.index:
            continue
        c = C.loc[sym]
        if isinstance(c, pd.DataFrame):  # același simbol de două ori: primul rând (cel afișat în radar)
            c = c.iloc[0]
        t = tick.get(sym, {}) or {}
        cv = {v: float(c["c_" + v]) for v in voci}
        fam = []
        # 1. Preț relativ = trend + revenire + maeștri + model complet + Kronos
        p_pb = sum(cv.get(v, 0.0) for v in VOCI_PRET)
        parti = " · ".join(f"{NUME_VOCI.get(v, v)} {_z(cv.get(v, 0.0)):+.1f}" for v in VOCI_PRET if v in cv)
        rg, nr = pc["rang"].get(sym), pc.get("n_rang")
        info = []
        if rg and nr:
            info.append(f"rang 24 h: locul {rg} din {nr}")
        r3 = pc["r3"].get(sym)
        if r3 is not None and r3_btc is not None and sym != btc:
            info.append(f"șoc 3 h rezidual față de BTC {100 * (r3 - float(betas.get(sym, 1.0)) * r3_btc):+.2f}%")
        fam.append({"k": "pret", "pb": round(p_pb, 2), "text": f"{_pb(p_pb)} pe 6 h ({parti})" +
                    (" · " + " · ".join(info) if info else "")})
        # 2. Poziționare: fundingul încasat/plătit de LONG pe orizont (sensul cash) + interesul deschis
        fr = _f(t.get("funding"))
        fl = _f(c.get("fund_long_pb"))
        if fl is None and fr is not None:
            fl = -fr * h * 1e4
        if fr is None and fl is None:
            fam.append({"k": "pozitionare", "pb": None, "text": "fundingul nu e cunoscut acum"})
        else:
            txt = f"{_pb(fl)} pe {h} h pentru LONG"
            if fr is not None:
                txt += (f" · funding {fr * 1e4:+.2f} pb/h: " + ("LONG plătește, SHORT încasează" if fr > 0 else
                                                                "SHORT plătește, LONG încasează" if fr < 0 else "zero"))
            oc = oich.get(sym)
            if oc is not None:
                txt += f" · interes deschis {100 * oc:+.1f}% în 24 h"
            fam.append({"k": "pozitionare", "pb": round(fl, 2) if fl is not None else None, "text": txt})
        # 3. Flux observat: nu există încă un model al fluxului (B08/B10) → gri, cu datele afișate
        r6 = pc["r6"].get(sym)
        fam.append({"k": "flux", "pb": None, "text": "fără model de flux încă (lichidări, agresori spot/perp): nu "
                    "contribuie la decizie" + (f" · preț 6 h {100 * r6:+.2f}%" if r6 is not None else "")})
        # 4. Piață comună: vocea „relații” (lideri) + BTC, beta, lărgimea, stresul
        com = sum(cv.get(v, 0.0) for v in VOCI_COMUN)
        info = []
        if r6_btc is not None:
            info.append(f"BTC 6 h {100 * r6_btc:+.2f}%")
        if sym in betas:
            info.append(f"beta {float(betas[sym]):.2f}")
        if pc.get("latime_pct") is not None:
            info.append(f"{pc['latime_pct']}% din piețe în creștere pe 6 h")
        if stres is not None:
            info.append(f"stres 15 ani {stres}%")
        fam.append({"k": "comun", "pb": round(com, 2), "text": f"{_pb(com)} (Relații, piețele-lider)" +
                    (" · " + " · ".join(info) if info else "")})
        # 5. Știri: contribuția vocii știri; gri dacă nu există nicio știre, neutru dacă știrea nu are orientare
        nw = news.get(sym)
        st_pb = sum(cv.get(v, 0.0) for v in VOCI_STIRI)
        voce_st = _f(r.get("stiri"), 0.0)
        if not nw and voce_st == 0:
            fam.append({"k": "stiri", "pb": None, "text": "nicio știre despre ea în 24 h (vocea știri tace)"})
        else:
            txt = f"{_pb(st_pb)}"
            if nw:
                u = nw["ultima"]
                age = max(0.0, (time.time() * 1000 - u["ts"]) / H)
                txt += f" · {nw['n']} știri în 24 h, ton {nw['ton']:+.2f} · ultima acum {age:.0f} h ({u['sursa']}, " \
                       f"{u['categorie']}): {str(u['titlu'])[:110]}"
            if voce_st == 0:
                txt += " · fără orientare (vocea știri tace)"
            fam.append({"k": "stiri", "pb": round(st_pb, 2), "text": txt})
        # 6. Execuție: legendă proprie
        cost_pb = _f(c.get("cost_pb"))
        stare, why = _executie(t, cost_pb)
        fam.append({"k": "executie", "pb": round(cost_pb, 1) if cost_pb is not None else None, "stare": stare, "text": why})
        # 7. Decizie și risc: E_net LONG și SHORT
        el, es, mu = _f(c.get("e_long_pb")), _f(c.get("e_short_pb")), _f(c.get("mu_pb"), 0.0)
        motiv = _motiv(engine, r, t, open_)
        if el is None or es is None:
            fam.append({"k": "decizie", "pb": None, "text": "E_net nu e calculat încă · " + motiv})
            dv = None
        else:
            best = el if el >= es else -es
            dv = 1 if el > PRAG_PB and el >= es else -1 if es > PRAG_PB else 0
            txt = f"E_net LONG {_z(el):+.1f} pb · SHORT {_z(es):+.1f} pb · " + (
                "LONG acoperă costurile" if dv == 1 else "SHORT acoperă costurile" if dv == -1 else
                "niciun sens nu acoperă costurile") + f" · {motiv}"
            fam.append({"k": "decizie", "pb": round(best, 2), "v": dv, "text": txt, "e_long_pb": round(el, 2),
                        "e_short_pb": round(es, 2)})
        nume = {k: (n, sc) for k, n, sc in FAMILII}
        for x in fam:
            x["nume"], x["scurt"] = nume[x["k"]]
            if x["k"] == "executie":
                x["v"] = None            # nu e o direcție
            elif "v" not in x:
                x["v"] = culoare(x["pb"])
        rest = sum(cv.get(v, 0.0) for v in voci if v not in VOCI_PRET + VOCI_COMUN + VOCI_STIRI)
        fl0 = _f(c.get("fund_long_pb"), 0.0)
        expl = (f"Preț {_z(p_pb):+.1f} {_op(com)} piață comună {_op(st_pb)} știri" +
                (f" {_op(rest)} alte voci" if abs(rest) >= 0.05 else "") +
                f" = mișcarea așteptată {_z(mu):+.1f} pb în {h} h.")
        if el is not None and es is not None and cost_pb is not None:
            expl += (f" LONG: {_z(mu):+.1f} − cost {cost_pb:.1f} {_op(fl0)} funding = {_z(el):+.1f} pb ·"
                     f" SHORT: {_z(-mu):+.1f} − cost {cost_pb:.1f} {_op(-fl0)} funding = {_z(es):+.1f} pb.")
        out[sym] = {"familii": fam, "mu_pb": round(mu, 2), "cost_pb": None if cost_pb is None else round(cost_pb, 2),
                    "e_long_pb": None if el is None else round(el, 2), "e_short_pb": None if es is None else round(es, 2),
                    "e_best_pb": None if el is None or es is None else round(max(el, es), 2),
                    "explicatie": expl, "ponderi": str(c.get("ponderi", "")),
                    "contributii_voci": {v: round(x, 3) for v, x in cv.items()}}
    return out


def radar_complet(engine) -> dict:
    """/api/radar: radarul existent (panou.radar) + cele 7 familii din protocol pe fiecare piață."""
    from . import panou
    R = panou.radar(engine)
    try:
        F = familii(engine)
    except Exception as e:  # radarul vechi rămâne vizibil chiar dacă familiile nu se pot calcula
        R["familii_eroare"] = str(e)[:200]
        F = {}
    for r in R.get("piete", []):
        f = F.get(r.get("simbol"))
        if f:
            r.update(f)
    R["legenda"] = {"prag_pb": PRAG_PB, "familii": [{"k": k, "nume": n, "scurt": sc} for k, n, sc in FAMILII],
                    "executie": list(EXEC_STARI)}
    return R


def piata_completa(engine, sym: str) -> dict:
    """/api/piata: detaliul existent + familiile pieței (decizia explicată în pb)."""
    from . import panou
    P = panou.piata(engine, sym)
    try:
        f = familii(engine).get(sym)
    except Exception:
        f = None
    if f and P.get("radar") is not None:
        P["radar"].update(f)
    # [RADAR] rularea 4: E_net la decizie pe fiecare bară, netul realizat după 6 h și precizia vocilor pe piață, acum
    try:
        from . import radar_piata
        P["istoric"] = radar_piata.istoric(engine.store, sym)
        P["grafic"] = radar_piata.tranzactii_grafic(engine.store, sym)
    except Exception as e:  # detaliul vechi rămâne întreg
        P["istoric"] = {"eroare": str(e)[:200], "bare": [], "voci": []}
        P["grafic"] = None
    return P
