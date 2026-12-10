"""[LAB] Prima măsurătoare a protocolului: oportunitățile pereche (PROTOCOL D, „Citirea rezultatului”).

„Prima măsurătoare se face asupra oportunităților pereche pentru a izola mecanismul. A doua se face pe simularea cu
capital, hedge, stopuri și un jurnal unic de fills pentru fiecare cont.” Până acum laboratorul avea doar a doua: fiecare
braț față de un braț aleator SEPARAT (alte bare, alte piețe, alt număr de tranzacții). Diferența dintre două conturi
independente poartă tot zgomotul pieței: pe U3 Top 2 față de U3 aleator, ±42,9 pb pe 56 + 56 de tranzacții.

Aici fiecare intrare a unui braț (piață, latură, bara deciziei) primește geamănul ei din motorul de scenarii M3
(`lab_scenarii`: aceeași piață și bară, pe mijlocul cotației, după toate costurile, la orizontul brațului, fără stop) și
se compară cu ALEATORUL DE PE ACEEAȘI BARĂ, din universul pe care brațul avea voie să-l aleagă în acea bară:
  - selecția = geamănul − media universului pe aceeași latură (alegerea pieței; direcția pieței se anulează);
  - față de aleator = geamănul − media universului pe ambele laturi (piața și latura la întâmplare, ca U3 aleator);
  - percentila: media brațului între mediile a R alegeri aleatoare (piață și latură) din aceleași bare și universuri;
  - eroarea standard e grupată pe bară (intrările din aceeași bară nu sunt independente);
  - LONG și SHORT separat; câte intrări mai așteaptă scenariul (nimic din viitor: un scenariu există numai după ce
    cotația de la ts + h a sosit).
Universul fiecărei bare se scrie de laborator în `lab_univers` (append-only): „lichid” (U1/U3 și brațele de pe fluxul
producției: spread < 1%, volum 24 h ≥ 250k USD, E_net cunoscut, fără BTC), „d2” (cele 40 de altcoins ale coșurilor
relative) și „1m” (piețele rețelei la minut, M8). Pentru barele de dinainte de tabel: piețele cu spread < 1% din
scenarii, marcate „univers aproximat”.
Orizontul: 1 h pentru brațele rebalansate în fiecare oră (M8 la minut, controlul și comparatorul lor), 24 h pentru
celulele D1 cu ieșire fixă 24 h, altfel 6 h (orizontul deciziei).
Doar raport: nu decide nimic, nu schimbă nicio tranzacție, limită sau poziție de studiu."""
import json
import math

import numpy as np
import pandas as pd

H = 3_600_000
ZILE = 30                     # fereastra raportului: intrările din ultimele 30 de zile
LICHID_SP = 0.01              # universul aproximat (bare fără `lab_univers`): spread sub 1% la intrare
SAMANTA = 20261207            # aceeași sămânță ca controalele aleatoare ale laboratorului
EFECT_PB = 20.0               # efectul de planificare: câte intrări / zile până la un verdict la 20 pb pe intrare
Z_PUTERE = 1.645 + 0.842      # unilateral 5%, putere 80% (protocol C, „Câte date?”)
SCHEMA_UNIVERS = ("CREATE TABLE IF NOT EXISTS lab_univers (ts INTEGER, univ TEXT, simboluri TEXT, "
                  "PRIMARY KEY (ts, univ)) WITHOUT ROWID")


def asigura(store):
    store.execute(SCHEMA_UNIVERS)


def salveaza_univers(store, ts: int, universuri: dict) -> int:
    """Universurile barei ts: {"lichid": [...], "d2": [...], "1m": [...]}. INSERT OR IGNORE: prima scriere rămâne."""
    rows = [(int(ts), str(u), json.dumps(sorted(str(s) for s in v), ensure_ascii=False))
            for u, v in (universuri or {}).items() if v is not None and len(v)]
    if rows:
        store.executemany("INSERT OR IGNORE INTO lab_univers VALUES (?,?,?)", rows)
    return len(rows)


def orizont_brat(P: dict) -> int:
    """Orizontul deciziei brațului, în bare: 1 (rebalansare în fiecare oră), 24 (D1 ieșire fixă 24 h) sau 6."""
    P = P or {}
    if P.get("ore") == "toate":
        return 1
    if P.get("tip") != "relativ" and P.get("iesire_fixa") and int(P.get("tinere", 6) or 6) >= 24:
        return 24
    return 6


def univers_brat(P: dict) -> str:
    P = P or {}
    if P.get("univ") == "1m":
        return "1m"
    return "d2" if P.get("tip") == "relativ" else "lichid"


