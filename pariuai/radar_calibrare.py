"""[RADAR] Calibrarea în bani a beculețului DEC, în afara eșantionului (lista veche a culoarului: radarul din protocol și
tabelul de probabilitate după costuri; protocol B20 „Radar de confluență și calibrare în bani” și C „Decizie și risc:
E_net LONG și SHORT cu incertitudine”).

Întrebarea: când radarul promite pe o piață E_net = +X pb (DEC), cât a rămas de fapt, după costuri, în cazurile
asemănătoare de DINAINTE, și cât de largă e plaja?

Cazurile = exact cele din `radar_probabilitate.date_cazuri` (prima copie a barei, E_net la decizie cu formula din
cost.scor_economic, rezultatul pe mark − costul real + funding). Fiecare caz dă două perechi (sens, E_net pe sens,
net realizat pe sens): LONG = brut − cost + funding, SHORT = −brut − cost − funding.

Fără viitor (walk-forward): la bara T se folosesc numai perechile MATURE (ts + orizont ≤ T). Pentru fiecare treaptă de E_net
(aceleași trepte ca tabelul de probabilitate) se calculează din trecut media realizată și banda de 80% (percentilele 10 și 90);
apoi cazurile barei T sunt judecate față de banda de atunci. Măsurile în afara eșantionului:
    abaterea promis − realizat pe sensul ales (calibrarea mediei), panta realizat ~ promis estimată numai din trecut,
    acoperirea benzii de 80% (ideal 80%), IC Spearman E_net → net realizat (ordinea), DEC verde: promis față de realizat.
Ce s-a încercat și a picat (rularea 33): înlocuirea E_net cu media treptei din trecut (calibrare pe trepte) strică ordinea
(IC 0,189 → 0,129 pe 19.175 de cazuri pe stație) — deci E_net rămâne valoarea afișată, iar treapta dă numai incertitudinea.

Pe piețele de acum: E_net-ul deciziei (engine.decisions) → treapta → „în trecut, la E_net în treapta asta: realizat m ± ic,
80% din cazuri între p10 și p90 (n)”. Numai citire, influență pe ordine zero."""
import math
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .radar_probabilitate import TREPTE_E, PRAG_PB, date_cazuri

VERSIUNE = "radar-calib-1"
H = 3_600_000
MIN_ANTRENARE = 2000        # perechi (caz × sens) mature înainte de bară, ca banda să fie judecată
MIN_TREAPTA = 30            # sub atâtea perechi în treaptă, banda vine din toate perechile mature
P_JOS, P_SUS = 10.0, 90.0   # banda de 80%
MIN_BLOCURI = 3


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def treapta(e) -> int:
    """Indicele treptei de E_net (pb) în TREPTE_E; -1 = lipsă."""
    e = _r(e, 9)
    if e is None:
        return -1
    for i, (lo, hi, _) in enumerate(TREPTE_E):
        if lo < e <= hi:
            return i
    return -1


def perechi(d: pd.DataFrame) -> pd.DataFrame:
    """Două perechi pe caz: (sens, E_net pe sens, net realizat pe sens), cu momentul maturării (ts + orizont)."""
    if d is None or d.empty:
        return pd.DataFrame(columns=["ts", "symbol", "t_out", "sens", "e", "y", "ales", "tr"])
    brut = d["brut_pb"].to_numpy(float)
    cost = d["cost_real_pb"].to_numpy(float)
    fl = d["fund_long_pb"].to_numpy(float)
    t_out = d["ts"].to_numpy("int64") + d["horizon"].astype("int64").to_numpy() * H
    ales = d["sens"].to_numpy(int)
    L = pd.DataFrame({"ts": d["ts"].to_numpy("int64"), "symbol": d["symbol"].to_numpy(), "t_out": t_out, "sens": 1,
                      "e": d["e_long_pb"].to_numpy(float), "y": brut - cost + fl, "ales": ales == 1})
    S = pd.DataFrame({"ts": d["ts"].to_numpy("int64"), "symbol": d["symbol"].to_numpy(), "t_out": t_out, "sens": -1,
                      "e": d["e_short_pb"].to_numpy(float), "y": -brut - cost - fl, "ales": ales == -1})
    P = pd.concat([L, S], ignore_index=True)
    P = P[np.isfinite(P["e"]) & np.isfinite(P["y"])]
    P["tr"] = [treapta(x) for x in P["e"]]
    return P.reset_index(drop=True)


