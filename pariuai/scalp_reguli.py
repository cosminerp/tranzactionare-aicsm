"""TAI-SCALP-01 secț. 7 — regulile din bibliotecă puse în cod, ca să poată fi MĂSURATE (nu tranzacționate).

Numai cercetare: nu importă brokerul, bursa, rețeaua sau setările; nu trimite ordine și nu intră în decizia aplicației.
Fiecare regulă vede numai barele până la cea curentă inclusiv (i) și răspunde +1 (LONG), −1 (SHORT) sau 0.
Parametrii sunt cei din cărți (cercetare/scalp/reguli_biblioteca.md) și din preînregistrare (cercetare/scalp/preinregistrare.json);
nu se potrivesc după rezultat. Python curat, fără numpy, ca să ruleze și pe Python-ul de sistem al stației.
"""
import math

VERSIUNE = "scalp-reguli-2"
MAX_BARE = 30          # cât stă cel mult o poziție
PAUZA = 30             # bare între două intrări ale aceleiași reguli pe aceeași piață
ZI = 86400


class Bare:
    """Bare cronologice ale unei piețe: ts (secunde, începutul barei), o, h, l, c, v."""
    __slots__ = ("ts", "o", "h", "l", "c", "v", "n", "pas")

    def __init__(self, ts, o, h, l, c, v, pas=60):
        self.ts, self.o, self.h, self.l, self.c, self.v = ts, o, h, l, c, v
        self.n = len(ts); self.pas = pas


def agrega(b: Bare, k: int) -> Bare:
    """Bare de k ori mai lungi (pas = lungimea barei mici, secunde), aliniate la ceas; o bară mare incompletă se păstrează."""
    pas = b.pas
    ts, o, h, l, c, v = [], [], [], [], [], []
    cur = None
    for i in range(b.n):
        g = b.ts[i] // (k * pas)
        if g != cur:
            cur = g
            ts.append(g * k * pas); o.append(b.o[i]); h.append(b.h[i]); l.append(b.l[i]); c.append(b.c[i]); v.append(b.v[i])
        else:
            if b.h[i] > h[-1]: h[-1] = b.h[i]
            if b.l[i] < l[-1]: l[-1] = b.l[i]
            c[-1] = b.c[i]; v[-1] += b.v[i]
    return Bare(ts, o, h, l, c, v, k * pas)


# ---------------------------------------------------------------- indicatori (fiecare valoare folosește numai trecutul)
def _medie(x, n):
    out = [None] * len(x); s = 0.0
    for i, a in enumerate(x):
        s += a
        if i >= n: s -= x[i - n]
        if i >= n - 1: out[i] = s / n
    return out


def _abatere(x, n):
    out = [None] * len(x); s = s2 = 0.0
    for i, a in enumerate(x):
        s += a; s2 += a * a
        if i >= n: s -= x[i - n]; s2 -= x[i - n] ** 2
        if i >= n - 1:
            m = s / n; out[i] = math.sqrt(max(0.0, s2 / n - m * m))
    return out


def _max_rulant(x, n):
    """maximul ultimelor n valori, inclusiv cea curentă (coadă monotonă)."""
    from collections import deque
    out = [None] * len(x); q = deque()
    for i, a in enumerate(x):
        while q and x[q[-1]] <= a: q.pop()
        q.append(i)
        if q[0] <= i - n: q.popleft()
        if i >= n - 1: out[i] = x[q[0]]
    return out


def _min_rulant(x, n):
    return [None if a is None else -a for a in _max_rulant([-a for a in x], n)]


def _rsi(c, n):
    out = [None] * len(c); up = dn = 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]; u, w = (d, 0.0) if d > 0 else (0.0, -d)
        if i <= n:
            up += u / n; dn += w / n
        else:
            up = (up * (n - 1) + u) / n; dn = (dn * (n - 1) + w) / n
        if i >= n: out[i] = 100.0 if dn == 0 else 100 - 100 / (1 + up / dn)
    return out


