"""[AI] U5, partea a doua (mandatul 05, 12.12.2026): familia acțiunilor tokenizate în „Cine urmează?”, pe sesiunea bursei
americane. Versiunea regulilor `urmeaza-act-1`; influență pe ordine: zero (umbră, nu trimite nimic).

De ce separat de `urmeaza.py` (`urmeaza-1`, pilotul crypto C01–C04): examenul U1 al Laboratorului (`validare_urmeaza`,
u1-1) și prima generație (gen-1) citesc TOATE rândurile `uf_*`; o familie nouă scrisă acolo le-ar schimba setul
preînregistrat. Aici familia are tabelele ei (`ufa_*`), aceleași coloane plus familia și starea barei, și pornește NUMAI
dacă fotografia calendarului (`sesiune.citeste`, `ses-1`) spune „verificat” pentru anul curent.

Ce e diferit față de `urmeaza-1` (restul — relațiile, contracția, pragurile de activare, fereastra de 60 de zile,
reantrenarea la 24 de bare — este exact `urmeaza._antreneaza`, refolosit, nu copiat):
  universul       tokenurile acțiunilor / ETF-urilor listate (`sesiune.aplicabil` = „bursa_sua”) cu lumânări pe ≥ 60% din
                  barele „regular” ale ferestrei (și ≥ 60 de bare); pre-IPO (SPCXX, OPENAIX) nu au sesiune → afară;
  timpul          factorul comun (mediana familiei), beta și volatilitatea se calculează NUMAI pe barele „regular”,
                  în ordinea lor (ferestre de 120 / minimum 48 de bare regulare = ~20 / 8 zile de bursă), fără viitor;
  șocul           numai pe o bară „regular”: bara „deschidere” (care conține 9:30 ET) e golul de peste noapte, iar barele
                  „extins” / „inchis” nu au prețul format la bursă — acolo nu se emite nimic;
  orizontul       1 și 3 bare, numai dacă toate barele T + 1 … T + h sunt „regular” în calendar (cunoscut dinainte: nu e
                  informație din viitor); 6 h nu încape într-o sesiune după o bară regulară, deci nu există aici;
  ținta           orice alt membru al familiei, cu date la T și fără șoc propriu (|z| ≥ 2) la bara declanșatorului.
Prognoza scrisă nu se rescrie; rezultatul se adaugă separat (`ufa_rezultate`). Reperul pe aceleași momente și ținte:
frecvențele obișnuite ale țintei pe barele eligibile (`ufa_baze`).

Diagnosticul (o dată la 24 h, `ufa_puls.diagnostic`): regulile `urmeaza-1` aplicate direct familiei (24 h pe zi) — câte
„șocuri” cad pe bara deschiderii / pe barele extinse și închise (golul și prețul fără bursă) față de barele regulare.
Criteriul (preînregistrat la primul pas, `ufa_puls.preinregistrare`, înaintea oricărui rezultat prospectiv): relațiile
familiei adaugă valoare la un orizont numai dacă, pe evenimentele `shadow_prospectiv` emise după preînregistrare, sunt
≥ 14 zile de bursă cu evenimente, iar Brier(frecvențe) − Brier(relații) pe prognozele cu relație are limita bootstrap
(zile întregi, 4.000 de replici) peste 0 cu p Holm ≤ 0,05 pe cele 2 orizonturi; altfel „neconcludent” (sub 14 zile
„insuficient”). Numai citire din `candles`, `news`, `uf_puls`; scrie numai în `ufa_*`."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time

import numpy as np
import pandas as pd

from . import urmeaza as U
from .. import sesiune as S

VERSIUNE = "urmeaza-act-1"
FAMILIE = "actiuni_sua"
H, ZI = U.H, U.ZI
REGULI = {"versiune": VERSIUNE, "familie": FAMILIE, "calendar": S.VERSIUNE, "bare_eligibile": "regular",
          "orizonturi": [1, 3], "fereastra_beta_regulare": 120, "min_beta_regulare": 48, "zile_date": 75,
          "acoperire_regulara_min": 0.6, "min_bare_regulare": 60, "reluare_zile": 14,
          "prag_soc_z": U.REGULI["prag_soc_z"], "soc_min": U.REGULI["soc_min"], "prag_deja_z": U.REGULI["prag_deja_z"],
          "theta_min": U.REGULI["theta_min"], "p_afisare": U.REGULI["p_afisare"], "max_tinte_afisate": U.REGULI["max_tinte_afisate"],
          "prospectiv_ms": U.REGULI["prospectiv_ms"], "reantrenare_bare": U.REGULI["reantrenare_bare"],
          "relatii": {k: U.REGULI[k] for k in ("fereastra_relatii_zile", "k_contractie", "min_episoade", "min_zile", "min_abatere", "min_z")}}
CRITERIU = {"set": "shadow_prospectiv emis după preînregistrare", "min_zile_bursa": 14, "metrica": "Brier multiclasă (sus/jos/fără), prognozele cu relație",
            "reper": "frecvențele obișnuite ale țintei (ufa_baze)", "reesantionare": "zile întregi, 4.000 de replici", "alfa": 0.05,
            "multiple": "Holm pe orizonturile 1 și 3", "samanta": 20261212}
AMPRENTA = hashlib.sha256(json.dumps({"r": REGULI, "c": CRITERIU}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
REIMPROSPATARE_DIAG_MS = 24 * H

SCHEMA = """
CREATE TABLE IF NOT EXISTS ufa_evenimente (event_id TEXT PRIMARY KEY, ts INTEGER, t_emitere INTEGER, sursa TEXT, sens INTEGER, z REAL, r_pb REAL,
  factor_pb REAL, rezidual_pb REAL, emis_la INTEGER, provenienta TEXT, versiune_relatii TEXT, n_universe INTEGER, n_tinte INTEGER, n_deja INTEGER,
  n_fara_date INTEGER, afisate TEXT, abtinere INTEGER, motiv TEXT, stiri TEXT, explicatie TEXT, familie TEXT, stare_bara TEXT, orizonturi TEXT,
  versiune_reguli TEXT);