def _ic_blocuri(v: np.ndarray, ts: np.ndarray, orizont_h: int = 6):
    """Jumătatea intervalului 95% al mediei, grupat pe blocuri de orizont (cazurile din același bloc se suprapun)."""
    n = len(v)
    if n == 0:
        return None, 0
    bloc = ts // (int(orizont_h) * H)
    nb = len(np.unique(bloc))
    if nb < MIN_BLOCURI:
        return None, int(nb)
    dev = pd.Series(v - v.mean())
    s = dev.groupby(bloc).sum()
    return float(1.96 * math.sqrt(float((s ** 2).sum())) / n), int(nb)


def _spearman(a, b):
    a, b = pd.Series(a, dtype=float), pd.Series(b, dtype=float)
    if len(a) < 3 or a.nunique() < 2 or b.nunique() < 2:
        return None
    return float(a.rank().corr(b.rank()))


def harta(P: pd.DataFrame, orizont_h: int = 6) -> list:
    """Treptele din perechile date (toate mature): promis, realizat ± ic, banda p10–p90, n."""
    out = []
    for i, (lo, hi, nm) in enumerate(TREPTE_E):
        g = P[P["tr"] == i]
        y = g["y"].to_numpy(float)
        rand = {"treapta": nm, "i": i, "n": int(len(g)), "promis": None, "realizat": None, "ic95": None, "p10": None,
                "p90": None, "blocuri": 0}
        if len(g):
            ic, nb = _ic_blocuri(y, g["ts"].to_numpy("int64"), orizont_h)
            rand.update({"promis": _r(g["e"].mean()), "realizat": _r(y.mean()), "ic95": _r(ic), "blocuri": nb,
                         "p10": _r(np.percentile(y, P_JOS)), "p90": _r(np.percentile(y, P_SUS))})
        out.append(rand)
    return out


def walk_forward(d: pd.DataFrame, min_antrenare: int = MIN_ANTRENARE, orizont_h: int = 6) -> dict:
    """Banda de 80% și media treptei, calculate la fiecare bară numai din perechile mature înainte de ea; judecate pe
    cazurile barei. Întoarce măsurile în afara eșantionului și rândurile evaluate (pentru control)."""
    P = perechi(d)
    out = {"bare": 0, "cazuri": 0, "perechi": 0, "rand": [], "fara_viitor": True}
    if P.empty:
        return out
    P = P.sort_values(["t_out", "ts", "symbol", "sens"], kind="mergesort").reset_index(drop=True)
    t_out = P["t_out"].to_numpy("int64")
    y_all, tr_all, e_all = P["y"].to_numpy(float), P["tr"].to_numpy(int), P["e"].to_numpy(float)
    bare = np.sort(P["ts"].unique())
    pe_bara = {int(t): g for t, g in P.groupby("ts")}
    rows = []
    for T in bare:
        k = int(np.searchsorted(t_out, int(T), side="right"))      # perechile mature la T (t_out ≤ T)
        if k < min_antrenare:
            continue
        if k and int(t_out[k - 1]) > int(T):
            out["fara_viitor"] = False
        yt, trt = y_all[:k], tr_all[:k]
        tot = (float(np.percentile(yt, P_JOS)), float(np.percentile(yt, P_SUS)), float(yt.mean()))
        benzi = {}
        for i in range(len(TREPTE_E)):
            m = trt == i
            if int(m.sum()) >= MIN_TREAPTA:
                yi = yt[m]
                benzi[i] = (float(np.percentile(yi, P_JOS)), float(np.percentile(yi, P_SUS)), float(yi.mean()), int(m.sum()))
        # panta realizat ~ promis, numai din trecut (OLS pe perechile mature)
        et = e_all[:k]
        vx = float(np.var(et))
        panta = float(np.cov(et, yt, bias=True)[0, 1] / vx) if vx > 0 else None
        g = pe_bara[int(T)]
        for r in g.itertuples(index=False):
            b = benzi.get(int(r.tr))
            lo, hi, med = (b[0], b[1], b[2]) if b else tot
            rows.append((int(T), r.symbol, int(r.sens), bool(r.ales), float(r.e), float(r.y), lo, hi, med,
                         bool(lo <= r.y <= hi), int(k), panta))
    if not rows:
        return out
    R = pd.DataFrame(rows, columns=["ts", "symbol", "sens", "ales", "e", "y", "p10", "p90", "medie_treapta", "in_banda",
                                    "antrenare", "panta"])
    out["rand"] = R
    A = R[R["ales"]]
    out["bare"] = int(A["ts"].nunique())
    out["cazuri"] = int(len(A))
    out["perechi"] = int(len(R))
    if A.empty:
        return out
    ts_a = A["ts"].to_numpy("int64")
    e, y = A["e"].to_numpy(float), A["y"].to_numpy(float)
    ic_y, nb = _ic_blocuri(y, ts_a, orizont_h)
    out["promis"] = _r(e.mean())
    out["realizat"] = _r(y.mean())
    out["realizat_ic95"] = _r(ic_y)
    out["blocuri"] = nb
    out["abatere"] = _r((e - y).mean())                          # promis − realizat (calibrarea mediei)
    out["panta_ultima"] = _r(A["panta"].iloc[-1], 3)
    out["ic_spearman"] = _r(_spearman(e, y), 3)                  # ordinea: E_net la decizie → net realizat
    out["ic_treapta"] = _r(_spearman(A["medie_treapta"].to_numpy(float), y), 3)   # media treptei în locul E_net
    out["acoperire_pct"] = _r(100.0 * float(A["in_banda"].mean()))
    out["acoperire_toate_pct"] = _r(100.0 * float(R["in_banda"].mean()))
    out["latime_banda"] = _r((A["p90"] - A["p10"]).median())
    V = A[A["e"] > PRAG_PB]
    vy = V["y"].to_numpy(float)
    ic_v, nb_v = _ic_blocuri(vy, V["ts"].to_numpy("int64"), orizont_h)
    out["verde"] = {"n": int(len(V)), "promis": _r(V["e"].mean()) if len(V) else None,
                    "realizat": _r(vy.mean()) if len(V) else None, "ic95": _r(ic_v), "blocuri": nb_v,
                    "in_banda_pct": _r(100.0 * float(V["in_banda"].mean())) if len(V) else None}
    return out


