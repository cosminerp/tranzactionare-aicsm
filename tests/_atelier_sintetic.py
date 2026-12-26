"""O bursă inventată pentru testele Atelierului: 26 de monede, Nasdaq și două acțiuni, 210 zile de bare orare, cu goluri, o piață scoasă, una nouă, finanțare și zilnice. Fără rețea."""
import datetime as dt, sys
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai.atelier import panou as PN  # noqa: E402

ZILE, ORE = 210, 210 * 24
MONEDE = ["PF_XBTUSD", "PF_ETHUSD"] + [f"PF_M{i:02d}USD" for i in range(24)]
ACTIUNI = ["PF_QQQXUSD", "PF_NVDAXUSD", "PF_SNDKUSD"]


def bursa(seed=1, semnal=0.0, ore=ORE):
    """Datele brute, pe piață: t0, c, h, l, vol (unități), fin; plus zilnicele. `semnal` = cât urcă prețul în ziua de după una cu prima foarte negativă."""
    g = np.random.default_rng(seed); S = MONEDE + ACTIUNI; zile = ore // 24; D = {}; piata = g.normal(0, .004, ore)
    Z = {k: np.full((zile, len(S)), np.nan, "f4") for k in PN.ZILNICE}
    for j, s in enumerate(S):
        t0 = 0 if j != 9 else 1000; n = ore - t0 if j != 7 else 3500                       # M07 (j=9) se listează târziu, M05 (j=7) e scoasă
        r = (.6 if j < 26 else .2) * piata[t0:t0 + n] + g.standard_t(4, n) * (.003 + .0003 * (j % 7)); ore_f = np.arange(t0, t0 + n) // 8
        f = np.repeat(g.standard_t(3, ore // 8 + 1), 8)[t0:t0 + n] * 1e-5
        prima = np.random.default_rng(1000 * seed + j).normal(0, .001, zile)
        if semnal and 2 <= j < 26:
            for d in np.flatnonzero(prima < -.001): a = max((d + 1) * 24 + 2 - t0, 0); r[a:a + 24] += semnal / 24
        c = (10.0 * (1 + j)) * np.exp(np.cumsum(r)); o = np.r_[c[0], c[:-1]]; e = np.abs(g.normal(0, .002, (2, n)))
        h, l = np.maximum(o, c) * (1 + e[0]), np.minimum(o, c) * (1 - e[1]); v = g.lognormal(0, 1, n) * (4e6 / (1 + j)) / 24 / c
        gol = g.random(n) < (.02 if j > 3 else 0)
        if j == 12: gol[2000:2060] = True                                                  # două zile și jumătate fără nicio tranzacție
        gol[0] = gol[-1] = False; c = c.copy()
        for i in np.flatnonzero(gol): c[i] = c[i - 1]
        h, l, v = np.where(gol, c, np.maximum(h, c)), np.where(gol, c, np.minimum(l, c)), np.where(gol, 0, v)
        D[s] = dict(t0=t0, c=c, h=h, l=l, vol=v, fin=np.where(np.arange(t0, t0 + n) >= ore - 80 * 24, f, np.nan), gol=gol)
        for d in range(t0 // 24, (t0 + n) // 24) if j != 14 else (): Z["fin_zi"][d, j] = f[max(d * 24 - t0, 0):(d + 1) * 24 - t0].sum()      # la M12 (j=14) finanțarea veche nu se știe
        a, b = t0 // 24, (t0 + n) // 24; k = b - a
        Z["spread"][a:b, j] = 2 + j; Z["oi"][a:b, j] = 1e4 * np.exp(np.cumsum(g.normal(0, .1, k))); Z["raport_long"][a:b, j] = .5 + .4 * np.tanh(g.normal(0, 1, k)); Z["prima"][a:b, j] = prima[a:b]
        Z["lichidari"][a:b, j] = g.lognormal(0, 1, k); Z["agresor"][a:b, j] = [g.uniform(-.5, .5) * v[max(d * 24 - t0, 0):(d + 1) * 24 - t0].sum() for d in range(a, b)]
    return S, D, Z


def scrie(dosar, S, D, Z, pana=None, nume="baza_1.npz"):
    """Pachetul de pe disc, tăiat la ora `pana` (nimic de după ea nu intră)."""
    pana = pana or max(x["t0"] + len(x["c"]) for x in D.values()); L = [s for s in S if D[s]["t0"] < pana]; j = [S.index(s) for s in L]; dosar = Path(dosar); dosar.mkdir(parents=True, exist_ok=True)
    f = lambda k: [D[s][k][:pana - D[s]["t0"]] for s in L]  # noqa: E731
    cl = ["monede" if s in MONEDE else "indici" if s == "PF_QQQXUSD" else "actiuni" for s in L]
    PN.scrie(dosar / nume, L, cl, [D[s]["t0"] + len(D[s]["c"]) >= pana for s in L], [D[s]["t0"] for s in L], f("c"), f("h"), f("l"), f("vol"), f("fin"), {k: x[:pana // 24, j] for k, x in Z.items()})
    return dosar


def ora(zi, h=0): return int((dt.datetime(2022, 3, 22, h, tzinfo=dt.timezone.utc) + dt.timedelta(days=zi)).timestamp() // 3600) - PN.INCEPUT


def piete_din(cale):
    """Piețele dintr-un pachet, cu fișierul închis la loc (pe Windows, unul rămas deschis nu se poate rescrie)."""
    with np.load(cale) as z: return z["S"].tolist()
