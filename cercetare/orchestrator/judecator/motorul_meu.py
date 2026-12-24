"""Reproducere independentă a regulii F7, scrisă numai din protocol. Convenții: rândul d = ce se știe / se face la 00:00 UTC în ziua d; randamentul zilei d = preț(d+1 00:00) / preț(d 00:00) - 1."""
import json, sys, warnings
import numpy as np, pandas as pd
warnings.filterwarnings('ignore')
L = '/home/claude/orch/s_judecator/lucru/'; D = '/home/claude/orch/date/'
TAIERE = pd.Timestamp('2026-12-24'); SEIF = pd.Timestamp('2025-01-01'); DEV = pd.Timestamp('2024-12-31')
STABILE = set("USDT USDC BUSD TUSD USDP DAI FDUSD USDS UST USTC EUR GBP USD1 PYUSD USDE RLUSD EURC AUD USDD FRAX GUSD".split())
ALTELE = set("PAXG XAUT XAU XAG WTIOIL BRENTOIL NATGAS SPY QQQ TSLA NVDA AAPL".split())
def nw_t(x, k=10):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x); e = x - x.mean(); v = e @ e / n
    for i in range(1, k + 1): v += 2 * (1 - i / (k + 1)) * (e[i:] @ e[:-i]) / n
    return x.mean() / np.sqrt(v / n)
def masura(x):
    x = x.dropna(); c = x.cumsum(); sd = x.std(); return {'zile': len(x), 'net_an': round(36500 * x.mean(), 1), 'sharpe': round(x.mean() / sd * 365 ** .5, 2), 't': round(nw_t(x), 2), 'scadere': round(100 * (c.cummax().clip(lower=0) - c).max(), 1)}
class Date:
    """Panourile brute aliniate zi x contract Kraken, plus cele Binance pe aceeași axă."""
    def __init__(s, exclude_nepotrivite=False):
        K = pd.read_pickle(L + 'kraken.pkl'); B = pd.read_pickle(L + 'binance.pkl'); info = {x['symbol']: x for x in json.load(open(D + 'binance_perp_info.json'))}
        bb = B['b_c']; per = {}
        for k in K['k_c'].columns:
            m = {'XBT': 'BTC', 'XDG': 'DOGE'}.get(k[3:-3], k[3:-3])
            if m in STABILE | ALTELE: continue
            for p in ('', '1000', '10000', '1000000', '1M'):
                b = p + m + 'USDT'
                if b in bb.columns and info.get(b, {}).get('underlyingType', 'COIN') == 'COIN': per[k] = b; break
        s.per = per; s.k = sorted(per); s.b = [per[k] for k in s.k]; s.zile = pd.date_range(K['k_c'].index[0], '2026-12-24'); s.S = len(s.k); s.T = len(s.zile)
        g = lambda p, c: p.reindex(index=s.zile, columns=c).to_numpy(float).copy()
        s.o, s.c, s.vol = g(K['k_o'], s.k), g(K['k_c'], s.k), g(K['k_vol'], s.k); s.bo, s.bc, s.bv = g(B['b_o'], s.b), g(B['b_c'], s.b), g(B['b_vol_usd'], s.b)
        s.vii = set(K['vii']); s.scoase = K['scoase']; s.btc = s.k.index('PF_XBTUSD')
        F = pd.read_pickle(L + 'finantare.pkl')['f']; F = F[F.simbol.isin(set(s.b))]; s.F = F
        s.fzi = s.finantare_zi(F)                                                            # suma plăților din (d 00:00, d+1 00:00] pe rândul d
        kf = pd.read_pickle(L + 'kfin.pkl'); s.kf = kf['kf_suma'].reindex(index=s.zile, columns=s.k).to_numpy(float).copy(); s.kfo = kf['kf_ore'].reindex(index=s.zile, columns=s.k).fillna(0).to_numpy(float)
        sp = pd.read_pickle(L + 'spread.pkl'); mid = (sp['bid'] + sp['ask']) / 2; q = (sp['ask'] - sp['bid']) / mid * 1e4; q = q.where((q >= 0) & (q < 2000)); s.spread_brut = q
        m = q.rolling(30, min_periods=5).median().shift(1).reindex(s.zile); m = m.ffill(limit=30).bfill(); s.sp = m.reindex(columns=s.k).to_numpy(float).copy()
    def finantare_zi(s, F, taie_ultima=False):
        """rândul d = plățile din (d 00:00, d+1 00:00]; cu taie_ultima plata de la d+1 00:00 trece în ziua următoare: [d 00:00, d+1 00:00)"""
        z0 = int(s.zile[0].timestamp() // 60); r = (F['min'].to_numpy() - z0 - (0 if taie_ultima else 1)) // 1440; j = F.simbol.map({b: i for i, b in enumerate(s.b)}).to_numpy().astype(int); ok = (r >= 0) & (r < s.T); f = np.zeros((s.T, s.S)); n = np.zeros((s.T, s.S))
        np.add.at(f, (r[ok], j[ok]), F.rata.to_numpy()[ok]); np.add.at(n, (r[ok], j[ok]), 1); f[n == 0] = np.nan; return f
def rulare(x, n, minim, fel):
    d = pd.DataFrame(x).rolling(n, min_periods=minim); return getattr(d, fel)().to_numpy()
def dat(x, k=1): return np.vstack([np.full((k, x.shape[1]), np.nan), x[:-k]])
