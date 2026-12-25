"""Fluxul înregistrat -> un npz pe zi, pe piață. Prețurile bid/ask în pași; marcajul și Binance în sutimi de pas. Numai transcriere, nicio socoteală."""
import ctypes as ct, json, sys, zlib, os
from pathlib import Path
import numpy as np
AICI = Path(__file__).resolve().parent
L = ct.CDLL(str(AICI / "libcit.so")); L.citeste.restype = ct.c_int64
FEL = dict(A=0, Q=1, T=2, M=3, B=4, N=5)
def p_(a): return a.ctypes.data_as(ct.c_void_p)
def fisier(cale):
    """Un fișier -> (antet, tablouri). Un fișier rupt la capăt se citește până unde e întreg."""
    txt = zlib.decompressobj(31).decompress(Path(cale).read_bytes())
    k = txt.rfind(b"\n") + 1; txt = txt[:k]
    h = json.loads(txt[1:txt.index(b"\n")]); n = txt.count(b"\n") + 3 * len(h["piete"]) + 10
    r = dict(fel=np.empty(n, "i1"), idx=np.empty(n, "i4"), t=np.empty(n, "i8"), a=np.empty(n, "i8"), b=np.empty(n, "i8"), c=np.empty(n, "f8"), d=np.empty(n, "i4"), e=np.empty(n, "i1"))
    st = np.zeros(5 * 200, "i8"); w = L.citeste(txt, ct.c_int64(len(txt)), ct.c_int64(h["t0"]), ct.c_int64(n), *[p_(r[x]) for x in ("fel", "idx", "t", "a", "b", "c", "d", "e")], p_(st))
    return h, {x: v[:w].copy() for x, v in r.items()}
def ore(dosar, din=None, pana=None):
    """Fișierele unei zile, în ordinea orei de început; din / pana = filtre pe numele fișierului (ora UTC), ex. '04'..'09'."""
    L_ = []
    for f in sorted(Path(dosar).glob("*.txt.gz")):
        hh = f.name[:2]
        if (din is None or hh >= din) and (pana is None or hh <= pana): L_.append(f)
    return sorted(L_, key=lambda f: json.loads(zlib.decompressobj(31).decompress(f.read_bytes(), 200000).split(b"\n", 1)[0][1:])["t0"])
if __name__ == "__main__":
    d, din, pana, out = sys.argv[1:5]; S = []; H = None; seg = 0
    for f in ore(d, din, pana):
        h, r = fisier(f); H = H or h; assert [x[:2] for x in h["piete"]] == [x[:2] for x in H["piete"]]; r["seg"] = np.full(len(r["t"]), seg, "i2"); seg += 1; S.append(r); print(f.name, len(r["t"]), h["t0"], int(r["t"][-1]))
    R = {k: np.concatenate([s[k] for s in S]) for k in S[0]}
    np.savez(out, piete=np.array([x[1] for x in H["piete"]]), pas=np.array([x[2] for x in H["piete"]], "f8"), **R); print("total", len(R["t"]))
