"""Din fișierele brute (tranzacțiile publice Kraken, prețul Binance la minut, cotațiile la minut) face o „lume” pentru Arenă. Aceleași formule ca în studiul plasei, scrise într-un singur loc.

  <dosar>/PF_XUSD_executii.csv.gz   ts, pret, cant, taker, marcaj, maker_ts, maker_upd, maker_cant, taker_cant, taker_fel, …
  <dosar>/PF_XUSD_binance.csv.gz    ts, o, h, l, c, vol_usd       (poate lipsi: atunci reperul e marcajul Kraken)
  <dosar>/PF_XUSD_minut.csv.gz      ts, bid, ask                  (poate lipsi: atunci spreadul zilnic din istorie)

Tot ce știe creierul la începutul minutului vine numai din minutele dinainte; `V` (prețul de evaluare) nu ajunge niciodată la el."""
from __future__ import annotations

import gc
import json
import time
from pathlib import Path

import numpy as np

from ..creiere import hrana as H, intrari as I

ZI = 86400
INCHIS = (1795392000, 1798070400)                            # 23.11.2026–23.12.2026: luna de probă a fabricii. Aici nu intră nici la învățat, nici la judecat, până nu o deschide ea.
LAT_MS = 1000                                                # prețul corect se știe cu o secundă întârziere (mai aspru decât cei 250 ms de pe viu)


def verifica_zile(T0, nz, luna_deschisa=False):
    if not luna_deschisa and T0 < INCHIS[1] and T0 + nz * ZI > INCHIS[0]:
        raise ValueError("perioada atinge luna de probă a fabricii (23.11–23.12.2026), care e închisă")


def _asezare(ts, mts, mup, p, s):
    """De când stă la prețul lui ordinul care a fost executat. Ora ultimei schimbări se mută și la o umplere parțială: atunci rămâne cea de dinainte."""
    n = len(ts)
    o = np.lexsort((np.arange(n), mts, s))
    m, sg, pr, t, u = mts[o], s[o], p[o], ts[o], mup[o]
    r = u.copy()
    if n > 1:
        ac = np.r_[False, (m[1:] == m[:-1]) & (sg[1:] == sg[:-1]) & (pr[1:] == pr[:-1])] & np.r_[False, (u[1:] == t[:-1]) | (u[1:] == u[:-1])]
        cap = np.maximum.accumulate(np.where(ac, 0, np.arange(n)))      # începutul fiecărui șir de umpleri parțiale
        r = u[cap]
    pl = np.empty_like(mup)
    pl[o] = r
    return pl


def marcaj_vechi(t, ef, em, lat=LAT_MS):
    """Marcajul Kraken cunoscut la t − lat, pentru fiecare eveniment (între două marcaje, pe linie dreaptă); la ordinele noi, ultimul marcaj. NaN = necunoscut."""
    n, e = len(t), np.arange(len(t))
    fm = np.full(n, np.nan)
    k = np.flatnonzero((ef < 2) & (em > 0))
    if not len(k):
        return fm
    ult = np.searchsorted(k, e, "right") - 1                 # ultimul marcaj până la evenimentul e (inclusiv)
    nou = (ef >= 2) & (ult >= 0)
    fm[nou] = em[k[ult[nou]]]
    q = np.flatnonzero((ef < 2) & (ult >= 0))
    j = np.minimum(np.searchsorted(t[k], t[q] - lat, "right") - 1, ult[q] - (k[ult[q]] == q))
    ok = (j >= 0) & (q - k[np.maximum(j, 0)] < 400)
    q, j = q[ok], j[ok]
    e1 = k[j]
    e2 = np.where(j + 1 < len(k), k[np.minimum(j + 1, len(k) - 1)], n)
    e2 = np.minimum(e2, q)
    kp, tp, kn, tn = em[e1], t[e1], em[e2], t[e2]
    with np.errstate(divide="ignore", invalid="ignore"):
        fm[q] = np.where(tn > tp, kp + (kn - kp) * ((t[q] - lat - tp) / (tn - tp)), kp)
    return fm