CREATE TABLE IF NOT EXISTS ufa_prognoze (event_id TEXT, tinta TEXT, h INTEGER, p_sus REAL, p_jos REAL, p_fara REAL, prag_pb REAL, ref REAL,
  cu_relatie INTEGER, PRIMARY KEY (event_id, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ufa_rezultate (event_id TEXT, tinta TEXT, h INTEGER, clasa INTEGER, prima_ora INTEGER, r_pb REAL, scris_la INTEGER,
  PRIMARY KEY (event_id, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ufa_relatii (versiune TEXT, sursa TEXT, sens INTEGER, tinta TEXT, h INTEGER, n INTEGER, zile INTEGER, p_sus REAL,
  p_jos REAL, b_sus REAL, b_jos REAL, abatere REAL, z REAL, directie INTEGER, stare TEXT, PRIMARY KEY (versiune, sursa, sens, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ufa_baze (versiune TEXT, tinta TEXT, h INTEGER, b_sus REAL, b_jos REAL, n INTEGER, PRIMARY KEY (versiune, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ufa_versiuni (versiune TEXT PRIMARY KEY, antrenat_pana INTEGER, de_la INTEGER, piete INTEGER, candidati INTEGER, active INTEGER,
  respinse INTEGER, expira_la INTEGER, creat_la INTEGER, schimbari TEXT);
CREATE TABLE IF NOT EXISTS ufa_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_ufa_ev_ts ON ufa_evenimente (ts);
"""


# ------------------------------------------------------------------------------------------------ datele, pe sesiune
class PiataActiuni:
    """Matricele orare ale familiei, cu aceleași atribute ca `urmeaza.Piata` (ca `urmeaza._antreneaza` să le folosească
    neschimbat). Factorul, beta și volatilitatea: numai pe barele „regular”, în ordinea lor; în afara lor NaN."""

    def __init__(self, con, pana_la_ms: int, simboluri=None, zile: int | None = None):
        R = REGULI
        self.gol, self.sim, self.excluse = True, [], {}
        t1 = (int(pana_la_ms) // H) * H
        t0 = t1 - int(zile or R["zile_date"]) * ZI
        try:
            c = pd.read_sql("SELECT symbol, ts, o, h AS hi, l AS lo, c, v FROM candles WHERE ts >= ? AND ts + ? <= ? AND symbol LIKE '%X/%'",
                            con, params=(t0, H, int(pana_la_ms)))
        except Exception:                                # noqa: BLE001 — fără tabela candles
            return
        if c.empty:
            return
        c = c[c["symbol"].map(S.aplicabil) == "bursa_sua"]
        if c.empty:
            return
        if simboluri is None:
            st_c = S.stari(c["ts"].to_numpy())
            nr = c[st_c == "regular"].groupby("symbol").size()
            n_reg = int((S.stari(np.arange(t0, t1, H)) == "regular").sum())
            prag = max(R["min_bare_regulare"], R["acoperire_regulara_min"] * n_reg)
            simboluri = sorted(s for s in nr.index if nr[s] >= prag)
            self.excluse = {s: int(nr.get(s, 0)) for s in sorted(c["symbol"].unique()) if s not in simboluri}
        c = c[c["symbol"].isin(simboluri)]
        if c.empty or len(set(c["symbol"])) < 2:
            return
        self.sim = sorted(set(c["symbol"]))
        self.grid = np.arange(int(c["ts"].min()), int(c["ts"].max()) + H, H)
        T, N = len(self.grid), len(self.sim)
        hmax = max(max(R["orizonturi"]), max(U.REGULI["orizonturi"]))   # _antreneaza cere și orizontul 6 (rămâne gol aici)
        # starea fiecărei bare, plus hmax bare după capătul grilei (calendarul e cunoscut dinainte)
        self.stare_ext = S.stari(np.arange(int(self.grid[0]), int(self.grid[-1]) + (hmax + 1) * H, H))
        self.stare = self.stare_ext[:T]
        self.reg = self.stare == "regular"
        piv = lambda col: c.pivot(index="ts", columns="symbol", values=col).reindex(index=self.grid, columns=self.sim)
        C, HI, LO, V = piv("c"), piv("hi"), piv("lo"), piv("v")
        inghetat = (V.fillna(0) <= 0) & (HI == LO)
        C, HI, LO = C.mask(inghetat), HI.mask(inghetat), LO.mask(inghetat)
        self.C, self.HI, self.LO = C.to_numpy(float), HI.to_numpy(float), LO.to_numpy(float)
        r = np.log(C / C.shift(1))
        ir = np.flatnonzero(self.reg)
        self.ir = ir
        Rr = r.iloc[ir].reset_index(drop=True)
        ok = Rr.notna().sum(axis=1) >= max(3, N // 4)
        mkt = Rr.median(axis=1).where(ok)
        w, mp = R["fereastra_beta_regulare"], R["min_beta_regulare"]
        beta = (Rr.rolling(w, min_periods=mp).cov(mkt).div(mkt.rolling(w, min_periods=mp).var(), axis=0)).shift(1).clip(-3, 5)
        if N < 4:
            beta = beta * 0.0
        beta = beta.fillna(1.0 if N >= 4 else 0.0)
        rez = Rr.sub(beta.mul(mkt.fillna(0.0), axis=0))
        vol_ant = rez.rolling(w, min_periods=mp).std().shift(1)
        vol_acum = rez.rolling(w, min_periods=mp).std()

        def plin(x):
            a = np.full((T, N), np.nan)
            if len(ir):
                a[ir] = np.asarray(x, dtype=float)
            return a

        self.r = r.to_numpy(float)
        self.mkt = np.full(T, np.nan)
        if len(ir):
            self.mkt[ir] = mkt.to_numpy(float)
        self.beta, self.rez = plin(beta), plin(rez)
        self.z = plin(rez / vol_ant)
        self.vol = plin(vol_acum)
        zz, rr = np.nan_to_num(self.z), np.nan_to_num(self.rez)
        self.soc = self.reg[:, None] & (np.abs(zz) >= R["prag_soc_z"]) & (np.abs(rr) >= R["soc_min"])
        self.deja = np.abs(zz) >= R["prag_deja_z"]
        self._et, self._ok = {}, {}
        self.gol = False

    def ok_orizont(self, h: int) -> np.ndarray:
        """Bara t e eligibilă pentru orizontul h dacă t și t + 1 … t + h sunt toate „regular” (din calendar)."""
        if h not in self._ok:
            T = len(self.grid)
            reg = self.stare_ext == "regular"
            ok = reg[:T].copy()
            for k in range(1, h + 1):
                ok &= reg[k:k + T]
            self._ok[h] = ok
        return self._ok[h]

    def theta(self, h):
        return np.maximum(REGULI["theta_min"], self.vol * np.sqrt(h))

    def etichete(self, h):
        """Ca `urmeaza.Piata.etichete`, dar numai pe barele cu orizontul întreg în sesiunea regulară; restul = 9
        (nu intră nici în frecvențe, nici în relații). Barele încă nematurizate rămân −1."""
        if h in self._et:
            return self._et[h]
        T, N = self.C.shape
        th, ref = self.theta(h), self.C
        cl = np.zeros((T, N), dtype=np.int8)
        prima = np.zeros((T, N), dtype=np.int8)
        nerez = np.isfinite(ref) & np.isfinite(th)
        cl[~nerez] = 9
        for k in range(1, h + 1):
            hi = np.full((T, N), np.nan); lo = np.full((T, N), np.nan)
            if k < T:
                hi[:-k], lo[:-k] = self.HI[k:], self.LO[k:]
            are = np.isfinite(hi) & np.isfinite(lo)
            sus, jos = are & (hi >= ref * (1 + th)), are & (lo <= ref * (1 - th))
            m = nerez & ~are
            cl[m] = 9
            for cond, cod in ((sus & jos, 3), (sus & ~jos, 1), (jos & ~sus, 2)):
                m2 = nerez & are & cond
                cl[m2] = cod; prima[m2] = k
            nerez &= are & ~sus & ~jos
        rh = np.full((T, N), np.nan)
        if h < T:
            rh[:-h] = np.log(self.C[h:] / self.C[:-h])
        cl[max(0, T - h):] = -1
        cl[~self.ok_orizont(h)] = 9
        self._et[h] = (cl, prima, rh)
        return self._et[h]


# ------------------------------------------------------------------------------------------------ poarta și pulsul
def _puls(con, cheie, valoare=None, emis=None):
    if valoare is None:
        r = con.execute("SELECT valoare FROM ufa_puls WHERE cheie = ?", (cheie,)).fetchone()
        return json.loads(r[0]) if r else None
    con.execute("INSERT OR REPLACE INTO ufa_puls VALUES (?, ?, ?)", (cheie, json.dumps(valoare, ensure_ascii=False, default=str), int(emis)))


def poarta(con, acum: int) -> dict:
    """Familia intră numai cu calendarul VERIFICAT pe date (fotografia `sesiune_calendar`, aceeași versiune, anul acoperit)."""
    try:
        d = S.citeste(con)
    except Exception:                                    # noqa: BLE001
        d = {}
    if not d:
        return {"deschisa": False, "motiv": "calendarul de sesiune nu a fost încă verificat (lipsește fotografia sesiune_calendar)"}
    if d.get("versiune") != S.VERSIUNE:
        return {"deschisa": False, "motiv": f"fotografia calendarului e altă versiune ({d.get('versiune')})"}
    if d.get("verdict") != "verificat":
        return {"deschisa": False, "motiv": f"calendarul nu e verificat: {d.get('motiv')}", "verdict": d.get("verdict")}
    if not S.acoperit(int(acum)):
        return {"deschisa": False, "motiv": "anul nu e în calendarul de sărbători"}
    return {"deschisa": True, "motiv": "calendar verificat", "verdict": "verificat", "as_of": d.get("as_of"), "zile_bursa": d.get("zile_bursa")}


def _preinregistreaza(con, emis: int):
    """Scris o singură dată, înainte de orice rezultat prospectiv; nu se rescrie (INSERT OR IGNORE)."""
    con.execute("INSERT OR IGNORE INTO ufa_puls VALUES ('preinregistrare', ?, ?)",
                (json.dumps({"versiune": VERSIUNE, "amprenta": AMPRENTA, "reguli": REGULI, "criteriu": CRITERIU, "creat_la": int(emis)},
                            ensure_ascii=False), int(emis)))


def _diagnostic(con, acum: int, P: PiataActiuni, emis: int, zile: int = 14) -> dict:
    """Regulile `urmeaza-1` aplicate direct familiei (24 h pe zi) față de regulile familiei, pe ultimele `zile` zile."""
    P0 = U.Piata(con, acum, list(P.sim))
    out = {"as_of": int(acum), "zile": zile, "simboluri": len(P.sim), "calculat_la": int(time.time() * 1000)}
    if P0.gol:
        return {**out, "motiv": "fără lumânări"}
    t_min = int(acum) - zile * ZI
    st0 = S.stari(P0.grid)
    m0 = P0.grid >= t_min
    pe_stare = {}
    for s in S.STARI:
        sel = P0.soc[m0 & (st0 == s)]
        rz = np.abs(P0.rez[m0 & (st0 == s)][sel]) * 1e4 if sel.size else np.array([])
        pe_stare[s] = {"socuri": int(sel.sum()), "bare": int((m0 & (st0 == s)).sum()),
                       "rezidual_median_pb": None if rz.size == 0 else round(float(np.median(rz)), 1)}
    tot = sum(v["socuri"] for v in pe_stare.values())
    afara = tot - pe_stare["regular"]["socuri"]
    m1 = P.grid >= t_min
    fam = int(P.soc[m1].sum())
    fara_oriz = int(sum(int(P.soc[i].sum()) for i in np.flatnonzero(m1) if not any(P.ok_orizont(h)[i] for h in REGULI["orizonturi"])))
    out.update({"urmeaza_1_pe_familie": {"socuri": tot, "pe_stare": pe_stare, "in_afara_sesiunii_regulare": afara,
                                         "cota_in_afara": None if tot == 0 else round(afara / tot, 3),
                                         "la_deschidere": pe_stare["deschidere"]["socuri"]},
                "urmeaza_act_1": {"socuri": fam, "toate_pe_bare_regulare": True, "fara_orizont_in_sesiune": fara_oriz,
                                  "emisibile": fam - fara_oriz}})
    return out


# ------------------------------------------------------------------------------------------------ pasul
def pas(con, acum: int, emis: int, max_bare: int = 48, simboluri=None, fortat: bool = False) -> dict | None:
    """Barele închise noi ale familiei, în ordine (aceeași mecanică ca `urmeaza.pas`): (re)antrenare la calendar cu
    `urmeaza._antreneaza`, emiterea declanșatoarelor de pe barele regulare, apoi rezultatele maturizate.
    Idempotent; cel mult o dată pe oră, cu excepția reluării rămase (tranșe de `max_bare`)."""
    con.executescript(SCHEMA)
    R = REGULI
    t_start = time.time()
    p = poarta(con, acum)
    if not p["deschisa"]:
        _puls(con, "puls", {"versiune": VERSIUNE, "oprit": True, "poarta": p, "ultimul_pas": int(emis)}, emis)
        con.commit()
        return {"bare": 0, "motiv": p["motiv"]}
    sp = _puls(con, "stare_pas") or {}
    if not fortat and sp.get("ora") == int(acum) // H and not sp.get("restanta"):
        return None
    _preinregistreaza(con, emis)
    P = PiataActiuni(con, acum, simboluri)
    if P.gol or len(P.sim) < 2:
        _puls(con, "puls", {"versiune": VERSIUNE, "oprit": False, "motiv": "fără lumânări pentru familia acțiunilor", "ultimul_pas": int(emis)}, emis)
        _puls(con, "stare_pas", {"ora": int(acum) // H, "restanta": False}, emis)
        con.commit()
        return {"bare": 0, "motiv": "fără lumânări pentru familia acțiunilor"}
    r = con.execute("SELECT valoare FROM ufa_puls WHERE cheie = 'ultima_bara'").fetchone()
    ult = int(r[0]) if r else int(P.grid[-1]) - R["reluare_zile"] * ZI
    idx = np.flatnonzero(P.grid > ult)
    restanta = False
    if max_bare and len(idx) > int(max_bare):
        idx, restanta = idx[:int(max_bare)], True
    rv = con.execute("SELECT versiune, antrenat_pana FROM ufa_versiuni ORDER BY antrenat_pana DESC LIMIT 1").fetchone()
    versiune, antr = (rv[0], rv[1]) if rv else (None, None)
    rel_mem = baze_mem = None
    n_ev = n_pr = n_fara_oriz = 0

    def incarca(v):
        rel = {}
        for src, sens, tg, h, ps, pj, d, ab in con.execute("SELECT sursa, sens, tinta, h, p_sus, p_jos, directie, abatere FROM ufa_relatii "
                                                           "WHERE versiune = ? AND stare = 'activa'", (v,)):
            rel.setdefault((src, sens), {})[(tg, h)] = (ps, pj, d, ab)
        bz = {(tg, h): (a, b) for tg, h, a, b in con.execute("SELECT tinta, h, b_sus, b_jos FROM ufa_baze WHERE versiune = ?", (v,))}
        return rel, bz

    for i in idx:
        t = int(P.grid[i]); T = t + H
        if antr is None or t - antr >= R["reantrenare_bare"] * H:
            v_nou = f"act-{t}"
            rel, baze = U._antreneaza(P, int(i) - 1, v_nou)   # numai rezultate mature înaintea barei curente
            vechi = {(a, b, c, d) for a, b, c, d in con.execute("SELECT sursa, sens, tinta, h FROM ufa_relatii WHERE versiune = ? AND stare = 'activa'",
                                                                (versiune,))} if versiune else set()
            noi = {(x[1], x[2], x[3], x[4]) for x in rel if x[14] == "activa"}
            con.executemany("INSERT OR IGNORE INTO ufa_relatii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rel)
            con.executemany("INSERT OR IGNORE INTO ufa_baze VALUES (?,?,?,?,?,?)", baze)
            sch = {"aparute": len(noi - vechi), "disparute": len(vechi - noi), "pastrate": len(noi & vechi),
                   "exemple_aparute": [list(x) for x in sorted(noi - vechi)[:5]]}
            con.execute("INSERT OR IGNORE INTO ufa_versiuni VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (v_nou, t, int(P.grid[max(0, int(i) - 1 - R["relatii"]["fereastra_relatii_zile"] * 24)]), len(P.sim), len(rel), len(noi),
                         len(rel) - len(noi), t + R["reantrenare_bare"] * H, int(emis), json.dumps(sch)))
            versiune, antr, rel_mem = v_nou, t, None
        if rel_mem is None:
            rel_mem, baze_mem = incarca(versiune)
        if not P.reg[i]:
            con.execute("INSERT OR REPLACE INTO ufa_puls VALUES ('ultima_bara', ?, ?)", (str(t), int(emis)))
            continue
        hs = [h for h in R["orizonturi"] if P.ok_orizont(h)[i]]
        for j in np.flatnonzero(P.soc[i]):
            src, sens = P.sim[j], int(np.sign(P.z[i, j]))
            eid = f"{t}:{src}:{sens}"
            if not hs:
                n_fara_oriz += 1                          # ultima bară a sesiunii: nicio țintă nu are orizontul întreg în sesiune
                continue
            if con.execute("SELECT 1 FROM ufa_evenimente WHERE event_id = ?", (eid,)).fetchone():
                continue
            are_date = np.isfinite(P.C[i]) & np.isfinite(P.vol[i])
            tinte = [k for k in range(len(P.sim)) if k != j and are_date[k] and not P.deja[i, k]]
            n_deja = int(sum(1 for k in range(len(P.sim)) if k != j and are_date[k] and P.deja[i, k]))
            rs = rel_mem.get((src, sens), {})
            rows, cand = [], []
            for k in tinte:
                tg = P.sim[k]
                for h in hs:
                    b = baze_mem.get((tg, h))
                    if b is None:
                        continue
                    x = rs.get((tg, h))
                    ps, pj = (x[0], x[1]) if x else b
                    rows.append((eid, tg, h, float(ps), float(pj), float(max(0.0, 1 - ps - pj)), float(P.theta(h)[i, k] * 1e4), float(P.C[i, k]), int(bool(x))))
                    if x:
                        cand.append({"tinta": tg, "h": h, "directie": int(x[2]), "p": float(ps if x[2] == 1 else pj),
                                     "obisnuit": float(b[0] if x[2] == 1 else b[1]), "abatere": float(x[3]), "prag_pb": float(P.theta(h)[i, k] * 1e4)})
            best = {}
            for cd in sorted(cand, key=lambda q: -abs(q["abatere"])):
                if cd["p"] >= R["p_afisare"] and cd["tinta"] not in best:
                    best[cd["tinta"]] = cd
            afis = list(best.values())[:R["max_tinte_afisate"]]
            motiv = None
            if not afis:
                motiv = ("nicio relație activă nu pornește din această piață pe acest sens" if not cand else
                         f"{len(cand)} relații active, dar niciuna nu dă țintei cel puțin {R['p_afisare']:.0%} șansă") + " → nimeni cu probabilitate suficientă"
            st = U._stiri(con, src, T - 6 * H, T)
            expl = "știre cunoscută înaintea închiderii barei (asociere, nu cauză dovedită)" if st else "cauză necunoscută la momentul emiterii"
            con.execute("INSERT OR IGNORE INTO ufa_evenimente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, t, T, src, sens, float(P.z[i, j]), float(P.r[i, j] * 1e4), float(P.beta[i, j] * np.nan_to_num(P.mkt[i]) * 1e4),
                         float(P.rez[i, j] * 1e4), int(emis), U._prov(T, emis), versiune, len(P.sim), len(tinte), n_deja, int((~are_date).sum()),
                         json.dumps(afis, ensure_ascii=False), int(not afis), motiv, json.dumps(st, ensure_ascii=False), expl,
                         FAMILIE, str(P.stare[i]), json.dumps(hs), VERSIUNE))
            con.executemany("INSERT OR IGNORE INTO ufa_prognoze VALUES (?,?,?,?,?,?,?,?,?)", rows)
            n_ev += 1; n_pr += len(rows)
        con.execute("INSERT OR REPLACE INTO ufa_puls VALUES ('ultima_bara', ?, ?)", (str(t), int(emis)))
        con.commit()
    # rezultatele maturizate: se ADAUGĂ
    n_rez = 0
    poz = {int(t): k for k, t in enumerate(P.grid)}
    col = {s: k for k, s in enumerate(P.sim)}
    for h in R["orizonturi"]:
        cl, prima, rh = P.etichete(h)
        cer = con.execute("SELECT p.event_id, p.tinta, e.ts FROM ufa_prognoze p JOIN ufa_evenimente e ON e.event_id = p.event_id "
                          "LEFT JOIN ufa_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h "
                          "WHERE p.h = ? AND r.event_id IS NULL AND e.ts + ? <= ?", (h, (h + 1) * H, int(acum))).fetchall()
        out = []
        for eid, tg, ts in cer:
            i, k = poz.get(int(ts)), col.get(tg)
            if i is None or k is None or cl[i, k] < 0:
                continue
            out.append((eid, tg, h, int(cl[i, k]), int(prima[i, k]), None if not np.isfinite(rh[i, k]) else float(rh[i, k] * 1e4), int(emis)))
        con.executemany("INSERT OR IGNORE INTO ufa_rezultate VALUES (?,?,?,?,?,?,?)", out)
        n_rez += len(out)
    dg = _puls(con, "diagnostic")
    if not dg or int(acum) - int(dg.get("as_of") or 0) >= REIMPROSPATARE_DIAG_MS:
        try:
            _puls(con, "diagnostic", _diagnostic(con, acum, P, emis), emis)
        except Exception as e:                           # noqa: BLE001 — diagnosticul nu oprește pasul
            _puls(con, "diagnostic", {"as_of": int(acum), "eroare": repr(e)[:300]}, emis)
    rez = {"versiune": VERSIUNE, "bare": int(len(idx)), "evenimente": n_ev, "prognoze": n_pr, "rezultate": n_rez, "piete": len(P.sim),
           "simboluri": [s.split("/")[0] for s in P.sim], "excluse": {k.split("/")[0]: v for k, v in P.excluse.items()},
           "socuri_fara_orizont": n_fara_oriz, "versiune_relatii": versiune, "restanta": restanta, "poarta": p,
           "durata_ms": int((time.time() - t_start) * 1000)}
    _puls(con, "puls", {**rez, "ultimul_pas": int(emis)}, emis)
    _puls(con, "stare_pas", {"ora": int(acum) // H, "restanta": restanta}, emis)
    con.commit()
    return rez


# ------------------------------------------------------------------------------------------------ citirea (numai citire)
_BRIER_P = ("(p.p_sus - (r.clasa = 1)) * (p.p_sus - (r.clasa = 1)) + (p.p_jos - (r.clasa = 2)) * (p.p_jos - (r.clasa = 2)) + "
            "(p.p_fara - (r.clasa = 0)) * (p.p_fara - (r.clasa = 0))")
_BRIER_B = ("(b.b_sus - (r.clasa = 1)) * (b.b_sus - (r.clasa = 1)) + (b.b_jos - (r.clasa = 2)) * (b.b_jos - (r.clasa = 2)) + "
            "((1 - b.b_sus - b.b_jos) - (r.clasa = 0)) * ((1 - b.b_sus - b.b_jos) - (r.clasa = 0))")
_JOIN = ("FROM ufa_prognoze p JOIN ufa_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h "
         "JOIN ufa_evenimente e ON e.event_id = p.event_id JOIN ufa_baze b ON b.versiune = e.versiune_relatii AND b.tinta = p.tinta AND b.h = p.h")


def examen(con, numai_prospectiv: bool, de_la: int | None = None) -> dict:
    """Pe aceleași momente și ținte: Brier multiclasă al relațiilor față de frecvențele obișnuite, pe orizont."""
    w = "AND e.provenienta = 'shadow_prospectiv'" if numai_prospectiv else ""
    if de_la is not None:
        w += f" AND e.t_emitere >= {int(de_la)}"
    out = {"pe_orizont": {}}
    for h in REGULI["orizonturi"]:
        a = con.execute(f"SELECT COUNT(*), AVG({_BRIER_P}), AVG({_BRIER_B}), SUM(p.cu_relatie), "
                        f"AVG(r.clasa = 1), AVG(r.clasa = 2), AVG(r.clasa = 0) {_JOIN} WHERE r.clasa IN (0, 1, 2) AND p.h = ? {w}", (h,)).fetchone()
        b = con.execute(f"SELECT COUNT(*), AVG({_BRIER_P}), AVG({_BRIER_B}) {_JOIN} WHERE r.clasa IN (0, 1, 2) AND p.h = ? AND p.cu_relatie = 1 {w}",
                        (h,)).fetchone()
        out["pe_orizont"][str(h)] = {"prognoze_cu_rezultat": a[0], "brier_prognoza": a[1], "brier_frecvente": a[2], "cu_relatie": a[3] or 0,
                                     "frecventa_sus": a[4], "frecventa_jos": a[5], "frecventa_fara": a[6],
                                     "pe_relatii": {"prognoze": b[0], "brier_relatii": b[1], "brier_frecvente": b[2]}}
    ev = con.execute(f"SELECT COUNT(*), SUM(abtinere), COUNT(DISTINCT ts / 86400000) FROM ufa_evenimente e WHERE 1 = 1 {w}").fetchone()
    out.update({"declansatoare": ev[0], "abtineri": ev[1] or 0, "zile": ev[2]})
    return out


def verdict(con) -> dict:
    """Criteriul preînregistrat (CRITERIU), pe evenimentele prospective emise după preînregistrare."""
    pre = _puls(con, "preinregistrare")
    if not pre:
        return {"verdict": "insuficient", "motiv": "fără preînregistrare"}
    creat = int(pre["creat_la"])
    zile = con.execute("SELECT COUNT(DISTINCT ts / 86400000) FROM ufa_evenimente WHERE provenienta = 'shadow_prospectiv' AND t_emitere >= ?",
                       (creat,)).fetchone()[0] or 0
    out = {"creat_la": creat, "zile_bursa": int(zile), "min_zile": CRITERIU["min_zile_bursa"], "pe_orizont": {}}
    D = pd.read_sql(f"SELECT e.ts / 86400000 AS zi, p.h, ({_BRIER_B}) - ({_BRIER_P}) AS d {_JOIN} WHERE r.clasa IN (0, 1, 2) AND p.cu_relatie = 1 "
                    "AND e.provenienta = 'shadow_prospectiv' AND e.t_emitere >= ?", con, params=(creat,))
    rng = np.random.default_rng(CRITERIU["samanta"])
    pv = {}
    for h in REGULI["orizonturi"]:
        g = D[D["h"] == h]
        if g.empty:
            out["pe_orizont"][str(h)] = {"prognoze": 0}
            continue
        zs = g.groupby("zi")["d"].agg(["sum", "count"])
        s, n = zs["sum"].to_numpy(float), zs["count"].to_numpy(float)
        k = rng.integers(0, len(s), size=(4000, len(s)))
        boot = s[k].sum(axis=1) / np.maximum(n[k].sum(axis=1), 1)
        p = float((np.sum(boot <= 0) + 1) / (len(boot) + 1))
        pv[h] = p
        out["pe_orizont"][str(h)] = {"prognoze": int(n.sum()), "zile": int(len(s)), "delta_brier": float(s.sum() / n.sum()),
                                     "interval_95": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))], "p": p}
    # Holm pe orizonturile cu date
    ordine = sorted(pv, key=pv.get)
    m = len(REGULI["orizonturi"])
    prec = 0.0
    for r_, h in enumerate(ordine):
        ph = min(1.0, max(prec, pv[h] * (m - r_)))
        prec = ph
        out["pe_orizont"][str(h)]["p_holm"] = ph
    if zile < CRITERIU["min_zile_bursa"]:
        out["verdict"], out["motiv"] = "insuficient", f"{zile} zile de bursă prospective din {CRITERIU['min_zile_bursa']}"
    elif any(out["pe_orizont"][str(h)].get("p_holm", 1.0) <= CRITERIU["alfa"] and out["pe_orizont"][str(h)].get("delta_brier", 0) > 0 for h in pv):
        out["verdict"], out["motiv"] = "valoare_adaugata", "relațiile bat frecvențele (Holm ≤ 0,05)"
    else:
        out["verdict"], out["motiv"] = "neconcludent", "relațiile nu bat frecvențele cu Holm ≤ 0,05"
    return out


def sumar(db, acum_ms: int | None = None, n: int = 20) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = U._ro(db)
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'ufa_puls'").fetchone() is None:
            return {"as_of": acum, "versiune": VERSIUNE, "pornit": False, "poarta": poarta(con, acum),
                    "mesaj": "Familia acțiunilor nu a făcut încă primul pas."}
        ev = []
        for e in con.execute("SELECT * FROM ufa_evenimente ORDER BY ts DESC, ABS(z) DESC LIMIT ?", (int(n),)):
            d = dict(e)
            d["afisate"], d["stiri"], d["orizonturi"] = json.loads(d["afisate"] or "[]"), json.loads(d["stiri"] or "[]"), json.loads(d["orizonturi"] or "[]")
            for a in d["afisate"]:
                x = con.execute("SELECT clasa, prima_ora, r_pb FROM ufa_rezultate WHERE event_id = ? AND tinta = ? AND h = ?",
                                (d["event_id"], a["tinta"], a["h"])).fetchone()
                a["rezultat"] = None if x is None else {"clasa": x[0], "nume": U.CLASE.get(x[0]), "prima_ora": x[1], "r_pb": x[2]}
            ev.append(d)
        v = con.execute("SELECT * FROM ufa_versiuni ORDER BY antrenat_pana DESC LIMIT 1").fetchone()
        pre = _puls(con, "preinregistrare")
        return {"as_of": acum, "versiune": VERSIUNE, "amprenta": AMPRENTA, "pornit": True, "familie": FAMILIE, "reguli": REGULI, "criteriu": CRITERIU,
                "poarta": poarta(con, acum), "puls": _puls(con, "puls"), "preinregistrare": pre and {k: pre[k] for k in ("versiune", "amprenta", "creat_la")},
                "diagnostic": _puls(con, "diagnostic"), "versiune_relatii": dict(v) if v else None,
                "relatii_active": con.execute("SELECT COUNT(*) FROM ufa_relatii WHERE versiune = ? AND stare = 'activa'", (v["versiune"],)).fetchone()[0] if v else 0,
                "examen_tot": examen(con, False), "examen_prospectiv": examen(con, True, pre and pre["creat_la"]), "verdict": verdict(con),
                "zile_prospective": con.execute("SELECT COUNT(DISTINCT ts / 86400000) FROM ufa_evenimente WHERE provenienta = 'shadow_prospectiv'").fetchone()[0],
                "evenimente": ev,
                "nota": "Familia acțiunilor tokenizate (bursa SUA), separată de pilotul crypto: șocuri și ținte numai pe barele regulare ale "
                        "sesiunii (bara deschiderii = golul de noapte), factorul comun al familiei. Umbră: nu schimbă nicio decizie. "
                        "Reluarea nu e dovadă; contează examenul prospectiv preînregistrat."}
    finally:
        con.close()
