"""[LAB] M3 (mandatul „Generația următoare”, Cosmin 9.12.2026 19:13): motorul de scenarii virtuale.

Pentru FIECARE piață cu cotație și FIECARE bară orară, două tranzacții virtuale, LONG și SHORT, pe trei orizonturi
(1 h, 6 h, 24 h), evaluate după toate costurile pe mijlocul cotației, indiferent dacă AI-ul le-a executat sau nu:
  - prețul: mijlocul (bid + ask) / 2 al cotației Kraken din oră în oră (`spread_istoric`), la ts și la ts + h.
    Aceeași convenție ca `brain._fwd_mijloc` (cotația cu marcajul ts ≈ închiderea lumânării ts, momentul deciziei);
  - costul, ca în laborator (`laborator._close`): comision 5 pb pe fiecare latură (pe valoarea umplerii), alunecare 3 pb
    și jumătate din spreadul real la intrare și la ieșire, plus fundingul orar (`funding`, etichetele ts + 1 … ts + h);
  - fără informații din viitor: un scenariu (ts, h) se scrie numai după ce cotația de la ts + h există.
Două tabele permanente (append-only: INSERT OR IGNORE, nimic nu se șterge; aplicația le creează):
  - `lab_scenarii` (ts, symbol, h): spreadul la intrare și la ieșire, fundingul, randamentul brut pe mijloc, netul
    LONG și netul SHORT, în pb pe valoarea intrării;
  - `lab_scenarii_decizie` (ts, symbol): ce știa AI-ul la ts (ansamblul, rangul, rețeaua orară, fiecare voce) și ce a
    executat contul principal în ora barei (latura, învățare sau nu). Predicțiile se șterg după 60 de zile; aici rămân.
De aici învață ponderile și rețelele (`set_invatare`). Nu decide nimic, nu schimbă nicio tranzacție sau limită.
Pe zi: ~178 de piețe × 24 de bare × 3 orizonturi × 2 laturi ≈ 25.600 de scenarii.

[LAB] K0 (rularea 17, 10.12): fotografia deciziei se scrie CHIAR LA BARĂ (`fotografie`, din pasul laboratorului), nu
când sosește cotația Kraken de la ts + 1 h (descărcarea e o dată la ~6 h: ultima bară rămânea în urmă în medie 4,1
bare, până la 10). Compania (`company/orchestration`) și rețeaua de levier pornesc de la acest tabel. Câmpurile încă
necunoscute la bară rămân NULL și se completează o singură dată, când devin cunoscute (nimic nu se suprascrie):
mid0 (mijlocul Kraken al barei), rețeaua orară (scrisă în firul ei orar) și execuția. Execuția barei ts = tranzacțiile
contului principal deschise în [ts + 1 h, ts + 2 h): decizia barei ts se ia la închiderea lumânării ei (ts + 1 h).
Până la rularea 17 se lua [ts, ts + 1 h), adică decizia barei anterioare (o bară mai târziu decât trebuia)."""
import math
import time

import numpy as np
import pandas as pd

H = 3_600_000
ORIZONTURI = (1, 6, 24)
FEE, SLIP = 0.0005, 0.0003          # ca în laborator.py (comision și alunecare pe latură)
SP_MAX = 0.05                       # spread relativ peste 5%: cotație greșită, piața lipsește la bara aceea
RESCAN_ORE = 72                     # cotațiile întârziate (aplicația oprită, descărcarea la 6 h) intră la pașii următori
ZILE_START = 14                     # prima rulare: cel mult 14 zile înapoi, de la prima bară cu predicții
MAX_BARE_PAS = 24 * 4               # cel mult 4 zile de bare noi pe un pas (prima rulare nu blochează bucla)
VOCI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric")
LICHID_SP = 0.01                    # piețe lichide: spread sub 1% la intrare (ca U3 și învățarea)
K_TOP = 2                           # top 2 LONG + ultimele 2 SHORT pe bară, ca R5 / M8
FOTO_ORE = 24                       # K0: barele cu predicții încă fără fotografie, cel mult 24 h înapoi
ACOPERIRE_ORE = 72                  # K0: piețele cu cotație Kraken validă în ultimele 72 h (ca motorul de scenarii)
COMPLETARE_ORE = 72                 # K0: câmpurile NULL (mid0, rețeaua, execuția) se caută cel mult 72 h înapoi

SCHEMA_SCENARII = ("CREATE TABLE IF NOT EXISTS lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, "
                   "fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h)) "
                   "WITHOUT ROWID")
SCHEMA_DECIZIE = ("CREATE TABLE IF NOT EXISTS lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, "
                  "rang REAL, retea REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, "
                  "istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol)) WITHOUT ROWID")
