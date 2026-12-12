"""Știrea ca declanșator al „Cine urmează?” (U2 = M2, mandatele 05 §3 și 07 §1: „o poveste nouă poate declanșa
predicția înainte de impulsul în preț”). Culoarul Știri, rularea 37 (12.12.2026). Versiunea `stiri-urm-1`.

De ce: `company/urmeaza.py` emite numai după un ȘOC de preț (mișcarea reziduală a pieței-sursă); știrea e doar atașată
evenimentului („cauză cunoscută”). Aici prima recepție a unei POVEȘTI NOI despre o piață-pilot deschide singură un
eveniment, la închiderea barei în care a fost recepționată (T = t + 1 h), fără să aștepte mișcarea prețului.

Pilot SEPARAT (tabele `ufs_*`), ca familia acțiunilor de la [AI] (`ufa_*`): nu scrie nimic în `uf_*`, deci setul
preînregistrat U1 al [LAB] și generația 1 rămân neatinse. Influența pe ordine = 0 (nimic de aici nu ajunge la decizii).

Definiții (înghețate în REGULI; se schimbă numai cu versiune nouă):
  etichete     EXACT cele din `urmeaza.Piata` (regulile `urmeaza-1`): bara t se închide la T; prima atingere a pragului
               ±θ (volatilitatea reziduală × √h, minimum 30 pb) în 1 / 3 / 6 h după T: sus / jos / fără mișcare;
               ambiguu și indisponibil separat; ținta „deja mișcată” (|z| ≥ 2 în bara t) nu mai e țintă.
  povestea nouă  articolele recepționate (ora recepției din `news`), FĂRĂ reviziile aceluiași articol (aceeași sursă +
               URL normalizat în 24 h, după prima versiune; plus registrul `stiri_versiuni` = `stiri_ore`), grupate cu
               `stiri_poveste` (polaritate: „aprobat” / „respins” rămân povești distincte); nouă = primul articol al
               poveștii. Numai trecutul: gruparea folosește doar articolele anterioare (fereastra de 24 h).
  eveniment    (bara t, piața numită) cu cel puțin o poveste nouă recepționată în [t, t + 1 h) despre o piață-pilot.
               `impuls`: „după” (piața avea un șoc în cele 6 bare de dinainte: știrea relatează mișcarea), „aceeași
               bară” (șoc în bara recepției) sau „înainte” (fără șoc: știrea vine înaintea impulsului).
  ținte        piața numită (rol „numita”) și piețele aceluiași birou (`registry.birou`, rol „birou”), cu date la T și
               nemișcate deja.
  modelul M    „știre nouă”: frecvențele claselor țintei pe 3 celule — 2 = poveste nouă despre țintă în bara t,
               1 = altă știre despre țintă în (T − 6 h, T], 0 = fără știri —, contrase (n / (n + 20)) spre frecvența
               obișnuită a ȚINTEI plus abaterea comună a celulei (contrasă N / (N + 200)); antrenat numai pe barele cu rezultat MATUR înaintea versiunii (60 de zile), reantrenat
               la 24 de bare. Pe aceleași rânduri se scriu reperele: R1 frecvențele obișnuite ale țintei (ca `uf_baze`),
               R2 dinamica proprie × factorul comun (9 celule, ca U1), R4 „numai știri” (știre în (T − 6 h, T], da / nu,
               ca U1). Examenul: Brier multiclasă pe aceleași momente și ținte, separat reluare / emisie prospectivă.
Prognoza scrisă nu se rescrie; rezultatul se adaugă separat (`ufs_rezultate`). Proveniența: `shadow_prospectiv` numai
dacă emiterea are loc în 30 de minute de la T, altfel `replay` (reluarea nu e dovadă)."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
VERSIUNE = "stiri-urm-1"
REGULI = {"versiune": VERSIUNE, "etichete": "urmeaza-1 (urmeaza.Piata)", "orizonturi": [1, 3, 6], "fereastra_stiri_h": 6,
          "impuls_bare": 6, "revizie_max_ms": 24 * H, "fereastra_antrenare_zile": 60, "reantrenare_bare": 24,
          "k_contractie": 20, "k_celula": 200, "prospectiv_ms": 30 * 60_000, "zile_reluare": 14, "max_bare_pas": 48,
          "max_povesti_eveniment": 5, "raport_s": 3600}
RAPORT_NUME = "stiri_urmeaza.json"
CLASE = {0: "fără mișcare", 1: "sus", 2: "jos", 3: "ordine ambiguă", 9: "indisponibil"}
MODELE = ("m", "r1", "r2", "r4")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ufs_evenimente (event_id TEXT PRIMARY KEY, ts INTEGER, t_emitere INTEGER, sursa TEXT, birou TEXT,
  n_povesti INTEGER, povesti TEXT, prima_receptie INTEGER, z REAL, impuls TEXT, sursa_deja INTEGER, emis_la INTEGER,
  provenienta TEXT, versiune_model TEXT, n_tinte INTEGER, n_deja INTEGER, revizii_scoase INTEGER, versiune_cod TEXT);
CREATE TABLE IF NOT EXISTS ufs_prognoze (event_id TEXT, tinta TEXT, h INTEGER, rol TEXT, celula INTEGER, p_sus REAL, p_jos REAL,
  r1_sus REAL, r1_jos REAL, r2_sus REAL, r2_jos REAL, r4_sus REAL, r4_jos REAL, prag_pb REAL, ref REAL,
  PRIMARY KEY (event_id, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ufs_rezultate (event_id TEXT, tinta TEXT, h INTEGER, clasa INTEGER, prima_ora INTEGER, r_pb REAL,
  scris_la INTEGER, PRIMARY KEY (event_id, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ufs_versiuni (versiune TEXT PRIMARY KEY, antrenat_pana INTEGER, de_la INTEGER, piete INTEGER,
  bare_stire_noua INTEGER, creat_la INTEGER, rezumat TEXT);
CREATE TABLE IF NOT EXISTS ufs_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_ufs_ev_ts ON ufs_evenimente (ts);
"""