def _ewm(x, H_):
    from scipy.signal import lfilter
    a, k = .5 ** (1 / H_), np.isfinite(x)
    n, d = lfilter([1], [1, -a], np.where(k, x, 0)), lfilter([1], [1, -a], k.astype(float))
    return np.where(d > 5, n / np.maximum(d, 1e-300), np.nan)


def _dosare(brut):
    return [Path(brut)] if isinstance(brut, (str, Path)) else [Path(x) for x in brut]


def _citeste(brut, nume, **k):
    """Același fișier din unul sau mai multe dosare (perioade la rând), cap la cap. None = nu există nicăieri."""
    import pandas as pd
    L = [pd.read_csv(d / nume, **k) for d in _dosare(brut) if (d / nume).exists()]
    return pd.concat(L, ignore_index=True) if L else None


def _tranzactii(brut, pf, T0, nz):
    """Tranzacțiile perioadei, de la cea mai veche la cea mai nouă, citite pe bucăți: la piețele mari un tabel întreg ar cere gigaocteți. În fișier, cele noi sunt primele."""
    import pandas as pd
    a, b, D = T0 * 1000, (T0 + nz * ZI) * 1000, []
    for f in (d / f"{pf}_executii.csv.gz" for d in _dosare(brut)):
        if not f.exists():
            continue
        B = []
        for t in pd.read_csv(f, chunksize=400_000, usecols=["ts", "pret", "cant", "taker", "marcaj", "maker_ts", "maker_upd", "maker_cant", "taker_fel"],
                             dtype={"ts": "int64", "pret": "float64", "cant": "float64", "taker": "str", "marcaj": "float64", "maker_ts": "float64", "maker_upd": "float64", "maker_cant": "float64", "taker_fel": "str"}):
            t = t[(t.ts >= a) & (t.ts < b)].iloc[::-1]
            if len(t):
                B.append(dict(ts=t.ts.to_numpy("i8", copy=True), pret=t.pret.to_numpy("f8", copy=True), q=t.cant.to_numpy("f4"), sg=np.where(t.taker.to_numpy() == "B", 1, -1).astype("i1"), mk=t.marcaj.to_numpy("f8", copy=True),
                              mts=t.maker_ts.fillna(0).to_numpy("int64"), mup=t.maker_upd.fillna(0).to_numpy("int64"), mq=t.maker_cant.to_numpy("f4"), lic=t.taker_fel.fillna("?").str.contains("iquid", regex=False).to_numpy(bool)))
        D += B[::-1]
    if not D:
        return None
    o = np.argsort(np.concatenate([x["ts"] for x in D]), kind="stable")
    return {k: np.concatenate([x.pop(k) for x in D])[o] for k in list(D[0])}