# [M15 §5.2.1] Kronos și starea lui efectivă în fotografia deciziei, într-un tabel ALĂTURAT (aceeași cheie): tabelul principal
# rămâne cu 15 coloane, ca inserările poziționale existente să nu se rupă. O predicție lipsă = NULL + „lipsa”, nu vot neutru.
SCHEMA_KRONOS = ("CREATE TABLE IF NOT EXISTS lab_scenarii_kronos (ts INTEGER, symbol TEXT, kronos REAL, kronos_stare TEXT, "
                 "PRIMARY KEY (ts, symbol)) WITHOUT ROWID")


INSERT_DECIZIE = "INSERT OR IGNORE INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"


def asigura(store):
    store.execute(SCHEMA_SCENARII)
    store.execute(SCHEMA_DECIZIE)
    store.execute(SCHEMA_KRONOS)
    store.execute("CREATE INDEX IF NOT EXISTS ix_lab_scen_h ON lab_scenarii(h, ts)")


def scrie_decizii(store, rows) -> None:
    """Fotografia: 15 coloane în lab_scenarii_decizie, Kronos (+ starea) alături, în lab_scenarii_kronos."""
    store.executemany(INSERT_DECIZIE, [r[:15] for r in rows])
    store.executemany("INSERT OR IGNORE INTO lab_scenarii_kronos VALUES (?,?,?,?)", [(r[0], r[1], r[15], r[16]) for r in rows if len(r) > 15])


def _tabel(store, nume) -> bool:
    try:
        return bool(store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))
    except Exception:
        return False