def _mii(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def verdict(w: dict) -> str:
    """O frază, cu cifrele: e calibrat E_net în medie, cât de largă e incertitudinea, ce a dat DEC verde."""
    if not w.get("cazuri"):
        return "insuficient: prea puține cazuri mature înaintea barelor judecate"
    ab = w.get("abatere")
    p = [f"în afara eșantionului ({_mii(w['cazuri'])} de cazuri, {w['bare']} de bare): E_net promis {w['promis']:+.1f} → "
         f"realizat {w['realizat']:+.1f} pb (abatere {ab:+.1f} pb"
         + (f", panta din trecut {w['panta_ultima']:.2f}" if w.get("panta_ultima") is not None else "") + ")"]
    if w.get("acoperire_pct") is not None:
        p.append(f"banda de 80% din trecut a cuprins {w['acoperire_pct']:.1f}% din rezultate (lățime mediană "
                 f"{w['latime_banda']:.0f} pb)")
    v = w.get("verde") or {}
    if v.get("n"):
        ic = f" ± {v['ic95']:.1f}" if v.get("ic95") is not None else ""
        p.append(f"DEC verde: promis {v['promis']:+.1f} → realizat {v['realizat']:+.1f}{ic} pb ({v['n']} cazuri)")
    else:
        p.append("DEC n-a fost verde pe niciun caz judecat")
    if w.get("ic_spearman") is not None and w.get("ic_treapta") is not None:
        p.append(f"ordinea E_net → net IC {w['ic_spearman']:+.3f} (media treptei în locul lui E_net: {w['ic_treapta']:+.3f})")
    return "; ".join(p)


def piete_acum(decizii: pd.DataFrame, harta_acum: list) -> dict:
    """Pe fiecare piață de acum: E_net LONG / SHORT (din decizia motorului), sensul mai bun și banda treptei lui."""
    out = {}
    if decizii is None or len(decizii) == 0 or "symbol" not in decizii:
        return out
    T = {r["i"]: r for r in harta_acum}
    for r in decizii.itertuples(index=False):
        eL, eS = _r(getattr(r, "e_long_pb", None)), _r(getattr(r, "e_short_pb", None))
        if eL is None and eS is None:
            continue
        sens = 1 if (eS is None or (eL is not None and eL >= eS)) else -1
        eb = eL if sens > 0 else eS
        t = T.get(treapta(eb)) or {}
        out[str(r.symbol)] = {"e_long": eL, "e_short": eS, "sens": sens, "e_best": eb, "treapta": t.get("treapta"),
                              "n": t.get("n", 0), "realizat": t.get("realizat"), "ic95": t.get("ic95"),
                              "p10": t.get("p10"), "p90": t.get("p90")}
    return out


class _Ro:
    """Conexiune numai-citire cu interfața `df` a lui Store (pentru `date_cazuri`)."""

    def __init__(self, db):
        p = Path(db)
        if not p.exists():
            raise FileNotFoundError(str(p))
        self.con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)

    def df(self, sql, params=()):
        return pd.read_sql_query(sql, self.con, params=params)

    def close(self):
        try:
            self.con.close()
        except Exception:
            pass