def _adx(h, l, c, n):
    N = len(c); pdi = [None] * N; mdi = [None] * N; adx = [None] * N
    tr = pm = mm = 0.0; a = None; k = 0
    for i in range(1, N):
        t = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        u, d = h[i] - h[i - 1], l[i - 1] - l[i]
        p = u if (u > d and u > 0) else 0.0; m = d if (d > u and d > 0) else 0.0
        if i <= n:
            tr += t; pm += p; mm += m
        else:
            tr = tr - tr / n + t; pm = pm - pm / n + p; mm = mm - mm / n + m
        if i >= n and tr > 0:
            pdi[i] = 100 * pm / tr; mdi[i] = 100 * mm / tr
            s = pdi[i] + mdi[i]; dx = 100 * abs(pdi[i] - mdi[i]) / s if s else 0.0
            k += 1
            a = dx if a is None else (a * (min(k, n) - 1) + dx) / min(k, n)
            if k >= n: adx[i] = a
    return pdi, mdi, adx


class Ind:
    """Indicatorii unei piețe, calculați o singură dată."""

    def __init__(self, b: Bare):
        c, h, l, o, v = b.c, b.h, b.l, b.o, b.v
        n = b.n
        self.ma20, self.ma50, self.ma100 = _medie(c, 20), _medie(c, 50), _medie(c, 100)
        sd = _abatere(c, 20)
        self.bb_sus = [None if m is None else m + 2 * s for m, s in zip(self.ma20, sd)]
        self.bb_jos = [None if m is None else m - 2 * s for m, s in zip(self.ma20, sd)]
        self.rsi14, self.rsi7 = _rsi(c, 14), _rsi(c, 7)
        hh, ll = _max_rulant(h, 5), _min_rulant(l, 5)
        k0 = [None if a is None else (50.0 if a == d else 100 * (x - d) / (a - d)) for a, d, x in zip(hh, ll, c)]
        self.stoh = [None] * n                      # stocastic (5,3,3): %K netezit pe 3
        for i in range(6, n):
            self.stoh[i] = (k0[i] + k0[i - 1] + k0[i - 2]) / 3
        self.pdi, self.mdi, self.adx = _adx(h, l, c, 20)
        tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
        self.atr = _medie(tr, 20)
        self.max60, self.min60 = _max_rulant(h, 60), _min_rulant(l, 60)
        self.max20, self.max8, self.min8 = _max_rulant(h, 20), _max_rulant(h, 8), _min_rulant(l, 8)
        self.min20 = _min_rulant(l, 20)
        self.v60 = _medie(v, 60)
        self.ema_dif = [0.0] * n                    # (media exponențială 12 − cea de 26) / preț — pentru R54
        e12 = e26 = c[0] if n else 0.0
        for i in range(n):
            e12 += (c[i] - e12) * 2 / 13; e26 += (c[i] - e26) * 2 / 27
            self.ema_dif[i] = (e12 - e26) / c[i] if c[i] > 0 else 0.0
        sv = [(1 if c[i] > o[i] else -1 if c[i] < o[i] else 0) * v[i] for i in range(n)]
        self.sv5 = [None if a is None else a * 5 for a in _medie(sv, 5)]     # volum cu semnul barei, 5 bare (parte agresivă INFERATĂ)
        self.v5 = [None if a is None else a * 5 for a in _medie(v, 5)]
        # pe zi (UTC): deschiderea zilei, VWAP-ul de până acum, mijlocul zilei precedente, dacă azi a fost străpuns convingător
        self.zi_o = [0.0] * n; self.vwap = [None] * n; self.mij_ieri = [None] * n
        self.rupt_sus = [False] * n; self.rupt_jos = [False] * n
        zi = None; pv = vv = 0.0; zh = zl = None; mij = None; rs = rj = False; zo = 0.0
        for i in range(n):
            z = b.ts[i] // ZI
            if z != zi:
                mij = None if zh is None else (zh + zl) / 2
                zi, pv, vv, zh, zl, rs, rj, zo = z, 0.0, 0.0, h[i], l[i], False, False, o[i]
            else:
                if h[i] > zh: zh = h[i]
                if l[i] < zl: zl = l[i]
            p = (h[i] + l[i] + c[i]) / 3; pv += p * v[i]; vv += v[i]
            self.zi_o[i] = zo; self.vwap[i] = pv / vv if vv > 0 else None; self.mij_ieri[i] = mij
            a = self.atr[i]
            if mij is not None and a:
                if c[i] > mij + a: rs = True
                if c[i] < mij - a: rj = True
            self.rupt_sus[i], self.rupt_jos[i] = rs, rj
        # puncte de întoarcere confirmate (minim sub cele 3 bare de după și nu peste cele 3 dinainte; cunoscut abia după 3 bare)
        self.tr_jos = [None] * n; self.tr_sus = [None] * n      # ultimele două, cunoscute la bara i: ((i1,p1),(i2,p2))
        jos, sus = [], []
        for i in range(n):
            j = i - 3
            if j >= 3:
                if all(l[j] <= l[j + d] for d in (-3, -2, -1)) and all(l[j] < l[j + d] for d in (1, 2, 3)): jos.append((j, l[j]))
                if all(h[j] >= h[j + d] for d in (-3, -2, -1)) and all(h[j] > h[j + d] for d in (1, 2, 3)): sus.append((j, h[j]))
            if len(jos) >= 2: self.tr_jos[i] = (jos[-2], jos[-1])
            if len(sus) >= 2: self.tr_sus[i] = (sus[-2], sus[-1])


