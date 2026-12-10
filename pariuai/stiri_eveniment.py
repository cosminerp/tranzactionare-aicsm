"""Știri, B15 (protocol): reacția anormală la eveniment, față de controale fără eveniment (culoarul Știri, rularea 20,
10.12.2026).

Întrebarea: când aplicația citește o știre despre o piață, piața se mișcă diferit față de orele obișnuite ale aceleiași
piețe? Înainte (știrea descrie o mișcare deja produsă), în ora în care a sosit, sau DUPĂ ce aplicația o putea folosi?
U6 (stiri_miscari) pornește de la mișcare și caută știrea; aici pornim de la știre și măsurăm reacția.

Definiții (MacKinlay; protocol B15):
- evenimentul = prima știre a fiecărei povești (stiri_poveste) pe fiecare piață legată (fără MACRO), cu ora la care
  aplicația o avea (`avail_ts` = first_seen; arhiva = publicare + 15 min). A = acea oră.
- b0 = prima limită de bară orară ≥ A: momentul în care decizia aplicației o poate folosi (ca în NewsBrain.features).
- randamentul anormal pe oră: ar = r − β·r_lider (lider: BTC pentru crypto, SPYX pentru acțiuni și tradiționale);
  β din cele 14 zile și σ orar (al părții proprii) din cele 30 de zile care se termină ÎNAINTE de ferestrele măsurate
  (b0 − 7 h), deci fără nimic din jurul știrii.
- ferestrele (în ore față de b0): `inainte` (−7, −1] (cu totul înainte de știre), `sosire` (−1, 0] (bara în care a
  sosit), `h1` (0, 1] (prima oră folosibilă), `h1_7` (1, 7] (ținta disjunctă din B15: după ora de confirmare) și `h0_6`
  (0, 6] (orizontul aplicației, de la decizie). z = CAR / (σ·√ore).
- control: aceeași piață, aceeași oră din zi, cu 1–7 zile înainte și după (cele de după numai dacă orele lor s-au
  încheiat), fără nicio știre a pieței în (b − 12 h, b + 7 h]; aceleași ferestre, β și σ calculate la fel (din trecutul
  fiecărui control). Simetric în timp, ca o schimbare de regim din ultimele zile să nu treacă drept efectul știrii.
  Raportul e explicativ, după fapt: controalele de după eveniment nu ajung în nicio decizie.
- tonul (stiri_ton) al primului titlu din poveste: în ce procent semnul lui are semnul reacției, pe fiecare fereastră;
  câștigul pe sensul tonului în pb (fără cost; costul unei idei e ~31 pb, Radar 10.12).
- „după mișcare” = |z_inainte| > 2 cu același semn ca tonul titlului: articolul descrie mișcarea care a avut loc.

Numai citire din memorie.db; nu schimbă nicio decizie, tranzacție, mărime sau poziție. Cu sub 30 de evenimente pe
categorie, cifrele sunt descriptive (B15).
"""
import time

import numpy as np
import pandas as pd

H_MS = 3_600_000
BARE_SIGMA = 30 * 24
MIN_BARE_SIGMA = 200
BARE_BETA = 14 * 24
MIN_BARE_BETA = 50
FERESTRE = {"inainte": (-7, -1), "sosire": (-1, 0), "h1": (0, 1), "h1_7": (1, 7), "h0_6": (0, 6)}
ZILE_CONTROL = 7
LINISTE_INAINTE_H = 12
MIN_PE_CATEGORIE = 30
VOL_MIN = 100_000.0
CACHE_S = 600
_cache = {}


def _clasa(symbol: str) -> str:
    from .exchange import asset_class
    return asset_class(str(symbol).split("/")[0])


def _lideri(simboluri) -> dict:
    from .stiri_miscari import lideri
    return lideri(simboluri)


