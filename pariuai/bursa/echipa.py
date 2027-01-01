"""Echipa de rețele a contului „Bursa” și istoricul din care învață.

Pornește cu cele opt din pachet. Cât e voie antrenarea pe calculator, învață cel mult patru rețele noi pe zi, aceeași rețetă, altă sămânță, cu prețurile de ieri cu tot: până la 32 se adaugă, apoi cea nouă ia locul celei mai vechi.
Nu se alege nimic după note, deci echipa nu se poate regla pe trecut; mai multe la un loc se înșală însă mai puțin decât una singură. Fiecare rețea e un fișier mic; lista lor e în `echipa.json`."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from . import calcul as C
from .cont import inlocuieste

CATE, PE_ZI, SAMANTA = 32, 4, 2_027_000
CHEI = ("mu", "sd", "W0", "W1", "W2", "W3", "W4", "W5")


def _ziua(t: float) -> str:
    from ..oracol.unelte import fus_ro
    return time.strftime("%Y-%m-%d", time.gmtime(t + fus_ro(t)))


def _lista(dosar) -> list:
    """Rețelele scrise, de la cea mai veche; goală dacă lista lipsește sau nu e bună."""
    try:
        L = json.loads((Path(dosar) / "echipa.json").read_text("utf-8"))["retele"]
        return L if isinstance(L, list) and all(isinstance(x["nr"], int) and isinstance(x["facuta_la"], (int, float)) for x in L) else []
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _fisier(dosar, nr: int) -> Path:
    return Path(dosar) / "echipa" / f"r{nr}.npz"


def _scrie(f: Path, continut: bytes):
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_bytes(continut)
    inlocuieste(tmp, f)


def _pune(dosar, L: list):
    _scrie(Path(dosar) / "echipa.json", json.dumps({"versiune": 1, "retele": L}, ensure_ascii=False).encode("utf-8"))


def _npz(r: dict) -> bytes:
    import io
    b = io.BytesIO()
    np.savez_compressed(b, **{k: r[k] for k in CHEI})
    return b.getvalue()


def citeste(dosar) -> list:
    """Rețelele care răspund azi. Una stricată lipsește; dacă nu rămâne niciuna, răspund cele din pachet."""
    R = []
    for x in _lista(dosar):
        try:
            with np.load(_fisier(dosar, x["nr"])) as z:
                r = {k: z[k] for k in CHEI}
            if all(np.isfinite(v).all() for v in r.values()):
                R.append(r)
        except (OSError, ValueError, KeyError):
            continue
    return R or C.retele()


def azi(dosar, t=None) -> int:
    """Câte au învățat azi (ziua României)."""
    t = time.time() if t is None else t
    return sum(_ziua(x["facuta_la"]) == _ziua(t) for x in _lista(dosar) if not x.get("din_pachet"))


def urmatoarea(dosar) -> int:
    return max((x["nr"] for x in _lista(dosar)), default=7) + 1


def adauga(dosar, r: dict, pana_la: str, acum: float) -> dict:
    """Pune rețeaua nouă în echipă. Întâi se scrie ea, apoi lista, apoi se șterge fișierul celei care a ieșit: o cădere la mijloc nu lasă lista fără fișiere."""
    L = _lista(dosar)
    if not L:                                                # prima lecție: cele din pachet devin începutul echipei
        for k, q in enumerate(C.retele()):
            _scrie(_fisier(dosar, k), _npz(q))
            L.append({"nr": k, "facuta_la": 0, "pana_la": C.PANA_LA, "din_pachet": True})
    nr = max(x["nr"] for x in L) + 1
    _scrie(_fisier(dosar, nr), _npz(r))
    L.append({"nr": nr, "facuta_la": round(acum, 1), "pana_la": pana_la, "nota": r.get("nota")})
    iese, L = L[:-CATE], L[-CATE:]
    _pune(dosar, L)
    for x in iese:
        _fisier(dosar, x["nr"]).unlink(missing_ok=True)
    return L[-1]


def starea(dosar, t=None) -> dict:
    L = _lista(dosar)
    noi = [x for x in L if not x.get("din_pachet")]
    return {"cate": len(L) or len(C.retele()), "cel_mult": CATE, "pe_zi": PE_ZI, "azi": azi(dosar, t), "ultima_la": int(noi[-1]["facuta_la"]) if noi else None, "pana_la": L[-1]["pana_la"] if L else C.PANA_LA}


# ---------- istoricul ----------
def istoricul(cale) -> dict | None:
    """{simbol: {"zile", o, h, l, c, a, v}} din 1993 până la ultima seară; None dacă fișierul lipsește sau e stricat."""
    try:
        with np.load(cale, allow_pickle=False) as z:
            zile, P, M = [str(x) for x in z["zile"]], [str(x) for x in z["piete"]], {k: z[k] for k in "ohlcav"}
        o = {}
        for j, p in enumerate(P):
            ok = np.isfinite(M["c"][:, j])
            if ok.any():
                o[p] = {"zile": [d for d, k in zip(zile, ok) if k], **{k: M[k][ok, j].astype(float) for k in "ohlcav"}}
        return o if "SPY" in o else None
    except (OSError, ValueError, KeyError):
        return None


def lipeste(vechi: dict, nou: dict) -> dict:
    """Istoricul, cu zilele aduse azi. Dacă între timp a fost un dividend sau o divizare, prețurile vechi se aduc la măsura celor noi, după o zi pe care o au amândouă."""
    o = {}
    for p in {*vechi, *nou}:
        a, b = vechi.get(p), nou.get(p)
        if a is None or b is None:
            o[p] = a or {k: b[k] for k in ("zile", *"ohlcav")}
            continue
        ia, k = {z: i for i, z in enumerate(a["zile"])}, None
        for j, z in enumerate(b["zile"]):
            i = ia.get(z)
            if i is not None and np.isfinite(a["c"][i]) and np.isfinite(b["c"][j]) and np.isfinite(a["a"][i]) and np.isfinite(b["a"][j]) and a["c"][i] > 0 and a["a"][i] > 0:
                k = (i, j)
                break
        if k is None:                                        # nicio zi comună: rămâne numai ce a venit acum, altfel prețurile ar sări la lipitură
            o[p] = {q: b[q] for q in ("zile", *"ohlcav")}
            continue
        i, j = k
        fc, fa = b["c"][j] / a["c"][i], b["a"][j] / a["a"][i]
        o[p] = {"zile": a["zile"][:i] + b["zile"][j:], **{q: np.r_[a[q][:i] * fc, b[q][j:]] for q in "ohlc"}, "a": np.r_[a["a"][:i] * fa, b["a"][j:]], "v": np.r_[a["v"][:i] / fc, b["v"][j:]]}
    return o


def scrie_istoricul(cale, I: dict):
    import io
    zile = sorted({z for p in I for z in I[p]["zile"]} if "SPY" not in I else set(I["SPY"]["zile"]))
    k, P = {z: i for i, z in enumerate(zile)}, sorted(I)
    M = {q: np.full((len(zile), len(P)), np.nan, np.float32) for q in "ohlcav"}
    for j, p in enumerate(P):
        i = np.array([k.get(z, -1) for z in I[p]["zile"]])
        ok = i >= 0
        for q in "ohlcav":
            M[q][i[ok], j] = I[p][q][ok]
    b = io.BytesIO()
    np.savez_compressed(b, zile=np.array(zile), piete=np.array(P), **M)
    _scrie(Path(cale), b.getvalue())
