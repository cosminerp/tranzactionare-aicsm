"""[AI] Direcția pieței separat de selecție (lista veche, M4 [AI]; protocol B04 / B11, C „Arhitectura”; rularea 48: vocile de
preț spun „scade” pe aproape toate piețele și greșesc împreună când piața urcă, deși ordonează piețele aproape independent).

Întrebarea: din ce câștigă (sau pierde) ansamblul — din NIVELUL comun al barei (o pariere pe direcția întregii piețe, aceeași
pentru toate piețele) sau din SELECȚIE (care piață e mai tare / mai slabă decât celelalte în aceeași bară)? Mandatul cere un
model pentru factorul comun și unul pentru selecția relativă, raportate separat (IC, net), combinate doar la dimensionare și
acoperire. Modulul măsoară, numai citire, influența pe ordine = zero (`brain.decide` neatins):

  1. Datele: aceleași ca `voci_grupare` (fotografia deciziei, Kronos din `predictions`, eticheta netă matură h = 6 din
     `lab_scenarii`), dar cu TOATE barele fotografiate: semnalul ansamblului e cel salvat (cel cu care s-a decis); refacerea
     lui din voci + ponderile barei e verificată unde ponderile simple există. Numai piețele lichide (spread < 1%) cu etichetă.
  2. Descompunerea pe fiecare bară t, pentru ansamblu și pentru fiecare voce: nivelul c_t = media semnalului pe piețele barei,
     selecția e_it = s_it − c_t. Eticheta la fel: mișcarea pieței m_t = media randamentului brut h = 6 pe piețele barei,
     mișcarea proprie = brut − m_t. Raportate separat:
       • partea comună a semnalului = Σ n_t·c_t² / Σ s² (față de 0, semnalul neutru: un nivel constant „scade” contează;
         varianța dintre bare singură l-ar ascunde — încercare picată în test, notată) și semnul nivelului (câte bare spun
         „scade”); `variatie_nivel` = varianța dintre bare / varianța totală, separat;
       • IC de selecție = media pe bare a corelației Spearman între piețe (semnal vs brut; nivelul nu schimbă rangurile);
       • IC de direcție = Spearman pe bare între c_t și m_t, plus nimerirea semnului; IC95 prin bootstrap pe zile.
  3. Netul la frecvență egală (aceleași K = 4 tranzacții pe bară, aceleași piețe lichide, după costuri, h = 6):
       • „actual”   — top K după |s|, latura = semnul lui s (cum alege ansamblul azi);
       • „selecție” — top K după |s − c_t|, latura = semnul abaterii (nivelul scos);
       • „neutru”   — ⌈K/2⌉ LONG cu abaterea cea mai mare + ⌊K/2⌋ SHORT cu cea mai mică (coș fără direcție).
     Diferența actual − selecție = cât aduce (sau costă) nivelul comun la același număr de tranzacții.
  4. Modelul de direcție, separat: reguli fixate aici, numai cu informație de până la T — „vocile” (semnul lui c_t al
     ansamblului), „mom6” / „mom24” (semnul mișcării pieței în ultimele 6 / 24 h, din etichetele deja mature la T), „rev24”
     (invers), „btc24” (mișcarea BTC în 24 h), „long”, „short”, „plat” (fără expunere). Netul unei reguli pe bară = coșul
     tuturor piețelor lichide LONG (media net_long) sau SHORT (media net_short), deci cu costurile fiecărei piețe.
     Walk-forward cu purjare 24 h: pentru fiecare zi, regula cu cel mai bun net pe zilele de până la începutul zilei − 24 h
     (cel puțin 3, cel mult 14), judecată pe ziua respectivă.
  5. Criteriile, preînregistrate ÎNAINTEA rezultatelor de pe stație:
       • selecția: ≥ 14 zile judecate și limita de jos a IC95 (bootstrap pe zile, 2.000) a Δ net zilnic (selecție − actual)
         > 0, la același număr de tranzacții pe bară → propunere: decizia pe abatere + direcția dintr-un model separat;
       • direcția: ≥ 14 zile judecate și limita de jos a IC95 a netului zilnic al regulii alese > 0 (bate „plat” după costuri)
         → propunere de acoperire / dimensionare din model; altfel direcția rămâne în afara deciziei.
     În ambele cazuri rămâne propunere; influența pe ordine rămâne zero până la decizie.
Pasul rulează din `company/coordinator.pas` cel mult o dată la 6 h, pe o conexiune separată numai-citire, și scrie un rând
în `factor_comun`; ruta `/api/factor_comun`."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import voci_grupare as VG

VERSIUNE = "fc-1"
H = VG.H
ZI = VG.ZI
VOCI = list(VG.VOCI)
VOCI_VOT = list(VG.VOCI_VOT)
K_BARA = VG.K_BARA
LICHID_SP = VG.LICHID_SP
MIN_PIETE_BARA = VG.MIN_PIETE_BARA
MIN_BARE_ZI = VG.MIN_BARE_ZI
ZILE_ANTRENARE_MIN = 3
ZILE_ANTRENARE_MAX = 14
PURJARE = 24 * H
MIN_ZILE_EXAMEN = 14
N_BOOT = 2000
SAMANTA = 20261212
PAS_ORE = 6
REGULI_DIRECTIE = ("plat", "vocile", "mom6", "mom24", "rev24", "btc24", "long", "short")
BTC = ("PF_XBTUSD", "PI_XBTUSD", "BTC/USD:USD", "XBT/USD:USD")
SCHEMA = "CREATE TABLE IF NOT EXISTS factor_comun (calculat_la INTEGER PRIMARY KEY, versiune TEXT, rezultat TEXT)"
REGULI = {"versiune": VERSIUNE, "h_eticheta": VG.H_ETICHETA, "piete": f"lichide (spread < {LICHID_SP:.0%}) cu etichetă matură",
          "nivel": "c_t = media semnalului pe piețele barei; selecția = s − c_t",
          "eticheta": "m_t = media randamentului brut h = 6 pe piețele barei; mișcarea proprie = brut − m_t",
          "ic_selectie": "media pe bare a Spearman între piețe (≥ %d piețe în bară)" % MIN_PIETE_BARA,
          "ic_directie": "Spearman pe bare între c_t și m_t; nimerirea semnului; IC95 bootstrap pe zile",
          "frecventa_egala": f"K = {K_BARA} pe bară: actual (|s|), selecție (|s − c_t|), neutru (⌈K/2⌉ LONG + ⌊K/2⌋ SHORT după s − c_t)",
          "directie": {"reguli": list(REGULI_DIRECTIE), "cos": "toate piețele lichide ale barei, media net_long / net_short",
                       "alegere": f"cel mai bun net pe zilele [zi − 24 h − {ZILE_ANTRENARE_MAX} z; zi − 24 h), minimum {ZILE_ANTRENARE_MIN} zile",
                       "intrari": "numai etichete mature la T (mișcarea pieței în ultimele 6 / 24 h) și semnul nivelului ansamblului"},
          "samanta": SAMANTA}
CRITERIU = {"zile_min": MIN_ZILE_EXAMEN, "reesantionare": f"bootstrap pe zile, {N_BOOT}",
            "selectie": "limita de jos a IC95 a Δ net zilnic (selecție − actual) > 0 la același număr de tranzacții pe bară",
            "directie": "limita de jos a IC95 a netului zilnic al regulii alese walk-forward > 0 (bate „plat” după costuri)",
            "efect": "propunere; până la decizie influența pe ordine rămâne zero"}


# ---------------------------------------------------------------- datele
def incarca(con, acum: int, zile: int = VG.ZILE_DATE) -> dict:
    """Ca `voci_grupare.incarca`, dar păstrează și barele fără ponderi salvate (dinainte de 8.12 06:00) și pe cele cu ponderi
    de context: semnalul ansamblului e cel SALVAT în fotografie (cel cu care s-a decis), iar refacerea din voci + ponderi se
    verifică pe barele unde ponderile simple există."""
    tab = VG._tabele(con)
    if not {"lab_scenarii_decizie", "lab_scenarii"} <= tab:
        return {"disponibil": False, "lipsa": sorted({"lab_scenarii_decizie", "lab_scenarii"} - tab)}
    t0 = int(acum) - int(zile) * ZI
    cols = [v for v in VOCI if v != "kronos"]
    D = pd.read_sql("SELECT ts, symbol, ansamblu, " + ", ".join(cols) + " FROM lab_scenarii_decizie "
                    "WHERE ts >= ? AND ts <= ? AND ansamblu IS NOT NULL", con, params=(t0, int(acum)))
    if D.empty:
        return {"disponibil": False, "motiv": "nicio fotografie a deciziei în fereastră"}
    D = D.drop_duplicates(["ts", "symbol"]).reset_index(drop=True)
    D["kronos"] = 0.0
    if "predictions" in tab:
        K = pd.read_sql("SELECT ts, symbol, signal FROM predictions WHERE evaluated IN (0, 1) AND ts >= ? AND ts <= ? "
                        "AND voice = 'kronos' ORDER BY id", con, params=(t0, int(acum)))
        if len(K):
            K = K.drop_duplicates(["ts", "symbol"], keep="first").set_index(["ts", "symbol"])["signal"]
            kr = K.reindex(pd.MultiIndex.from_frame(D[["ts", "symbol"]])).to_numpy(float)
            D["kronos"] = np.where(np.isfinite(kr), kr, 0.0)
    pond, jum = {}, {}
    if "ponderi_decizie" in tab:
        P = pd.read_sql("SELECT ts, ponderi, jumatate FROM ponderi_decizie WHERE ts >= ? AND ts <= ?", con,
                        params=(t0, int(acum)))
        for ts, txt, j in P.itertuples(index=False):
            try:
                w = json.loads(txt)
            except Exception:                            # noqa: BLE001
                continue
            if isinstance(w, dict) and "_context" not in w:
                pond[int(ts)] = [float(w.get(v, 0.0)) for v in VOCI]
                jum[int(ts)] = bool(j)
    E = pd.read_sql("SELECT ts, symbol, sp0, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? "
                    "AND ts <= ? AND net_long_pb IS NOT NULL", con, params=(VG.H_ETICHETA, t0, int(acum)))
    E = E.drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])
    ix = pd.MultiIndex.from_frame(D[["ts", "symbol"]])
    for c in ("sp0", "brut_pb", "net_long_pb", "net_short_pb"):
        D[c] = E[c].reindex(ix).to_numpy(float) if len(E) else np.nan
    for v in VOCI:
        D[v] = pd.to_numeric(D[v], errors="coerce").fillna(0.0).astype(float)
    D["ansamblu"] = pd.to_numeric(D["ansamblu"], errors="coerce").fillna(0.0).astype(float)
    tsv = D["ts"].astype("int64").to_numpy()
    cu_p = np.array([int(t) in pond for t in tsv], dtype=bool)
    rec = {"randuri_cu_ponderi": int(cu_p.sum()), "identice_1e12": 0, "abatere_max": None}
    if cu_p.any():
        Dp = D[cu_p]
        W = np.array([pond[int(t)] for t in Dp["ts"]], dtype=float)
        J = np.array([jum[int(t)] for t in Dp["ts"]], dtype=bool)
        dif = np.abs(VG.semnal(Dp[VOCI].to_numpy(float), W, J) - Dp["ansamblu"].to_numpy(float))
        rec.update({"identice_1e12": int((dif <= 1e-12).sum()), "abatere_max": float(dif.max())})
    return {"disponibil": True, "D": D, "reconstructie": rec}


# ---------------------------------------------------------------- panoul bare × piețe
class Panou(VG.Fereastra):
    """Fereastra lichidă a lui `voci_grupare` (aceleași rânduri, aceleași matrice NL / NS) plus brutul, nivelul pieței și
    coșul LONG / SHORT al fiecărei bare."""

    def __init__(self, D: pd.DataFrame):
        super().__init__(D)
        nb, ns_ = self.valid.shape
        self.B = np.full((nb, ns_), np.nan)
        if len(self.idx):
            self.B[self.tsc, self.symc] = D["brut_pb"].to_numpy(float)[self.idx]
        self.n_t = self.valid.sum(axis=1).astype(float)
        cnt = np.where(self.n_t > 0, self.n_t, 1.0)
        Bz = np.where(self.valid & np.isfinite(self.B), self.B, 0.0)
        self.m_t = np.where(self.n_t > 0, Bz.sum(axis=1) / cnt, np.nan)
        self.L_t = np.where(self.n_t > 0, np.where(self.valid, self.NL, 0.0).sum(axis=1) / cnt, np.nan)
        self.S_t = np.where(self.n_t > 0, np.where(self.valid, self.NS, 0.0).sum(axis=1) / cnt, np.nan)

    def nivel(self, M: np.ndarray) -> np.ndarray:
        cnt = np.where(self.n_t > 0, self.n_t, 1.0)
        return np.where(self.n_t > 0, np.where(self.valid, M, 0.0).sum(axis=1) / cnt, np.nan)

    def abatere(self, s: np.ndarray) -> np.ndarray:
        """s − c_t pe rândurile lichide ale panoului (în ordinea rândurilor lui D); în afara lor 0."""
        M = self._mat(s)
        c = self.nivel(M)
        e = np.zeros(self.n)
        e[self.idx] = s[self.idx] - c[self.tsc]
        return e

    def net_neutru(self, e: np.ndarray, k_bara: np.ndarray = None) -> pd.Series:
        """⌈k/2⌉ LONG cu abaterea cea mai mare + ⌊k/2⌋ SHORT cu cea mai mică, pe fiecare bară; netul mediu pe zi (pb)."""
        nb, ns_ = self.valid.shape
        if not nb or not ns_:
            return pd.Series(dtype=float)
        k = np.full(nb, K_BARA) if k_bara is None else np.asarray(k_bara)
        M = self._mat(e)
        sus = np.where(self.valid, M, -np.inf)
        jos = np.where(self.valid, -M, -np.inf)
        o_sus = np.argsort(-sus, axis=1, kind="stable")
        o_jos = np.argsort(-jos, axis=1, kind="stable")
        tot = np.zeros(nb)
        cnt = np.zeros(nb)
        for b in range(nb):
            kl, ks = int((k[b] + 1) // 2), int(k[b] // 2)
            nv = int(self.n_t[b])
            if k[b] <= 0 or nv < 2:
                continue
            kl, ks = min(kl, nv // 2 + nv % 2), min(ks, nv // 2)
            lo = o_sus[b, :kl]
            luate = set(int(j) for j in lo)
            sh = [int(j) for j in o_jos[b, :ks + kl] if int(j) not in luate][:ks]
            v = list(self.NL[b, lo]) + list(self.NS[b, sh])
            v = [x for x in v if np.isfinite(x)]
            if v:
                tot[b], cnt[b] = float(np.sum(v)), len(v)
        are = cnt > 0
        mb = np.where(are, tot / np.where(are, cnt, 1), 0.0)
        cz = np.bincount(self.bara_zi, are.astype(float), minlength=len(self.zile))
        sz = np.bincount(self.bara_zi, mb, minlength=len(self.zile))
        okz = cz > 0
        return pd.Series(sz[okz] / cz[okz], index=self.zile[okz])


# ---------------------------------------------------------------- măsurile
def _spearman_bare(P: Panou, M: np.ndarray) -> np.ndarray:
    """Corelația Spearman între piețe pe fiecare bară (semnal vs brut); NaN unde bara are < MIN_PIETE_BARA piețe sau fără
    variație."""
    nb = len(P.bare)
    out = np.full(nb, np.nan)
    for b in range(nb):
        ok = P.valid[b] & np.isfinite(P.B[b])
        if ok.sum() < MIN_PIETE_BARA:
            continue
        a = pd.Series(M[b, ok]).rank().to_numpy(float)
        y = pd.Series(P.B[b, ok]).rank().to_numpy(float)
        if np.std(a) == 0 or np.std(y) == 0:
            continue
        out[b] = float(np.corrcoef(a, y)[0, 1])
    return out


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 5:
        return float("nan")
    ra, rb = pd.Series(a[ok]).rank().to_numpy(float), pd.Series(b[ok]).rank().to_numpy(float)
    if np.std(ra) == 0 or np.std(rb) == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def _boot_medie(d: pd.Series, n: int = N_BOOT, seed: int = SAMANTA, dec: int = 2) -> list | None:
    d = d.dropna()
    if len(d) < 2:
        return None
    rng = np.random.default_rng(seed)
    b = rng.choice(d.to_numpy(float), size=(n, len(d)), replace=True).mean(axis=1)
    return [round(float(np.percentile(b, 2.5)), dec), round(float(np.percentile(b, 97.5)), dec)]


def _boot_corelatie(P: Panou, c: np.ndarray, n: int = 500, seed: int = SAMANTA) -> list | None:
    """IC95 al Spearman pe bare (c_t vs m_t) cu bootstrap pe zile întregi (barele aceleiași zile împreună)."""
    ok = np.isfinite(c) & np.isfinite(P.m_t)
    zi = P.bara_zi
    zile = np.unique(zi[ok])
    if len(zile) < 3:
        return None
    rng = np.random.default_rng(seed)
    pe_zi = {z: np.flatnonzero(ok & (zi == z)) for z in zile}
    v = []
    for _ in range(n):
        alese = rng.choice(zile, size=len(zile), replace=True)
        ix = np.concatenate([pe_zi[z] for z in alese])
        r = _spearman(c[ix], P.m_t[ix])
        if np.isfinite(r):
            v.append(r)
    if len(v) < 10:
        return None
    return [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]


def descompune(P: Panou, s: np.ndarray, bootstrap: bool = True) -> dict:
    """Partea comună / de selecție a unui semnal (pe rândurile lui D), cu IC-urile separate."""
    M = P._mat(s)
    v = P.valid
    c = P.nivel(M)
    nb = len(P.bare)
    if not nb or not v.any():
        return {"n": 0}
    x = M[v]
    gm = float(x.mean())
    tot = float(((x - gm) ** 2).sum())
    intre = float(np.nansum(P.n_t * (c - gm) ** 2))
    patrat = float((x ** 2).sum())                       # față de 0 (semnalul neutru): nivelul constant contează și el
    comun0 = float(np.nansum(P.n_t * c ** 2))
    ic_b = _spearman_bare(P, M)
    ic_z = pd.Series(ic_b).groupby(P.bara_zi).mean().dropna()
    okc = np.isfinite(c) & np.isfinite(P.m_t) & (c != 0)
    nim = float(np.mean(np.sign(c[okc]) == np.sign(P.m_t[okc]))) if okc.any() else float("nan")
    acop = float(np.mean(x != 0)) if len(x) else 0.0
    r_dir = _spearman(c, P.m_t)
    out = {"n": int(v.sum()), "acoperire": round(acop, 3),
           "parte_comuna": None if patrat <= 1e-18 else round(comun0 / patrat, 3),
           "variatie_nivel": None if tot <= 1e-18 else round(intre / tot, 3),
           "nivel_mediu": round(float(np.nanmean(c)), 4),
           "bare_scade_pct": round(100 * float(np.mean(c[np.isfinite(c)] < 0)), 1),
           "ic_selectie": None if not np.isfinite(ic_b).any() else round(float(np.nanmean(ic_b)), 4),
           "ic_selectie_t_zile": None if len(ic_z) < 3 or ic_z.std(ddof=1) == 0 else
           round(float(ic_z.mean() / (ic_z.std(ddof=1) / np.sqrt(len(ic_z)))), 2),
           "ic_selectie_ic95": _boot_medie(ic_z, dec=4) if bootstrap else None,
           "ic_directie": None if not np.isfinite(r_dir) else round(r_dir, 4),
           "ic_directie_ic95": _boot_corelatie(P, c) if bootstrap else None,
           "nimerire_directie_pct": None if not np.isfinite(nim) else round(100 * nim, 1)}
    return out


def eticheta(P: Panou) -> dict:
    v = P.valid & np.isfinite(P.B)
    if not v.any():
        return {"n": 0}
    x = P.B[v]
    gm = float(x.mean())
    tot = float(((x - gm) ** 2).sum())
    intre = float(np.nansum(P.n_t * (P.m_t - gm) ** 2))
    patrat = float((x ** 2).sum())
    comun0 = float(np.nansum(P.n_t * P.m_t ** 2))
    mt = P.m_t[np.isfinite(P.m_t)]
    return {"n": int(v.sum()), "parte_comuna": None if patrat <= 1e-18 else round(comun0 / patrat, 3),
            "variatie_nivel": None if tot <= 1e-18 else round(intre / tot, 3),
            "miscare_medie_pb": round(float(mt.mean()), 2), "bare_urca_pct": round(100 * float(np.mean(mt > 0)), 1),
            "abatere_m_pb": round(float(mt.std()), 2)}


# ---------------------------------------------------------------- modelul de direcție
def _btc_idx(P: Panou) -> int | None:
    simb = [str(x) for x in P.simb]
    for b in BTC:
        if b in simb:
            return simb.index(b)
    for i, x in enumerate(simb):
        if "XBT" in x.upper() or x.upper().startswith("BTC"):
            return i
    return None


def _trecut(P: Panou, x: np.ndarray, ore: int) -> np.ndarray:
    """x la bara t − ore (NaN dacă bara lipsește): eticheta h = 6 a barei t − 6 h e matură la t."""
    poz = {int(b): i for i, b in enumerate(P.bare)}
    out = np.full(len(P.bare), np.nan)
    for i, b in enumerate(P.bare):
        j = poz.get(int(b) - ore * H)
        if j is not None:
            out[i] = x[j]
    return out


def reguli_directie(P: Panou, c_ans: np.ndarray) -> dict:
    """Semnul ±1 / 0 al fiecărei reguli pe fiecare bară, numai cu informație de până la T."""
    m6 = _trecut(P, P.m_t, VG.H_ETICHETA)
    m24 = sum(_trecut(P, P.m_t, VG.H_ETICHETA * k) for k in (1, 2, 3, 4))
    bi = _btc_idx(P)
    if bi is not None:
        bx = np.where(P.valid[:, bi], P.B[:, bi], np.nan)
        b24 = sum(_trecut(P, bx, VG.H_ETICHETA * k) for k in (1, 2, 3, 4))
    else:
        b24 = np.full(len(P.bare), np.nan)
    z = lambda a: np.where(np.isfinite(a), np.sign(a), 0.0)   # noqa: E731
    nb = len(P.bare)
    return {"plat": np.zeros(nb), "vocile": z(c_ans), "mom6": z(m6), "mom24": z(m24), "rev24": -z(m24), "btc24": z(b24),
            "long": np.ones(nb), "short": -np.ones(nb)}


def net_directie(P: Panou, d: np.ndarray) -> np.ndarray:
    """Netul pe bară (pb) al coșului lichid în sensul d (LONG = media net_long, SHORT = media net_short, 0 = nimic)."""
    return np.where(d > 0, P.L_t, np.where(d < 0, P.S_t, 0.0))


def _pe_zi(P: Panou, x: np.ndarray, masca: np.ndarray = None) -> pd.Series:
    ok = np.isfinite(x) & (P.n_t > 0)
    if masca is not None:
        ok &= masca
    if not ok.any():
        return pd.Series(dtype=float)
    return pd.Series(x[ok]).groupby(P.zile[P.bara_zi[ok]]).mean()


def _zile_complete(P: Panou) -> list:
    nb = pd.Series(P.n_t > 0).groupby(P.bara_zi).sum()
    return [int(P.zile[i]) for i, n in nb.items() if n >= MIN_BARE_ZI]


# ---------------------------------------------------------------- calculul complet
def _verdict_selectie(n_z: int, ic) -> str:
    if n_z < MIN_ZILE_EXAMEN:
        return f"nematur: {n_z} zile judecate din minimum {MIN_ZILE_EXAMEN}"
    if ic and ic[0] > 0:
        return ("selecția fără nivelul comun bate ansamblul actual pe zile nevăzute, la același număr de tranzacții "
                "(propunere: decizia pe abatere + direcția din model separat; influența rămâne zero până la decizie)")
    if ic and ic[1] < 0:
        return "nivelul comun aduce net: scoaterea lui reduce netul (selecția singură pierde)"
    return "nedovedit: IC95 al Δ net zilnic conține 0"


def _verdict_directie(n_z: int, ic) -> str:
    if n_z < MIN_ZILE_EXAMEN:
        return f"nematur: {n_z} zile judecate din minimum {MIN_ZILE_EXAMEN}"
    if ic and ic[0] > 0:
        return "modelul de direcție bate „plat” după costuri pe zile nevăzute (propunere pentru acoperire / dimensionare)"
    return "nedovedit: direcția nu bate statul pe loc după costuri; rămâne în afara deciziei"


def calculeaza(con, acum: int = None) -> dict:
    t_start = time.time()
    acum = int(acum if acum is not None else time.time() * 1000)
    X = incarca(con, acum)
    out = {"versiune": VERSIUNE, "calculat_la": acum, "reguli": REGULI, "criteriu": CRITERIU,
           "influenta_pe_ordine": "zero: brain.decide neschimbat; selecția, coșul neutru și direcția sunt numai umbră"}
    if not X.get("disponibil"):
        out.update({"disponibil": False, "motiv": X.get("motiv") or X.get("lipsa")})
        return out
    D = X["D"]
    s = D["ansamblu"].to_numpy(float)                    # semnalul salvat: cel cu care s-a decis
    P = Panou(D)
    out["date"] = {"randuri": int(len(D)), "lichide_cu_eticheta": int(P.valid.sum()), "bare": int(len(P.bare)),
                   "piete": int(len(P.simb)), "zile": int(len(P.zile)),
                   "de_la": int(D["ts"].min()), "pana_la": int(D["ts"].max()),
                   "btc": None if _btc_idx(P) is None else str(P.simb[_btc_idx(P)]),
                   "reconstructie": X["reconstructie"]}
    out["eticheta"] = eticheta(P)
    out["ansamblu"] = descompune(P, s)
    out["voci"] = {v: descompune(P, D[v].to_numpy(float), bootstrap=False) for v in VOCI_VOT
                   if np.any(D[v].to_numpy(float) != 0)}
    # netul la frecvență egală, pe toată fereastra și pe zile
    e = P.abatere(s)
    k = P.k_comun(s, e)
    na, ns_, nn = P.net(s, k), P.net(e, k), P.net_neutru(e, k)
    for v, dv in out["voci"].items():
        x = D[v].to_numpy(float)
        ev = P.abatere(x)
        kv = P.k_comun(x, ev)
        dv["net_actual_pb"] = None if P.net(x, kv).empty else round(float(P.net(x, kv).mean()), 2)
        nnv = P.net_neutru(ev, kv)
        dv["net_neutru_pb"] = None if nnv.empty else round(float(nnv.mean()), 2)
    zile = _zile_complete(P)
    k_zi = pd.Series(k).groupby(P.zile[P.bara_zi]).sum() if len(k) else pd.Series(dtype=float)
    rez = []
    for z in zile:
        if z not in na.index:
            continue
        a, b_, c_ = float(na.get(z, np.nan)), float(ns_.get(z, np.nan)), float(nn.get(z, np.nan))
        rez.append({"zi": int(z * ZI), "tranzactii_pe_varianta": int(k_zi.get(z, 0)),
                    "net_actual_pb": round(a, 2), "net_selectie_pb": None if not np.isfinite(b_) else round(b_, 2),
                    "net_neutru_pb": None if not np.isfinite(c_) else round(c_, 2),
                    "delta_pb": None if not np.isfinite(b_) else round(b_ - a, 2),
                    "delta_neutru_pb": None if not np.isfinite(c_) else round(c_ - a, 2)})
    dz = pd.Series([r["delta_pb"] for r in rez], dtype=float)
    dn = pd.Series([r["delta_neutru_pb"] for r in rez], dtype=float)
    ic = _boot_medie(dz)
    n_z = int(dz.notna().sum())
    out["examen_selectie"] = {"zile": rez, "zile_judecate": n_z, "tranzactii": int(k.sum()),
                              "net_actual_pb": None if na.empty else round(float(na.mean()), 2),
                              "net_selectie_pb": None if ns_.empty else round(float(ns_.mean()), 2),
                              "net_neutru_pb": None if nn.empty else round(float(nn.mean()), 2),
                              "delta_medie_pb": None if not n_z else round(float(dz.mean()), 2), "ic95": ic,
                              "delta_neutru_medie_pb": None if not dn.notna().any() else round(float(dn.mean()), 2),
                              "ic95_neutru": _boot_medie(dn),
                              "verdict": _verdict_selectie(n_z, ic)}
    # modelul de direcție: regulile fixe și walk-forward cu purjare 24 h
    c_ans = P.nivel(P._mat(s))
    R = reguli_directie(P, c_ans)
    NR = {r: net_directie(P, d) for r, d in R.items()}
    pe_zi_r = {r: _pe_zi(P, x) for r, x in NR.items()}
    out["directie"] = {"reguli": {r: {"net_pb": None if pz.empty else round(float(pz.mean()), 2),
                                      "bare_activ": int(np.sum(R[r] != 0)),
                                      "nimerire_pct": None if not np.any((R[r] != 0) & np.isfinite(P.m_t)) else round(
                                          100 * float(np.mean(np.sign(P.m_t[(R[r] != 0) & np.isfinite(P.m_t)]) ==
                                                              R[r][(R[r] != 0) & np.isfinite(P.m_t)])), 1)}
                                  for r, pz in pe_zi_r.items()}}
    wf = []
    t_bare = P.bare
    zi_bara = P.zile[P.bara_zi]
    for z in zile:
        ds = z * ZI
        lo = max(int(t_bare.min()), ds - PURJARE - ZILE_ANTRENARE_MAX * ZI)
        m_tr = (t_bare >= lo) & (t_bare < ds - PURJARE)
        z_tr = [zz for zz in zile if m_tr[zi_bara == zz].sum() >= MIN_BARE_ZI]
        if len(z_tr) < ZILE_ANTRENARE_MIN:
            continue
        scor = {}
        for r in REGULI_DIRECTIE:
            pz = _pe_zi(P, NR[r], m_tr)
            pz = pz[pz.index.isin(z_tr)]
            scor[r] = float(pz.mean()) if len(pz) else float("-inf")
        best = max(REGULI_DIRECTIE, key=lambda r: (scor[r], -REGULI_DIRECTIE.index(r)))
        ev = pe_zi_r[best].get(z, np.nan)
        voc = pe_zi_r["vocile"].get(z, np.nan)
        wf.append({"zi": int(ds), "regula": best, "scor_antrenare_pb": round(scor[best], 2), "zile_antrenare": len(z_tr),
                   "net_pb": None if not np.isfinite(ev) else round(float(ev), 2),
                   "net_vocile_pb": None if not np.isfinite(voc) else round(float(voc), 2)})
    dd = pd.Series([w["net_pb"] for w in wf], dtype=float)
    icd = _boot_medie(dd)
    n_d = int(dd.notna().sum())
    out["directie"]["walk_forward"] = {"zile": wf, "zile_judecate": n_d,
                                       "net_mediu_pb": None if not n_d else round(float(dd.mean()), 2), "ic95": icd,
                                       "verdict": _verdict_directie(n_d, icd)}
    a = out["ansamblu"]
    out["concluzie"] = {
        "parte_comuna_semnal": a.get("parte_comuna"), "parte_comuna_eticheta": out["eticheta"].get("parte_comuna"),
        "ic_selectie": a.get("ic_selectie"), "ic_directie": a.get("ic_directie"),
        "nivelul_aduce_pb": None if na.empty or ns_.empty else round(float(na.mean() - ns_.mean()), 2),
        "text": _text(out)}
    out["disponibil"] = True
    out["durata_s"] = round(time.time() - t_start, 2)
    return out


def _text(out: dict) -> str:
    a, et, ex = out["ansamblu"], out["eticheta"], out["examen_selectie"]
    if not a.get("n"):
        return "fără date"
    parti = []
    if a.get("parte_comuna") is not None:
        parti.append(f"{100 * a['parte_comuna']:.0f}% din mărimea semnalului ansamblului (Σs², față de 0) e nivelul comun al "
                     f"barei („scade” pe {a['bare_scade_pct']:.0f}% din bare), față de {100 * (et.get('parte_comuna') or 0):.0f}% "
                     f"din mărimea mișcării pieței (piața a urcat pe {et.get('bare_urca_pct')}% din bare)")
    parti.append(f"IC selecție {a.get('ic_selectie')}, IC direcție {a.get('ic_directie')}")
    if ex.get("net_actual_pb") is not None and ex.get("net_selectie_pb") is not None:
        parti.append(f"la frecvență egală: actual {ex['net_actual_pb']} pb, selecție {ex['net_selectie_pb']} pb, "
                     f"neutru {ex['net_neutru_pb']} pb")
    return "; ".join(parti)


# ---------------------------------------------------------------- pasul periodic și citirea
def pas(con, acum: int = None) -> dict | None:
    """Din `coordinator.pas`: cel mult o dată la PAS_ORE; un rând nou în `factor_comun` (numai adăugare). Calculul rulează pe
    o conexiune separată numai-citire (conexiunea coordonatorului ține BEGIN IMMEDIATE); scrierea e o singură inserare."""
    acum = int(acum if acum is not None else time.time() * 1000)
    con.commit()
    con.execute(SCHEMA)
    con.commit()
    r = con.execute("SELECT MAX(calculat_la) FROM factor_comun").fetchone()
    if r and r[0] is not None and int(r[0]) > acum - PAS_ORE * H:
        return None
    cale = VG._cale(con)
    if cale:
        ro = sqlite3.connect(f"file:{Path(cale).as_posix()}?mode=ro", uri=True, timeout=30)
        try:
            rez = calculeaza(ro, acum)
        finally:
            ro.close()
    else:
        rez = calculeaza(con, acum)
    con.execute("INSERT OR IGNORE INTO factor_comun VALUES (?,?,?)",
                (acum, VERSIUNE, json.dumps(rez, ensure_ascii=False, default=float)))
    con.commit()
    return rez


def sumar(path, live: bool = False) -> dict:
    """Ultimul rând din `factor_comun`; fără rând (sau cu live=True), calculul pe loc pe o conexiune numai-citire."""
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        if not live and "factor_comun" in VG._tabele(con):
            r = con.execute("SELECT calculat_la, rezultat FROM factor_comun ORDER BY calculat_la DESC LIMIT 1").fetchone()
            if r:
                d = json.loads(r[1])
                d["sursa"] = "factor_comun"
                d["randuri_istoric"] = int(con.execute("SELECT COUNT(*) FROM factor_comun").fetchone()[0])
                return d
        d = calculeaza(con)
        d["sursa"] = "calcul_pe_loc"
        return d
    finally:
        con.close()