# ---------------------------------------------------------------- regulile: f(i, b, I) -> (direcție, distanța stopului sau None)
def r01(i, b, I):
    """Trend (media 50 față de 100) + retragere la medii + stocasticul iese din extremă."""
    if I.ma100[i] is None or I.stoh[i - 1] is None: return 0, None
    if I.ma50[i] > I.ma100[i] and min(b.l[i - 4:i + 1]) <= I.ma50[i] and b.c[i] > I.ma100[i] and I.stoh[i - 1] < 20 <= I.stoh[i]: return 1, None
    if I.ma50[i] < I.ma100[i] and max(b.h[i - 4:i + 1]) >= I.ma50[i] and b.c[i] < I.ma100[i] and I.stoh[i - 1] > 80 >= I.stoh[i]: return -1, None
    return 0, None


def r02(i, b, I):
    """Revenire din extreme: sub banda de jos + RSI(14) sub 30 + stocastic sub 20. Stop sub minimul barei."""
    if I.bb_jos[i] is None or I.rsi14[i] is None or I.stoh[i] is None or not I.atr[i]: return 0, None
    if b.c[i] < I.bb_jos[i] and I.rsi14[i] < 30 and I.stoh[i] < 20: return 1, max(b.c[i] - b.l[i], 0.25 * I.atr[i])
    if b.c[i] > I.bb_sus[i] and I.rsi14[i] > 70 and I.stoh[i] > 80: return -1, max(b.h[i] - b.c[i], 0.25 * I.atr[i])
    return 0, None


def _r03(i, I):
    if I.adx[i] is None or I.rsi7[i] is None: return 0
    if I.adx[i] >= 20 and I.pdi[i] > I.mdi[i] and I.rsi7[i] > 70: return 1
    if I.adx[i] >= 20 and I.mdi[i] > I.pdi[i] and I.rsi7[i] < 30: return -1
    return 0


def r03(i, b, I):
    """Forța trendului: +DI peste −DI, ADX(20) ≥ 20, RSI(7) peste 70 — în clipa în care condiția se împlinește."""
    d = _r03(i, I)
    return (d, None) if d and _r03(i - 1, I) != d else (0, None)


