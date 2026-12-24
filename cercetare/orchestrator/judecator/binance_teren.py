"""Terenul Binance pentru aceeași regulă F7 (cod propriu), inclusiv contractele scoase."""
from rapid import *
import sys
sys.path.insert(0, '/home/claude/orch/comun')
class DateB:
    def __init__(s):
        B = pd.read_pickle(L + 'binance.pkl'); info = {x['symbol']: x for x in json.load(open(D + 'binance_perp_info.json'))}; s.zile = pd.date_range('2019-09-08', '2026-12-24')
        def ok(b):
            m = b[:-4] if b.endswith('USDT') else None
            if m is None or info.get(b, {}).get('underlyingType', 'COIN') != 'COIN' or b == '1000000BOBUSDT': return False
            for p in ('1000000', '10000', '1000', '1M'):
                if m.startswith(p) and len(m) > len(p) + 1: m = m[len(p):]
            return m not in STABILE | ALTELE
        s.k = [b for b in B['b_c'].columns if ok(b)]; g = lambda p: p.reindex(index=s.zile, columns=s.k).to_numpy(float).copy(); s.o, s.c, s.usd = g(B['b_o']), g(B['b_c']), g(B['b_vol_usd']); s.T, s.S = s.o.shape; s.btc = s.k.index('BTCUSDT')
        F = pd.read_pickle(L + 'finantare.pkl')['f']; F = F[F.simbol.isin(set(s.k))]; z0 = int(s.zile[0].timestamp() // 60); r = (F['min'].to_numpy() - z0 - 1) // 1440; j = F.simbol.map({b: i for i, b in enumerate(s.k)}).to_numpy().astype(int); q = (r >= 0) & (r < s.T); f = np.zeros((s.T, s.S)); n = np.zeros((s.T, s.S)); np.add.at(f, (r[q], j[q]), F.rata.to_numpy()[q]); np.add.at(n, (r[q], j[q]), 1); f[n == 0] = np.nan; s.fzi = f
        # contract mort: zile fara volum la sfarsit
        viu = np.nan_to_num(s.usd) > 0; ult = np.flip(np.maximum.accumulate(np.flip(viu, 0), 0), 0); s.c[~ult] = np.nan; s.o[~ult] = np.nan
def teren_binance(X, volmin=0):
    ret = np.vstack([np.full((1, X.S), np.nan), X.c[1:] / X.c[:-1] - 1]); noapte = np.vstack([X.o[1:], np.full((1, X.S), np.nan)]) / X.c - 1; salt = np.abs(noapte) > .5; ret = np.where(np.vstack([np.zeros((1, X.S), bool), salt[:-1]]), np.nan, ret)
    vm = dat(rulare(X.usd, 30, 30, 'median')); vz = dat(rulare(ret, 30, 20, 'std')); b = ret[:, [X.btc]]; m = np.isfinite(ret) & np.isfinite(b); rr, bb = np.where(m, ret, np.nan), np.where(m, b, np.nan); mx, my, mxy, mxx = [rulare(q, 90, 30, 'mean') for q in (bb, rr, bb * rr, bb * bb)]; beta = .5 + .5 * dat((mxy - mx * my) / (mxx - mx * mx)); sem = dat(np.round(rulare(X.fzi, 7, 7, 'mean'), 9))
    rec = dat(rulare(salt.astype(float), 30, 1, 'max')) > 0; from comun import cost_latura; cost = np.tile(np.array([cost_latura(k) for k in X.k]) / 1e4, (X.T, 1)); P = dict(vm=vm, vz=vz, beta=beta, sem=sem, ret=ret); K = Teren(X, P, np.nan_to_num(X.fzi), cost, X.o, volmin, extra=~rec); s2 = np.where(salt, X.c / X.o - 1, K.rz); K.rz = np.ascontiguousarray(np.nan_to_num(s2)); return K, P
def taie(K, cols, X):
    """pastreaza numai coloanele cerute (mai rapid)"""
    import copy; N = copy.copy(K); 
    for a in ('el', 'viu', 'moare', 'vm', 'vz', 'beta', 'sem', 'cost', 'fin', 'rz'): setattr(N, a, np.ascontiguousarray(getattr(K, a)[:, cols]))
    N.S = len(cols); N.btc = list(cols).index(K.btc); return N
if __name__ == '__main__':
    import time; t0 = time.time(); X = DateB(); K, P = teren_binance(X); o = K.fa('2019-12-01', '2026-12-23', norma=1.0); print('Binance top 100:', X.S, 'contracte; timp', round(time.time() - t0, 1))
    print('DEV 2020-2024', masura(o.net['2020':'2024'])); print('2022-04-22..2024 (fereastra Kraken DEV)', masura(o.net['2022-04-22':'2024'])); print('2025-26', masura(o.net['2025':])); g = o.groupby(o.index.year)[['brut', 'cost', 'finantare', 'net']].sum() * 100; g['n'] = o.n.groupby(o.index.year).mean(); g['sharpe'] = o.net.groupby(o.index.year).apply(lambda x: x.mean() / x.std() * 365 ** .5); print(g.round(1).to_string()); pd.to_pickle({'o': o, 'X': X, 'K': K, 'P': P}, L + 'binance_teren.pkl')
