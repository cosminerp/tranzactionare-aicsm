"""[AI] S4 (mandatul 06 §2): profilul rețelei care crește singură și backendurile calculelor dominante (`nn-s4-1`).

De ce: pe stație, un pas al rețelei orare durează 28,7 s (174.429 de rânduri, 28 de neuroni) și unul al rețelei la minut
12,4 s (39.645 de rânduri, 57 de neuroni), din 10 în 10 minute; în cloud, aceeași formă de date (368.718 rânduri) ia 3,3 s.
Mandatul 06 cere: „Profileaz-o. Implementează un backend candidat PyTorch numai pe calculele dominante și testează aceleași
intrări, ponderi, pierdere și actualizare de gradient față de referința CPU, cu toleranțe numerice declarate. Compară timp
total pe epocă, exemple/secundă, consum de memorie, erori și predicții. Pentru o rețea mică poate câștiga CPU. Activează
backendul mai eficient pentru fiecare sarcină. O accelerare a unui calcul și o îmbunătățire a prognozelor primesc verdicte
distincte.”

Ce face:
1. `Cronometru`: pe fiecare etapă a pasului (citire, trăsături, filtru, antrenare, IC, alegere, scriere) timpul de ceas și
   timpul de procesor al firului; diferența = așteptare (GIL, procesor ocupat de alte fire / procese, disc). Așa se vede
   dacă blocajul e calculul, pregătirea datelor, I/O sau concurența.
2. Backendurile antrenării (aceleași intrări normalizate, aceleași ponderi de pornire, aceeași ordine a loturilor —
   permutarea rămâne la generatorul numpy al rețelei —, aceeași pierdere ½·MSE + ½·L2·(‖W‖² + ‖a‖²), același Adam):
     numpy        referința (codul de până acum, neschimbat);
     numpy_bucati aceleași formule, înmulțirile pe bucăți de rânduri sub pragul de la care OpenBLAS pornește mai multe fire;
     einsum       aceleași formule fără BLAS (bucle numpy, un singur fir);
     torch_cpu / torch_cuda  numai dacă `torch` se poate importa în procesul care antrenează (în aplicație: nu, PyTorch
                  e doar în `env_kronos`; acolo îl măsoară lucrarea de mai jos).
   Toleranțe declarate: float64 → abaterea maximă a parametrilor după lotul de probă ≤ TOL_F64 (relativ la mărimea lor);
   float32 (placa video) → abaterea maximă a predicțiilor ≤ TOL_F32_PRED și corelația lor ≥ CORELATIE_F32_MIN.
3. `alege(sarcina, …)`: pe un eșantion din datele reale ale sarcinii (`ora` / `minut`), fiecare backend disponibil face
   aceleași loturi din aceeași copie a rețelei; se păstrează cel mai rapid care trece toleranța (poate câștiga procesorul).
   Se reface la 24 h; fiecare probă e scrisă în `neuronal_backend` (append).
4. IC-ul (media corelațiilor de rang pe fiecare bară): `ic_vect` = aceeași măsură, vectorizată (o grupare cu sume, nu o
   funcție Python pe fiecare bară); se verifică față de referință (`neuronal.ic_ref`) la prima folosire din proces, pe
   datele reale (toleranța TOL_IC), altfel rămâne referința.
5. Lucrarea pe placa video (`pune_lucrarea_gpu`): aplicația scrie în D:\\AITrading_lucru\\modele\\ scriptul `neuronal_banc.py`
   și un instantaneu (eșantionul normalizat, ținta, ponderile și ordinea loturilor) și pune o lucrare în coada executantului
   (`company/lucrari.py`), în `env_kronos` (PyTorch 2.3.1+cu118, Quadro M4000). Lucrarea compară numpy (referința),
   torch pe procesor (float64), torch pe placă (float64 pentru exactitate și float32 pentru viteză): timpul pe epocă,
   exemple/s, memoria (vârful pe placă), abaterea parametrilor și a predicțiilor. Rezultatul: rapoarte\\neuronal_banc.json.
   Verdictul pentru aplicație: backendul cel mai rapid care trece toleranța ȘI rulează în procesul aplicației.

Numai viteză: nu schimbă ce învață rețeaua (aceleași actualizări, în toleranța declarată), nici o decizie, ordin sau mărime.
Verdictul de viteză e separat de calitatea prognozelor (IC-ul rămâne raportat ca până acum).
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

VERSIUNE = "nn-s4-1"
TOL_F64 = 1e-9                 # abaterea maximă a parametrilor (float64), relativ la max(1, |parametru|)
TOL_F32_PRED = 2e-3            # abaterea maximă a predicțiilor pe eșantion (float32, placa video); ținta e standardizată
CORELATIE_F32_MIN = 0.9999     # corelația predicțiilor float32 cu referința
TOL_IC = 1e-9                  # IC vectorizat față de referință
LOTURI_PROBA = 5               # câte loturi face fiecare backend într-o rundă (7 × 5 = 35, cât 3 × 12 înainte)
RUNDE = 7                      # runde intercalate, scurte (rularea 46: pe stație, 3 runde au ales pe rând numpy și
                               # numpy_bucati; numpy a măsurat 2,1 ms/lot la 17:03 și 20,8 ms/lot la 17:37 UTC)
MARJA_SCHIMBARE = 0.10         # se renunță la referință numai pentru un backend mai rapid cu ≥ 10% (raportul median pe runde)
REFA_ALEGEREA_S = 24 * 3600
PRAG_OPENBLAS = 262_144        # m·n·k sub care OpenBLAS rulează înmulțirea pe un singur fir (SMP_THRESHOLD_MIN × 4)
CPU = ("numpy", "numpy_bucati", "einsum")

SCHEMA = """
CREATE TABLE IF NOT EXISTS neuronal_profil (retea TEXT, ts INTEGER, scris_la INTEGER, secunde REAL, etape TEXT,
  backend TEXT, ic_backend TEXT, randuri INTEGER, neuroni INTEGER, fire INTEGER, versiune TEXT, PRIMARY KEY (retea, ts));
CREATE TABLE IF NOT EXISTS neuronal_backend (sarcina TEXT, backend TEXT, ts INTEGER, disponibil INTEGER, motiv TEXT,
  ms_lot REAL, ex_s REAL, abatere REAL, toleranta REAL, trecut INTEGER, activ INTEGER, randuri INTEGER, neuroni INTEGER,
  versiune TEXT, PRIMARY KEY (sarcina, backend, ts));