def _prima_limita(a_ms: int) -> int:
    """Prima limită de bară orară ≥ a_ms."""
    return int(-(-int(a_ms) // H_MS) * H_MS)


class _Serii:
    """Randamentele orare ale pieței și ale liderului ei, pe limitele de bară (ts = ora de închidere a barei)."""

    def __init__(self, cd: pd.DataFrame):
        P = cd.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last")
        P = P.reindex(np.arange(int(P.index.min()), int(P.index.max()) + H_MS, H_MS))
        R = np.log(P.where(P > 0)).diff()
        # randamentul barei care se deschide la ts se încheie la ts + 1 h: indexăm după închidere
        R.index = R.index + H_MS
        self.t = R.index.to_numpy(np.int64)
        self.R = {c: R[c].to_numpy(float) for c in R.columns}
        self.t0 = int(self.t[0]) if len(self.t) else 0

    def poz(self, b_ms: int) -> int:
        """Indicele limitei b (randamentul de pe poziția i acoperă (t[i] − 1 h, t[i]])."""
        return int((int(b_ms) - self.t0) // H_MS)

    def ar(self, sym: str, lider: str, b0: int):
        """(ferestrele CAR, σ orar, β) pentru limita b0; None dacă lipsesc date."""
        r = self.R.get(sym)
        if r is None:
            return None
        rl = self.R.get(lider) if lider and lider != sym else None
        i0 = self.poz(b0)
        a_min = min(a for a, _ in FERESTRE.values())
        b_max = max(b for _, b in FERESTRE.values())
        if i0 + a_min < 1 or i0 + b_max >= len(r):
            return None
        sfarsit_est = i0 + a_min  # estimarea se încheie înainte de toate ferestrele
        est = slice(max(0, sfarsit_est - BARE_SIGMA + 1), sfarsit_est + 1)
        x = r[est]
        if rl is not None:
            y = rl[est]
            ok = np.isfinite(x) & np.isfinite(y)
            if ok.sum() < MIN_BARE_SIGMA:
                return None
            xb, yb = x[ok][-BARE_BETA:], y[ok][-BARE_BETA:]
            if len(xb) < MIN_BARE_BETA or np.var(yb) <= 0:
                return None
            beta = float(np.cov(xb, yb)[0, 1] / np.var(yb, ddof=1))
            prop = x[ok] - beta * y[ok]
        else:
            ok = np.isfinite(x)
            if ok.sum() < MIN_BARE_SIGMA:
                return None
            beta, prop = 0.0, x[ok]
        sd = float(np.std(prop, ddof=1))
        if not sd > 0:
            return None
        out = {}
        for nume, (a, b) in FERESTRE.items():
            # ore (a, b] față de b0 = randamentele de pe pozițiile i0 + a + 1 … i0 + b
            s = slice(i0 + a + 1, i0 + b + 1)
            xa = r[s]
            ya = rl[s] if rl is not None else np.zeros(b - a)
            if not (np.isfinite(xa).all() and np.isfinite(ya).all()):
                return None
            car = float(np.sum(xa - beta * ya))
            out[nume] = car
            out["z_" + nume] = car / (sd * np.sqrt(b - a))
        out["sd"] = sd
        out["beta"] = beta
        return out


def evenimente(news: pd.DataFrame, piete: set) -> pd.DataFrame:
    """Prima știre din fiecare poveste, pe fiecare piață legată (fără MACRO)."""
    from .stiri_poveste import povesti
    if news.empty:
        return pd.DataFrame(columns=["id", "avail_ts", "title", "source", "category", "symbol", "pov", "live"])
    n = news.sort_values(["avail_ts", "id"]).reset_index(drop=True)
    n["pov"] = povesti(n["id"].tolist(), n["avail_ts"].tolist(), n["title"].tolist(), n["symbols"].tolist())
    rows, vazut = [], set()
    for r in n.itertuples(index=False):
        for s in str(r.symbols or "").split(","):
            if not s or s == "MACRO" or s not in piete or (r.pov, s) in vazut:
                continue
            vazut.add((r.pov, s))
            live = "received_ts" in n.columns and int(r.avail_ts) == int(r.received_ts or 0)
            rows.append((r.id, int(r.avail_ts), r.title, r.source, r.category, s, r.pov, live))
    return pd.DataFrame(rows, columns=["id", "avail_ts", "title", "source", "category", "symbol", "pov", "live"])


def _momente_cu_stire(news: pd.DataFrame) -> dict:
    out = {}
    for t, syms in news[["avail_ts", "symbols"]].itertuples(index=False):
        for s in str(syms or "").split(","):
            if s and s != "MACRO":
                out.setdefault(s, []).append(int(t))
    return {s: np.sort(np.asarray(v, np.int64)) for s, v in out.items()}


def _liniste(tt: np.ndarray, b: int) -> bool:
    """Nicio știre a pieței în (b − 12 h, b + 7 h]."""
    if tt is None or not len(tt):
        return True
    a, z = b - LINISTE_INAINTE_H * H_MS, b + max(x for _, x in FERESTRE.values()) * H_MS
    i = np.searchsorted(tt, a, side="right")
    return not (i < len(tt) and tt[i] <= z)


def masura(store, now_ms: int = None, zile: int = 14, clase: dict = None, vol_min: float = VOL_MIN) -> dict:
    """Evenimentele din ultimele `zile` zile cu reacția maturizată (b0 + 7 h ≤ acum), fiecare cu controalele ei."""
    from .stiri_miscari import e_comentariu
    from .stiri_ton import ton
    now_ms = int(now_ms or time.time() * 1000)
    t_ev = now_ms - zile * 24 * H_MS
    t_c = t_ev - (ZILE_CONTROL * 24 + BARE_SIGMA + 16) * H_MS
    cd = store.df("SELECT symbol, ts, c FROM candles WHERE ts >= ? AND ts <= ?", (t_c, now_ms))
    if cd.empty:
        return {"evenimente": 0}
    S = _Serii(cd)
    piete = set(cd["symbol"].unique())
    if vol_min and vol_min > 0:
        try:
            v = store.df("SELECT symbol, vol24 FROM inregistrari WHERE ts = (SELECT MAX(ts) FROM inregistrari)")
            if not v.empty:
                vol = dict(zip(v["symbol"], v["vol24"].fillna(0)))
                piete = {s for s in piete if vol.get(s, 0.0) >= vol_min}
        except Exception:
            pass
    clase = dict(clase or {})
    for s in piete:
        clase.setdefault(s, _clasa(s))
    lider = _lideri(sorted(set(cd["symbol"].unique())))
    news = store.df("SELECT id, avail_ts, received_ts, title, source, category, symbols FROM news "
                    "WHERE avail_ts > ? AND avail_ts <= ? "
                    "ORDER BY avail_ts, id", (t_ev - (ZILE_CONTROL + 2) * 24 * H_MS, now_ms))
    momente = _momente_cu_stire(news)
    ev = evenimente(news[news["avail_ts"] > t_ev - 24 * H_MS], piete)
    ev = ev[ev["avail_ts"] > t_ev]
    rows, ctl = [], []
    for e in ev.itertuples(index=False):
        b0 = _prima_limita(e.avail_ts)
        if b0 + 7 * H_MS > now_ms:
            continue
        L = lider.get(clase.get(e.symbol, "crypto"))
        x = S.ar(e.symbol, L, b0)
        if x is None:
            continue
        tn = float(ton(e.title or ""))
        rows.append({"id": e.id, "simbol": e.symbol, "b0": b0, "titlu": e.title, "sursa": e.source,
                     "live": bool(e.live),
                     "categorie": e.category or "altele", "clasa": clase.get(e.symbol, "crypto"), "ton": tn,
                     "comentariu": bool(e_comentariu(e.title or "")), **x})
        tt = momente.get(e.symbol)
        for d in list(range(-ZILE_CONTROL, 0)) + list(range(1, ZILE_CONTROL + 1)):
            b = b0 - d * 24 * H_MS
            if b + 7 * H_MS > now_ms or not _liniste(tt, b):
                continue
            y = S.ar(e.symbol, L, b)
            if y is not None:
                ctl.append({"id": e.id, "simbol": e.symbol, "b0": b, **y})
    E = pd.DataFrame(rows)
    C = pd.DataFrame(ctl)
    return {"de_la": t_ev, "pana_la": now_ms, "zile": zile, "piete": len(piete), "E": E, "C": C}


def _stat(x) -> dict:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if not len(x):
        return {"n": 0}
    se = float(np.std(x, ddof=1) / np.sqrt(len(x))) if len(x) > 1 else None
    return {"n": int(len(x)), "medie": round(float(np.mean(x)), 3), "se": None if se is None else round(se, 3)}


def rezumat(E: pd.DataFrame, C: pd.DataFrame) -> dict:
    """Pe fiecare fereastră: |z| mediu și procentul |z| > 2 la evenimente față de controale; tonul față de reacție."""
    if E is None or E.empty:
        return {"evenimente": 0}
    out = {"evenimente": int(len(E)), "povesti": int(E["id"].nunique()), "piete": int(E["simbol"].nunique()),
           "controale": int(len(C)), "ferestre": {}}
    for f in FERESTRE:
        ze, zc = E["z_" + f].abs(), (C["z_" + f].abs() if len(C) else pd.Series(dtype=float))
        d = {"z_abs_ev": round(float(ze.mean()), 3), "z_abs_ctl": None if zc.empty else round(float(zc.mean()), 3),
             "peste2_ev_pct": round(100.0 * float((ze > 2).mean()), 1),
             "peste2_ctl_pct": None if zc.empty else round(100.0 * float((zc > 2).mean()), 1)}
        d["raport"] = None if not d["z_abs_ctl"] else round(d["z_abs_ev"] / d["z_abs_ctl"], 2)
        T = E[E["ton"] != 0]
        if len(T):
            semn = np.sign(T["ton"].to_numpy())
            car = T[f].to_numpy()
            d["ton_n"] = int(len(T))
            d["ton_acord_pct"] = round(100.0 * float(np.mean(np.sign(car) == semn)), 1)
            d["pe_sensul_tonului_pb"] = _stat(1e4 * semn * car)
        out["ferestre"][f] = d
    def peste2(g, c):
        return {f: [round(100.0 * float((g["z_" + f].abs() > 2).mean()), 1),
                    None if c.empty else round(100.0 * float((c["z_" + f].abs() > 2).mean()), 1)] for f in FERESTRE}
    # citite pe loc (first_seen = ora citirii) față de arhivă (prima citire după pornire: publicare + 15 min)
    out["peste2_ev_ctl_pct"] = {}
    for nume, g in (("live", E[E["live"]]), ("arhiva", E[~E["live"]])):
        c = C[C["id"].isin(set(g["id"]))] if len(C) else C
        out["peste2_ev_ctl_pct"][nume] = {"n": int(len(g)), **(peste2(g, c) if len(g) else {})}
    # volatilitatea de după știre peste gruparea volatilității: numai când orele dinainte și bara sosirii erau liniștite
    q = E[(E["z_inainte"].abs() < 1) & (E["z_sosire"].abs() < 1)]
    qc = C[(C["z_inainte"].abs() < 1) & (C["z_sosire"].abs() < 1)] if len(C) else C
    out["dupa_liniste"] = {"n": int(len(q)), "n_ctl": int(len(qc)),
                           **({k: v for k, v in peste2(q, qc).items() if k in ("h1", "h1_7", "h0_6")} if len(q) else {})}
    T = E[E["ton"] != 0]
    out["dupa_miscare_pct"] = None if T.empty else round(
        100.0 * float(((T["z_inainte"].abs() > 2) & (np.sign(T["inainte"]) == np.sign(T["ton"]))).mean()), 1)
    pe_cat = []
    for (cat, com), g in E.groupby(["categorie", "comentariu"]):
        t = g[g["ton"] != 0]
        pe_cat.append({"categorie": cat, "tip": "comentariu" if com else "eveniment", "n": int(len(g)),
                       "descriptiv": bool(len(g) < MIN_PE_CATEGORIE),
                       "z_abs_sosire": round(float(g["z_sosire"].abs().mean()), 2),
                       "z_abs_h1_7": round(float(g["z_h1_7"].abs().mean()), 2),
                       "ton_n": int(len(t)),
                       "pe_sensul_tonului_h0_6_pb": _stat(1e4 * np.sign(t["ton"]) * t["h0_6"]) if len(t) else {"n": 0}})
    out["pe_categorie"] = sorted(pe_cat, key=lambda r: -r["n"])
    return out


def raport(store, now_ms: int = None, zile: int = 14, clase: dict = None, vol_min: float = VOL_MIN,
           cache: bool = True) -> dict:
    """Rezumatul B15 plus cele mai recente 40 de evenimente (cu reacția lor), pentru panou."""
    t_calc = time.time()
    now_ms = int(now_ms or time.time() * 1000)
    cheie = (now_ms // (CACHE_S * 1000) if cache else now_ms, zile, vol_min)
    if cache and cheie in _cache:
        return _cache[cheie]
    m = masura(store, now_ms, zile, clase, vol_min)
    E, C = m.get("E"), m.get("C")
    rez = rezumat(E, C if C is not None else pd.DataFrame())
    ult = []
    if E is not None and not E.empty:
        for r in E.sort_values("b0", ascending=False).head(40).itertuples(index=False):
            ult.append({"simbol": r.simbol, "b0": int(r.b0), "titlu": r.titlu, "sursa": r.sursa,
                        "categorie": r.categorie, "tip": "comentariu" if r.comentariu else "eveniment",
                        "ton": round(float(r.ton), 2),
                        **{f"{k}_pb": round(1e4 * float(getattr(r, k)), 1) for k in FERESTRE},
                        **{f"z_{k}": round(float(getattr(r, "z_" + k)), 2) for k in FERESTRE}})
    out = {"zile": zile, "de_la": m.get("de_la"), "pana_la": now_ms, "piete": m.get("piete", 0), "vol_min": vol_min,
           "ferestre_ore": {k: list(v) for k, v in FERESTRE.items()}, "rezumat": rez, "ultimele": ult,
           "calcul_s": round(time.time() - t_calc, 2)}
    if cache:
        _cache.clear()
        _cache[cheie] = out
    return out
