"""LISTĂRI NOI: semnalul zilnic, funcții pure (numai numpy și pandas, fără fișiere și fără rețea).

tinte(date, zi)            -> {simbol: pondere din capital}: SHORT pe monedele tinere, LONG pe BTC și ETH. Se cheamă la 00:00 UTC; folosește numai zile ÎNCHEIATE înainte de `zi`.
pas(date, zi, pozitii)     -> pozițiile dorite acum, după regula completă: ținte noi numai lunea, prag de rotație, plafonul zilnic, contracte oprite.

date = {'c': DataFrame zi × simbol (închideri), 'vol_usd': DataFrame zi × simbol (volum în USD), 'nasteri': {simbol: ziua în care moneda s-a tranzacționat prima oară oriunde},
        'btc': 'PF_XBTUSD', 'eth': 'PF_ETHUSD'}.  Index = zile UTC una după alta; lipsă = NaN; toate contractele existente, și cele vechi, și cele oprite între timp."""
import numpy as np, pandas as pd

PARAM = dict(a=14, b=90,                      # vârsta monedei, în zile întregi de la naștere
             smax=.50, cap=.04,               # total SHORT 50% din capital, cel mult 4% pe monedă
             sig0=.08, sigmin=.03, vmin=25e3, # volatilitate trasă spre 8% pe zi, minimum 3%; volum median minim pe 14 zile
             prag=.20, prag_acoperire=.10,    # se tranzacționează doar diferențe de cel puțin 20% (10% la acoperire)
             taie=1.5, zi_saptamana=0)        # SHORT-ul crescut peste 1,5 × plafon e tăiat zilnic la plafon; ținte noi lunea

def _plafon(q, S, cap):
    w = np.zeros(len(q)); liber = q > 0; rest = min(S, cap * liber.sum())
    while liber.any() and rest > 1e-12:
        x = q * liber; x = x / x.sum() * rest; peste = liber & (x >= cap - 1e-12)
        if not peste.any(): w[liber] = x[liber]; break
        w[peste] = cap; rest -= cap * peste.sum(); liber = liber & ~peste
    return w

def _panta(y, x, minim):
    ok = np.isfinite(y) & np.isfinite(x)
    if ok.sum() < minim: return np.nan, int(ok.sum())
    y, x = y[ok], x[ok]; v = np.mean(x * x) - x.mean() ** 2
    return ((np.mean(y * x) - y.mean() * x.mean()) / v if v > 0 else np.nan), int(ok.sum())

def tinte(date, zi, p=PARAM):
    zi = pd.Timestamp(zi); idx = pd.date_range(end=zi - pd.Timedelta(days=1), periods=96, freq='D')
    C = date['c'].reindex(idx); S = list(C.columns); V = date['vol_usd'].reindex(index=idx, columns=S).to_numpy('float64'); C = C.to_numpy('float64')
    viu = (V > 0) & np.isfinite(C); C = np.where(viu, C, np.nan); r = np.full_like(C, np.nan); r[1:] = C[1:] / C[:-1] - 1; r = r[1:]; viu = viu[1:]; V = np.where(viu, V[1:], np.nan)
    n0 = np.array([np.datetime64(pd.Timestamp(date['nasteri'].get(s, '2018-01-01')), 'D') for s in S]); zile = idx[1:].to_numpy().astype('datetime64[D]')
    varsta_azi = (np.datetime64(zi, 'D') - n0).astype(int); varsta = (zile[:, None] - n0[None]).astype(int); b, e = S.index(date['btc']), S.index(date['eth'])
    v14 = V[-14:]; med = np.array([np.nanmedian(v14[:, j]) if np.isfinite(v14[:, j]).sum() >= 3 else np.nan for j in range(len(S))])
    ok = viu[-3:].all(0) & (varsta_azi >= p['a']) & (varsta_azi <= p['b']) & (np.nan_to_num(med, nan=-1) >= p['vmin']); ok[[b, e]] = False
    if not ok.any(): return {}
    j = np.flatnonzero(ok); l = np.log1p(r[-30:, j]); n = np.isfinite(l).sum(0); q = np.array([np.nanvar(l[:, i], ddof=1) if n[i] >= 2 else 0.0 for i in range(len(j))])
    sig = np.maximum(p['sigmin'], np.sqrt((n * q + 10 * p['sig0'] ** 2) / (n + 10))); w = _plafon(1 / sig, p['smax'], p['cap'])
    h = np.nanmean(r[:, [b, e]], axis=1); y = np.clip(r, -.30, .30); y = np.where(np.isfinite(h)[:, None], y, np.nan); tin = (varsta >= 3) & (varsta <= 365) & np.isfinite(y); m = np.array([y[t, tin[t]].mean() if tin[t].any() else np.nan for t in range(len(y))])
    bp, _ = _panta(m[-90:], h[-90:], 30); bp = float(np.clip(bp, .6, 1.8)) if np.isfinite(bp) else 1.2; be = np.zeros(len(j))
    for i, k in enumerate(j): bi, nn = _panta(y[-60:, k], h[-60:], 5); be[i] = (nn * (bi if np.isfinite(bi) else bp) + 30 * bp) / (nn + 30)
    H = float(w @ be); k = 1 / max(1.0, w.sum() + H); o = {S[x]: -float(a) * k for x, a in zip(j, w) if a > 0}
    o[date['btc']] = o[date['eth']] = H / 2 * k; return o

def pas(date, zi, pozitii, p=PARAM):
    """pozitii = {simbol: pondere actuală, umflată sau micșorată de preț}; întoarce pozițiile dorite la deschiderea zilei."""
    zi = pd.Timestamp(zi); nou = dict(pozitii); ac = (date['btc'], date['eth'])
    if zi.weekday() == p['zi_saptamana']:
        T = tinte(date, zi, p)
        for s in set(T) | set(nou):
            t, a = T.get(s, 0.0), nou.get(s, 0.0)
            if t == 0 or abs(t - a) >= (p['prag_acoperire'] if s in ac else p['prag']) * abs(t): nou[s] = t
    return {s: (-p['cap'] if s not in ac and x < -p['taie'] * p['cap'] else x) for s, x in nou.items() if x != 0}