def _r(x, nd=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


def se_grupat(x, grup) -> float:
    """Eroarea standard a mediei, grupată pe bară (sumele abaterilor pe grup), cu corecția k/(k−1)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        return float("nan")
    g = pd.Series(x - x.mean()).groupby(np.asarray(grup)).sum().to_numpy(float)
    k = len(g)
    if k < 2:
        return float("nan")
    return float(math.sqrt(float((g ** 2).sum()) * k / (k - 1)) / n)


def intrari(store, state: dict, de_la: int) -> pd.DataFrame:
    """Toate intrările brațelor de la `de_la`: tranzacțiile închise (`lab_tranzactii`) și pozițiile încă deschise."""
    t = store.df("SELECT strategie, symbol, side, t0 FROM lab_tranzactii WHERE t0 >= ?", (int(de_la),))
    rows = [(sid, sym, int(p.get("side", 0)), int(p.get("t0", 0)))
            for sid, acc in (state or {}).items() for sym, p in ((acc or {}).get("pos") or {}).items()
            if int(p.get("t0", 0) or 0) >= int(de_la)]
    if rows:
        t = pd.concat([t, pd.DataFrame(rows, columns=["strategie", "symbol", "side", "t0"])], ignore_index=True)
    if t.empty:
        return pd.DataFrame(columns=["strategie", "symbol", "side", "t0"])
    t = t.assign(side=pd.to_numeric(t["side"], errors="coerce").fillna(0).astype(int),
                 t0=pd.to_numeric(t["t0"], errors="coerce").fillna(0).astype("int64"))
    return t[t["side"] != 0].drop_duplicates(["strategie", "symbol", "side", "t0"]).reset_index(drop=True)


def masoara(intr: pd.DataFrame, scen: pd.DataFrame, univ: dict, ore: dict, universuri: dict,
            replici: int = 1000, samanta: int = SAMANTA) -> dict:
    """Funcția pură. intr: strategie, symbol, side, t0. scen: ts, symbol, h, sp0, net_long_pb, net_short_pb.
    univ: {(ts, nume): set(simboluri)} din `lab_univers`. ore / universuri: {braț: h} / {braț: nume univers}.
    → {braț: raport}. O intrare fără scenariu maturat la (t0, piață, h) e „în așteptare”."""
    out = {}
    if intr is None or intr.empty:
        return out
    sc = scen if scen is not None else pd.DataFrame(columns=["ts", "symbol", "h", "sp0", "net_long_pb", "net_short_pb"])
    sc = sc.assign(ts=pd.to_numeric(sc["ts"], errors="coerce").astype("int64"),
                   h=pd.to_numeric(sc["h"], errors="coerce").astype(int))
    bare_sc = {(int(a), int(b)) for a, b in sc[["ts", "h"]].drop_duplicates().itertuples(index=False)}
    idx = sc.set_index(["ts", "h"]).sort_index() if len(sc) else None
    cache = {}

    def baza(ts, h, u):
        """Universul barei: piețele cu scenariu la (ts, h), din universul brațului; (LONG, SHORT, aproximat)."""
        k = (ts, h, u)
        if k in cache:
            return cache[k]
        if idx is None or (ts, h) not in bare_sc:
            cache[k] = None
            return None
        g = idx.loc[[(ts, h)]]
        mem = univ.get((ts, u))
        aprox = mem is None
        g = g[g["sp0"].astype(float) < LICHID_SP] if aprox else g[g["symbol"].isin(mem)]
        if len(g) < 2:
            cache[k] = None
            return None
        cache[k] = (pd.to_numeric(g["net_long_pb"], errors="coerce").to_numpy(float),
                    pd.to_numeric(g["net_short_pb"], errors="coerce").to_numpy(float), aprox)
        return cache[k]

    tw = intr.assign(h=intr["strategie"].map(lambda s: int(ore.get(s, 6))))
    m = tw.merge(sc[["ts", "symbol", "h", "net_long_pb", "net_short_pb"]], left_on=["t0", "symbol", "h"],
                 right_on=["ts", "symbol", "h"], how="left")
    m["geaman"] = np.where(m["side"] > 0, m["net_long_pb"], m["net_short_pb"]).astype(float)
    rng_root = np.random.default_rng(samanta)
    for sid, g in m.groupby("strategie", sort=True):
        u = universuri.get(sid, "lichid")
        n_tot = len(g)
        rows = []
        for r in g.itertuples(index=False):
            if not np.isfinite(r.geaman):
                continue
            b = baza(int(r.t0), int(r.h), u)
            if b is None:
                continue
            bl, bs, aprox = b
            rows.append((int(r.t0), int(r.side), float(r.geaman), float(np.nanmean(bl)), float(np.nanmean(bs)),
                         bool(aprox), bl, bs))
        rez = {"h": int(ore.get(sid, 6)), "univers": u, "intrari": int(n_tot), "maturate": len(rows),
               "in_asteptare": int(n_tot - len(rows))}
        if not rows:
            out[sid] = rez
            continue
        t0 = np.array([x[0] for x in rows], dtype="int64")
        side = np.array([x[1] for x in rows], dtype=int)
        gm = np.array([x[2] for x in rows], dtype=float)
        bl = np.array([x[3] for x in rows], dtype=float)
        bs = np.array([x[4] for x in rows], dtype=float)
        sel = gm - np.where(side > 0, bl, bs)          # alegerea pieței, la aceeași latură și bară
        fa = gm - (bl + bs) / 2                        # față de piață și latură la întâmplare, pe aceeași bară
        n = len(rows)
        se_s, se_f = se_grupat(sel, t0), se_grupat(fa, t0)
        rez.update({"bare": int(len(np.unique(t0))), "univers_aproximat": int(sum(x[5] for x in rows)),
                    "pb_geaman": _r(gm.mean()), "pb_aleator": _r(((bl + bs) / 2).mean()),
                    "selectie_pb": _r(sel.mean()), "selectie_se": _r(se_s),
                    "selectie_t": _r(sel.mean() / se_s, 2) if se_s and se_s > 0 else None,
                    "fata_aleator_pb": _r(fa.mean()), "fata_aleator_se": _r(se_f),
                    "fata_aleator_t": _r(fa.mean() / se_f, 2) if se_f and se_f > 0 else None})
        for nume, msk in (("long", side > 0), ("short", side < 0)):
            k = int(msk.sum())
            if k:
                se_k = se_grupat(sel[msk], t0[msk])
                rez[nume] = {"n": k, "pb_geaman": _r(gm[msk].mean()), "selectie_pb": _r(sel[msk].mean()),
                             "selectie_t": _r(sel[msk].mean() / se_k, 2) if se_k and se_k > 0 else None}
        # percentila față de aleator: R alegeri (piață și latură la întâmplare) din ACELEAȘI bare și universuri
        if n >= 5:
            reps = int(max(200, min(int(replici), 2_000_000 // n)))
            rng = np.random.default_rng([samanta, int(rng_root.integers(1 << 30)), n])
            sim = np.zeros(reps)
            for x in rows:
                vl, vs = x[6], x[7]
                j = rng.integers(0, len(vl), size=reps)
                lat = rng.random(reps) < 0.5
                sim += np.where(lat, vl[j], vs[j])
            sim /= n
            sim = sim[np.isfinite(sim)]
            if len(sim):
                rez["percentila_aleator"] = _r(float((sim < gm.mean()).mean() * 100), 1)
        # câte intrări (și zile, la ritmul brațului) până la un verdict la EFECT_PB, putere 80%
        if n >= 5 and se_f and se_f > 0:
            sd = se_f * math.sqrt(n)
            nec = int(math.ceil((Z_PUTERE * sd / EFECT_PB) ** 2))
            zile = max((int(g["t0"].max()) - int(g["t0"].min())) / 86_400_000, 1.0)
            rata = n_tot / zile
            rez["intrari_pt_verdict"] = nec
            rez["zile_pt_verdict"] = _r(nec / rata, 1) if rata > 0 else None
        out[sid] = rez
    return out


def raport(store, state: dict, parametri: dict, acum_ms: int, zile: int = ZILE) -> dict:
    """Raportul pe toate brațele: citește intrările, scenariile maturate și universurile; apoi `masoara`."""
    de_la = int(acum_ms) - int(zile) * 86_400_000
    intr = intrari(store, state, de_la)
    intr = intr[intr["strategie"].isin(list(parametri))] if parametri else intr
    if intr.empty:
        return {"brate": {}, "intrari": 0}
    ore = {sid: orizont_brat(P) for sid, P in parametri.items()}
    unv = {sid: univers_brat(P) for sid, P in parametri.items()}
    hs = sorted({int(ore.get(s, 6)) for s in intr["strategie"].unique()})
    t_min = int(intr["t0"].min())
    q = ",".join("?" * len(hs))
    try:
        sc = store.df(f"SELECT ts, symbol, h, sp0, net_long_pb, net_short_pb FROM lab_scenarii "
                      f"WHERE h IN ({q}) AND ts >= ?", (*hs, t_min))
    except Exception:  # fără motorul de scenarii (prima pornire, teste vechi): totul e „în așteptare”
        sc = pd.DataFrame(columns=["ts", "symbol", "h", "sp0", "net_long_pb", "net_short_pb"])
    sc = sc[sc["ts"].isin(intr["t0"].unique())] if len(sc) else sc
    univ = {}
    try:
        for ts, u, s in store.query("SELECT ts, univ, simboluri FROM lab_univers WHERE ts >= ?", (t_min,)):
            try:
                univ[(int(ts), str(u))] = set(json.loads(s or "[]"))
            except (TypeError, ValueError):
                continue
    except Exception:
        pass
    brate = masoara(intr, sc, univ, ore, unv)
    mat = [b for b in brate.values() if b.get("maturate")]
    return {"brate": brate, "intrari": int(len(intr)), "maturate": int(sum(b.get("maturate", 0) for b in brate.values())),
            "brate_cu_date": len(mat), "efect_planificare_pb": EFECT_PB,
            "ultima_bara_maturata": int(sc["ts"].max()) if len(sc) else None,
            "metoda": "geamănul M3 (mijloc, după costuri, orizontul brațului, fără stop) față de aleatorul de pe "
                      "aceeași bară, din universul brațului; SE grupată pe bară"}
