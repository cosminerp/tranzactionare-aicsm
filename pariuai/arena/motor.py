"""Învelișul motorului: o „lume” (o perioadă de piață pregătită), un creier, un cont. Aceeași socoteală o face și `motor_lent.py`, în Python curat, dacă biblioteca C lipsește."""
from __future__ import annotations

import ctypes as ct
import hashlib
import json
import os
import platform
from pathlib import Path

import numpy as np

K, DA, SCARA_X = 6, 8, 0.04                                  # brațele; numerele despre cont; intrările normalizate se țin ca întregi mici: x = întreg · 0,04 (±5)
EV = np.dtype([("t", "i8"), ("f", "f8"), ("q", "f4"), ("pr", "i4"), ("ep0", "i4"), ("m", "i2"), ("fl", "u1"), ("x", "u1")])
PARTE, NOU, INTRA, IESE = 1, 2, 4, 8
FIL = np.dtype([("m", "i4"), ("sens", "i1"), ("fel", "i1"), ("inch", "i1"), ("k", "i1"), ("minut", "i4"), ("x", "i4"), ("t", "i8"), ("p", "f8"), ("q", "f8"), ("F", "f8"), ("w", "f8")])
REZ = ("net", "comision", "finantare", "rulaj", "imediat", "minim", "scadere", "ora_rea", "stoc_max", "ordine_med", "umpleri", "lichidat_la", "intrat", "stoc_med", "x0", "x1")
_V = ct.c_void_p


class _Lume(ct.Structure):
    _fields_ = [(x, ct.c_int32) for x in ("M", "NM", "NZ", "D", "NA", "NR")] + [(x, _V) for x in ("F", "V", "hs", "on", "rata", "adv", "tick", "gs", "ev", "ia", "ro", "rm", "X", "lat")]


class _Par(ct.Structure):
    _fields_ = [(x, ct.c_double) for x in ("Q", "cap", "parte", "fm", "ft", "slip", "k_inc", "A2", "part", "min_usd", "dbb", "capital", "brut_max", "mm", "taxa_lich", "rateaza", "zgomot", "scara_q")] + \
               [("samanta", ct.c_int64)] + [(x, ct.c_int32) for x in ("lat", "exact", "x", "y")] + [(x, ct.c_double) for x in ("mu_e", "mu_h", "mu_x", "fr_ora", "fr_min", "fr_stoc", "fr_net", "ies_pb", "ies_hs", "ies_av", "ies_tau")] + [("mu", _V), ("av", _V), ("dst", _V), ("vst", _V), ("n_dst", ct.c_int32), ("pas_dst", ct.c_int32)]


class _Creier(ct.Structure):
    _fields_ = [(x, ct.c_int32) for x in ("D", "Da", "H", "G")] + [(x, _V) for x in ("W1", "b1", "W2", "Ap", "baza", "ix")] + [(x, ct.c_float) for x in ("q_usd", "scara_x", "sr", "su")]


M_MAX = 256                                                  # MMAX din motor.c
BAZA = dict(Q=1000.0, cap=3000.0, parte=15000.0, fm=2.0, ft=5.0, slip=1.0, k_inc=1.0, A2=1440.0, part=0.05, min_usd=10.0, dbb=7.0, capital=10000.0, brut_max=10.0, mm=0.0, taxa_lich=50.0,
            rateaza=0.0, zgomot=0.0, scara_q=1.0, samanta=0, lat=1000, exact=0, x=0, y=0, mu_e=0.0, mu_h=1e9, mu_x=0.0, fr_ora=0.0, fr_min=60.0, fr_stoc=0.0, fr_net=0.0, ies_pb=0.0, ies_hs=0.0, ies_av=0.0, ies_tau=0.0, mu=None, av=None, dst=None, vst=None)      # treapta 3 a lui Cosmin; întârzierea de 1 s e cea din studiu (mai aspră decât cei 250 ms de pe viu)


def amprenta_sursei() -> int:
    """Primele 32 de biți din sha256 al lui motor.c (sfârșiturile de rând ale Windows nu contează)."""
    return int(hashlib.sha256((Path(__file__).parent / "motor.c").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8], 16)


def _incarca_c():
    """Biblioteca C potrivită cu procesorul, sau None (atunci se folosește varianta lentă)."""
    d = Path(__file__).parent
    if os.environ.get("ARENA_LENT") == "1":
        return None
    for n in (["motor_avx2.dll", "motor_sse2.dll"] if os.name == "nt" else ["motor_avx2.so", "motor_sse2.so"]):
        f = d / "bin" / n
        if not f.exists():
            continue
        try:
            if "avx2" in n and not _are_avx2():
                continue
            L = ct.CDLL(str(f))
            L.sursa.restype = ct.c_uint32
            if L.versiune() == 1 and L.sursa() == amprenta_sursei():      # o bibliotecă făcută din altă sursă nu se folosește
                return L
        except OSError:
            continue
    return None