def r04(i, b, I):
    """Linia de trend prin ultimele două minime crescătoare: atingere și închidere deasupra → LONG; oglindit."""
    a = I.atr[i]
    if not a: return 0, None
    t = I.tr_jos[i]
    if t and t[1][1] > t[0][1]:
        (i1, p1), (i2, p2) = t; lin = p2 + (p2 - p1) / (i2 - i1) * (i - i2)
        if b.l[i] <= lin + 0.25 * a and b.c[i] > lin: return 1, None
    t = I.tr_sus[i]
    if t and t[1][1] < t[0][1]:
        (i1, p1), (i2, p2) = t; lin = p2 + (p2 - p1) / (i2 - i1) * (i - i2)
        if b.h[i] >= lin - 0.25 * a and b.c[i] < lin: return -1, None
    return 0, None


def r05(i, b, I):
    """Mijlocul zilei de ieri: zi deschisă sub el → rezistență (SHORT la respingere); după străpungere convingătoare → suport."""
    m, a = I.mij_ieri[i], I.atr[i]
    if m is None or not a: return 0, None
    if I.zi_o[i] < m:
        if I.rupt_sus[i]:
            if b.l[i] <= m + 0.25 * a and b.c[i] > m: return 1, None
        elif b.h[i] >= m and b.c[i] < m: return -1, None
    elif I.zi_o[i] > m:
        if I.rupt_jos[i]:
            if b.h[i] >= m - 0.25 * a and b.c[i] < m: return -1, None
        elif b.l[i] <= m and b.c[i] > m: return 1, None
    return 0, None


def r06(i, b, I):
    """Cifre rotunde, în sensul zilei: bara atinge nivelul rotund și închide de partea trendului zilei."""
    p = b.c[i]
    if p <= 0: return 0, None
    pas = 10 ** (math.floor(math.log10(p)) - 1)
    niv = round(p / pas) * pas
    if b.l[i] <= niv < b.c[i] and b.c[i] > I.zi_o[i]: return 1, None
    if b.h[i] >= niv > b.c[i] and b.c[i] < I.zi_o[i]: return -1, None
    return 0, None


def r07(i, b, I):
    """Străpungere după tensiune: 8 bare strânse sub barieră, media de 20 împinge din spate, bara curentă rupe bariera."""
    if i < 21 or I.ma20[i - 8] is None or not I.atr[i - 1]: return 0, None
    a = I.atr[i - 1]
    if I.max8[i - 1] - I.min8[i - 1] <= 1.5 * a:
        if I.max20[i - 1] - I.max8[i - 1] <= 0.25 * a and I.ma20[i - 1] > I.ma20[i - 8] and b.c[i - 1] > I.ma20[i - 1] and b.c[i] > I.max8[i - 1]:
            return 1, max(b.c[i] - I.min8[i - 1], 0.5 * a)
        if I.min8[i - 1] - I.min20[i - 1] <= 0.25 * a and I.ma20[i - 1] < I.ma20[i - 8] and b.c[i - 1] < I.ma20[i - 1] and b.c[i] < I.min8[i - 1]:
            return -1, max(I.max8[i - 1] - b.c[i], 0.5 * a)
    return 0, None