"""

_lacat = threading.Lock()
_ales: dict = {}               # sarcina -> {"backend", "la", "probe"}
_ic: dict = {"backend": None, "verificat": None}


# ---------------------------------------------------------------- profilul
def rss_mb() -> float | None:
    """Memoria procesului (working set pe Windows, RSS pe Linux), MB; None dacă nu se poate citi. Pe Windows, cu tipurile
    declarate (fără ele, pseudo-handle-ul procesului se trunchiază la 32 de biți și apelul nu întoarce nimic — eroarea
    lucrării pe placă din rularea 45, unde vârful de RAM a ieșit 0)."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class _PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            f = k32.K32GetProcessMemoryInfo
            f.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD]
            f.restype = wintypes.BOOL
            c = _PMC()
            c.cb = ctypes.sizeof(_PMC)
            return round(c.WorkingSetSize / 2**20, 1) if f(k32.GetCurrentProcess(), ctypes.byref(c), c.cb) else None
        with open("/proc/self/statm") as fh:
            return round(int(fh.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20, 1)
    except Exception:                                   # noqa: BLE001
        return None


class Cronometru:
    """Timpul de ceas și timpul de procesor al firului, pe etape (se adună dacă etapa se repetă)."""

    def __init__(self):
        self.etape: dict = {}
        self.t0 = time.perf_counter()
        self.p0 = time.process_time()
        self.rss0 = rss_mb()
        self.rss_max = self.rss0

    @contextmanager
    def __call__(self, nume: str):
        t, c, m0 = time.perf_counter(), time.thread_time(), rss_mb()
        try:
            yield
        finally:
            m1 = rss_mb()
            e = self.etape.setdefault(nume, {"ms": 0.0, "cpu_ms": 0.0, "n": 0, "rss_delta_mb": None})
            e["ms"] += (time.perf_counter() - t) * 1000.0
            e["cpu_ms"] += (time.thread_time() - c) * 1000.0
            e["n"] += 1
            if m0 is not None and m1 is not None:   # memoria procesului (toate firele): un indiciu, nu o atribuire exactă
                e["rss_delta_mb"] = round(max(e["rss_delta_mb"] or 0.0, m1 - m0), 1)
                self.rss_max = max(self.rss_max or 0.0, m1)

    def rezumat(self) -> dict:
        total = (time.perf_counter() - self.t0) * 1000.0
        et = {k: {"ms": round(v["ms"], 1), "cpu_ms": round(v["cpu_ms"], 1), "n": v["n"], "rss_delta_mb": v.get("rss_delta_mb"),
                  "asteptare_pct": round(100.0 * max(0.0, v["ms"] - v["cpu_ms"]) / v["ms"], 1) if v["ms"] > 0 else 0.0,
                  "pondere_pct": round(100.0 * v["ms"] / total, 1) if total > 0 else 0.0}
              for k, v in self.etape.items()}
        dom = max(et, key=lambda k: et[k]["ms"]) if et else None
        cache = sum(float(v.get("mb") or 0.0) for v in _cache_stat.values())
        return {"total_ms": round(total, 1), "proces_cpu_ms": round((time.process_time() - self.p0) * 1000.0, 1),
                "etape": et, "dominanta": dom, "fire_python": threading.active_count(),
                "rss_mb": {"inceput": self.rss0, "sfarsit": rss_mb(), "max": self.rss_max}, "fereastra_mb": round(cache, 1)}


def scrie_profil(con: sqlite3.Connection, retea: str, ts: int, prof: dict, backend: str, ic_backend: str,
                 randuri: int, neuroni: int) -> None:
    con.executescript(SCHEMA)
    con.execute("INSERT OR REPLACE INTO neuronal_profil VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (retea, int(ts), int(time.time() * 1000), round(prof["total_ms"] / 1000.0, 2),
                 json.dumps(prof, ensure_ascii=False), backend, ic_backend, int(randuri), int(neuroni),
                 int(prof.get("fire_python") or 0), VERSIUNE))