# ------------------------------------------------------------------------------------------------ poveștile noi
class _Q:
    """Adaptor minim (`query`) pentru funcțiile care primesc un Store."""

    def __init__(self, con):
        self.con = con

    def query(self, sql, params=()):
        return self.con.execute(sql, params).fetchall()


def revizii(df: pd.DataFrame, con=None) -> set:
    """Id-urile din `news` care sunt versiuni ULTERIOARE ale unui articol deja recepționat: aceeași sursă (grupul ei) și
    același URL normalizat, în cel mult 24 h de la prima versiune (numai trecutul), plus registrul `stiri_versiuni`."""
    from . import stiri_ore
    out = set()
    prima = {}
    for nid, tr, src, url in zip(df["id"], df["tr"], df["source"], df["url"]):
        u = stiri_ore.norm_url(url)
        if not u:
            continue
        k = (stiri_ore.grup_sursa(src), u)
        p = prima.get(k)
        if p is None or int(tr) - p[1] > REGULI["revizie_max_ms"]:
            prima[k] = (nid, int(tr))
        elif p[0] != nid:
            out.add(nid)
    if con is not None:
        try:
            out |= set(stiri_ore.id_prima_versiune(_Q(con), list(df["id"])))
        except Exception:                                # noqa: BLE001 — baza fără registru
            pass
    return out


def citeste_stiri(con, t0: int, t1: int) -> pd.DataFrame:
    """Rândurile din `news` recepționate în [t0 − 30 h, t1) (30 h = fereastra grupării + o bară), în ordinea recepției;
    coloanele `revizie` și `noua` (primul articol al unei povești, fără revizii)."""
    try:
        d = pd.read_sql("SELECT id, COALESCE(received_ts, avail_ts, ts) AS tr, title, source, url, COALESCE(symbols, '') AS symbols "
                        "FROM news WHERE COALESCE(received_ts, avail_ts, ts) >= ? AND COALESCE(received_ts, avail_ts, ts) < ? "
                        "ORDER BY COALESCE(received_ts, avail_ts, ts), id", con, params=(int(t0) - 30 * H, int(t1)))
    except Exception:                                    # noqa: BLE001 — fără tabelul `news`
        return pd.DataFrame(columns=["id", "tr", "title", "source", "url", "symbols", "revizie", "noua", "pov"])
    if d.empty:
        d["revizie"], d["noua"], d["pov"] = [], [], []
        return d
    d["title"] = d["title"].fillna("").astype(str)
    d["url"] = d["url"].fillna("").astype(str)
    d["source"] = d["source"].fillna("").astype(str)
    rv = revizii(d, con)
    d["revizie"] = d["id"].isin(rv)
    d["noua"] = False
    d["pov"] = d["id"]
    k = d[~d["revizie"]]
    if not k.empty:
        from . import stiri_poveste
        pov = stiri_poveste.povesti(list(k["id"]), list(k["tr"]), list(k["title"]), list(k["symbols"]), polaritate=True)
        d.loc[k.index, "pov"] = pov
        d.loc[k.index, "noua"] = [a == b for a, b in zip(pov, k["id"])]
    return d