def _are_avx2() -> bool:
    if os.name == "nt":
        try:                                                 # PF_AVX2_INSTRUCTIONS_AVAILABLE = 40; procesoarele cu AVX2 au și FMA3
            return bool(ct.windll.kernel32.IsProcessorFeaturePresent(40))
        except Exception:  # noqa: BLE001
            return False
    try:
        f = open("/proc/cpuinfo").read()
        return " avx2" in f and " fma" in f
    except OSError:
        return platform.machine() in ("x86_64", "AMD64")


C = _incarca_c()
TRAITE = [0]                                                 # câte zile de piață s-au trăit în procesul acesta
_p = lambda a: None if a is None else a.ctypes.data_as(_V)


class Lume:
    """O perioadă pregătită de `lume.py`, citită direct de pe disc (memorie împărțită între fire)."""

    def __init__(self, dosar):
        self.dosar = d = Path(dosar)
        self.fisa = json.loads((d / "fisa.json").read_text(encoding="utf-8"))
        self.piete, self.T0, self.M, self.NM, self.NZ, self.D = [self.fisa[k] for k in ("piete", "T0", "M", "NM", "NZ", "D")]
        if self.M > M_MAX:                                   # altfel motorul C ar scrie peste memoria lui, fără să spună nimic
            raise ValueError(f"cel mult {M_MAX} de piețe într-o lume, aici sunt {self.M}")
        for k in ("F", "V", "hs", "on", "rata", "adv", "tick", "gs", "ev", "ia", "ro", "rm", "X", "lat"):
            setattr(self, k, np.load(d / f"{k}.npy", mmap_mode="r"))
        self.NA, self.NR = len(self.ro) - 1, len(self.rm)
        self.c = _Lume(self.M, self.NM, self.NZ, self.D, self.NA, self.NR, *[a.ctypes.data for a in (self.F, self.V, self.hs, self.on, self.rata, self.adv, self.tick, self.gs, self.ev, self.ia, self.ro, self.rm, self.X, self.lat)])
        self.minut_rand = np.repeat(np.flatnonzero(np.asarray(self.ia) >= 0), np.diff(np.asarray(self.ro)))      # minutul fiecărui rând

    def randuri(self, z0, z1):
        """Rândurile zilelor [z0, z1)."""
        a, b = np.searchsorted(self.minut_rand, [z0 * 1440, z1 * 1440])
        return slice(int(a), int(b))


class Creier:
    """Greutățile, așezate cum le cere motorul. ix: intrările folosite; W1 [len(ix) + DA, H + 24], b1 [H + 24], W2 [H, 24]; ieșirile: 0–5 rata (ln), 8–13 câștigul (unități de 100 pb),
    16–21 suma (ln). baza [rânduri, 2, 16]: ieșirile unor straturi înghețate, calculate dinainte (rata 0–5, suma 8–13); se adună la ale rețelei."""

    def __init__(self, W1, b1, W2, ix=None, Ap=None, baza=None, q_usd=1000.0, da=DA, sr=1.0, su=1.0):
        self.W1, self.b1, self.W2 = (np.ascontiguousarray(x, "f4") for x in (W1, b1, W2))
        self.Ap = None if Ap is None else np.ascontiguousarray(Ap, "f4")
        self.baza = baza
        H = self.W2.shape[0]
        self.H, self.D, self.q_usd, self.da = H, self.W1.shape[0] - da, float(q_usd), da
        self.ix = np.arange(self.D, dtype="i4") if ix is None else np.ascontiguousarray(ix, "i4")
        if H % 8 or self.W1.shape[1] != H + 24 or self.b1.shape != (H + 24,) or self.W2.shape[1:] != (24,) or len(self.ix) != self.D or self.D + da > 256 or H > 64 or (baza is not None and (baza.dtype != np.dtype("f4") or baza.shape[1:] != (2, 16))):
            raise ValueError("forme greșite")
        self.c = _Creier(self.D, da, H, 0, *[_p(x) for x in (self.W1, self.b1, self.W2, self.Ap, baza, self.ix)], self.q_usd, SCARA_X, sr, su)

    def iesiri(self, X, acc=None):
        """Ieșirile rețelei (fără `baza`) pentru rânduri [n, D] de întregi mici (pentru teste și export)."""
        X = np.ascontiguousarray(X, "i1")
        o = np.zeros((len(X), 24), "f4")
        acc = np.zeros((len(X), max(self.da, 1)), "f4") if acc is None else np.ascontiguousarray(acc, "f4")
        C.creier_calcul(ct.byref(self.c), ct.c_int64(len(X)), X.shape[1], _p(X), _p(acc), _p(o))
        return o