# ---------------------------------------------------------------- IC
def ic_vect(pred: np.ndarray, y: np.ndarray, ts: np.ndarray) -> float:
    """Aceeași măsură ca `neuronal.ic_ref` (media pe bare a corelației Pearson între rangurile medii, bare cu ≥ 10 piețe),
    fără funcție Python pe fiecare bară. Cu valori lipsă întoarce None (apelantul folosește referința)."""
    pred = np.asarray(pred, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(pred) < 50:
        return float("nan")
    if not (np.isfinite(pred).all() and np.isfinite(y).all()):
        return None
    d = pd.DataFrame({"t": np.asarray(ts), "p": pred, "y": y})
    g = d.groupby("t", sort=False)
    n = g["p"].transform("size").to_numpy(dtype=float)
    m = (n + 1.0) / 2.0                                  # media rangurilor medii pe bară, exact
    a = g["p"].rank().to_numpy(dtype=float) - m
    b = g["y"].rank().to_numpy(dtype=float) - m
    s = pd.DataFrame({"t": d["t"].to_numpy(), "ab": a * b, "aa": a * a, "bb": b * b, "n": n}).groupby("t", sort=False).agg(
        ab=("ab", "sum"), aa=("aa", "sum"), bb=("bb", "sum"), n=("n", "first"))
    num = s["ab"].to_numpy()
    den = np.sqrt(s["aa"].to_numpy() * s["bb"].to_numpy())
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where((s["n"].to_numpy() >= 10) & (den > 0), num / den, np.nan)
    r = r[np.isfinite(r)]
    return float(r.mean()) if len(r) else float("nan")


def ic(pred, y, ts, ref) -> float:
    """IC cu backendul ales: la prima folosire din proces, `ic_vect` se compară cu referința pe aceleași date; trece numai
    dacă abaterea ≤ TOL_IC. Altfel (sau la orice eroare) rămâne referința."""
    if _ic["backend"] == "pandas":
        return ref(pred, y, ts)
    try:
        v = ic_vect(pred, y, ts)
    except Exception:                                   # noqa: BLE001
        v = None
    if v is None:
        return ref(pred, y, ts)
    if _ic["backend"] is None and len(pred) >= 50:
        r = ref(pred, y, ts)
        ab = abs(v - r) if np.isfinite(v) and np.isfinite(r) else (0.0 if np.isfinite(v) == np.isfinite(r) else float("inf"))
        _ic.update(backend="vectorizat" if ab <= TOL_IC else "pandas", verificat={"abatere": ab, "toleranta": TOL_IC})
        return v if ab <= TOL_IC else r
    return v


# ---------------------------------------------------------------- backendurile antrenării
def _adam(A, grads, LR):
    A[4] += 1
    k = A[4]
    out = []
    for (m, s), g in zip(A[:4], grads):
        m *= 0.9; m += 0.1 * g
        s *= 0.999; s += 0.001 * g * g
        out.append(LR * (m / (1 - 0.9 ** k)) / (np.sqrt(s / (1 - 0.999 ** k)) + 1e-8))
    return out


def epoca_numpy(net, Z, y, ordine, LOT, LR, L2):
    """Referința: exact bucla de până acum din `Retea.invata` (o epocă, ordinea dată)."""
    A = net._adam
    n = len(Z)
    for i in range(0, n, LOT):
        j = ordine[i:i + LOT]
        z, t = Z[j], y[j]
        h = np.tanh(z @ net.W + net.b)
        e = (h @ net.a + net.c - t) / len(j)
        ga = h.T @ e + L2 * net.a
        gc = np.array([e.sum()])
        dh = np.outer(e, net.a) * (1 - h * h)
        gW = z.T @ dh + L2 * net.W
        gb = dh.sum(axis=0)
        noi = _adam(A, (gW, gb, ga, gc), LR)
        net.W -= noi[0]; net.b -= noi[1]; net.a -= noi[2]; net.c -= float(noi[3][0])


def _bucata(d: int, k: int, LOT: int) -> int:
    return int(max(16, min(LOT, PRAG_OPENBLAS // max(1, d * k))))


def epoca_numpy_bucati(net, Z, y, ordine, LOT, LR, L2):
    """Aceleași formule; înmulțirile cu W pe bucăți de rânduri, fiecare sub pragul de la care OpenBLAS pornește mai multe
    fire (pe o placă de bază cu 12 fire logice și alte procese, firele în plus așteaptă mai mult decât calculează)."""
    A = net._adam
    n, d = Z.shape
    for i in range(0, n, LOT):
        j = ordine[i:i + LOT]
        z, t = Z[j], y[j]
        B = _bucata(d, net.W.shape[1], LOT)
        m = len(j)
        pre = np.empty((m, net.W.shape[1]))
        for u in range(0, m, B):
            pre[u:u + B] = z[u:u + B] @ net.W
        h = np.tanh(pre + net.b)
        e = (h @ net.a + net.c - t) / m
        ga = h.T @ e + L2 * net.a
        gc = np.array([e.sum()])
        dh = np.outer(e, net.a) * (1 - h * h)
        gW = np.zeros_like(net.W)
        for u in range(0, m, B):
            gW += z[u:u + B].T @ dh[u:u + B]
        gW += L2 * net.W
        gb = dh.sum(axis=0)
        noi = _adam(A, (gW, gb, ga, gc), LR)
        net.W -= noi[0]; net.b -= noi[1]; net.a -= noi[2]; net.c -= float(noi[3][0])


def epoca_einsum(net, Z, y, ordine, LOT, LR, L2):
    """Aceleași formule, fără BLAS (einsum fără optimizare = bucle numpy pe un singur fir)."""
    A = net._adam
    n = len(Z)
    for i in range(0, n, LOT):
        j = ordine[i:i + LOT]
        z, t = Z[j], y[j]
        h = np.tanh(np.einsum("ij,jk->ik", z, net.W) + net.b)
        e = (np.einsum("ik,k->i", h, net.a) + net.c - t) / len(j)
        ga = np.einsum("ik,i->k", h, e) + L2 * net.a
        gc = np.array([e.sum()])
        dh = np.outer(e, net.a) * (1 - h * h)
        gW = np.einsum("ij,ik->jk", z, dh) + L2 * net.W
        gb = dh.sum(axis=0)
        noi = _adam(A, (gW, gb, ga, gc), LR)
        net.W -= noi[0]; net.b -= noi[1]; net.a -= noi[2]; net.c -= float(noi[3][0])


def _torch():
    try:
        import torch  # noqa: F401
        return torch
    except Exception:                                   # noqa: BLE001
        return None


def epoca_torch(net, Z, y, ordine, LOT, LR, L2, dispozitiv="cpu", dtype="float64"):
    """Aceleași intrări / ponderi / ordine; pierderea ½·Σ(p − t)²/m + ½·L2·(‖W‖² + ‖a‖²) derivată de autograd; Adam cu
    aceleași formule (scris de mână, ca să fie identic). Parametrii și starea Adam se întorc în rețea (float64)."""
    torch = _torch()
    dt = getattr(torch, dtype)
    dev = torch.device(dispozitiv)
    Zt = torch.as_tensor(Z, dtype=dt, device=dev)
    yt = torch.as_tensor(y, dtype=dt, device=dev)
    ot = torch.as_tensor(np.asarray(ordine, dtype=np.int64), device=dev)
    P = [torch.tensor(np.asarray(p, dtype=float), dtype=dt, device=dev, requires_grad=True)
         for p in (net.W, net.b, net.a, np.array([float(net.c)]))]
    A = net._adam
    M = [torch.tensor(m, dtype=dt, device=dev) for m, _ in A[:4]]
    S = [torch.tensor(s, dtype=dt, device=dev) for _, s in A[:4]]
    k = A[4]
    n = len(Z)
    for i in range(0, n, LOT):
        j = ot[i:i + LOT]
        z, t = Zt[j], yt[j]
        W, b, a, c = P
        h = torch.tanh(z @ W + b)
        p = h @ a + c
        pierdere = 0.5 * ((p - t) ** 2).sum() / len(j) + 0.5 * L2 * ((W * W).sum() + (a * a).sum())
        g = torch.autograd.grad(pierdere, P)
        k += 1
        with torch.no_grad():
            for q in range(4):
                M[q].mul_(0.9).add_(0.1 * g[q])
                S[q].mul_(0.999).add_(0.001 * g[q] * g[q])
                P[q].sub_(LR * (M[q] / (1 - 0.9 ** k)) / (torch.sqrt(S[q] / (1 - 0.999 ** k)) + 1e-8))
    if dev.type == "cuda":
        torch.cuda.synchronize()
    net.W = P[0].detach().double().cpu().numpy().copy()
    net.b = P[1].detach().double().cpu().numpy().copy()
    net.a = P[2].detach().double().cpu().numpy().copy()
    net.c = float(P[3].detach().double().cpu().numpy()[0])
    A[:4] = [[M[q].double().cpu().numpy().copy(), S[q].double().cpu().numpy().copy()] for q in range(4)]
    A[4] = k


EPOCI = {"numpy": epoca_numpy, "numpy_bucati": epoca_numpy_bucati, "einsum": epoca_einsum}


def disponibile() -> dict:
    """backend -> (disponibil, motiv). torch_cuda numai cu placă vizibilă din procesul curent."""
    out = {b: (True, "") for b in CPU}
    t = _torch()
    if t is None:
        motiv = "torch lipsește din interpretorul aplicației (e numai în env_kronos: vezi lucrarea pe placă)"
        out["torch_cpu"] = (False, motiv)
        out["torch_cuda"] = (False, motiv)
    else:
        out["torch_cpu"] = (True, "")
        ok = bool(getattr(t, "cuda", None) and t.cuda.is_available())
        out["torch_cuda"] = (ok, "" if ok else "CUDA indisponibilă în acest interpretor")
    return out


def epoca(nume: str | None):
    """Funcția de epocă pentru backend (None / necunoscut = referința)."""
    if nume == "torch_cpu":
        return lambda net, Z, y, o, LOT, LR, L2: epoca_torch(net, Z, y, o, LOT, LR, L2, "cpu", "float64")
    if nume == "torch_cuda":
        return lambda net, Z, y, o, LOT, LR, L2: epoca_torch(net, Z, y, o, LOT, LR, L2, "cuda", "float32")
    return EPOCI.get(nume or "numpy", epoca_numpy)


# ---------------------------------------------------------------- alegerea
def _clona(net):
    """Copie completă, cu starea generatorului (fără să consume din generatorul rețelei, ca `Retea.copie`)."""
    return pickle.loads(pickle.dumps(net))


def _params(net) -> np.ndarray:
    return np.concatenate([np.ravel(net.W), np.ravel(net.b), np.ravel(net.a), [float(net.c)]])


def proba(net, Z, y, backenduri=None, loturi: int = LOTURI_PROBA, LOT: int = 2048, LR: float = 0.003,
          L2: float = 1e-4, seed: int = 20261211, runde: int = RUNDE) -> list:
    """Fiecare backend disponibil face aceleași `loturi` din aceeași copie a rețelei (aceleași ponderi, starea Adam,
    aceeași ordine), în `runde` runde intercalate (ordinea backendurilor se rotește de la o rundă la alta). Timpul pe lot
    = mediana rundelor (rularea 45: o singură rundă, sub concurență, a ales einsum, iar antrenarea orară a crescut de la
    7,0 la 15,7 s). Abaterea față de referință se măsoară în prima rundă."""
    n = min(len(Z), loturi * LOT)
    if n < LOT:
        return []
    rng = np.random.default_rng(seed)
    idx = np.sort(rng.choice(len(Z), size=n, replace=False))
    Zs, ys = np.ascontiguousarray(Z[idx]), np.ascontiguousarray(y[idx])
    ordine = rng.permutation(n)
    disp = disponibile()
    lista = list(backenduri or list(disp))
    rez = {b: {"backend": b, "disponibil": int(bool(disp.get(b, (False, ""))[0])), "motiv": disp.get(b, (False, "necunoscut"))[1],
               "ms_lot": None, "ex_s": None, "abatere": None, "ms_runde": [],
               "toleranta": TOL_F32_PRED if b == "torch_cuda" else TOL_F64, "trecut": 0} for b in lista}
    loturi_f = -(-n // LOT)
    for k in range(max(1, int(runde))):
        rot = lista[k % len(lista):] + lista[:k % len(lista)] if lista else []
        for b in rot:
            r = rez[b]
            if not r["disponibil"]:
                continue
            c = _clona(net)
            if c._adam is None:
                c._adam = [[np.zeros_like(p), np.zeros_like(p)] for p in (c.W, c.b, c.a, np.zeros(1))] + [0]
            try:
                f = epoca(b)
                if b.startswith("torch") and k == 0:     # încălzirea (alocări, nuclee) nu intră în timp
                    w = _clona(c)
                    f(w, Zs[:LOT], ys[:LOT], np.arange(LOT), LOT, LR, L2)
                t = time.perf_counter()
                f(c, Zs, ys, ordine, LOT, LR, L2)
                dt = time.perf_counter() - t
            except Exception as e:                      # noqa: BLE001
                r.update(disponibil=0, motiv=f"eroare: {type(e).__name__}: {e}"[:300])
                continue
            r["ms_runde"].append(round(dt * 1000.0 / loturi_f, 3))
            r.setdefault("_pe_runda", {})[k] = dt
            if k == 0:
                r["_net"] = c
    ref_r = (rez.get("numpy") or {}).get("_pe_runda") or {}
    for r in rez.values():
        if r["ms_runde"]:
            med = float(np.median(r["ms_runde"]))
            r.update(ms_lot=round(med, 3), ex_s=round(LOT * 1000.0 / med, 1) if med > 0 else None)
        # [AI] S4 partea 5 (rularea 46): raportul față de referință în ACEEAȘI rundă (măsurători vecine în timp, aceeași
        # sarcină a procesorului), apoi mediana pe runde: o rafală de concurență care lovește 1–3 runde nu mai mută alegerea
        pr = r.pop("_pe_runda", {})
        rap = [pr[k] / ref_r[k] for k in sorted(pr) if k in ref_r and ref_r[k] > 0]
        r["raport_runde"] = [round(x, 4) for x in rap]
        r["raport_median"] = round(float(np.median(rap)), 4) if rap else None
    ref = rez.get("numpy", {}).get("_net")
    if ref is None:
        for r in rez.values():
            r.pop("_net", None)
        return list(rez.values())
    p0 = _params(ref)
    pr0 = np.tanh(Zs @ ref.W + ref.b) @ ref.a + ref.c
    for r in rez.values():
        c = r.pop("_net", None)
        if c is None:
            continue
        if r["backend"] == "torch_cuda":
            pr = np.tanh(Zs @ c.W + c.b) @ c.a + c.c
            ab = float(np.max(np.abs(pr - pr0)))
            cor = float(np.corrcoef(pr, pr0)[0, 1]) if np.std(pr0) > 0 else 1.0
            r.update(abatere=ab, corelatie=round(cor, 7), trecut=int(ab <= TOL_F32_PRED and cor >= CORELATIE_F32_MIN))
        else:
            ab = float(np.max(np.abs(_params(c) - p0) / np.maximum(1.0, np.abs(p0))))
            r.update(abatere=ab, trecut=int(ab <= TOL_F64))
    return list(rez.values())


def decide(probe: list, marja: float = MARJA_SCHIMBARE) -> str:
    """Backendul activ: referința (numpy), cu excepția unui backend care trece toleranța și e mai rapid cu cel puțin
    `marja`. Cu rapoarte pe runde (rularea 46): pe raportul median față de referință în aceeași rundă; altfel pe mediana
    timpilor. Fără timp pentru referință: cel mai rapid care trece."""
    bune = [r for r in probe if r.get("trecut") and r.get("ms_lot")]
    if not bune:
        return "numpy"
    ref = next((r for r in bune if r["backend"] == "numpy"), None)
    if ref is None:
        return min(bune, key=lambda r: r["ms_lot"])["backend"]
    cu_raport = [r for r in bune if r["backend"] != "numpy" and r.get("raport_median") is not None]
    if cu_raport:
        cel = min(cu_raport, key=lambda r: r["raport_median"])
        return cel["backend"] if cel["raport_median"] <= 1.0 - marja else "numpy"
    cel = min(bune, key=lambda r: r["ms_lot"])
    return cel["backend"] if cel["ms_lot"] <= (1.0 - marja) * ref["ms_lot"] else "numpy"


def scrie_probe(con: sqlite3.Connection, sarcina: str, x: dict, ts: int, randuri: int, neuroni: int) -> None:
    """Proba backendurilor (o dată, când s-a refăcut alegerea) în `neuronal_backend` (append, cheie sarcină × backend × ts)."""
    con.executescript(SCHEMA)
    con.executemany("INSERT OR REPLACE INTO neuronal_backend VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(sarcina, r["backend"], int(ts), r["disponibil"], r.get("motiv") or "", r.get("ms_lot"), r.get("ex_s"),
                      r.get("abatere"), r.get("toleranta"), int(r.get("trecut") or 0), int(r["backend"] == x["backend"]),
                      int(randuri), int(neuroni), VERSIUNE) for r in x.get("probe") or []])
    x["scris"] = int(ts)


def alegerea_din_baza(db, sarcina: str, acum_ms: int | None = None) -> dict | None:
    """[AI] S4 partea 5 (rularea 46): ultima probă a sarcinii din `neuronal_backend` (aceeași versiune, mai nouă de 24 h),
    cu backendul ei activ încă disponibil și în toleranță; altfel None. Pe stație aplicația repornește de ~2 ori pe oră
    (actualizările culoarelor) și fiecare repornire refăcea proba: alegerea sărea între numpy și numpy_bucati."""
    acum_ms = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    try:
        con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=30)
    except Exception:                                   # noqa: BLE001
        return None
    try:
        r = con.execute("SELECT MAX(ts) FROM neuronal_backend WHERE sarcina = ? AND versiune = ?", (sarcina, VERSIUNE)).fetchone()
        if not r or r[0] is None or acum_ms - int(r[0]) >= REFA_ALEGEREA_S * 1000 or int(r[0]) > acum_ms + 3_600_000:
            return None
        ts = int(r[0])
        rows = con.execute("SELECT backend, ms_lot, trecut, activ, disponibil FROM neuronal_backend WHERE sarcina = ? "
                           "AND ts = ? AND versiune = ?", (sarcina, ts, VERSIUNE)).fetchall()
    except Exception:                                   # noqa: BLE001
        return None
    finally:
        con.close()
    activ = [b for b, _ms, trecut, a, disp in rows if a == 1 and trecut == 1 and disp == 1]
    if len(activ) != 1 or not disponibile().get(activ[0], (False, ""))[0]:
        return None
    return {"backend": activ[0], "la": ts / 1000.0, "probe": [], "scris": ts, "din_baza": ts, "accelerare": None}


def alege(sarcina: str, net, Z, y, con: sqlite3.Connection | None = None, acum_ms: int | None = None,
          fortat: bool = False, db=None, **kw) -> dict:
    """Backendul activ pentru sarcină: cel mai rapid dintre cele care trec toleranța (referința dacă niciunul).
    Proba se reface la 24 h; cu conexiune, se scrie imediat în `neuronal_backend` (altfel o scrie apelantul: `scrie_probe`).
    Cu `db` (rularea 46): după o repornire, alegerea din ultimele 24 h se ia din `neuronal_backend`, fără probă nouă."""
    with _lacat:
        x = _ales.get(sarcina)
        if x and not fortat and time.time() - x["la"] < REFA_ALEGEREA_S:
            return x
    if db is not None and not fortat and x is None:
        y_ = alegerea_din_baza(db, sarcina, acum_ms)
        if y_ is not None:
            with _lacat:
                _ales[sarcina] = y_
            return y_
    rez = proba(net, Z, y, **kw)
    activ = decide(rez)
    ref = next((r for r in rez if r["backend"] == "numpy" and r.get("ms_lot")), None)
    cel = next((r for r in rez if r["backend"] == activ), None)
    x = {"backend": activ, "la": time.time(), "probe": rez,
         "accelerare": round(ref["ms_lot"] / cel["ms_lot"], 2) if ref and cel and cel.get("ms_lot") else None}
    x["scris"] = None
    with _lacat:
        _ales[sarcina] = x
    if con is not None and rez:
        scrie_probe(con, sarcina, x, int(acum_ms if acum_ms is not None else time.time() * 1000), int(len(Z)),
                    int(net.W.shape[1]))
    return x


def stare_ic() -> dict:
    return dict(_ic)


# ---------------------------------------------------------------- fereastra de date ținută în memorie (S4, partea 2)
# Pe stație (primul profil, 11.12 15:13 UTC): citirea lumânărilor = 23,6 s din 38,1 s ai pasului orar, cu 97% așteptare
# (firul nu e pe procesor). Modulul sqlite3 eliberează și reia GIL-ul la FIECARE rând; cu ~45 de fire ocupate în aplicație,
# fiecare reluare așteaptă. Fereastra de 120 de zile (~512.000 de rânduri) se recitea întreagă la fiecare pas, deși între
# doi pași se schimbă doar ultimele ore. Aici: rândurile vechi rămân în memorie; la fiecare pas se citesc numai cele din
# ultimele MARJA ms, iar partea păstrată se verifică cu o sumă de control pe UN singur rând (COUNT, SUM(ts), SUM(coloane)).
# La orice diferență (completări de istoric, revizii), la ferestre care încep mai devreme sau la 6 h: citire completă.
# Rezultatul e identic cu citirea completă (testat: `test_ai_41`).
MARJA_ORA_MS = 48 * 3_600_000
MARJA_MINUT_MS = 3 * 3_600_000
REFA_COMPLET_S = 6 * 3600
CACHE_MAX = 4
_cache: dict = {}
_cache_lacat = threading.Lock()
_cache_stat: dict = {}


def _sume(df: pd.DataFrame, cols: tuple) -> tuple:
    return (int(len(df)), int(df["ts"].astype("int64").sum()) if len(df) else 0,
            *[float(pd.to_numeric(df[c], errors="coerce").sum()) if len(df) else 0.0 for c in cols])


def _egal(a: tuple, b: tuple) -> bool:
    if a[0] != b[0] or a[1] != b[1]:
        return False
    return all(abs(x - y) <= 1e-9 * max(1.0, abs(x), abs(y)) for x, y in zip(a[2:], b[2:]))


def citeste_fereastra(db, tabel: str, coloane: tuple, lo: int, hi: int, marja_ms: int, acum_s: float | None = None) -> pd.DataFrame:
    """Ca `SELECT symbol, ts, <coloane> FROM <tabel> WHERE ts >= lo AND ts <= hi` (aceleași rânduri și valori; ordinea
    rândurilor poate diferi), cu partea veche din memorie. Tabelul trebuie să aibă cheia (symbol, ts).
    Rularea 46: după o repornire (memoria goală), partea veche se ia din copia de pe disc (`dosar_fereastra`), verificată
    cu aceeași sumă de control ca memoria; fără copie, cu alt format sau la orice diferență: citire completă."""
    acum_s = time.time() if acum_s is None else acum_s
    t_apel = time.perf_counter()
    cols = ", ".join(("symbol", "ts") + tuple(coloane))
    num = tuple(coloane)
    cheie = (str(Path(db).resolve()), tabel, num)
    with _cache_lacat:
        x = _cache.get(cheie)
    st = _cache_stat.setdefault(tabel, {"complete": 0, "incrementale": 0, "neconcordante": 0, "randuri_citite": 0,
                                        "randuri_servite": 0, "din_disc": 0, "disc_scrieri": 0, "disc_erori": 0})
    for k in ("din_disc", "disc_scrieri", "disc_erori"):
        st.setdefault(k, 0)
    dosar = dosar_fereastra(db)
    din_disc = False
    if x is None and dosar is not None:                # [AI] S4 partea 4: memoria e goală după fiecare repornire
        x = _incarca_disc(dosar, cheie, st)
        din_disc = x is not None
    citite = 0
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        complet = (x is None or acum_s - x["la_complet"] > REFA_COMPLET_S or lo < x["lo"] or hi < x["hi"])
        if not complet:
            taie = max(lo, int(x["max_ts"]) - int(marja_ms))
            vechi = x["df"][(x["df"]["ts"] >= lo) & (x["df"]["ts"] < taie)]
            sql = (f"SELECT COUNT(*), COALESCE(SUM(ts), 0), " + ", ".join(f"COALESCE(SUM({c}), 0)" for c in num) +
                   f" FROM {tabel} WHERE ts >= ? AND ts < ?")
            r = con.execute(sql, (lo, taie)).fetchone()
            if _egal(tuple(r), _sume(vechi, num)):
                nou = pd.read_sql(f"SELECT {cols} FROM {tabel} WHERE ts >= ? AND ts <= ?", con, params=(taie, hi))
                st["incrementale"] += 1
                st["randuri_citite"] += len(nou)
                citite = len(nou)
                parti = [p.astype({"symbol": object}) for p in (vechi, nou) if len(p)]
                df = pd.concat(parti, ignore_index=True) if parti else nou
            else:
                st["neconcordante"] += 1
                complet = True
        if complet:
            df = pd.read_sql(f"SELECT {cols} FROM {tabel} WHERE ts >= ? AND ts <= ?", con, params=(lo, hi))
            st["complete"] += 1
            st["randuri_citite"] += len(df)
            citite = len(df)
    finally:
        con.close()
    st["randuri_servite"] += len(df)
    if len(df):
        df = df.astype({"ts": "int64", "symbol": object})
    # în memorie, simbolul ca „category” (≈ 3× mai puțină memorie); apelantul primește aceleași tipuri ca la citirea completă
    pastrat = df.astype({"symbol": "category"}) if len(df) else df
    intrare = {"df": pastrat, "lo": int(lo), "hi": int(hi), "max_ts": int(df["ts"].max()) if len(df) else int(lo),
               "la_complet": acum_s if complet else x["la_complet"],
               "pe_disc_la": (x or {}).get("pe_disc_la") if not complet else None}
    with _cache_lacat:
        _cache[cheie] = intrare
        while len(_cache) > CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        st["mb"] = round(float(pastrat.memory_usage(deep=True).sum()) / 2**20, 1) if len(pastrat) else 0.0
    ms_scriere = None
    if dosar is not None and len(pastrat) and (complet or intrare["pe_disc_la"] is None
                                               or acum_s - float(intrare["pe_disc_la"]) >= SCRIE_DISC_S):
        ms_scriere = _salveaza_disc(dosar, cheie, intrare, st, acum_s)
    st["ultima"] = {"mod": "complet" if complet else "incremental", "din_disc": bool(din_disc and not complet),
                    "disc_incercat": bool(din_disc), "randuri_citite": int(citite), "randuri": int(len(df)),
                    "ms": round((time.perf_counter() - t_apel) * 1000.0, 1), "scriere_disc_ms": ms_scriere}
    return df


# ---------------------------------------------------------------- fereastra păstrată pe disc (S4 partea 4, rularea 46)
# Pe stație (11.12, 14:38–18:09 UTC) aplicația a repornit de 7 ori în 3,5 ore (fiecare actualizare a unui culoar), iar pasul
# orar rulează imediat după pornire: cu memoria goală, citirea incrementală din partea 2 nu apuca niciodată pasul orar
# (citirea 13,8 s + filtrul 5,0 s la mediană, 93% așteptare). Aici fereastra se scrie pe disc, în afara proiectului și a
# `date\` (D:\AITrading_lucru\cache\neuronal), după fiecare citire completă și cel mult o dată la SCRIE_DISC_S; la pornire
# se citește de pe disc și trece prin ACEEAȘI sumă de control ca memoria (COUNT, SUM(ts), SUM(coloane) pe partea veche):
# orice diferență, alt format, altă bază sau alte coloane = citire completă. Citirea completă forțată la 6 h rămâne
# (`la_complet` se păstrează pe disc). Numai pe baza reală a aplicației (testele folosesc DOSAR_TEST).
FORMAT_DISC = "fer-disc-1"
SCRIE_DISC_S = 30 * 60
DOSAR_TEST = None              # testele: un dosar temporar; None = numai pentru baza reală (D:\AITrading_lucru\cache\neuronal)


def dosar_fereastra(db) -> Path | None:
    if DOSAR_TEST is not None:
        return Path(DOSAR_TEST)
    try:
        rad, _ = dosare(db)
    except Exception:                                   # noqa: BLE001
        return None
    if rad is None or not Path(rad).parent.exists():
        return None
    return Path(rad) / "cache" / "neuronal"


def fisier_disc(dosar, cheie) -> Path:
    h = hashlib.sha1(json.dumps([cheie[0], cheie[1], list(cheie[2])]).encode("utf-8")).hexdigest()[:12]
    return Path(dosar) / f"fereastra_{cheie[1]}_{h}.npz"


def _salveaza_disc(dosar, cheie, intrare, st, acum_s) -> float | None:
    """Copia ferestrei (simbolul ca coduri + categorii, ts, coloanele cu tipul lor), scrisă atomic (.tmp → înlocuire)."""
    t = time.perf_counter()
    df = intrare["df"]
    try:
        sym = df["symbol"]
        if not isinstance(sym.dtype, pd.CategoricalDtype):
            sym = sym.astype("category")
        arr = {"simbol_categorii": np.asarray([str(c) for c in sym.cat.categories], dtype=str),
               "simbol_coduri": sym.cat.codes.to_numpy(), "ts": df["ts"].to_numpy(dtype="int64")}
        for i, c in enumerate(cheie[2]):
            a = df[c].to_numpy()
            if a.dtype == object:                       # fără pickle: o coloană mixtă nu se păstrează pe disc
                st["disc_sarit"] = f"coloana {c} are tipul object"
                return None
            arr[f"col{i}"] = a
        meta = {"format": FORMAT_DISC, "versiune": VERSIUNE, "db": cheie[0], "tabel": cheie[1], "coloane": list(cheie[2]),
                "lo": int(intrare["lo"]), "hi": int(intrare["hi"]), "max_ts": int(intrare["max_ts"]),
                "la_complet": float(intrare["la_complet"]), "randuri": int(len(df)), "scris_la": float(acum_s)}
        arr["meta"] = np.array(json.dumps(meta))
        p = fisier_disc(dosar, cheie)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        with open(tmp, "wb") as fh:
            np.savez(fh, **arr)
        os.replace(tmp, p)
        intrare["pe_disc_la"] = float(acum_s)
        st["disc_scrieri"] = st.get("disc_scrieri", 0) + 1
        ms = round((time.perf_counter() - t) * 1000.0, 1)
        st["disc_scriere_ms"] = ms
        st["disc_mb"] = round(p.stat().st_size / 2**20, 1)
        return ms
    except Exception as e:                              # noqa: BLE001
        st["disc_erori"] = st.get("disc_erori", 0) + 1
        st["disc_eroare"] = f"scriere: {type(e).__name__}: {e}"[:200]
        return None


def _incarca_disc(dosar, cheie, st) -> dict | None:
    """Intrarea ferestrei din copia de pe disc, sau None (lipsă, alt format / bază / coloane, fișier stricat)."""
    p = fisier_disc(dosar, cheie)
    if not p.exists():
        return None
    t = time.perf_counter()
    try:
        with np.load(p, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
            if (meta.get("format") != FORMAT_DISC or meta.get("db") != cheie[0] or meta.get("tabel") != cheie[1]
                    or tuple(meta.get("coloane") or ()) != tuple(cheie[2])):
                st["disc_respins"] = "alt format / bază / tabel / coloane"
                return None
            cats = [str(c) for c in z["simbol_categorii"]]
            cod = np.asarray(z["simbol_coduri"])
            ts = np.asarray(z["ts"], dtype="int64")
            date = {c: np.asarray(z[f"col{i}"]) for i, c in enumerate(cheie[2])}
        if len(ts) != int(meta["randuri"]) or any(len(a) != len(ts) for a in date.values()):
            st["disc_respins"] = "număr de rânduri diferit"
            return None
        df = pd.DataFrame({"symbol": pd.Categorical.from_codes(cod, categories=cats), "ts": ts, **date})
        st["din_disc"] = st.get("din_disc", 0) + 1
        st["disc_incarcare_ms"] = round((time.perf_counter() - t) * 1000.0, 1)
        return {"df": df, "lo": int(meta["lo"]), "hi": int(meta["hi"]), "max_ts": int(meta["max_ts"]),
                "la_complet": float(meta["la_complet"]), "pe_disc_la": float(meta.get("scris_la") or 0.0)}
    except Exception as e:                              # noqa: BLE001
        st["disc_erori"] = st.get("disc_erori", 0) + 1
        st["disc_eroare"] = f"citire: {type(e).__name__}: {e}"[:200]
        return None


def stare_cache() -> dict:
    return {k: dict(v) for k, v in _cache_stat.items()}


def _pasi_detaliu(g: pd.DataFrame, n: int = 8) -> dict:
    """[AI] S4 partea 4: ultimii pași ai unei rețele, unul câte unul (ora scrierii, durata, citirea / filtrul / antrenarea,
    backendul, memoria procesului, sursa ferestrei) și antrenarea mediană pe backend — ca să se vadă pe stație efectul
    repornirilor, al copiei de pe disc și al alegerii backendului, nu doar mediane."""
    pasi, pe_backend = [], {}
    for _, r in g.sort_values("scris_la", ascending=False).iterrows():
        try:
            j = json.loads(r["etape"])
        except Exception:                               # noqa: BLE001
            j = {}
        et = j.get("etape") or {}
        ms = {k: round(float((et.get(k) or {}).get("ms") or 0.0), 1) for k in ("citire", "filtru", "antrenare", "alegere")}
        if ms["antrenare"] > 0:
            pe_backend.setdefault(str(r["backend"]), []).append(ms["antrenare"])
        if len(pasi) < n:
            fer = j.get("fereastra_pas") or {}
            pasi.append({"ts": int(r["ts"]), "scris_la": int(r["scris_la"]) if pd.notna(r["scris_la"]) else None,
                         "secunde": float(r["secunde"]), "backend": r["backend"], **{f"{k}_ms": v for k, v in ms.items()},
                         "rss_max_mb": (j.get("rss_mb") or {}).get("max"),
                         "rss_delta_max_mb": max([float(v.get("rss_delta_mb") or 0.0) for v in et.values()] or [0.0]),
                         "fereastra": {t: ({"mod": v.get("mod"), "din_disc": v.get("din_disc"),
                                            "randuri_citite": v.get("randuri_citite")} if isinstance(v, dict) else None)
                                       for t, v in fer.items()}})
    return {"pasi_detaliu": pasi,
            "antrenare_pe_backend": {b: {"pasi": len(v), "ms_median": round(float(np.median(v)), 1)}
                                     for b, v in pe_backend.items()}}


# ---------------------------------------------------------------- raportul (numai citire)
def raport(db, n: int = 48) -> dict:
    """Ultimele profiluri pe rețea, mediana etapelor, backendul activ pe sarcină și lucrarea pe placă."""
    out = {"versiune": VERSIUNE, "retele": {}, "backend": {}, "placa": None}
    try:                                                # [AI] S4 partea 4: fereastra în acest proces (memorie / disc)
        dosar = dosar_fereastra(db)
        out["fereastra"] = {"pe_tabel": {k: {kk: vv for kk, vv in v.items()} for k, v in stare_cache().items()},
                            "disc": str(dosar) if dosar is not None else None, "format": FORMAT_DISC,
                            "scrie_disc_s": SCRIE_DISC_S, "refa_complet_s": REFA_COMPLET_S}
    except Exception as e:                              # noqa: BLE001
        out["fereastra"] = {"eroare": repr(e)[:200]}
    with _lacat:                                        # [AI] S4 partea 5: alegerea din acest proces (din bază sau din probă)
        out["ales"] = {s_: {"backend": x.get("backend"), "din_baza": x.get("din_baza"), "la": x.get("la"),
                            "accelerare": x.get("accelerare"),
                            "raport_median": {r["backend"]: r.get("raport_median") for r in (x.get("probe") or [])
                                              if r.get("raport_median") is not None}}
                       for s_, x in _ales.items()}
    try:
        con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=30)
    except Exception as e:                              # noqa: BLE001
        return {**out, "eroare": repr(e)[:200]}
    try:
        try:
            pr = pd.read_sql("SELECT retea, ts, scris_la, secunde, etape, backend, ic_backend, randuri, neuroni FROM neuronal_profil "
                             "ORDER BY ts DESC LIMIT ?", con, params=(n * 2,))
        except Exception:                               # noqa: BLE001
            pr = pd.DataFrame()
        for retea, g in (pr.groupby("retea") if len(pr) else []):
            et = {}
            for js in g["etape"]:
                try:
                    for k, v in (json.loads(js).get("etape") or {}).items():
                        et.setdefault(k, []).append((v["ms"], v["cpu_ms"]))
                except Exception:                       # noqa: BLE001
                    pass
            med = {k: {"ms_median": round(float(np.median([a for a, _ in v])), 1),
                       "asteptare_pct_median": round(float(np.median([100 * max(0, a - c) / a if a > 0 else 0 for a, c in v])), 1)}
                   for k, v in et.items()}
            u = g.iloc[0]
            out["retele"][retea] = {"pasi": int(len(g)), "secunde_mediana": round(float(g["secunde"].median()), 2),
                                    "ultimul": {"ts": int(u["ts"]), "secunde": float(u["secunde"]), "backend": u["backend"],
                                                "ic_backend": u["ic_backend"], "randuri": int(u["randuri"]),
                                                "neuroni": int(u["neuroni"])},
                                    "etape_mediana": med,
                                    "dominanta": max(med, key=lambda k: med[k]["ms_median"]) if med else None,
                                    **_pasi_detaliu(g)}
        try:
            b = pd.read_sql("SELECT * FROM neuronal_backend WHERE ts = (SELECT MAX(ts) FROM neuronal_backend b2 "
                            "WHERE b2.sarcina = neuronal_backend.sarcina)", con)
            for s, g in b.groupby("sarcina"):
                out["backend"][s] = g.drop(columns=["sarcina"]).to_dict("records")
        except Exception:                               # noqa: BLE001
            pass
    finally:
        con.close()
    return out


# ---------------------------------------------------------------- lucrarea pe placa video (env_kronos)
LUCRARE_GPU = "neuronal_banc_1"
SCRIPT_GPU = "neuronal_banc.py"
DATE_GPU = "neuronal_banc_date.npz"
REZULTAT_GPU = "neuronal_banc.json"

SCRIPT = r'''"""neuronal_banc ([AI] S4, rularea 45): rețeaua care crește singură — numpy (referința) față de PyTorch pe procesor și pe
placa video, pe același instantaneu (eșantionul normalizat, ținta, ponderile, starea Adam, ordinea loturilor). Scris de
aplicație (pariuai/neuronal_backend.py). Numai calcul: nu citește baza, nu descarcă nimic. Ieșire: rapoarte/neuronal_banc.json."""
import json, os, sys, time, ctypes
import numpy as np


def jurnal(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def varf_ram_mb():
    try:
        from ctypes import wintypes
        class PMC(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        f = k32.K32GetProcessMemoryInfo
        f.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]; f.restype = wintypes.BOOL
        c = PMC(); c.cb = ctypes.sizeof(PMC)
        return round(c.PeakWorkingSetSize / 2**20, 1) if f(k32.GetCurrentProcess(), ctypes.byref(c), c.cb) else None
    except Exception:
        return None


def adam(A, grads, LR):
    A[4] += 1
    k = A[4]
    out = []
    for (m, s), g in zip(A[:4], grads):
        m *= 0.9; m += 0.1 * g
        s *= 0.999; s += 0.001 * g * g
        out.append(LR * (m / (1 - 0.9 ** k)) / (np.sqrt(s / (1 - 0.999 ** k)) + 1e-8))
    return out


def epoca_numpy(P, A, Z, y, ordine, LOT, LR, L2):
    W, b, a, c = P
    for i in range(0, len(Z), LOT):
        j = ordine[i:i + LOT]
        z, t = Z[j], y[j]
        h = np.tanh(z @ W + b)
        e = (h @ a + c[0] - t) / len(j)
        ga = h.T @ e + L2 * a
        gc = np.array([e.sum()])
        dh = np.outer(e, a) * (1 - h * h)
        gW = z.T @ dh + L2 * W
        gb = dh.sum(axis=0)
        noi = adam(A, (gW, gb, ga, gc), LR)
        W -= noi[0]; b -= noi[1]; a -= noi[2]; c -= noi[3]


def epoca_torch(torch, P0, A0, Z, y, ordine, LOT, LR, L2, dev, dt):
    Zt = torch.as_tensor(Z, dtype=dt, device=dev); yt = torch.as_tensor(y, dtype=dt, device=dev)
    ot = torch.as_tensor(ordine, device=dev)
    P = [torch.tensor(p, dtype=dt, device=dev, requires_grad=True) for p in P0]
    M = [torch.tensor(m, dtype=dt, device=dev) for m, _ in A0[:4]]
    S = [torch.tensor(s, dtype=dt, device=dev) for _, s in A0[:4]]
    k = A0[4]
    for i in range(0, len(Z), LOT):
        j = ot[i:i + LOT]
        z, t = Zt[j], yt[j]
        W, b, a, c = P
        h = torch.tanh(z @ W + b)
        p = h @ a + c
        pierdere = 0.5 * ((p - t) ** 2).sum() / len(j) + 0.5 * L2 * ((W * W).sum() + (a * a).sum())
        g = torch.autograd.grad(pierdere, P)
        k += 1
        with torch.no_grad():
            for q in range(4):
                M[q].mul_(0.9).add_(0.1 * g[q]); S[q].mul_(0.999).add_(0.001 * g[q] * g[q])
                P[q].sub_(LR * (M[q] / (1 - 0.9 ** k)) / (torch.sqrt(S[q] / (1 - 0.999 ** k)) + 1e-8))
    if dev.type == "cuda":
        torch.cuda.synchronize()
    return [p.detach().double().cpu().numpy() for p in P]


def prezice(P, Z):
    W, b, a, c = P
    return np.tanh(Z @ W + b) @ a + c[0]


def main():
    dosar = os.path.dirname(os.path.abspath(__file__))
    proiect = os.environ.get("AITRADING_PROIECT") or os.path.join(os.path.dirname(os.path.dirname(dosar)), "AITrading")
    d = np.load(os.path.join(dosar, sys.argv[1]), allow_pickle=False)
    Z, y, ordine = d["Z"], d["y"], d["ordine"]
    P0 = [d["W"], d["b"], d["a"], d["c"]]
    A0 = [[d[f"m{q}"], d[f"s{q}"]] for q in range(4)] + [int(d["k"])]
    LOT, LR, L2 = int(d["LOT"]), float(d["LR"]), float(d["L2"])
    epoci = 1
    tol64, tol32, cor32 = float(d["tol64"]), float(d["tol32"]), float(d["cor32"])
    out = {"versiune": str(d["versiune"]), "amprenta": str(d["amprenta"]), "randuri": int(len(Z)), "dim": int(Z.shape[1]),
           "neuroni": int(P0[0].shape[1]), "lot": LOT, "epoci": epoci, "toleranta_f64": tol64, "toleranta_f32_pred": tol32,
           "corelatie_f32_min": cor32, "rezultate": [], "eroare": None}
    jurnal("instantaneu", out["randuri"], "x", out["dim"], "neuroni", out["neuroni"])
    # referința numpy
    P = [p.copy() for p in P0]; A = [[m.copy(), s.copy()] for m, s in A0[:4]] + [A0[4]]
    t = time.perf_counter()
    epoca_numpy(P, A, Z, y, ordine, LOT, LR, L2)
    dt = time.perf_counter() - t
    ref = [p.copy() for p in P]; pr0 = prezice(ref, Z)
    out["rezultate"].append({"backend": "numpy", "dispozitiv": "cpu", "dtype": "float64", "s_epoca": round(dt, 4),
                             "ex_s": round(len(Z) / dt, 1), "abatere_param": 0.0, "abatere_pred": 0.0, "trecut": 1,
                             "varf_ram_mb": varf_ram_mb()})
    jurnal("numpy", out["rezultate"][-1])
    try:
        import torch
        out["torch"] = torch.__version__; out["cuda_compilat"] = torch.version.cuda
        out["cuda"] = bool(torch.cuda.is_available()); out["fire_torch"] = torch.get_num_threads()
        if out["cuda"]:
            out["placa"] = torch.cuda.get_device_name(0); out["capabilitate"] = list(torch.cuda.get_device_capability(0))
    except Exception as e:
        out["eroare"] = f"torch: {type(e).__name__}: {e}"[:300]
        torch = None
    variante = [("cpu", "float64"), ("cuda", "float64"), ("cuda", "float32")] if torch is not None else []
    for dispozitiv, tip in variante:
        r = {"backend": f"torch_{dispozitiv}", "dispozitiv": dispozitiv, "dtype": tip}
        try:
            if dispozitiv == "cuda" and not out.get("cuda"):
                r.update(trecut=0, motiv="CUDA indisponibilă"); out["rezultate"].append(r); continue
            dev = torch.device(dispozitiv); dt_ = getattr(torch, tip)
            if dispozitiv == "cuda":
                torch.cuda.reset_peak_memory_stats()
            epoca_torch(torch, P0, A0, Z[:LOT], y[:LOT], np.arange(LOT), LOT, LR, L2, dev, dt_)   # încălzire, fără timp
            t = time.perf_counter()
            Pq = epoca_torch(torch, P0, A0, Z, y, ordine, LOT, LR, L2, dev, dt_)
            dt = time.perf_counter() - t
            r["s_epoca"] = round(dt, 4); r["ex_s"] = round(len(Z) / dt, 1)
            r["vram_varf_mb"] = round(torch.cuda.max_memory_allocated() / 2**20, 1) if dispozitiv == "cuda" else None
            r["varf_ram_mb"] = varf_ram_mb()
            pa = max(float(np.max(np.abs(a - b) / np.maximum(1.0, np.abs(b)))) for a, b in zip(Pq, ref))
            pp = prezice(Pq, Z)
            pd_ = float(np.max(np.abs(pp - pr0))); cor = float(np.corrcoef(pp, pr0)[0, 1])
            r.update(abatere_param=pa, abatere_pred=pd_, corelatie_pred=round(cor, 8))
            r["trecut"] = int(pa <= tol64) if tip == "float64" else int(pd_ <= tol32 and cor >= cor32)
        except Exception as e:
            r.update(trecut=0, motiv=f"{type(e).__name__}: {e}"[:300])
        out["rezultate"].append(r)
        jurnal(r)
    ref1 = out["rezultate"][0]
    bune = [x for x in out["rezultate"] if x.get("trecut") and x.get("s_epoca")]
    cel = min(bune, key=lambda x: x["s_epoca"]) if bune else ref1
    out["cel_mai_rapid"] = {"backend": cel["backend"], "dtype": cel.get("dtype"), "s_epoca": cel["s_epoca"],
                            "fata_de_numpy": round(ref1["s_epoca"] / cel["s_epoca"], 2) if cel["s_epoca"] else None}
    out["terminat_la"] = time.time()
    for p in (os.path.join(proiect, "rapoarte"), dosar):
        try:
            os.makedirs(p, exist_ok=True)
            f = os.path.join(p, "neuronal_banc.json")
            with open(f + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(out, fh, ensure_ascii=False, indent=1)
            os.replace(f + ".tmp", f)
            jurnal("scris", f)
        except Exception as e:
            jurnal("nu pot scrie", p, e)
    jurnal("gata", out["cel_mai_rapid"])


if __name__ == "__main__":
    main()
'''


def _scrie(p: Path, d) -> None:
    tmp = p.with_name(p.name + ".tmp")
    if isinstance(d, (bytes, bytearray)):
        tmp.write_bytes(d)
    else:
        tmp.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def dosare(db) -> tuple:
    """(rad lucrări, rapoarte) numai pentru baza reală a aplicației (D:\\AITrading\\date\\memorie.db); testele nu pun
    lucrări pe stație."""
    p = Path(db).resolve()
    proiect = Path(__file__).resolve().parents[1]
    if p.name != "memorie.db" or p.parent.name != "date" or p.parent.parent != proiect:
        return None, None
    from .company import lucrari
    return lucrari.radacina(), proiect / "rapoarte"


def instantaneu(net, Z, y, loturi: int = 40, LOT: int = 2048, LR: float = 0.003, L2: float = 1e-4,
                seed: int = 20261211) -> tuple:
    """(bytes npz, amprenta): eșantionul normalizat (≤ loturi × LOT rânduri), ținta, ponderile, starea Adam, ordinea."""
    import io
    n = min(len(Z), loturi * LOT)
    rng = np.random.default_rng(seed)
    idx = np.sort(rng.choice(len(Z), size=n, replace=False))
    A = net._adam or [[np.zeros_like(p), np.zeros_like(p)] for p in (net.W, net.b, net.a, np.zeros(1))] + [0]
    d = {"Z": np.ascontiguousarray(Z[idx], dtype=float), "y": np.ascontiguousarray(y[idx], dtype=float),
         "ordine": rng.permutation(n).astype(np.int64), "W": np.asarray(net.W, float), "b": np.asarray(net.b, float),
         "a": np.asarray(net.a, float), "c": np.array([float(net.c)]), "k": np.array(int(A[4])),
         "LOT": np.array(LOT), "LR": np.array(LR), "L2": np.array(L2), "epoci": np.array(1),
         "tol64": np.array(TOL_F64), "tol32": np.array(TOL_F32_PRED), "cor32": np.array(CORELATIE_F32_MIN),
         "versiune": np.array(VERSIUNE)}
    for q in range(4):
        d[f"m{q}"] = np.asarray(A[q][0], float)
        d[f"s{q}"] = np.asarray(A[q][1], float)
    h = hashlib.sha1()
    for k in ("Z", "y", "ordine", "W", "a"):
        h.update(d[k].tobytes())
    d["amprenta"] = np.array(h.hexdigest()[:12])
    b = io.BytesIO()
    np.savez(b, **d)
    return b.getvalue(), str(d["amprenta"])


def pune_lucrarea_gpu(rad: Path, rapoarte: Path, net, Z, y, acum: float | None = None) -> dict:
    """O singură lucrare (id fix, fără dubluri; un eșec rămâne vizibil în `gata` / `respinse`). Nu face nimic fără
    `modele\\env_kronos` sau dacă rezultatul există deja."""
    rad, rapoarte = Path(rad), Path(rapoarte)
    acum = time.time() if acum is None else acum
    modele = rad / "modele"
    if not (modele / "env_kronos").exists():
        return {"stare": "fara_env_kronos"}
    rez = citeste_banc(rapoarte)
    if rez.get("rezultate"):
        return {"stare": "rezultat_gata", "cel_mai_rapid": rez.get("cel_mai_rapid")}
    luc = rad / "lucrari"
    for dd in ("coada", "in_lucru", "gata", "respinse"):
        f = luc / dd / f"{LUCRARE_GPU}.json"
        if f.exists():
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except Exception:                           # noqa: BLE001
                j = {}
            return {"stare": {"coada": "in_coada", "in_lucru": "ruleaza", "gata": "terminata", "respinse": "respinsa"}[dd],
                    "cod": j.get("cod"), "motiv": j.get("motiv")}
    date, amprenta = instantaneu(net, Z, y)
    (luc / "coada").mkdir(parents=True, exist_ok=True)
    _scrie(modele / SCRIPT_GPU, SCRIPT)
    _scrie(modele / DATE_GPU, date)
    _scrie(luc / "coada" / f"{LUCRARE_GPU}.json",
           {"id": LUCRARE_GPU, "script": SCRIPT_GPU, "python": "kronos", "resursa": "gpu_neuronal", "args": [DATE_GPU],
            "timeout_min": 20, "pus_de": "culoarul AI (aplicația), rularea 45",
            "descriere": "S4 (mandatul 06 §2): rețeaua care crește singură — numpy față de PyTorch pe procesor și pe placă, "
                         "același instantaneu, toleranțe declarate (numai calcul)", "pus_la": acum})
    return {"stare": "pus_in_coada", "id": LUCRARE_GPU, "amprenta": amprenta}


def citeste_banc(rapoarte: Path | None) -> dict:
    if rapoarte is None:
        return {}
    try:
        return json.loads((Path(rapoarte) / REZULTAT_GPU).read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return {}