def control_db(con, d: pd.DataFrame, rez: dict, now_ms: int, zile: int, esantion: int = 8) -> dict:
    """DB = API pe alt drum: numărul de cazuri și de bare refăcut în SQL; treptele renumărate rând cu rând în Python;
    banda și acoperirea refăcute de la zero (bucle, percentila liniară scrisă de mână) pe un eșantion de bare; „fără viitor”."""
    ver = []

    def v(nume, api, db, tol=1e-6):
        try:
            ok = (api is None and db is None) or (api is not None and db is not None and abs(float(api) - float(db)) <= tol)
        except Exception:
            ok = api == db
        ver.append({"verificare": nume, "api": api, "db": db, "ok": bool(ok)})

    t0 = int(now_ms) - int(zile) * 86_400_000
    q = ("SELECT COUNT(*), COUNT(DISTINCT p.ts) FROM predictions p "
         "JOIN (SELECT MIN(id) AS id FROM predictions WHERE evaluated=1 AND voice='ansamblu' AND ts >= ? GROUP BY ts, symbol) f "
         "ON f.id = p.id JOIN inregistrari i ON i.ts = p.ts AND i.symbol = p.symbol "
         "WHERE p.realized IS NOT NULL AND p.realized != 0 AND p.ts + p.horizon * 3600000 <= ? "
         "AND i.spread IS NOT NULL AND i.spread >= 0")
    n_db, b_db = con.execute(q, (t0, int(now_ms))).fetchone()
    v("cazuri (SQL)", rez.get("n_cazuri"), int(n_db or 0), 0)
    v("bare cu cazuri (SQL)", rez.get("n_bare"), int(b_db or 0), 0)
    # treptele, rând cu rând (if-uri, fără pandas): n și media realizată pe fiecare sens
    n = [0] * len(TREPTE_E)
    s = [0.0] * len(TREPTE_E)
    for r in d.itertuples(index=False):
        b, c, f = float(r.brut_pb), float(r.cost_real_pb), float(r.fund_long_pb)
        for e, y in ((float(r.e_long_pb), b - c + f), (float(r.e_short_pb), -b - c - f)):
            if not (math.isfinite(e) and math.isfinite(y)):
                continue
            for i, (lo, hi, _) in enumerate(TREPTE_E):
                if lo < e <= hi:
                    n[i] += 1
                    s[i] += y
                    break
    for t in rez.get("trepte") or []:
        i = t["i"]
        v(f"treapta {t['treapta']}: n", t["n"], n[i], 0)
        if n[i]:
            v(f"treapta {t['treapta']}: realizat", t["realizat"], round(s[i] / n[i], 1), 0.051)
    # banda refăcută de la zero pe un eșantion de bare (inclusiv prima și ultima judecată)
    W = rez.get("_wf") or {}
    R = W.get("rand")
    if isinstance(R, pd.DataFrame) and len(R):
        bare = sorted(R["ts"].unique())
        idx = sorted(set([0, len(bare) - 1] + list(np.linspace(0, len(bare) - 1, min(esantion, len(bare))).astype(int))))
        pairs = []
        for r in d.itertuples(index=False):
            b, c, f = float(r.brut_pb), float(r.cost_real_pb), float(r.fund_long_pb)
            to = int(r.ts) + int(r.horizon) * H
            pairs.append((to, int(r.ts), float(r.e_long_pb), b - c + f, int(r.sens) == 1))
            pairs.append((to, int(r.ts), float(r.e_short_pb), -b - c - f, int(r.sens) == -1))

        def pct(xs, p):
            xs = sorted(xs)
            if not xs:
                return None
            k = (len(xs) - 1) * p / 100.0
            f0 = math.floor(k)
            c0 = min(f0 + 1, len(xs) - 1)
            return xs[f0] + (xs[c0] - xs[f0]) * (k - f0)

        in_api, in_db, k_api, k_db = 0, 0, 0, 0
        for j in idx:
            T = int(bare[j])
            mat = [(e, y) for (to, ts, e, y, al) in pairs if to <= T and math.isfinite(e) and math.isfinite(y)]
            k_db += len(mat)
            k_api += int(R.loc[R["ts"] == T, "antrenare"].iloc[0])
            pe_tr = {}
            for e, y in mat:
                pe_tr.setdefault(treapta(e), []).append(y)
            toti = [y for _, y in mat]
            banda_toti = (pct(toti, P_JOS), pct(toti, P_SUS))
            benzi = {i: (pct(ys, P_JOS), pct(ys, P_SUS)) for i, ys in pe_tr.items() if len(ys) >= MIN_TREAPTA}
            for (to, ts, e, y, al) in pairs:
                if ts != T or not al or not (math.isfinite(e) and math.isfinite(y)):
                    continue
                lo, hi = benzi.get(treapta(e), banda_toti)
                in_db += int(lo <= y <= hi)
            g = R[(R["ts"] == T) & R["ales"]]
            in_api += int(g["in_banda"].sum())
        v(f"acoperirea benzii pe {len(idx)} bare (refăcută)", in_api, in_db, 0)
        v(f"fără viitor: perechile mature la bară (ts + orizont ≤ T), {len(idx)} bare", k_api, k_db, 0)
    v("fără viitor (walk-forward)", 1, int(bool(W.get("fara_viitor", True))), 0)
    return {"verificari": ver, "ok": sum(1 for x in ver if x["ok"]), "total": len(ver)}