def traieste(L: Lume, creier: Creier | None, z0: int, z1: int, dat=None, pe_piete=False, minute=False, umpleri=0, **kw) -> dict:
    """Contul creierului de la începutul zilei z0 până la sfârșitul zilei z1 − 1 (atunci se închide tot, cu cost). `dat` [NR, 2, 3]: hotărâri gata făcute (lățime, preț, sumă), în loc de creier."""
    q = {**BAZA, **kw}
    TRAITE[0] += z1 - z0
    par = _Par()
    vst = q["vst"] = None if q["dst"] is None else np.ascontiguousarray(q["vst"], "f4")
    forme = {"mu": (L.NM, L.M), "av": (L.NM, L.M, 2)}        # float32: ce spun straturile; None = fără ele
    if q["dst"] is not None:
        par.n_dst, par.pas_dst = len(vst), L.NM // q["dst"].shape[1]
        forme["dst"] = (len(vst), L.NM // par.pas_dst, L.M, 2)
        if par.pas_dst * q["dst"].shape[1] != L.NM or vst[0] != 0:
            raise ValueError("dst: rânduri pe întreaga lume, din câte în câte minute se împarte ziua; prima vârstă e 0")
    for n in ("mu", "av", "dst", "vst"):
        x = q.get(n)
        if x is not None and (x.dtype != np.dtype("f4") or (n in forme and x.shape != forme[n]) or not x.flags.c_contiguous):
            raise ValueError(f"{n}: aștept {forme.get(n)} float32")
        setattr(par, n, None if x is None else x.ctypes.data)
    for k, v in q.items():
        if k not in ("mu", "av", "dst", "vst"):
            setattr(par, k, v)
    zile = np.zeros(L.NZ)
    pz = np.zeros((L.M, L.NZ)) if pe_piete else None
    eqm = np.zeros(L.NM) if minute else None
    fil = np.zeros(umpleri, FIL) if umpleri else None
    R = np.zeros(len(REZ))
    if C is None:
        from . import motor_lent
        motor_lent.arena(L, q, creier, dat, z0 * 1440, z1 * 1440, pz, zile, eqm, fil, R)
    else:
        if dat is not None:
            dat = np.ascontiguousarray(dat, "f4")
        C.arena(ct.byref(L.c), ct.byref(par), ct.byref(creier.c) if creier is not None else None, _p(dat), z0 * 1440, z1 * 1440, _p(pz), _p(zile), _p(eqm), _p(fil), ct.c_int64(umpleri), _p(R))
    o = dict(zip(REZ, R.tolist()))
    o["zile"] = zile[z0:z1]
    if pe_piete:
        o["piete"] = pz[:, z0:z1]
    if minute:
        o["eq"] = eqm[z0 * 1440:z1 * 1440]
    if umpleri:
        o["fil"] = fil[:min(int(o["umpleri"]), umpleri)]
    return o


def urmari(L: Lume, piata, parte, t0, usd, varste, distante, scara_q=1.0) -> dict:
    """Ce s-ar fi întâmplat cu niște poziții adevărate dacă ordinul de ieșire ar fi stat la fiecare din distanțe (× jumătatea de spread), pe fiecare etapă de vârstă (minute): {"fr", "cs" [n, etape, distanțe], "df" [n, etape]}."""
    n, va, dh = len(piata), np.ascontiguousarray(varste, "f8"), np.ascontiguousarray(distante, "f8")
    if C is None:
        raise RuntimeError("urmările cer biblioteca C")
    if len(dh) > 16:
        raise ValueError("cel mult 16 distanțe")
    a = [np.ascontiguousarray(x, d) for x, d in ((piata, "i4"), (parte, "i1"), (t0, "i8"), (usd, "f8"))]
    fr, cs, df = np.zeros((n, len(va) - 1, len(dh)), "f4"), np.zeros((n, len(va) - 1, len(dh)), "f4"), np.zeros((n, len(va) - 1), "f4")
    if C.urmari(ct.byref(L.c), ct.c_int64(n), *[_p(x) for x in a], len(va) - 1, _p(va), len(dh), _p(dh), ct.c_double(scara_q), _p(fr), _p(cs), _p(df)):
        raise MemoryError("urmările: nu a ajuns memoria")
    return {"fr": fr, "cs": cs, "df": df}


class _Sag(ct.Structure):
    _fields_ = [(x, ct.c_double) for x in ("capital", "q_max", "part_adv", "lev", "kelly", "marja", "ft", "slip", "iese")] + [("lat", ct.c_int32), ("x", ct.c_int32)]


SAG = dict(capital=10000.0, q_max=3000.0, part_adv=.01, lev=10.0, kelly=1.0, marja=0.0, ft=5.0, slip=1.0, iese=0.0, lat=1, x=0)


def sageata(L: Lume, mu, sd, z0: int, z1: int, **kw) -> dict:
    """Intrări imediate, cu cost întreg, după mișcarea așteptată mu și abaterea ei sd ([NM, M] float32, pb)."""
    p, zile, R = _Sag(), np.zeros(L.NZ), np.zeros(7)
    for k, v in {**SAG, **kw}.items():
        setattr(p, k, v)
    C.sageata(ct.byref(L.c), _p(mu), _p(sd), ct.byref(p), z0 * 1440, z1 * 1440, _p(zile), _p(R))
    return {**dict(zip(("net", "cost", "rulaj", "intrari", "brut_max", "brut_mediu", "scadere"), R.tolist())), "zile": zile[z0:z1]}