def _povesti_brute(d: pd.DataFrame) -> pd.Series:
    """Fără deduplicarea pe articol (gruparea veche pe toate rândurile): câte povești noi ar fi pornit reviziile."""
    from . import stiri_poveste
    pov = stiri_poveste.povesti(list(d["id"]), list(d["tr"]), list(d["title"]), list(d["symbols"]), polaritate=True)
    return pd.Series([a == b for a, b in zip(pov, d["id"])], index=d.index)


# ------------------------------------------------------------------------------------------------ celulele, fără viitor
def celule(P, d: pd.DataFrame) -> dict:
    """Pe fiecare (bară, piață) a lui P, cunoscute la T = grid[t] + 1 h:
    `m`  2 = poveste nouă despre piață recepționată în [t, T); 1 = altă știre (fără revizii) în (T − 6 h, T]; 0 = nimic;
    `r4` 1 = orice rând din `news` despre piață în (T − 6 h, T] (definiția U1);
    `rev` reviziile scoase, pe bara recepției (pentru raport)."""
    Tn, N = len(P.grid), len(P.sim)
    col = {s: k for k, s in enumerate(P.sim)}
    g0 = int(P.grid[0])
    nou = np.zeros((Tn, N), dtype=bool)
    rev = np.zeros((Tn, N), dtype=np.int16)
    dif_all = np.zeros((Tn + 1, N), dtype=np.int32)
    dif_ded = np.zeros((Tn + 1, N), dtype=np.int32)
    W = REGULI["fereastra_stiri_h"]
    for tr, sy, nv, rv in zip(d["tr"].to_numpy(np.int64), d["symbols"].astype(str), d["noua"].to_numpy(bool), d["revizie"].to_numpy(bool)):
        ks = [col[s] for s in {x.strip() for x in sy.split(",")} if s in col]
        if not ks:
            continue
        ib = (int(tr) - g0) // H                         # bara recepției: [grid[ib], grid[ib] + 1 h)
        # bara i vede știrea în (T − 6 h, T] dacă grid[i] + H ≥ tr > grid[i] + H − 6 H  (ca U1)
        a = int(np.ceil((int(tr) - H - g0) / H))
        b = int(np.floor((int(tr) + (W - 1) * H - 1 - g0) / H))
        a, b = max(a, 0), min(b, Tn - 1)
        for k in ks:
            if a <= b:
                dif_all[a, k] += 1
                dif_all[b + 1, k] -= 1
                if not rv:
                    dif_ded[a, k] += 1
                    dif_ded[b + 1, k] -= 1
            if 0 <= ib < Tn:
                if nv:
                    nou[ib, k] = True
                if rv:
                    rev[ib, k] += 1
    toate = np.cumsum(dif_all, axis=0)[:Tn] > 0
    ded = np.cumsum(dif_ded, axis=0)[:Tn] > 0
    m = np.where(nou, 2, np.where(ded, 1, 0)).astype(np.int16)
    return {"m": m, "r4": toate.astype(np.int16), "rev": rev}


def _r2_celule(P) -> np.ndarray:
    """R2 (ca U1 `proprie_factor`): z-ul rezidual al țintei la T (≤ −1 / mijloc / ≥ 1) × factorul comun în σ anterioare."""
    z = np.nan_to_num(P.z, nan=0.0)
    c_own = np.where(z <= -1, 0, np.where(z >= 1, 2, 1))
    m = pd.Series(P.mkt)
    sm = m.rolling(168, min_periods=48).std().shift(1).to_numpy()
    mz = np.where(np.isfinite(sm) & (sm > 0), np.nan_to_num(P.mkt) / np.where(sm > 0, sm, 1.0), 0.0)
    c_mkt = np.where(mz <= -1, 0, np.where(mz >= 1, 2, 1))
    return (c_own * 3 + c_mkt[:, None]).astype(np.int16)


def _frecvente(cel, cls, ok, ncel):
    """Pe țintă și celulă: frecvențele (sus, jos), contrase spre frecvența comună a celulei (n / (n + k))."""
    K = REGULI["k_contractie"]
    N = cel.shape[1]
    fs, fj = np.zeros((ncel, N)), np.zeros((ncel, N))
    for c in range(ncel):
        m = ok & (cel == c)
        n = m.sum(axis=0).astype(float)
        us = (m & (cls == 1)).sum(axis=0).astype(float)
        js = (m & (cls == 2)).sum(axis=0).astype(float)
        nt = n.sum()
        bs = us.sum() / nt if nt > 0 else 1 / 3
        bj = js.sum() / nt if nt > 0 else 1 / 3
        fs[c] = (us + K * bs) / (n + K)
        fj[c] = (js + K * bj) / (n + K)
    return fs, fj