def _f(x, nd=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


# ---------- calculul (funcție pură, testată separat) ----------
def net_pb(mid0, mid1, sp0, sp1, fund_rel):
    """Netul LONG și SHORT în pb pe valoarea intrării, exact ca o tranzacție a laboratorului umplută la mijloc:
    intrarea la mijloc × (1 ± (alunecare + spread/2)), ieșirea la fel, comision pe fiecare umplere, funding
    (`fund_rel` = Σ ratelor orare: LONG plătește când e pozitiv, SHORT primește)."""
    mid0, mid1 = np.asarray(mid0, float), np.asarray(mid1, float)
    sp0, sp1, fund_rel = np.asarray(sp0, float), np.asarray(sp1, float), np.asarray(fund_rel, float)
    e_l, f_l = mid0 * (1 + SLIP + sp0 / 2), mid1 * (1 - SLIP - sp1 / 2)
    e_s, f_s = mid0 * (1 - SLIP - sp0 / 2), mid1 * (1 + SLIP + sp1 / 2)
    nl = (f_l - e_l) / e_l - FEE - FEE * f_l / e_l - fund_rel
    ns = (e_s - f_s) / e_s - FEE - FEE * f_s / e_s + fund_rel
    return nl * 1e4, ns * 1e4


def _cotatii(store, t0: int, t1: int) -> pd.DataFrame:
    q = store.df("SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts <= ?", (int(t0), int(t1)))
    if q is None or q.empty:
        return pd.DataFrame(columns=["symbol", "ts", "mid", "sp"])
    b, a = q["bid"].astype(float), q["ask"].astype(float)
    mid = (b + a) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        sp = (a - b) / mid
    q = q.assign(mid=mid, sp=sp)
    q = q[(b > 0) & (a >= b) & np.isfinite(q["sp"]) & (q["sp"] <= SP_MAX)]
    return q[["symbol", "ts", "mid", "sp"]].drop_duplicates(["symbol", "ts"], keep="last")


def calculeaza(quotes: pd.DataFrame, funding: pd.DataFrame, ts_de_la: int, ts_pana_la: int, h: int) -> pd.DataFrame:
    """Scenariile cu decizia la ts în [ts_de_la, ts_pana_la] și ieșirea la ts + h bare. quotes: symbol, ts, mid, sp.
    funding: symbol, ts, rate (rata orară cu eticheta ts + 1 bară). Doar perechile cu cotație la ambele capete."""
    if quotes is None or quotes.empty:
        return pd.DataFrame()
    q0 = quotes[(quotes["ts"] >= ts_de_la) & (quotes["ts"] <= ts_pana_la)]
    if q0.empty:
        return pd.DataFrame()
    q1 = quotes.rename(columns={"mid": "mid1", "sp": "sp1"}).assign(ts=lambda d: d["ts"] - int(h) * H)
    m = q0.merge(q1, on=["symbol", "ts"], how="inner")
    if m.empty:
        return pd.DataFrame()
    fr = np.zeros(len(m))
    if funding is not None and len(funding):
        F = funding.pivot_table(index="ts", columns="symbol", values="rate", aggfunc="last")
        try:
            st = F.stack(future_stack=True)
        except TypeError:  # pandas < 2.1
            st = F.stack()
        st = st[np.isfinite(st)]
        ts_arr, sym_arr = m["ts"].to_numpy("int64"), m["symbol"].to_numpy()
        for k in range(1, int(h) + 1):
            v = st.reindex(pd.MultiIndex.from_arrays([ts_arr + k * H, sym_arr])).to_numpy(float)
            fr += np.nan_to_num(v, nan=0.0)
    nl, ns = net_pb(m["mid"], m["mid1"], m["sp"], m["sp1"], fr)
    return pd.DataFrame({"ts": m["ts"].astype("int64"), "symbol": m["symbol"], "h": int(h),
                         "sp0": m["sp"].astype(float), "sp1": m["sp1"].astype(float), "fund_pb": fr * 1e4,
                         "brut_pb": (m["mid1"] / m["mid"] - 1.0) * 1e4, "net_long_pb": nl, "net_short_pb": ns,
                         "mid0": m["mid"].astype(float)})


def _executii(store, t0: int, t1: int) -> pd.DataFrame:
    """K0: execuțiile contului principal pe bara deciziei. Decizia barei ts se ia la închiderea lumânării (ts + 1 h),
    deci tranzacțiile deschise în [ts + 1 h, ts + 2 h) (și cele forțate de știri în ora aceea) țin de bara ts.
    Index (ts, symbol) → lat (+1/−1), inv (1 = intrare de învățare); prima tranzacție a barei."""
    tr = store.df("SELECT symbol, side, entry_ts, why FROM trades WHERE entry_ts >= ? AND entry_ts < ?",
                  (int(t0) + H, int(t1) + 2 * H))
    if tr is None or tr.empty:
        return pd.DataFrame(columns=["lat", "inv"])
    tr = tr.sort_values("entry_ts", kind="stable")
    tr = tr.assign(ts=(tr["entry_ts"].astype("int64") // H) * H - H,
                   lat=np.where(tr["side"].astype(str).str.lower().str.startswith("l"), 1, -1),
                   inv=tr["why"].astype(str).str.startswith("[învățare]").astype(int))
    return tr.drop_duplicates(["ts", "symbol"], keep="first").set_index(["ts", "symbol"])[["lat", "inv"]]


def _decizie(store, ts_list, simboluri_mid: pd.DataFrame, now_ms: int = None) -> list:
    """Contextul deciziei pe (ts, symbol): ce spunea AI-ul la ts și ce a executat contul principal pe bara ts.
    Execuția e cunoscută abia după ce ora ei s-a încheiat (ts + 2 h ≤ acum); până atunci rămâne NULL."""
    if simboluri_mid.empty:
        return []
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    t0, t1 = int(min(ts_list)), int(max(ts_list))
    d = simboluri_mid[["ts", "symbol", "mid0"]].drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])
    if _tabel(store, "predictions"):
        p = store.df("SELECT ts, symbol, voice, signal FROM predictions WHERE ts >= ? AND ts <= ? ORDER BY id",
                     (t0, t1))
        if p is not None and len(p):
            p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
            w = p.pivot_table(index=["ts", "symbol"], columns="voice", values="signal", aggfunc="first")
            for col, voce in [("ansamblu", "ansamblu"), ("rang", "ansamblu_rang")] + [(v, v) for v in VOCI]:
                if voce in w.columns:
                    d[col] = w[voce].reindex(d.index)
    if _tabel(store, "neuronal_pred"):
        n = store.df("SELECT ts, symbol, pred FROM neuronal_pred WHERE ts >= ? AND ts <= ?", (t0, t1))
        if n is not None and len(n):
            d["retea"] = n.drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])["pred"].reindex(d.index)
    d["exec_latura"], d["exec_invatare"] = 0.0, 0.0
    tr = _executii(store, t0, t1)
    if len(tr):
        hit = d.index.intersection(tr.index)
        d.loc[hit, "exec_latura"] = tr.loc[hit, "lat"].to_numpy(float)
        d.loc[hit, "exec_invatare"] = tr.loc[hit, "inv"].to_numpy(float)
    necunoscut = d.index.get_level_values(0).to_numpy("int64") + 2 * H > now_ms  # ora execuției încă deschisă
    d.loc[necunoscut, ["exec_latura", "exec_invatare"]] = np.nan
    cols = ["mid0", "ansamblu", "rang", "retea"] + list(VOCI) + ["exec_latura", "exec_invatare"]
    for c in cols:
        if c not in d.columns:
            d[c] = np.nan
    kr = w["kronos"].reindex(d.index) if "p" in locals() and p is not None and len(p) and "kronos" in w.columns else pd.Series(np.nan, index=d.index)
    d = d.reset_index()
    kr = kr.to_numpy(float)
    out = []
    for i, r in enumerate(d[["ts", "symbol"] + cols].itertuples(index=False)):
        row = [int(r[0]), str(r[1])]
        for v in r[2:-2]:
            row.append(float(v) if v is not None and np.isfinite(v) else None)
        row += [int(r[-2]) if np.isfinite(r[-2]) else None, int(r[-1]) if np.isfinite(r[-1]) else None]
        k = kr[i]
        row += [float(k) if np.isfinite(k) else None, "emis" if np.isfinite(k) else "lipsa"]
        out.append(tuple(row))
    return out