def r08(i, b, I):
    """Media de 20 ca parte: deasupra ei numai LONG, sub ea numai SHORT (o dată la 30 de bare)."""
    if I.ma20[i] is None or (b.ts[i] // b.pas) % 30 != 29: return 0, None
    return (1 if b.c[i] > I.ma20[i] else -1 if b.c[i] < I.ma20[i] else 0), None


def h1(i, b, I):
    """H1 — continuare după ieșirea din intervalul ultimelor 60 de bare (format ÎNAINTE de bara curentă)."""
    if i < 61 or I.max60[i - 1] is None: return 0, None
    if b.c[i] > I.max60[i - 1]: return 1, None
    if b.c[i] < I.min60[i - 1]: return -1, None
    return 0, None


def h1v(i, b, I):
    """H1 cu volum: aceeași ieșire din interval, numai dacă volumul barei e de cel puțin 1,5 ori media pe 60."""
    d, s = h1(i, b, I)
    return (d, s) if d and I.v60[i - 1] and b.v[i] >= 1.5 * I.v60[i - 1] else (0, None)


def h2(i, b, I):
    """H2 — presiune fără progres: 5 bare cu volum mare, aproape tot într-un sens, dar prețul n-a înaintat → revenire.
    Partea agresivă e INFERATĂ din semnul barelor (nu avem fluxul de tranzacții)."""
    if i < 66 or not I.v5[i] or not I.v60[i - 5] or not I.atr[i]: return 0, None
    if I.v5[i] < 1.5 * 5 * I.v60[i - 5]: return 0, None
    prog = b.c[i] - b.o[i - 4]
    if I.sv5[i] >= 0.6 * I.v5[i] and prog <= 0.25 * I.atr[i]: return -1, None
    if I.sv5[i] <= -0.6 * I.v5[i] and prog >= -0.25 * I.atr[i]: return 1, None
    return 0, None


def vw(i, b, I):
    """Regula din clip: peste VWAP-ul zilei și peste prețul de acum 60 de bare → LONG; sub ambele → SHORT (la 30 de bare)."""
    if i < 60 or I.vwap[i] is None or (b.ts[i] // b.pas) % 30 != 29: return 0, None
    if b.c[i] > I.vwap[i] and b.c[i] > b.c[i - 60]: return 1, None
    if b.c[i] < I.vwap[i] and b.c[i] < b.c[i - 60]: return -1, None
    return 0, None


def trend(i, b, I):
    """Martor: tendință simplă — semnul mișcării ultimelor 60 de bare, o dată la 30 de bare."""
    if i < 60 or (b.ts[i] // b.pas) % 30 != 29: return 0, None
    return (1 if b.c[i] > b.c[i - 60] else -1 if b.c[i] < b.c[i - 60] else 0), None


def r45(i, b, I):
    """R45 — mergi cu mișcarea ultimelor 60 de bare NUMAI când volumul barei e mare (cel puțin 1,5 ori media pe 60)."""
    d, s = trend(i, b, I)
    return (d, s) if d and I.v60[i - 1] and b.v[i] >= 1.5 * I.v60[i - 1] else (0, None)


def r54(i, b, I):
    """R54 — momentum pe medii exponențiale: diferența (12 − 26) / preț trece pragul de 0,3% (aproximare; autorul: 4 ore)."""
    if i < 60: return 0, None
    if I.ema_dif[i - 1] < 0.003 <= I.ema_dif[i]: return 1, None
    if I.ema_dif[i - 1] > -0.003 >= I.ema_dif[i]: return -1, None
    return 0, None


# id → (funcție, raport țintă/stop, sursa)
REGULI = {
    "R01": (r01, 2.0, "T02 p.5–7"), "R02": (r02, 2.0, "T02 p.11–13"), "R03": (r03, 1.5, "T02 p.34–36"),
    "R04": (r04, 1.5, "T05 p.1–3 (aproximare)"), "R05": (r05, 1.5, "T01 p.8"), "R06": (r06, 1.5, "T01 p.2"),
    "R07": (r07, 1.0, "B06 p.12–41 (aproximare pe bare de timp)"), "R08": (r08, 1.5, "B06 p.17"),
    "H1": (h1, 1.5, "mandat secț. 7"), "H1V": (h1v, 1.5, "mandat secț. 7"), "H2": (h2, 1.5, "mandat secț. 7 (parte agresivă inferată)"),
    "VW": (vw, 1.5, "clipul lui Cosmin"), "TREND": (trend, 1.5, "martor"),
    "R45": (r45, 1.5, "B04 p.122, 126"), "R54": (r54, 1.5, "S11 p.10–11 (aproximare)"),
}


def semnale(b: Bare, I: Ind, regula: str, de_la=101, pana_la=None):
    """Semnalele unei reguli, cu pauza de PAUZA bare între intrări. → [(i, direcție, stop)], stop = distanță de preț."""
    f = REGULI[regula][0]; out = []; liber = 0
    sf = (b.n if pana_la is None else pana_la) - 2
    for i in range(max(de_la, 101), sf):
        if i < liber: continue
        d, s = f(i, b, I)
        if not d: continue
        if s is None:
            a = I.atr[i]
            if not a: continue
            s = 2 * a
        if s <= 0 or b.c[i] <= 0: continue
        out.append((i, d, s)); liber = i + PAUZA
    return out


def iesire(b: Bare, i_in: int, pret_in: float, d: int, stop: float, raport: float, mutat=False, pasiv=False):
    """Stop / țintă / cel mult MAX_BARE, de la bara i_in (intrarea e la deschiderea ei sau la o limită în ea).
    Dacă stopul și ținta cad în aceeași bară se socotește stopul. → (mișcare în pb, în sensul d; motiv; bare)."""
    st = pret_in - d * stop; ti = pret_in + d * raport * stop; mut = False
    sf = min(b.n - 1, i_in + MAX_BARE - 1)
    for j in range(i_in, sf + 1):
        o, h, l = b.o[j], b.h[j], b.l[j]
        if j > i_in and (o - st) * d <= 0:                      # deschidere dincolo de stop: se iese la deschidere
            return d * (o - pret_in) / pret_in * 1e4, "stop", j - i_in + 1
        if (l <= st) if d > 0 else (h >= st):
            return d * (st - pret_in) / pret_in * 1e4, ("prag" if mut else "stop"), j - i_in + 1
        if pasiv and j == i_in: continue                        # în bara în care s-a executat limita nu se socotește ținta (ordinea nu se știe)
        if (h >= ti) if d > 0 else (l <= ti):
            return d * (ti - pret_in) / pret_in * 1e4, "tinta", j - i_in + 1
        if mutat and not mut and ((h >= pret_in + stop) if d > 0 else (l <= pret_in - stop)):
            st, mut = pret_in, True                              # R32: stopul urcă la prețul de intrare (valabil de la bara următoare)
    return d * (b.c[sf] - pret_in) / pret_in * 1e4, "timp", sf - i_in + 1


def masoara(b: Bare, sem, raport: float):
    """Pentru fiecare semnal, AMBELE direcții (regula, pe dos; media lor = direcție la întâmplare) și cele 4 feluri de execuție.
    → listă de dict: ts, d, stop_pb, o1/o2/o5 (mișcarea brută la 1, 2, 5 bare, în sensul regulii),
      im/im_dos (imediat), mu (imediat cu stop mutat), pa (pasiv; None = neexecutat), am (amânat), toate brute, în pb."""
    out = []
    for i, d, s in sem:
        if i + 6 >= b.n: continue
        p = b.o[i + 1]
        if p <= 0: continue
        r = {"ts": b.ts[i + 1], "d": d, "stop_pb": s / p * 1e4, "tinta_pb": raport * s / p * 1e4}
        for k in (1, 2, 5):
            r[f"o{k}"] = d * (b.c[i + k] - p) / p * 1e4
        r["im"], r["motiv"], r["bare"] = iesire(b, i + 1, p, d, s, raport)
        r["im_dos"] = iesire(b, i + 1, p, -d, s, raport)[0]
        r["mu"] = iesire(b, i + 1, p, d, s, raport, mutat=True)[0]
        lim = b.c[i]; r["pa"] = None; r["pa_dos"] = None
        for j in range(i + 1, i + 4):                            # limită valabilă 3 bare, executată numai la trecere strictă
            if r["pa"] is None and ((b.l[j] < lim) if d > 0 else (b.h[j] > lim)):
                r["pa"] = iesire(b, j, lim, d, s, raport, pasiv=True)[0] if j + 1 < b.n else None
            if r["pa_dos"] is None and ((b.h[j] > lim) if d > 0 else (b.l[j] < lim)):
                r["pa_dos"] = iesire(b, j, lim, -d, s, raport, pasiv=True)[0] if j + 1 < b.n else None
        p2 = b.o[i + 2]
        r["am"] = iesire(b, i + 2, p2, d, s, raport)[0] if p2 > 0 else None
        out.append(r)
    return out