def _frecvente_tinta(cel, cls, ok, ncel, b_sus, b_jos):
    """Modelul M: pe țintă și celulă, frecvențele (sus, jos) contrase spre frecvența obișnuită a ȚINTEI (R1) plus
    abaterea comună a celulei (Δ_c, ea însăși contrasă: N_c / (N_c + 200)). Cu puține știri, M = R1 exact.
    (Contracția spre frecvența comună a celulei, ca la U1, pierdea față de R1 pe reluarea copiei din 10.12:
    Brier 0,630 față de 0,610 la h = 1 — piața numită e de cele mai multe ori BTC / ETH, cu frecvențe proprii diferite.)"""
    K, K2 = REGULI["k_contractie"], REGULI["k_celula"]
    N = cel.shape[1]
    bs = np.nan_to_num(b_sus, nan=1 / 3)
    bj = np.nan_to_num(b_jos, nan=1 / 3)
    fs, fj = np.zeros((ncel, N)), np.zeros((ncel, N))
    for c in range(ncel):
        m = ok & (cel == c)
        n = m.sum(axis=0).astype(float)
        us = (m & (cls == 1)).sum(axis=0).astype(float)
        js = (m & (cls == 2)).sum(axis=0).astype(float)
        nt = n.sum()
        ds = float((us - n * bs).sum() / nt) * nt / (nt + K2) if nt > 0 else 0.0
        dj = float((js - n * bj).sum() / nt) * nt / (nt + K2) if nt > 0 else 0.0
        ps, pj = np.clip(bs + ds, 0.005, 0.99), np.clip(bj + dj, 0.005, 0.99)
        fs[c] = (us + K * ps) / (n + K)
        fj[c] = (js + K * pj) / (n + K)
    return fs, fj


def antreneaza(P, cel: dict, c2: np.ndarray, iv: int) -> dict:
    """Modelul și reperele pentru versiunea antrenată la bara iv (exclusiv): numai barele cu rezultat MATUR (bara + h
    < iv), fereastra de 60 de zile; țintele deja mișcate ies (ca U1)."""
    out = {}
    i0 = max(0, iv - 1 - REGULI["fereastra_antrenare_zile"] * 24)
    for h in REGULI["orizonturi"]:
        cl, _, _ = P.etichete(h)
        hi = iv - 1 - h
        if hi <= i0 + 24:
            continue
        L = cl[i0:hi + 1]
        val = (L >= 0) & (L <= 2)
        ok = val & ~P.deja[i0:hi + 1]
        n_b = val.sum(axis=0)
        b_sus = np.where(n_b > 0, ((L == 1) & val).sum(axis=0) / np.maximum(n_b, 1), np.nan)
        b_jos = np.where(n_b > 0, ((L == 2) & val).sum(axis=0) / np.maximum(n_b, 1), np.nan)
        out[h] = {"r1": (b_sus, b_jos), "n_b": n_b,
                  "m": _frecvente_tinta(cel["m"][i0:hi + 1], L, ok, 3, b_sus, b_jos),
                  "r4": _frecvente(cel["r4"][i0:hi + 1], L, ok, 2),
                  "r2": _frecvente(c2[i0:hi + 1], L, ok, 9),
                  "n_stire_noua": int((ok & (cel["m"][i0:hi + 1] == 2)).sum())}
    return out


# ------------------------------------------------------------------------------------------------ pasul
def _prov(T, emis):
    return "shadow_prospectiv" if emis <= T + REGULI["prospectiv_ms"] else "replay"