def calibrare_db(db, decizii: pd.DataFrame = None, now_ms: int = None, zile: int = 30, control: bool = True,
                 min_antrenare: int = MIN_ANTRENARE) -> dict:
    """/api/radar/calibrare: harta de acum (toate perechile mature), măsurile în afara eșantionului, piețele de acum și
    controlul DB = API. Numai citire."""
    t0 = time.time()
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    S = _Ro(db)
    try:
        d = date_cazuri(S, now_ms, zile)
        out = {"versiune": VERSIUNE, "zile": int(zile), "acum": now_ms, "n_cazuri": int(len(d)), "n_bare": 0,
               "prag_pb": PRAG_PB, "banda_pct": [P_JOS, P_SUS], "min_antrenare": int(min_antrenare)}
        if d.empty:
            out.update({"trepte": [], "oos": {"cazuri": 0}, "verdict": "insuficient: nicio bară verificată", "piete": {}})
            return out
        orz = int(pd.to_numeric(d["horizon"], errors="coerce").median())
        out["n_bare"] = int(d["ts"].nunique())
        out["de_la"], out["pana_la"], out["orizont_h"] = int(d["ts"].min()), int(d["ts"].max()), orz
        P = perechi(d)
        out["n_perechi"] = int(len(P))
        out["trepte"] = harta(P, orz)
        w = walk_forward(d, min_antrenare, orz)
        out["oos"] = {k: v for k, v in w.items() if k != "rand"}
        out["verdict"] = verdict(w)
        out["piete"] = piete_acum(decizii, out["trepte"])
        if control:
            out["_wf"] = w
            try:
                out["control"] = control_db(S.con, d, out, now_ms, zile)
            except Exception as e:  # noqa: BLE001 — controlul nu strică răspunsul
                out["control"] = {"eroare": str(e)[:200], "ok": 0, "total": 0, "verificari": []}
            out.pop("_wf", None)
        out["durata_s"] = _r(time.time() - t0, 2)
        return out
    finally:
        S.close()