def piata(brut, pf, tick, T0, nz, adv_zi, rata_ora, spread_zi):
    """Tot ce trebuie despre o piață pe [T0, T0 + nz zile): dicționar ca în studiu (et, ep, ep0, eq, ef, fm, F, V, hs, S, sig, soc, rata, adv, tick, prim_min) + `fapte` pe minut pentru intrări. None = prea puține date.
    adv_zi [nz] volumul mediu zilnic (USD) cunoscut dimineața (NaN = se ia din tranzacții); rata_ora [nz · 24]; spread_zi [nz] în pb (NaN = necunoscut)."""
    import pandas as pd
    from scipy.signal import lfilter
    N = nz * 1440
    t = _tranzactii(brut, pf, T0, nz)
    n = len(t["ts"]) if t else 0
    if n < 200:
        return None
    ts, sg, mk, q, mts, mq, lic = t["ts"] - T0 * 1000, t["sg"], t["mk"], t["q"], t["mts"], t["mq"], t["lic"]
    ep = np.rint(t.pop("pret") / tick).astype("i8")
    pl = _asezare(t.pop("ts"), mts, np.maximum(t.pop("mup"), mts), ep, sg) - T0 * 1000
    px, mi = ep * tick, ts // 60000
    usd = px * q
    # reperul: Binance la minut, sau marcajul Kraken
    g, b = np.arange(N + 1) * 60000, _citeste(brut, f"{pf}_binance.csv.gz")
    cu_b = b is not None and len(b[(b.ts >= T0) & (b.ts < T0 + N * 60)]) > 0
    if cu_b:
        b = b[(b.ts >= T0) & (b.ts < T0 + N * 60)]
        i, o, c = ((b.ts.to_numpy() - T0) // 60).astype(int), np.full(N, np.nan), np.full(N, np.nan)
        o[i], c[i] = b.o.to_numpy(), b.c.to_numpy()
        gol, j = ~np.isfinite(c), np.maximum.accumulate(np.where(np.isfinite(c), np.arange(N), -1))
        c = np.where(j >= 0, c[np.maximum(j, 0)], np.nan)
        B = np.r_[o[0], c]                                   # B[i] = prețul la T_i (închiderea minutului dinainte)
        x = ts / 60000
        k = np.clip(np.floor(x).astype("i8"), 0, N - 1)
        fr = np.clip(x - k, 0, 1)
        bl = B[k] * (1 - fr) + B[k + 1] * fr
        with np.errstate(divide="ignore", invalid="ignore"):
            r = 1e4 * np.log(mk / bl)
        ok = np.isfinite(r) & (mk > 0)
        s, nn = np.bincount(mi[ok], r[ok], N), np.bincount(mi[ok], minlength=N)
        obs = np.where(nn > 0, s / np.maximum(nn, 1), np.nan)
    else:
        j = np.searchsorted(ts, g, "left") - 1
        B = np.where(j >= 0, mk[np.maximum(j, 0)], np.nan)
        v = np.where(j >= 0, g - ts[np.maximum(j, 0)], 10 ** 18)
        gol, obs = v[1:] > 6 * 36e5, np.zeros(N)
    a, k = .5 ** (1 / 60), np.isfinite(obs)
    num, den = lfilter([1], [1, -a], np.where(k, obs, 0)), lfilter([1], [1, -a], k.astype(float))
    bz, den = np.r_[np.nan, np.where(den > 1e-6, num / np.maximum(den, 1e-300), np.nan)], np.r_[0, den]
    F = B * np.exp(bz / 1e4)
    F[den < 2.0 ** -6] = np.nan
    F[np.r_[False, np.convolve(gol.astype(float), np.ones(5))[:N] >= 5]] = np.nan
    if cu_b:                                                 # numai pentru evaluare: diferența mediană din ±30 de minute
        x = pd.Series(obs).rolling(61, center=True, min_periods=3).median().interpolate(limit_direction="both").to_numpy()
        V = B * np.exp(np.r_[x[0], x] / 1e4)
    else:
        V = np.interp(g, ts, mk)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.r_[np.nan, np.diff(np.log(B))] * 1e4
    sig = np.sqrt(_ewm(r ** 2, 30))
    with np.errstate(invalid="ignore"):
        soc = (np.abs(r) > 4 * np.maximum(np.r_[np.nan, sig[:-1]], .5)) & (np.abs(r) > 5)
    # spreadul obișnuit
    m = _citeste(brut, f"{pf}_minut.csv.gz")
    if m is not None:
        m = m[(m.ts >= T0) & (m.ts < T0 + N * 60)]
        sp = np.full(N, np.nan, "f4")
        sp[((m.ts.to_numpy() - T0) // 60).astype(int)] = ((m.ask - m.bid) / (m.ask + m.bid) * 2e4).to_numpy()
        S = pd.Series(np.where(np.isfinite(sp) & (sp > 0), sp, np.nan)).rolling(1440, min_periods=240).median().shift(1).to_numpy()
    else:
        S = np.repeat(np.asarray(spread_zi, float), 1440)
    S = np.r_[S, S[-1]]
    # evenimentele: tranzacțiile (0 = vânzător grăbit, 1 = cumpărător grăbit) și ordinele noi, văzute din prima lor executare (2, 3)
    nou = np.r_[True, (sg[1:] != sg[:-1]) | (ts[1:] - ts[:-1] > 10)]
    ep0 = ep[np.maximum.accumulate(np.where(nou, np.arange(n), 0))]
    o = np.lexsort((np.arange(n), pl, mts, sg))
    pr = np.r_[True, (mts[o][1:] != mts[o][:-1]) | (sg[o][1:] != sg[o][:-1]) | (pl[o][1:] != pl[o][:-1]) | (ep[o][1:] != ep[o][:-1])]
    j = o[pr]
    j = j[pl[j] >= 0]
    T_, fe = np.r_[pl[j], ts], np.r_[np.where(sg[j] > 0, 2, 3), np.where(sg > 0, 1, 0)].astype("i1")
    k = np.lexsort((np.r_[np.arange(len(j)), np.arange(n)], fe < 2, T_))
    et, ef, em = T_[k], fe[k], np.r_[mk[j], mk][k].astype("f8")
    vz = np.bincount(mi // 1440, usd, nz)
    A = np.asarray(adv_zi, float)
    A = np.nan_to_num(np.where(np.isfinite(A), A, np.r_[np.nan, pd.Series(vz).rolling(14, min_periods=1).mean().to_numpy()[:-1]]))
    # faptele pe minut, pentru intrări
    fl = I.aduna(ts + T0 * 1000, sg, px, usd, mk, lic, T0 * 1000, N)
    dif = np.zeros(N)
    if cu_b:
        dif[1:] = np.nan_to_num(obs[:N - 1] - bz[1:N])
    sig4, S4 = np.maximum(sig, .5).astype("f4"), S.astype("f4")
    Z = np.concatenate([fl, np.stack([F[:N], dif, S4[:N], sig4[:N], np.repeat(np.asarray(rata_ora, float), 60)[:N], np.repeat(A, 1440)[:N]], 1)], 1)
    ep, ep0, eq, prim = np.r_[ep[j], ep][k].astype("i4"), np.r_[ep[j], ep0][k].astype("i4"), np.r_[mq[j], q][k].astype("f4"), int(mi[0])
    t = ts = sg = mk = q = mts = mq = lic = pl = px = mi = usd = nou = o = pr = j = T_ = fe = k = fr = bl = x = None     # la o piață mare, toate la un loc țin peste un gigaoctet
    return dict(et=et, ef=ef, ep=ep, ep0=ep0, eq=eq, fm=marcaj_vechi(et, ef, em), F=F, V=V, S=S4, hs=np.nan_to_num(S4 / 2, nan=30).astype("f4"),
                sig=sig4, soc=soc.astype("i1"), rata=np.nan_to_num(np.asarray(rata_ora, float)), adv=A, vz=vz, tick=float(tick), prim_min=prim, binance=cu_b, fapte=Z)


# ---------- toate piețele la un loc ----------
class Sursa:
    """Piețele unei perioade, în forma cerută de `lume.construieste`: evenimentele tuturor, puse în ordinea timpului."""

    def __init__(self, piete, nz, dosar):
        self.pf, self.d = list(piete), list(piete.values())
        self.M, self.NZ, self.NM = len(self.pf), nz, nz * 1440
        N, g, self.gs = sum(len(x["et"]) for x in self.d), 0, np.zeros(self.NM + 1, "i8")
        self.gm, self.ge = (np.lib.format.open_memmap(Path(dosar) / f"{k}.npy", "w+", t, (max(N, 1),)) for k, t in (("gm", "i2"), ("ge", "i4")))
        for z in range(nz):                                  # zi cu zi: memoria rămâne mică și la zeci de milioane de evenimente
            lim = [np.searchsorted(x["et"], [z * ZI * 1000, (z + 1) * ZI * 1000]) for x in self.d]
            t = np.concatenate([x["et"][a:b] for x, (a, b) in zip(self.d, lim)])
            o = np.argsort(t, kind="stable")
            self.gm[g:g + len(t)] = np.repeat(np.arange(self.M, dtype="i2"), [b - a for a, b in lim])[o]
            self.ge[g:g + len(t)] = np.concatenate([np.arange(a, b, dtype="i4") for a, b in lim])[o]
            self.gs[z * 1440:(z + 1) * 1440] = g + np.searchsorted(t[o], (z * 1440 + np.arange(1440)) * 60000)
            g += len(t)
        self.gs[-1] = g


def _pe_disc(x, d):
    """Evenimentele unei piețe se mută din memorie pe disc; de acolo se citesc numai când e nevoie de ele."""
    d.mkdir(parents=True, exist_ok=True)
    for k in ("et", "ef", "ep", "ep0", "eq", "fm"):
        np.save(d / f"{k}.npy", x[k])
        x[k] = np.load(d / f"{k}.npy", mmap_mode="r")
    return x


def _zilnic_orar(sursa, piete, T0, nz):
    """Volumul mediu zilnic (USD, ultimele 14 zile încheiate) din lumânările orare Kraken, dacă fișierul există: {piață: [nz]}."""
    import pandas as pd
    f = Path(sursa) if sursa else None
    if f is None or not f.exists():
        return {}
    z = pd.read_csv(f, usecols=["simbol", "ts", "c", "vol"])
    k = 1000 if z.ts.iloc[0] > 10 ** 11 else 1
    z["zi"] = z.ts // (k * ZI)
    z = z[z.simbol.isin(piete) & (z.zi >= T0 // ZI - 20) & (z.zi < T0 // ZI + nz)]
    v = (z.c * z.vol).groupby([z.zi, z.simbol]).sum().unstack().reindex(range(T0 // ZI - 20, T0 // ZI + nz))
    m = v.rolling(14, min_periods=3).mean().shift(1).iloc[20:]
    return {pf: m[pf].to_numpy() for pf in m.columns}


def _finantare(sursa, piete, T0, nz):
    import pandas as pd
    f = Path(sursa) if sursa else None
    if f is None or not f.exists():
        return {}
    z = pd.read_csv(f, usecols=["simbol", "ts", "rata_relativa"])
    z = z[z.simbol.isin(piete)]
    h = ((pd.to_datetime(z.ts, utc=True) - pd.Timestamp(T0, unit="s", tz="UTC")) // pd.Timedelta("1h")).astype("int64").to_numpy()
    o, ok, s, r = {}, (h >= 0) & (h < nz * 24), z.simbol.to_numpy(), z.rata_relativa.to_numpy()
    for pf in piete:
        x = np.zeros(nz * 24)
        k = ok & (s == pf)
        x[h[k]] = r[k]
        o[pf] = np.nan_to_num(x)
    return o


def _btc_eth(brut, T0, N):
    o = np.full((N, 2), np.nan)
    for j, s in enumerate(("XBT", "ETH")):
        b = _citeste(brut, f"PF_{s}USD_binance.csv.gz", usecols=["ts", "c"])
        if b is not None:
            i = ((b.ts.to_numpy() - T0) // 60).astype(int) + 1     # închiderea minutului i − 1 = prețul la T_i
            k = (i >= 0) & (i < N)
            o[i[k], j] = b.c.to_numpy()[k]
    return o


# ---------- brațele și Bătrânul, cu motorul Arenei ----------
def _fix(L, k):
    """Hotărâri gata făcute: aceeași lățime (indicele k) peste tot."""
    o = np.ones((L.NR, 2, 3), "f4")
    o[:, :, 0], o[:, :, 2] = np.asarray(L.lat)[:, k, None], 1e6
    return o


def _pe_zi(L, k, **kw):
    from . import motor as Mo
    r = Mo.traieste(L, None, 0, L.NZ, dat=_fix(L, k), pe_piete=True, umpleri=6_000_000 // max(1, 60 // max(L.NZ, 1)), parte=1e15, x=1, **kw)
    f = r["fil"]
    n = np.zeros((L.M, L.NZ))
    np.add.at(n, (f["m"], f["minut"] // 1440), 1)
    return r["piete"], n, f


def brate(L, q=1000.0):
    """Cele șase brațe (lățime fixă, 1.000 USD, 3 ordine pe piață, fără plafon pe parte): câștigul și umplerile pe [piață, braț, zi] și toate umplerile lor."""
    net, n, F = np.zeros((L.M, I.D and len(I.BRATE), L.NZ)), np.zeros((L.M, len(I.BRATE), L.NZ)), []
    for k in range(len(I.BRATE)):
        net[:, k], n[:, k], f = _pe_zi(L, k, Q=q, cap=3 * q, part=1e9)
        F.append((np.full(len(f), k, "i1"), f))
    return net, n, F


def trecut_zile(net, n, prim_zi):
    """[zile, piețe, 18]: ce se știe dimineața despre cele șase lățimi (scorul pe 14 zile, ultimele trei zile, ieri)."""
    M, K, NZ = net.shape
    x, o = net / 10.0, np.zeros((NZ, M, 3 * K))              # la 100 USD pe ordin, ca pe viu
    for m in range(M):
        x[m, :, :prim_zi[m]] = np.nan
    for z in range(NZ):
        a, u, k = np.full((M, K, 14), np.nan), np.zeros((M, K, 14)), min(z, 14)
        if k:
            a[:, :, 14 - k:], u[:, :, 14 - k:] = x[:, :, z - k:z], n[:, :, z - k:z]
        o[z] = I.trecut(a, u)
    return o


def batran(L, q=1000.0):
    """R5: în fiecare zi, pe fiecare piață, lățimea (1; 2; 3,5) cu scorul cel mai bun pe 14 zile; fără scor pe plus nu se stă. Întoarce (brațul ales sau −1 [piață, zi], locul [piață, zi])."""
    S = []
    for k in (0, 2, 4):
        S.append(_pe_zi(L, k, Q=q, cap=3 * q)[:2])
    A, loc = np.full((L.M, L.NZ), -1), np.tile(np.arange(L.M)[:, None], (1, L.NZ))
    for z in range(7, L.NZ):
        s = []
        for net, n in S:
            x, m = net[:, max(0, z - 14):z], n[:, max(0, z - 14):z]
            v = x.sum(1) / (x.std(1) * np.sqrt(x.shape[1]) + .5)
            v[(m.sum(1) < 20) | ((m > 0).sum(1) < 3)] = -1
            s.append(v)
        s = np.array(s)
        b, j = s.max(0), s.argmax(0)
        A[b > 0, z] = np.array([0, 2, 4])[j[b > 0]]
        loc[np.argsort(-b, kind="stable"), z] = np.arange(L.M)
    return A, loc


def batran_dat(L, A, loc):
    """R5 ca hotărâri pe rândurile lumii: locurile se dau în ordinea scorului, ordine întregi."""
    zi, m = L.minut_rand // 1440, np.asarray(L.rm)
    k, o = A[m, zi], np.zeros((L.NR, 2, 3), "f4")
    w = np.take_along_axis(np.asarray(L.lat), np.maximum(k, 0)[:, None], 1)[:, 0]
    o[:, :, 0] = np.where(k >= 0, w, 0)[:, None]
    o[:, :, 1] = np.exp(-(loc[m, zi][:, None] + np.array([0, .5])) / 4)
    o[:, :, 2] = 1e6
    return o


def randuri(F, piete, V, rata, X_zi, ok, T0, q=1000.0, rata_goale=.02):
    """Rândurile din care învață simțurile, ca hrana fabricii: minutele cu umpleri la vreun braț și 2% din celelalte. X_zi(z) → [1440, piețe, 2, D]."""
    b, f = np.concatenate([x[0] for x in F]), np.concatenate([x[1] for x in F])
    o = np.lexsort((b, f["t"]))
    com = f["p"] * f["q"] * np.where(f["fel"] == 4, 5e-4, 2e-4)
    T = [x[o].tolist() for x in (b, f["m"], f["t"], f["sens"], f["p"], f["q"], com)]
    soc, i, N, NM = H.Socoteala(list(piete), q), 0, len(o), len(V) - 1
    for mi in range(NM + 1):
        while i < N and T[2][i] < mi * 60000:
            soc.umplere(T[0][i], piete[T[1][i]], *[x[i] for x in T[2:]])
            i += 1
        soc.minut(mi * 60, V[mi], rata[min(mi // 60, len(rata) - 1)])
    M, NZ, R_, cif = len(piete), NM // 1440, [], np.array([H.cifra_piata(s) for s in piete])
    tot = {}
    for (t, j, p, k), v in soc.rez.items():
        tot.setdefault(t // ZI, []).append((t // 60 % 1440, j, p, k, *v))
    for (j, k), L_ in soc.loturi.items():                    # ce a rămas deschis la sfârșit intră la ultimul marcaj
        for c, p, q_, pr, f0 in L_:
            s = 1 if p == 0 else -1
            tot.setdefault(c[0] // ZI, []).append((c[0] // 60 % 1440, j, p, k, 0.0, s * q_ * (soc.mk[j] - pr) - s * q_ * (soc.fin[j] - f0), 0.0))
    for z in range(NZ):
        u = np.zeros((3, 1440, M, 2, len(I.BRATE)), "f4")
        for mi, j, p, k, *v in tot.get(z, []):
            u[:, mi, j, p, k] += v
        d = {"ora": T0 + z * ZI, "piete": np.array(piete), "X": X_zi(z), "ok": ok[z * 1440:(z + 1) * 1440].astype("u1"), "usd": u[0], "rez": u[1], "rez30": u[2]}
        R_.append(H.randuri(d, rata_goale))
    return H.uneste(R_)


def construieste(brut, iesire, T0, nz, tickuri, clase, piete=None, orar=None, finantare=None, spread=None, norma=None, invata=True, joc=3.0, trecut_fix=None, luna_deschisa=False, noteaza=print):
    """Lumea întreagă a unei perioade. brut: dosarul cu fișierele (sau mai multe, la rând); tickuri {piață: pasul de preț}; clase {piață: „monede” | „actiuni” | „marfuri”}; spread(piață) → [nz] pb sau None.
    trecut_fix [18]: pentru perioadele prea scurte ca să aibă un trecut de 14 zile (zilele de prăbușire): toate piețele pornesc cu trecutul obișnuit al uneia active, iar Bătrânul stă pe toate cu lățimea 2;
    e cazul cel mai rău, cu plasa întinsă peste tot când începe căderea.
    Pe lângă lume scrie `batran.npz` (alegerea zilnică R5), `trecut.npy` și, dacă `invata`, `randuri.npz` (din ce învață simțurile)."""
    from . import lume as Lu, motor as Mo
    verifica_zile(T0, nz, luna_deschisa)
    t0, D, ies, fap = time.time(), {}, Path(iesire), None
    lum = ies.with_name(ies.name + ".brate")
    L = piete or sorted({x.name[:-len("_executii.csv.gz")] for d in _dosare(brut) for x in d.glob("PF_*_executii.csv.gz")})
    L = [p for p in L if p in tickuri]
    adv, fin = _zilnic_orar(orar, L, T0, nz), _finantare(finantare, L, T0, nz)
    for pf in L:
        try:
            x = piata(brut, pf, tickuri[pf], T0, nz, adv.get(pf, np.full(nz, np.nan)), fin.get(pf, np.zeros(nz * 24)), (spread(pf) if spread else None) if spread and spread(pf) is not None else np.full(nz, np.nan))
        except Exception as e:  # noqa: BLE001 — un fișier rupt nu oprește celelalte piețe
            noteaza(f"{pf} sărită: {type(e).__name__}: {str(e)[:100]}")
            continue
        if x is not None:                                    # faptele pe minut stau pe disc: la trei luni ar cere peste un gigaoctet de memorie
            if fap is None:
                lum.mkdir(parents=True, exist_ok=True)
                fap = np.lib.format.open_memmap(lum / "fapte.npy", "w+", "f4", (len(L), nz * 1440, I.NF + I.NS))
            fap[len(D)] = x.pop("fapte")
            D[pf] = _pe_disc(x, lum / f"p{len(D)}")
    x, P = None, Sursa(D, nz, lum)
    noteaza(f"{P.M} piețe, {len(P.gm)} evenimente, {time.time() - t0:.0f} s")
    c = lambda k: np.stack([x[k][:P.NM] for x in P.d], 1)
    ok = np.isfinite(c("F")) & (c("S") >= 5) & (c("soc") == 0)
    # întâi fără intrări, ca să meargă brațele; apoi trecutul lor intră printre intrări
    Lu.construieste(P, lum, 0, nz, None, ok, joc=0.0, T0=T0, noteaza=lambda m: None)
    W = Mo.Lume(lum)
    net, n, F = brate(W)
    A, loc = batran(W)
    TR = trecut_zile(net, n, [x["prim_min"] // 1440 for x in P.d])
    if trecut_fix is not None:
        TR[:] = np.asarray(trecut_fix, float)
        A[:], loc[:] = 2, np.argsort(np.argsort(-np.stack([x["adv"] for x in P.d]), 0, kind="stable"), 0, kind="stable")
    fisa = I.fisa_piete(P.pf, clase, [p for p in P.pf if D[p]["binance"]])
    BE, FF = _btc_eth(brut, T0, P.NM), c("F")
    gc.collect()

    def X_zi(z):
        a, b = max(z - 1, 0) * 1440, (z + 1) * 1440
        q = np.swapaxes(fap[:P.M, a:b], 0, 1).astype("f8")
        q[:, :, I.NF] = FF[a:b]                              # prețul corect, cu toate zecimalele lui
        return np.clip(I.calculeaza(q, BE[a:b], T0 + 60 * a, fisa, TR[z], z * 1440 - a), -100, 100)
    if norma is None:                                        # normalizarea: din zilele acestei perioade, fără nicio legătură cu câștigul
        g, S = np.random.default_rng(0), []
        for z in range(1, nz, 2):
            q = g.integers(0, 1440, 40)
            S.append(X_zi(z)[q][ok[z * 1440 + q]].reshape(-1, I.D))
        S = np.concatenate(S)
        norma = S.mean(0), np.where(S.std(0) > 1e-3, S.std(0), 1)
    Lu.construieste(P, ies, 0, nz, X_zi, ok, norma=norma, joc=joc, T0=T0, noteaza=noteaza)
    np.savez(ies / "batran.npz", A=A, loc=loc)
    np.save(ies / "trecut.npy", TR)
    np.savez(ies / "brate.npz", net=net, n=n, prim=np.array([x["prim_min"] // 1440 for x in P.d]))
    if invata:
        r = randuri(F, P.pf, np.asarray(W.V), np.asarray(W.rata), X_zi, ok, T0)
        np.savez(ies / "randuri.npz", **{k: v.astype("f2") if k == "X" else v for k, v in r.items()})
        noteaza(f"rânduri de învățat: {len(r['minut'])}, cu umpleri {int((r['usd'].max(1) > 0).sum())}")
    f = json.loads((ies / "fisa.json").read_text(encoding="utf-8"))
    f.update(clase=[clase.get(p, "monede") for p in P.pf], binance=[bool(D[p]["binance"]) for p in P.pf])
    (ies / "fisa.json").write_text(json.dumps(f), encoding="utf-8")
    del W, X_zi, fap, P, D, c                                # pe Windows un fișier ținut deschis nu se poate șterge
    gc.collect()
    for x in sorted(lum.rglob("*"), key=lambda x: -len(x.parts)):
        try:
            x.rmdir() if x.is_dir() else x.unlink()
        except OSError:
            pass
    try:
        lum.rmdir()
    except OSError:
        pass
    noteaza(f"lumea {ies.name} e gata, {time.time() - t0:.0f} s")
    return Mo.Lume(ies)