def pas(con, acum: int, emis: int, zile_reluare: int | None = None, simboluri=None, max_bare: int | None = None) -> dict:
    """Barele închise noi, în ordine: (re)antrenează la calendar, emite evenimentele „poveste nouă”, apoi adaugă
    rezultatele maturizate. Idempotent (INSERT OR IGNORE; ultima bară făcută e în `ufs_puls`). Nu atinge `uf_*`."""
    from .company import registry, urmeaza
    con.executescript(SCHEMA)
    R = REGULI
    t_start = time.time()
    P = urmeaza.Piata(con, acum, simboluri)
    if P.gol or len(P.sim) < 2:
        return {"bare": 0, "motiv": "fără lumânări pentru universul-pilot"}
    zr = R["zile_reluare"] if zile_reluare is None else int(zile_reluare)
    r = con.execute("SELECT valoare FROM ufs_puls WHERE cheie = 'ultima_bara'").fetchone()
    ult = int(r[0]) if r else int(P.grid[-1]) - zr * ZI
    idx = np.flatnonzero(P.grid > ult)
    idx = idx[idx >= urmeaza.REGULI["min_beta"] + 24]
    idx = idx[P.grid[idx] + H <= int(acum)]              # numai barele închise
    # o bară recentă cu lumânările încă nesalvate pentru majoritatea piețelor se reia la pasul următor (nu se marchează)
    plin = np.isfinite(P.C).sum(axis=1)
    incomplete = [j for j, i in enumerate(idx) if P.grid[i] >= int(acum) - 3 * H
                  and plin[i] < 0.8 * np.median(plin[max(0, i - 24):i] if i > 0 else plin[:1])]
    if incomplete:
        idx = idx[:incomplete[0]]
    if max_bare:
        idx = idx[:int(max_bare)]
    t_lim = int(P.grid[idx[-1]]) + H if len(idx) else int(acum)
    d = citeste_stiri(con, int(P.grid[0]), min(int(acum), t_lim))
    cel = celule(P, d)
    c2 = _r2_celule(P)
    birou = [registry.birou(s) for s in P.sim]
    rv = con.execute("SELECT versiune, antrenat_pana FROM ufs_versiuni ORDER BY antrenat_pana DESC LIMIT 1").fetchone()
    versiune, antr = (rv[0], rv[1]) if rv else (None, None)
    pos = {int(t): i for i, t in enumerate(P.grid)}
    # pragul θ (toată matricea bare × piețe) o singură dată pe orizont, nu pe fiecare rând de prognoză: rularea 37 a găsit
    # pe stație o tranșă de reluare de 60,8 s, din care cea mai mare parte era `P.theta(h)` recalculat la fiecare rând
    TH = {h: P.theta(h) for h in R["orizonturi"]}
    model = None
    n_ev = n_pr = 0
    poz_d = {}
    if len(d):
        ib = ((d["tr"].to_numpy(np.int64) - int(P.grid[0])) // H)
        for j, b in enumerate(ib):
            poz_d.setdefault(int(b), []).append(j)
    for i in idx:
        t = int(P.grid[i]); T = t + H
        if antr is None or t - antr >= R["reantrenare_bare"] * H:
            v_nou = f"stu-{t}"
            model = antreneaza(P, cel, c2, i)
            rez = {str(h): {"n_bare_stire_noua": m["n_stire_noua"]} for h, m in model.items()}
            con.execute("INSERT OR IGNORE INTO ufs_versiuni VALUES (?,?,?,?,?,?,?)",
                        (v_nou, t, int(P.grid[max(0, i - 1 - R["fereastra_antrenare_zile"] * 24)]), len(P.sim),
                         int(sum(m["n_stire_noua"] for m in model.values())), int(emis), json.dumps(rez)))
            versiune, antr = v_nou, t
        if model is None:
            iv = pos.get(int(antr))
            model = antreneaza(P, cel, c2, iv if iv is not None else i)
        for k in np.flatnonzero(cel["m"][i] == 2):
            src = P.sim[k]
            eid = f"{t}:stire:{src}"
            if con.execute("SELECT 1 FROM ufs_evenimente WHERE event_id = ?", (eid,)).fetchone():
                continue
            rows_d = [j for j in poz_d.get(int(i), []) if bool(d["noua"].iat[j]) and src in {x.strip() for x in str(d["symbols"].iat[j]).split(",")}]
            pov = [{"id": str(d["id"].iat[j]), "primit_la": int(d["tr"].iat[j]), "titlu": str(d["title"].iat[j])[:140],
                    "sursa": str(d["source"].iat[j])[:60]} for j in rows_d[:R["max_povesti_eveniment"]]]
            i6 = max(0, i - R["impuls_bare"])
            impuls = "dupa" if P.soc[i6:i, k].any() else ("aceeasi_bara" if P.soc[i, k] else "inainte")
            are = np.isfinite(P.C[i]) & np.isfinite(P.vol[i])
            fam = [q for q in range(len(P.sim)) if q == k or (birou[q] is not None and birou[q] == birou[k])]
            tinte = [q for q in fam if are[q] and not P.deja[i, q]]
            n_deja = int(sum(1 for q in fam if are[q] and P.deja[i, q]))
            rows = []
            for q in tinte:
                for h in R["orizonturi"]:
                    m = model.get(h)
                    if m is None or not np.isfinite(m["r1"][0][q]) or m["n_b"][q] < 100:
                        continue
                    cm, c4, cr2 = int(cel["m"][i, q]), int(cel["r4"][i, q]), int(c2[i, q])
                    rows.append((eid, P.sim[q], h, "numita" if q == k else "birou", cm,
                                 float(m["m"][0][cm, q]), float(m["m"][1][cm, q]),
                                 float(m["r1"][0][q]), float(m["r1"][1][q]),
                                 float(m["r2"][0][cr2, q]), float(m["r2"][1][cr2, q]),
                                 float(m["r4"][0][c4, q]), float(m["r4"][1][c4, q]),
                                 float(TH[h][i, q] * 1e4), float(P.C[i, q])))
            con.execute("INSERT OR IGNORE INTO ufs_evenimente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, t, T, src, birou[k], len(rows_d), json.dumps(pov, ensure_ascii=False),
                         min((p["primit_la"] for p in pov), default=None),
                         None if not np.isfinite(P.z[i, k]) else float(P.z[i, k]), impuls, int(bool(P.deja[i, k])), int(emis),
                         _prov(T, emis), versiune, len(tinte), n_deja, int(cel["rev"][i, k]), VERSIUNE))
            con.executemany("INSERT OR IGNORE INTO ufs_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            n_ev += 1; n_pr += len(rows)
        con.execute("INSERT OR REPLACE INTO ufs_puls VALUES ('ultima_bara', ?, ?)", (str(t), int(emis)))
        con.commit()                                     # o bară = o tranzacție scurtă
    # rezultatele maturizate: se ADAUGĂ (prognoza nu se rescrie), aceleași etichete ca „Cine urmează?”
    n_rez = 0
    col = {s: k for k, s in enumerate(P.sim)}
    for h in R["orizonturi"]:
        cl, prima, rh = P.etichete(h)
        cer = con.execute("SELECT p.event_id, p.tinta, e.ts FROM ufs_prognoze p JOIN ufs_evenimente e ON e.event_id = p.event_id "
                          "LEFT JOIN ufs_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h "
                          "WHERE p.h = ? AND r.event_id IS NULL AND e.ts + ? <= ?", (h, (h + 1) * H, int(acum))).fetchall()
        out = []
        for eid, tg, ts in cer:
            i, k = pos.get(int(ts)), col.get(tg)
            if i is None or k is None or cl[i, k] < 0:
                continue
            out.append((eid, tg, h, int(cl[i, k]), int(prima[i, k]), None if not np.isfinite(rh[i, k]) else float(rh[i, k] * 1e4), int(emis)))
        con.executemany("INSERT OR IGNORE INTO ufs_rezultate VALUES (?,?,?,?,?,?,?)", out)
        n_rez += len(out)
    rez = {"bare": int(len(idx)), "evenimente": n_ev, "prognoze": n_pr, "rezultate": n_rez, "piete": len(P.sim),
           "versiune_model": versiune, "stiri_citite": int(len(d)), "revizii_scoase": int(d["revizie"].sum()) if len(d) else 0,
           "durata_ms": int((time.time() - t_start) * 1000)}
    con.execute("INSERT OR REPLACE INTO ufs_puls VALUES ('puls', ?, ?)", (json.dumps({**rez, "ultimul_pas": int(emis)}), int(emis)))
    con.commit()
    return rez


# ------------------------------------------------------------------------------------------------ examenul
def _brier(ps, pj, cls):
    pf = 1.0 - ps - pj
    return (ps - (cls == 1)) ** 2 + (pj - (cls == 2)) ** 2 + (pf - (cls == 0)) ** 2


def examen(con, provenienta: str | None = None) -> dict:
    """Pe aceleași momente și ținte (rezultat 0/1/2): Brier multiclasă M / R1 / R2 / R4, pe orizont, rol și impuls;
    Δ = Brier(reper) − Brier(M) (pozitiv = M mai bun), cu media pe zile și t-ul pe zile (zile întregi = blocuri)."""
    w = "AND e.provenienta = ?" if provenienta else ""
    par = (provenienta,) if provenienta else ()
    try:
        D = pd.read_sql(f"SELECT p.event_id, p.tinta, p.h, p.rol, p.celula, p.p_sus, p.p_jos, p.r1_sus, p.r1_jos, p.r2_sus, p.r2_jos, "
                        f"p.r4_sus, p.r4_jos, r.clasa, e.ts, e.impuls, e.provenienta FROM ufs_prognoze p "
                        f"JOIN ufs_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h "
                        f"JOIN ufs_evenimente e ON e.event_id = p.event_id WHERE r.clasa IN (0, 1, 2) {w}", con, params=par)
    except Exception:                                    # noqa: BLE001
        return {"prognoze_cu_rezultat": 0}
    if D.empty:
        return {"prognoze_cu_rezultat": 0}
    cls = D["clasa"].to_numpy(int)
    for m in MODELE:
        a, b = ("p_sus", "p_jos") if m == "m" else (f"{m}_sus", f"{m}_jos")
        D[f"b_{m}"] = _brier(D[a].to_numpy(float), D[b].to_numpy(float), cls)
    D["zi"] = D["ts"] // ZI

    def bloc(g):
        o = {"prognoze": int(len(g)), "evenimente": int(g["event_id"].nunique()), "zile": int(g["zi"].nunique())}
        for m in MODELE:
            o[f"brier_{m}"] = round(float(g[f"b_{m}"].mean()), 5)
        for m in ("r1", "r2", "r4"):
            dd = g[f"b_{m}"] - g["b_m"]
            v = dd.groupby(g["zi"]).mean().to_numpy(float)
            o[f"delta_{m}"] = round(float(dd.mean()), 5)
            o[f"t_zile_{m}"] = (round(float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))), 2)
                                if len(v) >= 3 and v.std(ddof=1) > 0 else None)
        return o

    out = {"prognoze_cu_rezultat": int(len(D)), "evenimente": int(D["event_id"].nunique()), "zile": int(D["zi"].nunique()),
           "pe_orizont": {}}
    for h, g in D.groupby("h"):
        o = bloc(g)
        o["pe_rol"] = {r: bloc(x) for r, x in g.groupby("rol")}
        o["numita_pe_impuls"] = {r: bloc(x) for r, x in g[g["rol"] == "numita"].groupby("impuls")}
        out["pe_orizont"][str(int(h))] = o
    return out


