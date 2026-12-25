"""Istoria DEV: execuțiile Kraken (npz făcute de formator, numai până la 22.11) și Binance la 100 ms. Ore de bursă."""
import numpy as np, json, glob, os, sys
from scipy.signal import lfilter
W = '<lucru>/s_formator/lucru/npz/'; B1 = '<lucru>/date/binance100/'; T0 = 1790812800
ACTIUNI = {"AMD","ANTX","CRCLX","EWY","GLDX","HOODX","MRVL","MSTRX","MU","NATGAS","NBIS","NVDAX","PLTR","SAMSUNG","SNDK","SOXL","SOXS","SPCXX","XAG"}
def piete(): return sorted(os.path.basename(f)[3:-7] for f in glob.glob(W + 'PF_*.npz') if '/pre_' not in f)
def exec_(n, W_=W):
    z = np.load(W_ + 'PF_%sUSD.npz' % n); m = json.loads(str(z['meta'])); r = dict(t=z['e_ts'], p=z['e_p'] * m['tick'], s=z['e_sg'].astype('i1'), mk=z['e_mk'], q=z['e_q'].astype('f8'), mq=z['e_mq'], mts=z['e_mts'], fel=z['e_fel'], red=z['e_red'], tick=m['tick'], nume_fel=m['fel'], sp=z['sp']); r['usd'] = r['p'] * r['q']; return r
def b100(n, zi):
    import pandas as pd
    f = B1 + 'PF_%sUSD_%s_b100.csv.gz' % (n, zi)
    if not os.path.exists(f): return None
    b = pd.read_csv(f); t, p = b.ms.to_numpy('i8'), b.pret.to_numpy('f8'); o = np.argsort(t, kind='stable'); return t[o], p[o]
def la(tx, v, t, side="right"):
    j = np.searchsorted(tx, t, side=side) - 1; return np.where(j >= 0, v[np.maximum(j, 0)], np.nan)
def ema_t(t_ms, x, H_s, fara_ultimele_ms=2000):
    """Medie exponențială în timp pe grilă de o secundă; valoarea la secunda i folosește citiri de până la i - 2 s. -> funcție de ora ms."""
    g0 = int(t_ms[0]) // 1000; n = int(t_ms[-1]) // 1000 - g0 + 2; i = t_ms // 1000 - g0; k = np.isfinite(x); s = np.bincount(i[k], x[k], n); c = np.bincount(i[k], minlength=n); y = np.where(c > 0, s / np.maximum(c, 1), 0.); a = .5 ** (1 / H_s); u = lfilter([1], [1, -a], y); d = lfilter([1], [1, -a], (c > 0).astype(float)); r = np.where(d > .05, u / np.maximum(d, 1e-300), np.nan); ies = max(1, fara_ultimele_ms // 1000 + 1)
    r = np.r_[np.full(ies, np.nan), r[:-ies]]; return lambda t: r[np.clip(np.asarray(t) // 1000 - g0, 0, n - 1)]
def zile_b100(n): return sorted(os.path.basename(f).split('_')[2] for f in glob.glob(B1 + 'PF_%sUSD_*_b100.csv.gz' % n))
def zi_ms(z): import pandas as pd; return int(pd.Timestamp(z).value // 10**6)
