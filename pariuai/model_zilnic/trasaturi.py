"""Trăsăturile variantei A și evaluarea pădurii LightGBM, numai cu biblioteca standard. Paritatea cu pandas și LightGBM e testată.
O piață = lista barelor zilnice ÎNCHISE [(zi, o, h, l, c, volum USD)], crescător; se folosește numai segmentul neîntrerupt care se termină în ziua deciziei."""
import json
import math
import struct
from pathlib import Path

NAN = float("nan")
ZILE_MIN, VOL60_MIN = 60, .01


def _medie(x): return math.fsum(x) / len(x)


def _std(x, minim):
    x = [v for v in x if v == v]
    if len(x) < max(minim, 2):
        return NAN
    m = _medie(x)
    return math.sqrt(math.fsum((v - m) ** 2 for v in x) / (len(x) - 1))


def _mediana(x):
    x = sorted(v for v in x if v == v)
    n = len(x)
    return NAN if not n else x[n // 2] if n % 2 else (x[n // 2 - 1] + x[n // 2]) / 2


def _imp(a, b): return a / b if b else NAN


def _ranguri(d):
    """Rangul procentual cu medie la egalitate, ca rank(pct=True)."""
    s = sorted(d.values())
    poz = {}
    for i, v in enumerate(s, 1):
        a = poz.setdefault(v, [i, i]); a[1] = i
    return {k: (poz[v][0] + poz[v][1]) / 2 / len(s) for k, v in d.items()}


def _ema(x, alfa):
    y = x[0]
    for v in x[1:]:
        y = (1 - alfa) * y + alfa * v
    return y


def segment(bare, zi):
    """Barele neîntrerupte până la ziua `zi` inclusiv; gol dacă ziua lipsește."""
    b = [x for x in bare if x[0] <= zi]
    if not b or b[-1][0] != zi:
        return []
    i = len(b) - 1
    while i and b[i - 1][0] == b[i][0] - 1:
        i -= 1
    return b[i:]


def _piata(b):
    h, l, c, v = ([x[k] for x in b] for k in (2, 3, 4, 5))
    lc = [math.log(x) for x in c]; r = [a - z for z, a in zip(lc, lc[1:])]; n = len(b)
    v7, v30, v60 = _std(r[-7:], 5), _std(r[-30:], 20), _std(r[-60:], 60) if len(r) >= 60 else NAN
    o = {"vol7": v7, "vol30": v30, "vol60": v60, "volr": _imp(v7, v30), "_x": {k: lc[-1] - lc[-1 - k] if n > k else NAN for k in (1, 3, 7, 14, 30, 90)},
         "_volm": _mediana(v[-30:]) if n >= 30 else NAN}
    if n < ZILE_MIN + 1:
        return o
    dc = [a - z for z, a in zip(c, c[1:])]
    up, dn = _ema([max(x, 0.0) for x in dc], 1 / 14), _ema([max(-x, 0.0) for x in dc], 1 / 14)
    o["rsi14"] = 1 - 1 / (1 + up / dn) if dn else NAN
    for k in (20, 50, 200):
        o[f"ema{k}"] = _imp(c[-1] / _ema(c, 2 / (k + 1)) - 1, v60) if n >= k // 2 else NAN
    o["atr"] = _medie([max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(n - 14, n)]) / c[-1]
    for k in (20, 100):
        lo, hi = min(l[-k:]), max(h[-k:]); o[f"poz{k}"] = _imp(c[-1] - lo, hi - lo) if n >= k // 2 else NAN
    o["volz"] = _imp(v[-1] - _medie(v[-30:]), _std(v[-30:], 20))
    a = [abs(x) / y for x, y in zip(r[-30:], v[-30:]) if y]
    o["amihud"] = math.log(_medie(a)) if len(a) >= 20 and any(a) else NAN
    o["max30"] = max(r[-30:]); o["varsta"] = math.log1p(n)
    return o


def calculeaza(piete, zi, volum_min):
    """{piață: trăsături} pentru piețele eligibile la închiderea zilei `zi`; medianele, rangurile și dispersia se iau pe toate cele eligibile."""
    T = {k: _piata(s) for k, b in piete.items() if (s := segment(b, zi))}
    T = {k: t for k, t in T.items() if t["_volm"] >= volum_min and t["vol60"] >= VOL60_MIN}
    if not T:
        return {}
    for n in (1, 3, 7, 14, 30, 90):
        x = {k: t["_x"][n] for k, t in T.items()}; m = _mediana(x.values())
        rang = _ranguri(x) if n in (7, 30) else None
        d = _std(list(x.values()), 2)
        for k, t in T.items():
            t[f"r{n}"] = (x[k] - m) / (t["vol60"] * math.sqrt(n))
            if rang:
                t[f"rang{n}"], t[f"piata{n}"] = rang[k], m
            if n == 7:
                t["disp7"] = d
    rv = _ranguri({k: t["_volm"] for k, t in T.items()})
    for k, t in T.items():
        t["rangvol"] = rv[k]; t["volum"] = t.pop("_volm"); del t["_x"]
    return T


def incarca(f=None):
    return json.loads(Path(f or Path(__file__).with_name("model.json")).read_text(encoding="utf-8"))


def _f32(x):
    """Modelul a fost antrenat pe valori pe 32 de biți; infinitul devine lipsă."""
    return struct.unpack("f", struct.pack("f", x))[0] if math.isfinite(x) else NAN


def scor(model, x):
    """Media celor două păduri pentru un rând de trăsături în ordinea din model."""
    x = [_f32(v) for v in x]; paduri = []
    for p in model["paduri"]:
        s = 0.0
        for f, prag, stg, lipsa, st, dr, val in p:
            i = 0
            while i >= 0:
                v = x[f[i]]
                if v != v and lipsa[i] != 2:
                    v = 0.0
                la_st = bool(stg[i]) if v != v or (lipsa[i] == 1 and abs(v) <= 1e-35) else v <= prag[i]
                i = st[i] if la_st else dr[i]
            s += val[-i - 1]
        paduri.append(s)
    return sum(paduri) / len(paduri)


def scoruri(model, T):
    nume = model["antet"]["trasaturi"]
    return {k: scor(model, [t[n] for n in nume]) for k, t in T.items()}