def avans(con, P) -> dict:
    """„Înaintea impulsului”: pentru evenimentele cu impuls „înainte” și 6 bare mature după T, cât de des urmează un șoc
    rezidual al pieței numite în 1–6 bare, față de toate barele aceleiași piețe din aceleași zile, fără șoc în cele 6
    bare de dinainte (frecvența obișnuită, aceeași definiție)."""
    try:
        E = pd.read_sql("SELECT ts, sursa, impuls, provenienta FROM ufs_evenimente", con)
    except Exception:                                    # noqa: BLE001
        return {}
    if E.empty:
        return {"evenimente": 0}
    pos = {int(t): i for i, t in enumerate(P.grid)}
    col = {s: k for k, s in enumerate(P.sim)}
    Tn = len(P.grid)
    B = REGULI["impuls_bare"]
    dupa, ore = [], Counter()
    zile_p = defaultdict(set)
    for ts, s, imp in zip(E["ts"], E["sursa"], E["impuls"]):
        i, k = pos.get(int(ts)), col.get(s)
        if i is None or k is None or imp != "inainte" or i + B >= Tn:
            continue
        f = np.flatnonzero(P.soc[i + 1:i + 1 + B, k])
        dupa.append(bool(len(f)))
        if len(f):
            ore[int(f[0]) + 1] += 1
        zile_p[k].add(int(ts) // ZI)
    baza = []
    for k, zile in zile_p.items():
        for i in range(B, Tn - B):
            if int(P.grid[i]) // ZI not in zile or P.soc[i - B:i + 1, k].any():
                continue
            baza.append(bool(P.soc[i + 1:i + 1 + B, k].any()))
    ev = E["impuls"].value_counts().to_dict()
    return {"evenimente": int(len(E)), "pe_impuls": {k: int(v) for k, v in ev.items()},
            "inainte_mature": len(dupa), "urmate_de_soc_6h": int(sum(dupa)),
            "urmate_de_soc_pct": round(100.0 * sum(dupa) / len(dupa), 2) if dupa else None,
            "baza_aceleasi_piete_zile_pct": round(100.0 * float(np.mean(baza)), 2) if baza else None,
            "baza_bare": len(baza), "ore_pana_la_soc": {str(k): v for k, v in sorted(ore.items())}}


def raport(con, acum: int, P=None) -> dict:
    t = time.time()
    if P is None:
        from .company import urmeaza
        P = urmeaza.Piata(con, acum)
    puls = con.execute("SELECT valoare FROM ufs_puls WHERE cheie = 'puls'").fetchone()
    ev = con.execute("SELECT COUNT(*), COUNT(DISTINCT ts / ?), SUM(provenienta = 'shadow_prospectiv'), SUM(revizii_scoase), "
                     "MIN(ts), MAX(ts) FROM ufs_evenimente", (ZI,)).fetchone()
    rap = {"versiune": VERSIUNE, "as_of": int(acum), "reguli": REGULI, "puls": json.loads(puls[0]) if puls else None,
           "evenimente": {"total": ev[0], "zile": ev[1], "prospective": ev[2] or 0, "revizii_scoase_pe_bara_eveniment": ev[3] or 0,
                          "prima_bara": ev[4], "ultima_bara": ev[5]},
           "examen_tot": examen(con), "examen_prospectiv": examen(con, "shadow_prospectiv"),
           "inaintea_impulsului": avans(con, P) if not P.gol else {}}
    try:                                                 # deduplicarea pe articol: povești noi false evitate (7 zile)
        d0 = citeste_stiri(con, int(acum) - 7 * ZI, int(acum))
        if len(d0):
            d0 = d0.assign(bruta=_povesti_brute(d0))
            d0 = d0[d0["tr"] >= int(acum) - 7 * ZI]
            sim = set(P.sim) if not P.gol else set()
            pil = d0["symbols"].astype(str).map(lambda s: any(x.strip() in sim for x in s.split(",")))
            rap["deduplicare_7_zile"] = {"randuri_news": int(len(d0)), "revizii": int(d0["revizie"].sum()),
                                         "povesti_noi_fara_deduplicare": int(d0["bruta"].sum()),
                                         "povesti_noi_cu_deduplicare": int(d0["noua"].sum()),
                                         "povesti_noi_false_evitate": int((d0["bruta"] & d0["revizie"]).sum()),
                                         "pe_piete_pilot_false_evitate": int((d0["bruta"] & d0["revizie"] & pil).sum())}
    except Exception as e:                               # noqa: BLE001
        rap["deduplicare_7_zile"] = {"eroare": repr(e)[:200]}
    rap["durata_ms"] = int((time.time() - t) * 1000)
    rap["nota"] = ("Pilot separat (ufs_*): o poveste nouă despre o piață-pilot deschide singură un eveniment „Cine urmează?” la "
                   "închiderea barei recepției; aceleași etichete ca urmeaza-1. Influența pe ordine 0. Examenul care contează e "
                   "cel prospectiv; reluarea nu e dovadă.")
    return rap


# ------------------------------------------------------------------------------------------------ din colectarea știrilor
_STARE = {"ultima_bara": None, "ultim_raport": 0.0}


def _dosar_rapoarte(store):
    from . import stiri_ore
    return stiri_ore.dosar_rapoarte(store)


def pas_din_colectare(store, now_ms: int | None = None, rapoarte=None, fortat: bool = False) -> dict:
    """Din `news.collect`: numai pe baza reală (sau cu `rapoarte` dat), cel mult o dată pe bară închisă (și tranșe de
    48 de bare la reluare). Conexiune proprie (nu ține lacătul Store-ului), închisă la final."""
    d = rapoarte if rapoarte is not None else _dosar_rapoarte(store)
    if d is None:
        return {"stare": "nu_e_baza_reala"}
    now = int(now_ms or time.time() * 1000)
    bara = (now // H) * H - H                            # ultima bară închisă
    if not fortat and _STARE["ultima_bara"] == bara and now / 1000.0 - _STARE["ultim_raport"] < REGULI["raport_s"]:
        return {"stare": "nimic_nou"}
    con = sqlite3.connect(str(Path(store.path)), timeout=30)
    try:
        con.execute("PRAGMA busy_timeout = 30000")
        r = pas(con, now, now, max_bare=REGULI["max_bare_pas"])
        ult = con.execute("SELECT valoare FROM ufs_puls WHERE cheie = 'ultima_bara'").fetchone()
        if ult and int(ult[0]) >= bara:
            _STARE["ultima_bara"] = bara
        if fortat or now / 1000.0 - _STARE["ultim_raport"] >= REGULI["raport_s"] or r.get("bare", 0) > 0:
            _STARE["ultim_raport"] = now / 1000.0
            try:
                Path(d).mkdir(parents=True, exist_ok=True)
                f, tmp = Path(d) / RAPORT_NUME, Path(d) / (RAPORT_NUME + ".tmp")
                tmp.write_text(json.dumps(raport(con, now), ensure_ascii=False, indent=1, default=float), encoding="utf-8")
                os.replace(tmp, f)
                r["raport"] = str(f)
            except Exception as e:                       # noqa: BLE001
                r["raport_eroare"] = repr(e)[:200]
        return r
    finally:
        con.close()