def fotografie(store, ts_bara: int = None, now_ms: int = None) -> dict:
    """[LAB] K0: fotografia deciziei, scrisă la bară. Pentru fiecare bară cu predicții (ansamblu) din ultimele
    FOTO_ORE, până la `ts_bara`, încă fără rânduri în `lab_scenarii_decizie`: un rând pe fiecare piață acoperită de
    motorul de scenarii (cotație Kraken validă în ultimele ACOPERIRE_ORE) care are predicție sau înregistrare la bară.
    Doar ce se știa la bară; mid0, rețeaua și execuția încă necunoscute rămân NULL (le completează `completeaza`).
    INSERT OR IGNORE: o fotografie scrisă nu se mai schimbă."""
    asigura(store)
    if not _tabel(store, "predictions"):
        return {"bare": 0, "randuri": 0}
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    sus = int(ts_bara) if ts_bara is not None else (now_ms // H) * H - H
    jos = sus - FOTO_ORE * H
    bare = [int(r[0]) for r in store.query(
        "SELECT DISTINCT ts FROM predictions WHERE voice='ansamblu' AND ts >= ? AND ts <= ? AND ts NOT IN "
        "(SELECT DISTINCT ts FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?) ORDER BY ts", (jos, sus, jos, sus))]
    if not bare:
        return {"bare": 0, "randuri": 0}
    q = _cotatii(store, min(bare) - ACOPERIRE_ORE * H, max(bare)) if _tabel(store, "spread_istoric") \
        else pd.DataFrame(columns=["symbol", "ts", "mid", "sp"])
    n = 0
    for ts in bare:
        acop = set(q.loc[(q["ts"] >= ts - ACOPERIRE_ORE * H) & (q["ts"] <= ts), "symbol"])
        sym = {r[0] for r in store.query("SELECT DISTINCT symbol FROM predictions WHERE ts = ? AND voice='ansamblu'",
                                         (ts,))}
        if _tabel(store, "inregistrari"):
            sym |= {r[0] for r in store.query("SELECT symbol FROM inregistrari WHERE ts = ?", (ts,))}
        sym = sorted(sym & acop)
        if not sym:
            continue
        m0 = q[q["ts"] == ts].set_index("symbol")["mid"]
        sm = pd.DataFrame({"ts": ts, "symbol": sym, "mid0": [m0.get(x, np.nan) for x in sym]})
        rows = _decizie(store, [ts], sm, now_ms)
        scrie_decizii(store, rows)
        n += len(rows)
    return {"bare": len(bare), "randuri": n, "ultima": max(bare)}


def completeaza(store, now_ms: int = None) -> dict:
    """[LAB] K0: câmpurile fotografiei necunoscute la bară se completează o singură dată, când devin cunoscute
    (UPDATE doar unde valoarea e NULL; nimic scris nu se schimbă): mid0 din cotația Kraken a barei, rețeaua orară din
    `neuronal_pred`, execuția după încheierea orei ei (ts + 2 h ≤ acum)."""
    asigura(store)
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    jos = now_ms - COMPLETARE_ORE * H
    rez = {"mid0": 0, "retea": 0, "executie": 0}
    lips = store.df("SELECT ts, symbol, mid0, retea, exec_latura FROM lab_scenarii_decizie WHERE ts >= ? AND "
                    "(mid0 IS NULL OR retea IS NULL OR exec_latura IS NULL)", (jos,))
    if lips is None or lips.empty:
        return rez
    lips = lips.astype({"ts": "int64"})
    t0, t1 = int(lips["ts"].min()), int(lips["ts"].max())
    m = lips[lips["mid0"].isna()]
    if len(m) and _tabel(store, "spread_istoric"):
        q = _cotatii(store, int(m["ts"].min()), int(m["ts"].max())).set_index(["ts", "symbol"])["mid"]
        k = pd.MultiIndex.from_frame(m[["ts", "symbol"]])
        v = q.reindex(k).to_numpy(float)
        upd = [(float(x), int(a), str(b)) for x, (a, b) in zip(v, k) if np.isfinite(x)]
        store.executemany("UPDATE lab_scenarii_decizie SET mid0 = ? WHERE ts = ? AND symbol = ? AND mid0 IS NULL", upd)
        rez["mid0"] = len(upd)
    m = lips[lips["retea"].isna()]
    if len(m) and _tabel(store, "neuronal_pred"):
        n = store.df("SELECT ts, symbol, pred FROM neuronal_pred WHERE ts >= ? AND ts <= ?", (t0, t1))
        if n is not None and len(n):
            n = n.drop_duplicates(["ts", "symbol"]).astype({"ts": "int64"}).set_index(["ts", "symbol"])["pred"]
            k = pd.MultiIndex.from_frame(m[["ts", "symbol"]])
            v = pd.to_numeric(n.reindex(k), errors="coerce").to_numpy(float)
            upd = [(float(x), int(a), str(b)) for x, (a, b) in zip(v, k) if np.isfinite(x)]
            store.executemany("UPDATE lab_scenarii_decizie SET retea = ? WHERE ts = ? AND symbol = ? AND retea IS NULL",
                              upd)
            rez["retea"] = len(upd)
    m = lips[lips["exec_latura"].isna() & (lips["ts"] + 2 * H <= now_ms)]
    if len(m):
        tr = _executii(store, int(m["ts"].min()), int(m["ts"].max()))
        upd = []
        for a, b in zip(m["ts"], m["symbol"]):
            if (int(a), b) in tr.index:
                r = tr.loc[(int(a), b)]
                upd.append((int(r["lat"]), int(r["inv"]), int(a), str(b)))
            else:
                upd.append((0, 0, int(a), str(b)))
        store.executemany("UPDATE lab_scenarii_decizie SET exec_latura = ?, exec_invatare = ? WHERE ts = ? AND "
                          "symbol = ? AND exec_latura IS NULL", upd)
        rez["executie"] = len(upd)
    return rez


def actualizeaza(store, now_ms: int = None, ts_bara: int = None) -> dict:
    """Un pas, o dată pe bară: întâi fotografia deciziei barei (K0, chiar la bară) și completarea câmpurilor devenite
    cunoscute; apoi scenariile ale căror ieșiri au cotație (ts + h ≤ ultima cotație ≤ acum) și contextul deciziei
    pentru barele încă fără fotografie. Idempotent. Întoarce câte rânduri noi au intrat și cât a durat."""
    t_start = time.time()
    asigura(store)
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    foto = fotografie(store, ts_bara, now_ms)
    if not _tabel(store, "spread_istoric"):
        return {"noi": 0, "motiv": "fără cotații", "fotografie": foto}
    r = store.query("SELECT MAX(ts) FROM spread_istoric WHERE ts <= ?", (now_ms,))
    qmax = r[0][0] if r and r[0][0] is not None else None
    if qmax is None:
        return {"noi": 0, "motiv": "fără cotații", "fotografie": foto}
    qmax = int(qmax)
    start = qmax - ZILE_START * 86_400_000
    if _tabel(store, "predictions"):
        p0 = store.query("SELECT MIN(ts) FROM predictions WHERE voice='ansamblu'")
        if p0 and p0[0][0] is not None:
            start = max(start, int(p0[0][0]))
    start = (start // H) * H
    noi, dec_noi, plan = 0, 0, []
    for h in ORIZONTURI:
        last = store.query("SELECT MAX(ts) FROM lab_scenarii WHERE h=?", (int(h),))[0][0]
        de_la = start if last is None else max(start, int(last) - RESCAN_ORE * H)
        pana = min(qmax - int(h) * H, de_la + MAX_BARE_PAS * H)
        if pana >= de_la:
            plan.append((h, de_la, pana))
    if not plan:
        return {"noi": 0, "decizii_noi": 0, "fotografie": foto, "completate": completeaza(store, now_ms),
                "secunde": round(time.time() - t_start, 2)}
    t0 = min(p[1] for p in plan)
    t1 = max(p[2] + p[0] * H for p in plan)
    quotes = _cotatii(store, t0, t1)
    fund = store.df("SELECT symbol, ts, rate FROM funding WHERE ts > ? AND ts <= ?", (t0, t1)) \
        if _tabel(store, "funding") else pd.DataFrame()
    toate = []
    for h, de_la, pana in plan:
        sc = calculeaza(quotes, fund, de_la, pana, h)
        if sc.empty:
            continue
        ex = store.df("SELECT ts, symbol FROM lab_scenarii WHERE h=? AND ts >= ? AND ts <= ?", (int(h), de_la, pana))
        if ex is not None and len(ex):
            k = pd.MultiIndex.from_frame(ex[["ts", "symbol"]].astype({"ts": "int64"}))
            sc = sc[~pd.MultiIndex.from_frame(sc[["ts", "symbol"]]).isin(k)]
        if sc.empty:
            continue
        rows = list(sc[["ts", "symbol", "h", "sp0", "sp1", "fund_pb", "brut_pb", "net_long_pb", "net_short_pb"]]
                    .itertuples(index=False, name=None))
        store.executemany("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                          [(int(a), str(b), int(c), float(d), float(e), float(f), float(g), float(i), float(j))
                           for a, b, c, d, e, f, g, i, j in rows])
        noi += len(rows)
        toate.append(sc[["ts", "symbol", "mid0"]])
    if toate:
        s = pd.concat(toate).drop_duplicates(["ts", "symbol"])
        ex = store.df("SELECT ts, symbol FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?",
                      (int(s["ts"].min()), int(s["ts"].max())))
        if ex is not None and len(ex):
            k = pd.MultiIndex.from_frame(ex[["ts", "symbol"]].astype({"ts": "int64"}))
            s = s[~pd.MultiIndex.from_frame(s[["ts", "symbol"]]).isin(k)]
        if len(s):
            rows = _decizie(store, s["ts"].tolist(), s, now_ms)
            scrie_decizii(store, rows)
            dec_noi = len(rows)
    return {"noi": int(noi), "decizii_noi": int(dec_noi), "ultima_cotatie": qmax, "fotografie": foto,
            "completate": completeaza(store, now_ms), "secunde": round(time.time() - t_start, 2)}


# ---------- pentru învățare și pentru raport ----------
def set_invatare(store, de_la_ms: int = 0, h: int = 6) -> pd.DataFrame:
    """Setul de învățare: un rând pe (ts, symbol) cu netul LONG și SHORT pe orizontul h, după costuri pe mijloc, și
    tot ce știa AI-ul la ts (vocile, ansamblul, rangul, rețeaua) plus ce a executat. Pentru ponderi și rețele (M3)."""
    asigura(store)
    s = store.df("SELECT s.ts, s.symbol, s.h, s.sp0, s.sp1, s.fund_pb, s.brut_pb, s.net_long_pb, s.net_short_pb, "
                 "d.mid0, d.ansamblu, d.rang, d.retea, d.trend, d.revenire, d.relatii, d.stiri, d.maestri, d.ml, "
                 "d.istoric, d.exec_latura, d.exec_invatare FROM lab_scenarii s LEFT JOIN lab_scenarii_decizie d "
                 "ON d.ts = s.ts AND d.symbol = s.symbol WHERE s.h = ? AND s.ts >= ? ORDER BY s.ts",
                 (int(h), int(de_la_ms)))
    if s is None or s.empty:
        return s
    # K0 (rularea 17): execuția pe bara deciziei, recalculată la citire din `trades` ([ts + 1 h, ts + 2 h)). Rândurile
    # scrise înainte de rularea 17 au în tabel execuția barei următoare; tabelul nu se rescrie, citirea e corectă.
    tr = _executii(store, int(s["ts"].min()), int(s["ts"].max()))
    k = pd.MultiIndex.from_arrays([s["ts"].astype("int64").to_numpy(), s["symbol"].to_numpy()])
    lat = pd.to_numeric(tr["lat"], errors="coerce").reindex(k).to_numpy(float) if len(tr) else np.full(len(s), np.nan)
    inv = pd.to_numeric(tr["inv"], errors="coerce").reindex(k).to_numpy(float) if len(tr) else np.full(len(s), np.nan)
    deschis = s["ts"].astype("int64").to_numpy() + 2 * H > int(time.time() * 1000)
    s["exec_latura"] = np.where(deschis, np.nan, np.nan_to_num(lat, nan=0.0))
    s["exec_invatare"] = np.where(deschis, np.nan, np.nan_to_num(inv, nan=0.0))
    return s


def _ic_bara(ts, x, y) -> tuple:
    """IC Spearman mediu pe bară (min. 8 piețe) și t pe bare. Vectorizat (o singură trecere prin grupuri)."""
    df = pd.DataFrame({"ts": np.asarray(ts, "int64"), "x": np.asarray(x, float), "y": np.asarray(y, float)}).dropna()
    if df.empty:
        return None, None, 0
    g = df.groupby("ts")
    df["rx"], df["ry"] = g["x"].rank(), g["y"].rank()
    g = df.groupby("ts")
    df["dx"] = df["rx"] - g["rx"].transform("mean")
    df["dy"] = df["ry"] - g["ry"].transform("mean")
    a = df.assign(xy=df["dx"] * df["dy"], xx=df["dx"] ** 2, yy=df["dy"] ** 2).groupby("ts")[["xy", "xx", "yy"]].sum()
    n = df.groupby("ts").size()
    with np.errstate(divide="ignore", invalid="ignore"):
        c = a["xy"] / np.sqrt(a["xx"] * a["yy"])
    v = c[(n >= 8) & np.isfinite(c)].to_numpy(float)
    if len(v) == 0:
        return None, None, 0
    t = float(v.mean() / v.std(ddof=1) * math.sqrt(len(v))) if len(v) > 1 and v.std(ddof=1) > 0 else None
    return float(v.mean()), t, int(len(v))


def _top_k(g: pd.DataFrame, col: str, k: int = K_TOP) -> dict:
    """Pe bară: netul mediu al primelor k LONG (semnalul cel mai mare) și al ultimelor k SHORT, față de media
    tuturor piețelor din bară pe aceeași latură (alegerea la întâmplare). pb pe tranzacție. Egalitățile (ex. vocea
    „istoric”: aceeași valoare pe zeci de piețe) se rup la întâmplare, cu sămânță fixă; altfel ordinea alfabetică ar
    alege mereu aceleași piețe și ar părea un avantaj (pe 59 de bare: +82 pb „față de aleator”, t 7,3 → +11, t 1,1)."""
    b = g.dropna(subset=[col])[["ts", col, "net_long_pb", "net_short_pb"]]
    if b.empty:
        return {}
    b = b.assign(_r=np.random.default_rng(20261209).random(len(b))).sort_values(["ts", col, "_r"])
    gr = b.groupby("ts")
    b["_jos"], b["_sus"] = gr.cumcount(), gr.cumcount(ascending=False)
    n = gr["ts"].transform("size")
    b = b[n >= 2 * k + 2]
    if b.empty:
        return {}
    gr = b.groupby("ts")
    lo = b[b["_sus"] < k].groupby("ts")["net_long_pb"].mean()
    sh = b[b["_jos"] < k].groupby("ts")["net_short_pb"].mean()
    lo_r, sh_r = gr["net_long_pb"].mean().reindex(lo.index), gr["net_short_pb"].mean().reindex(lo.index)
    lo, sh, lo_r, sh_r = (x.to_numpy(float) for x in (lo, sh.reindex(lo.index), lo_r, sh_r))
    d = (lo - lo_r + sh - sh_r) / 2

    def t(x):
        return _f(x.mean() / x.std(ddof=1) * math.sqrt(len(x)), 2) if len(x) > 2 and x.std(ddof=1) > 0 else None
    return {"bare": int(len(lo)), "long_pb": _f(lo.mean()), "short_pb": _f(sh.mean()),
            "net_pb": _f((lo.mean() + sh.mean()) / 2), "fata_de_aleator_pb": _f(d.mean()), "t": t(d),
            "aleator_long_pb": _f(lo_r.mean()), "aleator_short_pb": _f(sh_r.mean())}


def stare_fotografie(store) -> dict:
    """K0: cât de la zi e fotografia deciziei față de ultima bară decisă de motor (predicțiile ansamblului) și câte
    câmpuri așteaptă încă să devină cunoscute (mid0, rețeaua, execuția) în ultimele 72 h."""
    try:
        foto = store.query("SELECT MAX(ts) FROM lab_scenarii_decizie")[0][0]
        pred = store.query("SELECT MAX(ts) FROM predictions WHERE voice='ansamblu'")[0][0] \
            if _tabel(store, "predictions") else None
        out = {"ultima_bara": int(foto) if foto is not None else None,
               "ultima_bara_motor": int(pred) if pred is not None else None,
               "in_urma_bare": int((int(pred) - int(foto)) // H) if foto is not None and pred is not None else None}
        if foto is not None:
            r = store.query("SELECT SUM(mid0 IS NULL), SUM(retea IS NULL), SUM(exec_latura IS NULL), COUNT(*) FROM "
                            "lab_scenarii_decizie WHERE ts >= ?", (int(foto) - COMPLETARE_ORE * H,))[0]
            out.update({"fara_mid0": int(r[0] or 0), "fara_retea": int(r[1] or 0), "executie_in_asteptare": int(r[2] or 0),
                        "randuri_72h": int(r[3] or 0)})
        return out
    except Exception as e:  # raportul nu are voie să oprească pasul
        return {"eroare": f"{type(e).__name__}: {e}"}


def raport(store, now_ms: int = None, zile: int = 7, h: int = 6) -> dict:
    """Raportul orar al motorului de scenarii: câte scenarii pe zi, câte au net pozitiv (oportunitățile după cost),
    pe fiecare semnal IC-ul pe mijloc și top 2 LONG + ultimele 2 SHORT față de alegerea la întâmplare (LONG și SHORT
    separat), toate piețele și cele lichide, plus deciziile executate față de cele neexecutate."""
    asigura(store)
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    foto = stare_fotografie(store)
    tot = store.query("SELECT COUNT(*), MIN(ts), MAX(ts) FROM lab_scenarii")[0]
    if not tot[0]:
        return {"scenarii": 0, "fotografie": foto}
    ultim = int(tot[2])
    de_la = ultim - int(zile) * 86_400_000
    per = store.df("SELECT h, COUNT(*) AS n, AVG(brut_pb) AS brut, AVG(net_long_pb) AS nl, AVG(net_short_pb) AS ns, "
                   "AVG(CASE WHEN net_long_pb > 0 OR net_short_pb > 0 THEN 1.0 ELSE 0.0 END) AS opt, "
                   "AVG(CASE WHEN sp0 < ? THEN 1.0 ELSE 0.0 END) AS lic FROM lab_scenarii WHERE ts > ? GROUP BY h",
                   (LICHID_SP, de_la))
    zi = store.query("SELECT COUNT(*) FROM lab_scenarii WHERE ts > ?", (ultim - 86_400_000,))[0][0]
    out = {"scenarii": int(tot[0]) * 2, "randuri": int(tot[0]), "prima_bara": int(tot[1]), "ultima_bara": ultim,
           "scenarii_ultimele_24h": int(zi) * 2, "zile": int(zile), "orizont_raport": int(h), "fotografie": foto,
           "pe_orizont": {int(r.h): {"scenarii": int(r.n) * 2, "brut_pb": _f(r.brut), "net_long_pb": _f(r.nl),
                                     "net_short_pb": _f(r.ns), "cost_pb": _f(-(r.nl + r.ns) / 2),
                                     "oportunitati_pct": _f(100 * r.opt), "lichide_pct": _f(100 * r.lic)}
                          for r in per.itertuples()}}
    s = set_invatare(store, de_la, h)
    if s.empty:
        return out
    semnale = ["ansamblu", "rang", "retea"] + list(VOCI)
    for nume, sub in (("toate", s), ("lichide", s[s["sp0"] < LICHID_SP])):
        rez = {}
        for col in semnale:
            if sub[col].notna().sum() < 50:
                continue
            ic, t_ic, nb = _ic_bara(sub["ts"].to_numpy(), sub[col].to_numpy(float), sub["brut_pb"].to_numpy(float))
            rez[col] = {"ic_mijloc": _f(ic, 4), "ic_t": _f(t_ic, 2), "bare_ic": nb, **_top_k(sub, col)}
        out[f"semnale_{nume}"] = rez
    ex = s[s["exec_latura"].fillna(0) != 0]
    if len(ex):
        lat = ex["exec_latura"].astype(int)
        ales = np.where(lat > 0, ex["net_long_pb"], ex["net_short_pb"])
        opus = np.where(lat > 0, ex["net_short_pb"], ex["net_long_pb"])
        # aceeași latură, aceleași bare, piețele neexecutate (alegerea la întâmplare de comparat)
        neex = s[(s["exec_latura"].fillna(0) == 0) & s["ts"].isin(ex["ts"])]
        m_l = neex.groupby("ts")["net_long_pb"].mean()
        m_s = neex.groupby("ts")["net_short_pb"].mean()
        ref = np.where(lat > 0, ex["ts"].map(m_l), ex["ts"].map(m_s))
        out["executate"] = {"n": int(len(ex)), "long": int((lat > 0).sum()), "short": int((lat < 0).sum()),
                            "invatare": int(ex["exec_invatare"].fillna(0).sum()),
                            "net_ales_pb": _f(np.nanmean(ales)), "net_opus_pb": _f(np.nanmean(opus)),
                            "neexecutate_aceeasi_latura_pb": _f(np.nanmean(ref)),
                            "long_pb": _f(np.nanmean(ales[lat.to_numpy() > 0])) if (lat > 0).any() else None,
                            "short_pb": _f(np.nanmean(ales[lat.to_numpy() < 0])) if (lat < 0).any() else None}
    return out
