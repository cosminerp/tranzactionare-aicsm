"""[AI] Vocile redundante, grupate (protocol C.4 „Decizii asupra vocilor” și „Cum se evită numărarea dublă”; mandatul 13 §3).

Protocolul: „Calculează corelația Spearman a predicțiilor OOF și a erorilor pe ore comune. Dacă |ρ| > 0,80 și eliminarea
uneia nu reduce P&L net la frecvență egală, grupează-le sau păstrează modelul simplu. Contrastează cu permutare pe zile
întregi, cu toate simbolurile aceleiași zile împreună; ablația cere refit, nu doar mascarea după fit.” Mandatul 13 §3 a
găsit pe stație „revenire” și „ml” greșind identic (1,00) și „maestri” la 0,86–0,91 cu ele: în ansamblul cu ponderi egale
(≈ 1/7 fiecare) aceeași informație de preț votează de trei ori.

Ce face (numai citire; influența pe ordine = zero; `brain.decide` rămâne neschimbat):
  1. Datele: fotografia deciziei (`lab_scenarii_decizie`: vocile la bară), vocea Kronos din `predictions` (prima copie),
     ponderile cu care s-a decis fiecare bară (`ponderi_decizie`) și eticheta netă matură la h = 6 (`lab_scenarii`: netul
     LONG / SHORT după spread, comision, alunecare, funding). Ansamblul refăcut din ele = cel salvat (verificat, raportat).
  2. Pe fereastra de antrenare (≤ 14 zile, ≥ 3 zile, purjare 24 h înaintea zilei judecate): ρ Spearman al predicțiilor pe
     rândurile comune (și media pe bară, între piețe), ρ al erorilor y − p (cu un placebo: aceeași voce amestecată în bară,
     ca să se vadă cât din ρ vine numai din ținta comună) și corelația erorilor binare (definiția mandatului 13).
  3. Ablația la frecvență egală: pe fiecare bară aceleași K = 4 piețe lichide (spread < 1%) cu |semnal| maxim, netul la
     h = 6; ansamblul fără o voce = combinația refăcută (ponderile renormalizate), nu masca după calcul. Contrast: vocea
     înlocuită cu valorile ei din ALTĂ zi (aceeași piață, aceeași oră; toate simbolurile zilei împreună), 200 de permutări.
  4. Regula, fixată aici înaintea rezultatelor: o pereche cu |ρ_pred| > 0,80 se grupează dacă eliminarea a cel puțin unuia
     dintre membri NU reduce netul la frecvență egală (Δ ≤ 0 sau p de permutare > 0,05). Grupurile = legătură completă
     (fiecare pereche din grup trece regula). Grupul votează o dată: semnalul = media ponderată a membrilor activi,
     ponderea = media ponderilor lor (în loc de sumă). O voce singură rămâne exact ca acum.
  5. Walk-forward cu purjare 24 h: fiecare zi e judecată cu grupurile alese numai din zilele anterioare (până la începutul
     zilei − 24 h); comparația ansamblu actual / ansamblu grupat pe aceleași bare, aceleași piețe, același număr de
     tranzacții pe bară; bootstrap pe zile.
  6. Criteriul de adoptare (preînregistrat): ≥ 14 zile judecate și limita de jos a IC95 (bootstrap pe zile, 2.000) a
     diferenței zilnice de net la frecvență egală > 0 pb, fără mai puține piețe peste pragurile de semnal. Până atunci (și
     după, până la decizia de promovare) ansamblul grupat e numai umbră.
Pasul rulează din `company/coordinator.pas` cel mult o dată la 6 h și scrie un rând în `voci_grupare`; ruta `/api/voci`."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from itertools import permutations
from pathlib import Path

import numpy as np
import pandas as pd

from . import brain as B

VERSIUNE = "voci-grup-1"
H = 3_600_000
ZI = 86_400_000
VOCI = list(B.VOCI)                                   # ordinea din decizie (aceeași ordine a sumelor ca brain._combina)
VOCI_VOT = [v for v in VOCI if v not in B.FARA_VOT_ORAR]
PRAG_RHO = 0.80
ZILE_ANTRENARE_MAX = 14
ZILE_ANTRENARE_MIN = 3
PURJARE = 24 * H
H_ETICHETA = 6
K_BARA = 4
LICHID_SP = 0.01
MIN_PIETE_BARA = B.MIN_RANG
MIN_BARE_ZI = 12
MIN_RANDURI_RHO = 200
N_PERMUTARI = 200
N_PERMUTARI_WF = 100                                # pe fiecare zi a walk-forward-ului (rezoluția p: 1/101)
ALFA = 0.05
SAMANTA = 20261212
N_BOOT = 2000
MIN_ZILE_EXAMEN = 14
ZILE_DATE = 35                                      # 14 zile de antrenare + cel mult 21 de zile judecate
PAS_ORE = 6
PRAGURI_FRECVENTA = (0.05, 0.18, 0.35)
SCHEMA = ("CREATE TABLE IF NOT EXISTS voci_grupare (calculat_la INTEGER PRIMARY KEY, versiune TEXT, rezultat TEXT)")
REGULI = {"versiune": VERSIUNE, "prag_rho": PRAG_RHO, "rho": "Spearman al predicțiilor pe rândurile comune (ore × piețe)",
          "zile_antrenare": [ZILE_ANTRENARE_MIN, ZILE_ANTRENARE_MAX], "purjare_ore": PURJARE // H, "h_eticheta": H_ETICHETA,
          "frecventa_egala": f"top {K_BARA} piețe lichide (spread < {LICHID_SP:.0%}) după |semnal| pe fiecare bară",
          "permutari": N_PERMUTARI, "alfa": ALFA, "samanta": SAMANTA,
          "grupare": "|ρ| > 0,80 și eliminarea unuia nu reduce netul (Δ ≤ 0 sau p > 0,05); legătură completă",
          "vot_grup": "semnal = media ponderată a membrilor activi; pondere = media ponderilor membrilor activi"}
CRITERIU = {"zile_min": MIN_ZILE_EXAMEN, "metrica": "Δ net zilnic (grupat − actual) la frecvență egală, pb, h = 6",
            "reesantionare": f"bootstrap pe zile, {N_BOOT}", "prag": "limita de jos a IC95 > 0",
            "conditie": "fără mai puține piețe peste pragurile de semnal 0,05 / 0,18 / 0,35",
            "efect": "propunere de promovare; până la decizie influența pe ordine rămâne zero"}


# ---------------------------------------------------------------- combinația (aceeași aritmetică ca brain._combina)
def _ponderi_active(S: np.ndarray, W: np.ndarray, fara=()) -> np.ndarray:
    wv = np.array(W, dtype=float, copy=True)
    for j, v in enumerate(VOCI):
        if v in B.TAC_LA_ZERO:
            wv[:, j] = np.where(S[:, j] != 0, wv[:, j], 0.0)
        if v in fara:
            wv[:, j] = 0.0
    return wv


def combina(S: np.ndarray, W: np.ndarray, grupuri=None, fara=()) -> np.ndarray:
    """Media ponderată a vocilor, exact ca `brain._combina` (aceleași sume, în aceeași ordine) când nu există grupuri.
    Cu grupuri: fiecare grup contribuie o dată (suma membrilor activi împărțită la câți sunt activi, la numărător și la
    numitor). `fara` = ablația: vocea scoasă, ponderile celorlalte renormalizate (combinația refăcută)."""
    wv = _ponderi_active(S, W, fara)
    gr = [g for g in (grupuri or []) if len(g) > 1]
    if not gr:
        tot = 0
        for j in range(len(VOCI)):
            tot = tot + wv[:, j]
        tot = np.where(tot == 0.0, 1.0, tot)
        acc = 0
        for j in range(len(VOCI)):
            acc = acc + S[:, j] * wv[:, j]
        return acc / tot
    idx = {v: j for j, v in enumerate(VOCI)}
    in_grup = {v for g in gr for v in g}
    num, den = 0.0, 0.0
    for v in VOCI:                                      # vocile singure: exact ca acum
        if v not in in_grup:
            j = idx[v]
            num = num + S[:, j] * wv[:, j]
            den = den + wv[:, j]
    for g in gr:
        js = [idx[v] for v in g]
        n_act = np.maximum(sum((wv[:, j] > 0).astype(float) for j in js), 1.0)
        num = num + sum(S[:, j] * wv[:, j] for j in js) / n_act
        den = den + sum(wv[:, j] for j in js) / n_act
    den = np.where(np.asarray(den) == 0.0, 1.0, den)
    return num / den


def semnal(S, W, jum, grupuri=None, fara=()) -> np.ndarray:
    s = np.clip(combina(S, W, grupuri, fara), -1, 1)
    return np.where(jum, s * 0.5, s)


# ---------------------------------------------------------------- datele
def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')").fetchall()}


def incarca(con, acum: int, zile: int = ZILE_DATE) -> dict:
    tab = _tabele(con)
    if not {"lab_scenarii_decizie", "ponderi_decizie", "lab_scenarii"} <= tab:
        return {"disponibil": False, "lipsa": sorted({"lab_scenarii_decizie", "ponderi_decizie", "lab_scenarii"} - tab)}
    t0 = int(acum) - int(zile) * ZI
    cols = [v for v in VOCI if v != "kronos"]
    D = pd.read_sql("SELECT ts, symbol, ansamblu, " + ", ".join(cols) + " FROM lab_scenarii_decizie "
                    "WHERE ts >= ? AND ts <= ? AND ansamblu IS NOT NULL", con, params=(t0, int(acum)))
    if D.empty:
        return {"disponibil": False, "motiv": "nicio fotografie a deciziei în fereastră"}
    D["kronos"] = 0.0
    n_kr = 0
    if "predictions" in tab:
        K = pd.read_sql("SELECT ts, symbol, signal FROM predictions WHERE evaluated IN (0, 1) AND ts >= ? AND ts <= ? "
                        "AND voice = 'kronos' ORDER BY id", con, params=(t0, int(acum)))
        if len(K):
            K = K.drop_duplicates(["ts", "symbol"], keep="first").set_index(["ts", "symbol"])["signal"]
            kr = K.reindex(pd.MultiIndex.from_frame(D[["ts", "symbol"]])).to_numpy(float)
            D["kronos"] = np.where(np.isfinite(kr), kr, 0.0)
            n_kr = int(np.isfinite(kr).sum())
    P = pd.read_sql("SELECT ts, ponderi, jumatate FROM ponderi_decizie WHERE ts >= ? AND ts <= ?", con,
                    params=(t0, int(acum)))
    pond, jum, ctx = {}, {}, set()
    for ts, txt, j in P.itertuples(index=False):
        try:
            w = json.loads(txt)
        except Exception:                                # noqa: BLE001
            continue
        if isinstance(w, dict) and "_context" in w:
            ctx.add(int(ts))
        pond[int(ts)] = [float(w.get(v, 0.0)) if isinstance(w, dict) else 0.0 for v in VOCI]
        jum[int(ts)] = bool(j)
    tsv = D["ts"].astype("int64").to_numpy()
    are_p = np.array([t in pond and t not in ctx for t in tsv])
    fara_p = int((~np.array([t in pond for t in tsv])).sum())
    bare_ctx = int(len({t for t in tsv if t in ctx}))
    D = D[are_p].reset_index(drop=True)
    E = pd.read_sql("SELECT ts, symbol, sp0, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? "
                    "AND ts <= ? AND net_long_pb IS NOT NULL", con, params=(H_ETICHETA, t0, int(acum)))
    E = E.drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])
    ix = pd.MultiIndex.from_frame(D[["ts", "symbol"]])
    for c in ("sp0", "brut_pb", "net_long_pb", "net_short_pb"):
        D[c] = E[c].reindex(ix).to_numpy(float) if len(E) else np.nan
    for v in VOCI:
        D[v] = pd.to_numeric(D[v], errors="coerce").fillna(0.0).astype(float)
    W = np.array([pond[int(t)] for t in D["ts"]], dtype=float) if len(D) else np.zeros((0, len(VOCI)))
    J = np.array([jum[int(t)] for t in D["ts"]], dtype=bool) if len(D) else np.zeros(0, bool)
    return {"disponibil": bool(len(D)), "D": D, "W": W, "J": J, "kronos_randuri": n_kr, "fara_ponderi": fara_p,
            "bare_cu_context": bare_ctx, "motiv": None if len(D) else "nicio bară cu ponderile salvate"}


def _S(D: pd.DataFrame) -> np.ndarray:
    return D[VOCI].to_numpy(float)


# ---------------------------------------------------------------- măsurile
def _rang(x: np.ndarray) -> np.ndarray:
    return pd.Series(x).rank().to_numpy(float)


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3:
        return float("nan")
    ra, rb = _rang(a), _rang(b)
    if np.std(ra) == 0 or np.std(rb) == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def _spearman_pe_bara(ts: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    """Media pe bare a corelației Spearman între piețe (bare cu ≥ MIN_PIETE_BARA piețe și variație)."""
    if len(ts) == 0:
        return float("nan")
    df = pd.DataFrame({"ts": ts, "a": a, "b": b})
    ra = df.groupby("ts")["a"].rank().to_numpy(float)
    rb = df.groupby("ts")["b"].rank().to_numpy(float)
    tsc = np.unique(ts, return_inverse=True)[1]
    n = np.bincount(tsc).astype(float)
    sa, sb = np.bincount(tsc, ra), np.bincount(tsc, rb)
    saa, sbb, sab = np.bincount(tsc, ra * ra), np.bincount(tsc, rb * rb), np.bincount(tsc, ra * rb)
    with np.errstate(invalid="ignore", divide="ignore"):
        cov = sab / n - (sa / n) * (sb / n)
        va, vb = saa / n - (sa / n) ** 2, sbb / n - (sb / n) ** 2
        r = cov / np.sqrt(va * vb)
    ok = (n >= MIN_PIETE_BARA) & (va > 1e-12) & (vb > 1e-12) & np.isfinite(r)
    return float(np.mean(r[ok])) if ok.any() else float("nan")


class Fereastra:
    """Rândurile lichide cu etichetă ale unei ferestre, pregătite o dată ca matrice bare × piețe: selecția la frecvență
    egală și netul pe zi se calculează apoi pentru orice semnal fără sortări complete (permutările rulează de sute de ori)."""

    def __init__(self, D: pd.DataFrame):
        self.n = len(D)
        sp = D["sp0"].to_numpy(float)
        nl = D["net_long_pb"].to_numpy(float)
        self.idx = np.flatnonzero((sp < LICHID_SP) & np.isfinite(nl))
        ts = D["ts"].to_numpy("int64")[self.idx]
        self.bare, self.tsc = np.unique(ts, return_inverse=True)
        self.simb, self.symc = np.unique(D["symbol"].to_numpy()[self.idx], return_inverse=True) if len(self.idx) \
            else (np.zeros(0, object), np.zeros(0, int))
        self.zile, self.bara_zi = np.unique(self.bare // ZI, return_inverse=True)
        nb, ns_ = len(self.bare), len(self.simb)
        self.NL = np.full((nb, ns_), np.nan)
        self.NS = np.full((nb, ns_), np.nan)
        self.NL[self.tsc, self.symc] = nl[self.idx]
        self.NS[self.tsc, self.symc] = D["net_short_pb"].to_numpy(float)[self.idx]
        self.valid = np.zeros((nb, ns_), bool)
        self.valid[self.tsc, self.symc] = True

    def _mat(self, s: np.ndarray) -> np.ndarray:
        M = np.zeros(self.valid.shape)
        M[self.tsc, self.symc] = s[self.idx]
        return M

    def k_comun(self, *semnale) -> np.ndarray:
        """Același număr de tranzacții pe bară pentru toate variantele: min(K, candidați cu semnal ≠ 0 în fiecare)."""
        k = np.full(len(self.bare), K_BARA)
        for s in semnale:
            k = np.minimum(k, np.bincount(self.tsc, (s[self.idx] != 0).astype(float), minlength=len(self.bare)).astype(int))
        return k

    def net(self, s: np.ndarray, k_bara: np.ndarray = None) -> pd.Series:
        """Netul mediu pe zi (pb, h = 6) al celor k piețe alese pe fiecare bară (|s| maxim; egalitățile după piață)."""
        nb, ns_ = self.valid.shape
        if not nb or not ns_:
            return pd.Series(dtype=float)
        k = np.full(nb, K_BARA) if k_bara is None else np.asarray(k_bara)
        M = self._mat(s)
        A = np.where(self.valid, np.abs(M), -1.0)
        kk = min(K_BARA, ns_)
        top = np.argpartition(-A, kk - 1, axis=1)[:, :kk] if ns_ > kk else np.tile(np.arange(ns_), (nb, 1))
        r = np.arange(nb)[:, None]
        At = A[r, top]
        o = np.lexsort((top, -At), axis=1)                    # ordinea în top: |s| descrescător, apoi indicele pieței
        top = np.take_along_axis(top, o, axis=1)
        alese = np.arange(top.shape[1])[None, :] < k[:, None]
        sg = np.sign(M[r, top])
        v = np.where(sg > 0, self.NL[r, top], np.where(sg < 0, self.NS[r, top], np.nan))
        v = np.where(alese, v, np.nan)
        cnt = np.isfinite(v).sum(axis=1)
        are = cnt > 0
        mb = np.where(are, np.nansum(v, axis=1) / np.where(are, cnt, 1), 0.0)
        cz = np.bincount(self.bara_zi, are.astype(float), minlength=len(self.zile))
        sz = np.bincount(self.bara_zi, mb, minlength=len(self.zile))
        okz = cz > 0
        return pd.Series(sz[okz] / cz[okz], index=self.zile[okz])


def net_frecventa_egala(D: pd.DataFrame, s: np.ndarray, k_bara=None) -> pd.Series:
    F = Fereastra(D)
    if isinstance(k_bara, dict):
        k_bara = np.array([int(k_bara.get(int(b), 0)) for b in F.bare])
    return F.net(s, k_bara)


def _ic_bara(D: pd.DataFrame, s: np.ndarray) -> float | None:
    v = _spearman_pe_bara(D["ts"].to_numpy("int64"), s, D["brut_pb"].to_numpy(float))
    return None if not np.isfinite(v) else round(v, 4)


def _zile_complete(D: pd.DataFrame) -> list:
    z = D.loc[np.isfinite(D["net_long_pb"].to_numpy(float)), "ts"].astype("int64") // ZI
    nb = D.loc[z.index].groupby(z)["ts"].nunique()
    return [int(d) for d, n in nb.items() if n >= MIN_BARE_ZI]


def _permutari(n: int, rng, nmax: int = N_PERMUTARI) -> list:
    if n < 2:
        return []
    if math.factorial(n) <= 5040:
        der = [p for p in permutations(range(n)) if all(p[i] != i for i in range(n))]
        if len(der) <= nmax:
            return [np.array(p) for p in der]
        alese = rng.choice(len(der), size=nmax, replace=False)
        return [np.array(der[i]) for i in alese]
    out = []
    while len(out) < nmax:
        p = rng.permutation(n)
        if np.all(p != np.arange(n)):
            out.append(p)
    return out


class _Permutator:
    """Valorile unei voci din ALTĂ zi: aceeași piață, aceeași oră; toate simbolurile zilei se mută împreună."""

    def __init__(self, D: pd.DataFrame):
        ts = D["ts"].to_numpy("int64")
        self.zile, self.zi_i = np.unique(ts // ZI, return_inverse=True)
        self.ora = (ts % ZI) // H
        self.symc, self.symv = np.unique(D["symbol"].to_numpy(), return_inverse=True)

    def tabel(self, x: np.ndarray) -> np.ndarray:
        A = np.full((len(self.zile), 24, len(self.symc)), np.nan)
        A[self.zi_i, self.ora, self.symv] = x
        return A

    def aplica(self, A: np.ndarray, perm: np.ndarray) -> np.ndarray:
        out = A[perm[self.zi_i], self.ora, self.symv]
        return np.where(np.isfinite(out), out, 0.0)


def corelatii(D: pd.DataFrame, rng=None) -> list:
    rng = rng or np.random.default_rng(SAMANTA)
    S = _S(D)
    ts = D["ts"].to_numpy("int64")
    brut = D["brut_pb"].to_numpy(float)
    are_y = np.isfinite(brut)
    y = (brut > 0).astype(float)
    out = []
    for i, a in enumerate(VOCI_VOT):
        for b in VOCI_VOT[i + 1:]:
            ja, jb = VOCI.index(a), VOCI.index(b)
            m = (S[:, ja] != 0) & (S[:, jb] != 0)
            n = int(m.sum())
            rp = _spearman(S[m, ja], S[m, jb]) if n >= MIN_RANDURI_RHO else float("nan")
            rpb = _spearman_pe_bara(ts[m], S[m, ja], S[m, jb]) if n >= MIN_RANDURI_RHO else float("nan")
            me = m & are_y
            re_ = rpl = rbin = float("nan")
            if me.sum() >= MIN_RANDURI_RHO:
                ea = y[me] - B.signal_to_prob(S[me, ja])
                eb = y[me] - B.signal_to_prob(S[me, jb])
                re_ = _spearman(ea, eb)
                sb = pd.Series(S[me, jb]).groupby(ts[me]).transform(lambda x: x.sample(frac=1.0, random_state=int(rng.integers(1 << 30))).to_numpy())
                rpl = _spearman(ea, y[me] - B.signal_to_prob(sb.to_numpy(float)))
                ga = (np.sign(S[me, ja]) != np.sign(brut[me])).astype(float)
                gb = (np.sign(S[me, jb]) != np.sign(brut[me])).astype(float)
                if ga.std() > 0 and gb.std() > 0:
                    rbin = float(np.corrcoef(ga, gb)[0, 1])
            out.append({"a": a, "b": b, "n": n,
                        "rho_pred": None if not np.isfinite(rp) else round(rp, 3),
                        "rho_pred_pe_bara": None if not np.isfinite(rpb) else round(rpb, 3),
                        "rho_err": None if not np.isfinite(re_) else round(re_, 3),
                        "rho_err_placebo": None if not np.isfinite(rpl) else round(rpl, 3),
                        "rho_err_binar": None if not np.isfinite(rbin) else round(rbin, 3)})
    return out


def ablatie(D: pd.DataFrame, W: np.ndarray, J: np.ndarray, a: str, b: str, rng=None, n_perm: int = N_PERMUTARI) -> dict:
    """Valoarea fiecărui membru al perechii dat fiind celălalt: net(ansamblu întreg) − net(fără membru), la frecvență
    egală, pe zile; contrastul = membrul înlocuit cu valorile lui din altă zi (permutare pe zile întregi). Permutările
    rulează numai când pot schimba decizia: un membru cu Δ ≤ 0 (sau cu p > α) decide deja gruparea."""
    rng = rng or np.random.default_rng(SAMANTA)
    S = _S(D)
    F = Fereastra(D)
    s_full = semnal(S, W, J)
    pm = _Permutator(D)
    perms = _permutari(len(pm.zile), rng, n_perm)
    out, fara = {}, {}
    for x in (a, b):
        s_fara = semnal(S, W, J, fara=(x,))
        kb = F.k_comun(s_full, s_fara)
        d = (F.net(s_full, kb) - F.net(s_fara, kb)).dropna()
        obs = float(d.mean()) if len(d) else float("nan")
        fara[x] = s_fara
        out[x] = {"delta_pb": None if not np.isfinite(obs) else round(obs, 2), "p_permutare": None, "permutari": 0,
                  "eliminarea_reduce_netul": False, "_obs": obs}
    decis = any(not (np.isfinite(out[x]["_obs"]) and out[x]["_obs"] > 0) for x in (a, b))
    for x in (a, b):
        if decis or not perms:
            continue
        obs, s_fara = out[x]["_obs"], fara[x]
        j = VOCI.index(x)
        A = pm.tabel(S[:, j])
        ge = 0
        for pr in perms:
            Sp = S.copy()
            Sp[:, j] = pm.aplica(A, pr)
            sp = semnal(Sp, W, J)
            kp = F.k_comun(sp, s_fara)
            dp = (F.net(sp, kp) - F.net(s_fara, kp)).dropna()
            if len(dp) and float(dp.mean()) >= obs:
                ge += 1
        p = (1 + ge) / (1 + len(perms))
        out[x].update({"p_permutare": round(p, 4), "permutari": len(perms), "eliminarea_reduce_netul": bool(p <= ALFA)})
        if p > ALFA:
            decis = True
    for x in (a, b):
        out[x].pop("_obs")
    out["grupeaza"] = not (out[a]["eliminarea_reduce_netul"] and out[b]["eliminarea_reduce_netul"])
    return out


def alege_grupuri(D: pd.DataFrame, W: np.ndarray, J: np.ndarray, rng=None, n_perm: int = N_PERMUTARI) -> dict:
    """Corelațiile, ablația perechilor peste prag și grupurile (legătură completă) pe o fereastră de antrenare."""
    rng = rng or np.random.default_rng(SAMANTA)
    cor = corelatii(D, rng)
    cand = sorted([c for c in cor if c["rho_pred"] is not None and abs(c["rho_pred"]) > PRAG_RHO],
                  key=lambda c: -abs(c["rho_pred"]))
    ok = {}
    abl = []
    for c in cand:
        r = ablatie(D, W, J, c["a"], c["b"], rng, n_perm)
        ok[frozenset((c["a"], c["b"]))] = r["grupeaza"]
        abl.append({"pereche": f"{c['a']}–{c['b']}", "rho_pred": c["rho_pred"], **r})
    grup = {v: {v} for v in VOCI_VOT}
    for c in cand:
        ga, gb = grup[c["a"]], grup[c["b"]]
        if ga is gb:
            continue
        if all(ok.get(frozenset((x, y)), False) for x in ga for y in gb):
            g = ga | gb
            for v in g:
                grup[v] = g
    gr = []
    for v in VOCI_VOT:
        g = sorted(grup[v], key=VOCI.index)
        if len(g) > 1 and g not in gr:
            gr.append(g)
    return {"corelatii": cor, "ablatie": abl, "grupuri": gr}


def ponderi_efective(w: dict, grupuri: list) -> dict:
    """Cât cântărește fiecare voce în ansamblul grupat (toate active), față de ponderile salvate."""
    in_g = {v: g for g in grupuri for v in g}
    raw = {}
    for v in VOCI:
        x = float(w.get(v, 0.0))
        raw[v] = x / len(in_g[v]) if v in in_g else x
    tot = sum(raw.values()) or 1.0
    return {v: round(x / tot, 4) for v, x in raw.items()}


def _boot(d: pd.Series, n: int = N_BOOT, seed: int = SAMANTA) -> list | None:
    d = d.dropna()
    if len(d) < 2:
        return None
    rng = np.random.default_rng(seed)
    b = rng.choice(d.to_numpy(float), size=(n, len(d)), replace=True).mean(axis=1)
    return [round(float(np.percentile(b, 2.5)), 2), round(float(np.percentile(b, 97.5)), 2)]


# ---------------------------------------------------------------- calculul complet
def calculeaza(con, acum: int = None, n_perm: int = N_PERMUTARI) -> dict:
    t_start = time.time()
    acum = int(acum if acum is not None else time.time() * 1000)
    X = incarca(con, acum)
    out = {"versiune": VERSIUNE, "calculat_la": acum, "reguli": REGULI, "criteriu": CRITERIU,
           "influenta_pe_ordine": "zero: brain.decide neschimbat; ansamblul grupat e numai umbră"}
    if not X.get("disponibil"):
        out.update({"disponibil": False, "motiv": X.get("motiv") or X.get("lipsa")})
        return out
    D, W, J = X["D"], X["W"], X["J"]
    S = _S(D)
    s_ref = semnal(S, W, J)
    salvat = D["ansamblu"].to_numpy(float)
    dif = np.abs(s_ref - salvat)
    out["date"] = {"randuri": int(len(D)), "bare": int(D["ts"].nunique()), "piete": int(D["symbol"].nunique()),
                   "de_la": int(D["ts"].min()), "pana_la": int(D["ts"].max()),
                   "cu_eticheta_h6": int(np.isfinite(D["net_long_pb"].to_numpy(float)).sum()),
                   "kronos_randuri": X["kronos_randuri"], "fara_ponderi": X["fara_ponderi"], "bare_cu_context": X["bare_cu_context"],
                   "reconstructie": {"identice_1e12": int((dif <= 1e-12).sum()), "identice_1e9": int((dif <= 1e-9).sum()),
                                     "randuri": int(len(D)), "abatere_max": float(dif.max()) if len(dif) else None}}
    rng = np.random.default_rng(SAMANTA)
    ts = D["ts"].to_numpy("int64")
    # grupurile de acum (pentru barele următoare): fereastra până la acum − 24 h
    lim = acum - PURJARE
    m_now = (ts < lim) & (ts >= lim - ZILE_ANTRENARE_MAX * ZI)
    Dn = D[m_now].reset_index(drop=True)
    acum_g = {"fereastra": [int(lim - ZILE_ANTRENARE_MAX * ZI), int(lim)], "randuri": int(len(Dn)),
              "zile": len(_zile_complete(Dn)) if len(Dn) else 0}
    if len(Dn) and acum_g["zile"] >= ZILE_ANTRENARE_MIN:
        g = alege_grupuri(Dn, W[m_now], J[m_now], rng, n_perm)
        w_ult = dict(zip(VOCI, W[-1])) if len(W) else {}
        acum_g.update(g)
        acum_g["ponderi_salvate"] = {v: round(float(x), 4) for v, x in w_ult.items()}
        acum_g["ponderi_efective_grupat"] = ponderi_efective(w_ult, g["grupuri"])
    else:
        acum_g["motiv"] = f"sub {ZILE_ANTRENARE_MIN} zile complete înainte de acum − 24 h"
    out["acum"] = acum_g
    # walk-forward cu purjare 24 h
    zile = _zile_complete(D)
    t_first = int(ts.min())
    rez = []
    for z in zile:
        ds = z * ZI
        lo = max(t_first, ds - PURJARE - ZILE_ANTRENARE_MAX * ZI)
        m_tr = (ts >= lo) & (ts < ds - PURJARE)
        m_ev = (ts >= ds) & (ts < ds + ZI)
        if not m_tr.any() or not m_ev.any():
            continue
        Dt = D[m_tr].reset_index(drop=True)
        if len(_zile_complete(Dt)) < ZILE_ANTRENARE_MIN:
            continue
        g = alege_grupuri(Dt, W[m_tr], J[m_tr], np.random.default_rng(SAMANTA + z), min(n_perm, N_PERMUTARI_WF))
        De = D[m_ev].reset_index(drop=True)
        Se, We, Je = _S(De), W[m_ev], J[m_ev]
        sa = semnal(Se, We, Je)
        sg = semnal(Se, We, Je, g["grupuri"])
        Fe = Fereastra(De)
        kb = Fe.k_comun(sa, sg)
        na, ng = Fe.net(sa, kb), Fe.net(sg, kb)
        nt = int(kb.sum())
        brut = De["brut_pb"].to_numpy(float)
        okd = np.isfinite(brut) & (De["sp0"].to_numpy(float) < LICHID_SP)
        rez.append({"zi": int(ds), "grupuri": g["grupuri"], "tranzactii_pe_varianta": nt,
                    "net_actual_pb": None if na.empty else round(float(na.mean()), 2),
                    "net_grupat_pb": None if ng.empty else round(float(ng.mean()), 2),
                    "delta_pb": None if na.empty or ng.empty else round(float(ng.mean() - na.mean()), 2),
                    "ic_actual": _ic_bara(De, sa), "ic_grupat": _ic_bara(De, sg),
                    "directie_actual_pct": round(100 * float(np.mean(np.sign(sa[okd & (sa != 0)]) == np.sign(brut[okd & (sa != 0)]))), 1) if (okd & (sa != 0)).any() else None,
                    "directie_grupat_pct": round(100 * float(np.mean(np.sign(sg[okd & (sg != 0)]) == np.sign(brut[okd & (sg != 0)]))), 1) if (okd & (sg != 0)).any() else None,
                    "frecventa": {str(p): [int((np.abs(sa) > p).sum()), int((np.abs(sg) > p).sum())] for p in PRAGURI_FRECVENTA}})
    dz = pd.Series([r["delta_pb"] for r in rez], dtype=float)
    ic = _boot(dz)
    n_z = int(dz.notna().sum())
    mai_putine = any(r["frecventa"][str(p)][1] < r["frecventa"][str(p)][0] for r in rez for p in PRAGURI_FRECVENTA)
    if n_z < MIN_ZILE_EXAMEN:
        verdict = f"nematur: {n_z} zile judecate din minimum {MIN_ZILE_EXAMEN}"
    elif ic and ic[0] > 0 and not mai_putine:
        verdict = "grupare dovedită pe zile nevăzute (propunere de promovare; influența rămâne zero până la decizie)"
    elif ic and ic[0] > 0:
        verdict = "netul crește, dar pe unele zile mai puține piețe trec pragurile: nepromovabil (frecvența nu se taie)"
    else:
        verdict = "nedovedit: limita de jos a IC95 pe zile nu e peste 0"
    out["walk_forward"] = {"zile": rez, "zile_judecate": n_z,
                           "delta_medie_pb": None if not n_z else round(float(dz.mean()), 2), "ic95": ic,
                           "zile_cu_grupuri": int(sum(1 for r in rez if r["grupuri"])),
                           "mai_putine_piete_peste_prag": bool(mai_putine), "verdict": verdict}
    out["disponibil"] = True
    out["durata_s"] = round(time.time() - t_start, 2)
    return out


# ---------------------------------------------------------------- pasul periodic și citirea
def _cale(con) -> str | None:
    try:
        for _, nume, fis in con.execute("PRAGMA database_list").fetchall():
            if nume == "main" and fis:
                return fis
    except Exception:                                    # noqa: BLE001
        pass
    return None


def pas(con, acum: int = None, n_perm: int = N_PERMUTARI) -> dict | None:
    """Din `coordinator.pas`: cel mult o dată la PAS_ORE; un rând nou în `voci_grupare` (numai adăugare). Calculul rulează
    pe o conexiune separată, numai-citire: conexiunea coordonatorului (BEGIN IMMEDIATE) nu ține blocarea de scriere cât
    durează permutările; scrierea e o singură inserare, confirmată imediat."""
    acum = int(acum if acum is not None else time.time() * 1000)
    con.commit()
    con.execute(SCHEMA)
    con.commit()
    r = con.execute("SELECT MAX(calculat_la) FROM voci_grupare").fetchone()
    if r and r[0] is not None and int(r[0]) > acum - PAS_ORE * H:
        return None
    cale = _cale(con)
    if cale:
        ro = sqlite3.connect(f"file:{Path(cale).as_posix()}?mode=ro", uri=True, timeout=30)
        try:
            rez = calculeaza(ro, acum, n_perm)
        finally:
            ro.close()
    else:
        rez = calculeaza(con, acum, n_perm)
    con.execute("INSERT OR IGNORE INTO voci_grupare VALUES (?,?,?)",
                (acum, VERSIUNE, json.dumps(rez, ensure_ascii=False, default=float)))
    con.commit()
    return rez


def sumar(path, live: bool = False) -> dict:
    """Ultimul rând din `voci_grupare`; fără rând (sau cu live=True), calculul pe loc pe o conexiune numai-citire."""
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        if not live and "voci_grupare" in _tabele(con):
            r = con.execute("SELECT calculat_la, rezultat FROM voci_grupare ORDER BY calculat_la DESC LIMIT 1").fetchone()
            if r:
                d = json.loads(r[1])
                d["sursa"] = "voci_grupare"
                d["randuri_istoric"] = int(con.execute("SELECT COUNT(*) FROM voci_grupare").fetchone()[0])
                return d
        d = calculeaza(con)
        d["sursa"] = "calcul_pe_loc"
        return d
    finally:
        con.close()
