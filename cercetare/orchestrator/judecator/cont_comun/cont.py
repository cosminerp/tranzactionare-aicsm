"""Contul comun: risc egal pe familii (trend = BTC/ETH + saptamanal Kraken; model = MODEL2), tinta 15%, marimi schimbate joia, numai cu ce se stia ieri."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); from motorul_meu import *
from scipy.stats import norm
FX = '/home/claude/orch/comun/fluxuri/'; LM = '/home/claude/orch/s_judecator/lucru/m2/'; LC = '/home/claude/orch/s_judecator/lucru/cont/'; fl = lambda f: pd.read_csv(f, index_col=0, parse_dates=True)
A0, Z0 = pd.Timestamp('2022-07-13'), pd.Timestamp('2026-12-23'); idx = pd.date_range('2020-01-01', Z0)
def surse(cinstit, cu_fin=False):
    b, t, m, mb, f = fl(FX + 'trend_btc_eth.csv'), fl(FX + 'trend_saptamanal_kraken.csv'), fl(FX + 'model2.csv'), fl(FX + 'model2_binance_dev.csv'), fl(FX + 'finantare.csv'); tb = fl(FX + 'trend_saptamanal.csv')
    if cinstit:
        for x in (b, t, tb): x['net'] = x.net - .5 * x.cost
        c = fl(LM + 'flux_cinstit_m2.csv'); m = c if 'expunere' in c else m; r = fl('/home/claude/orch/s_judecator/livrare/flux_realist_finantare.csv'); r['expunere'] = f.expunere.reindex(r.index); f = r
    def leg(k, v): x = k.reindex(idx); y = v.reindex(idx); return x.where(idx >= k.index[0], y)                       # inainte de Kraken: varianta Binance, numai pentru estimarea riscului
    N = {'btc_eth': b.net.reindex(idx), 'saptamanal': leg(t.net, tb.net), 'model2': leg(m.net, mb.net)}; E = {'btc_eth': b.expunere.reindex(idx), 'saptamanal': leg(t.expunere, tb.expunere), 'model2': leg(m.expunere, mb.expunere)}
    if cu_fin: N['finantare'] = f.net.reindex(idx); E['finantare'] = f.expunere.reindex(idx)
    return pd.DataFrame(N).fillna(0.), pd.DataFrame(E).ffill().fillna(0.)
def cont(N, E, fam, tinta=.15, brut_max=3.0, risc=None, cost_pb=8.0, frana=None):
    """fam = lista de liste de surse; risc = ponderea de risc a fiecarei familii"""
    S = list(N.columns); v60 = N.rolling(60, min_periods=40).std().shift(1); v365 = N.rolling(365, min_periods=120).std().shift(1); v = np.maximum(v60, .5 * v365.fillna(v60)); k = pd.Series(0., S); O = []; risc = risc or [1.] * len(fam); joi = (idx - pd.Timestamp('1970-01-01')).days.to_numpy() % 7 == 0; M = N.to_numpy(); eq = 0.; vf = 0.
    for d in range(idx.get_loc(A0), len(idx)):
        co = 0.
        if joi[d] or d == idx.get_loc(A0):
            C = np.corrcoef(M[max(0, d - 90):d].T + 1e-12 * np.random.default_rng(0).normal(size=(len(S), min(90, d)))); C = .5 * C + .5 * np.eye(len(S)); u = np.zeros(len(S))
            for g, r in zip(fam, risc): j = [S.index(x) for x in g]; w = np.ones(len(j)); w = w / np.sqrt(w @ C[np.ix_(j, j)] @ w); u[j] = w * r
            u = u / np.sqrt(u @ C @ u) * tinta / 365 ** .5; nou = pd.Series(np.where(v.iloc[d] > 0, u / v.iloc[d], 0.), S); b = (nou * E.iloc[d - 1]).sum(); nou = nou * min(1., brut_max / b) if b > 0 else nou; co = float((abs(nou - k) * E.iloc[d - 1]).sum() * cost_pb / 1e4); k = nou
        g = float((k * N.iloc[d]).sum()); O.append((idx[d], g - co, co, float((k * E.iloc[d]).sum()), *(k * N.iloc[d])))
    return pd.DataFrame(O, columns=['zi', 'net', 'cost_marime', 'brut'] + S).set_index('zi')
def fisa(x):
    m = masura(x); m['vol'] = round(100 * x.std() * 365 ** .5, 1); return m
btc = pd.read_csv(D + 'zilnic.csv.gz', usecols=['simbol', 'ts', 'c']); btc = btc[btc.simbol == 'BTCUSDT']; btc = pd.Series(btc.c.to_numpy(), pd.to_datetime(btc.ts, unit='ms')); mm = btc[btc.index < TAIERE].resample('ME').last().pct_change(); et = mm.map(lambda x: 'urcare' if x > .10 else 'coborare' if x < -.10 else 'lateral'); et.index = et.index.to_period('M')
def reg(r): e = pd.Series(r.index.to_period('M'), index=r.index).map(et.to_dict()); return {k: (round(36500 * r[e == k].mean(), 1), round(nw_t(r[e == k]), 1)) for k in ('urcare', 'lateral', 'coborare')}
if __name__ == '__main__':
    R = {}; FAM = [['btc_eth', 'saptamanal'], ['model2']]; flx = {}
    for nume, cin in (('publicat', False), ('cinstit', True)):
        N, E = surse(cin); print('==', nume, '| surse 07.2022-2026:', {k: (fisa(N[k][A0:])['net_an'], fisa(N[k][A0:])['sharpe'], fisa(N[k][A0:])['t'], fisa(N[k][A0:])['scadere']) for k in N}); print('   corelatii zilnice', N[A0:].corr().round(2).to_numpy()[np.triu_indices(3, 1)], 'saptamanale', N[A0:].resample('W-WED').sum().corr().round(2).to_numpy()[np.triu_indices(3, 1)], '(btc-sapt, btc-m2, sapt-m2)')
        for et_, fam, kw in (('familii egale, 15%', FAM, {}), ('trei surse egale, 15%', [['btc_eth'], ['saptamanal'], ['model2']], {}), ('numai trendurile, 15%', FAM[:1], {}), ('numai MODEL2, 15%', FAM[1:], {}), ('model2 cu jumatate de risc', FAM, {'risc': [1., .5]}), ('familii egale, 10%', FAM, {'tinta': .10})):
            c = cont(N, E, fam, **kw); x = c.net; R[f'{nume}: {et_}'] = {'tot': fisa(x), 'DEV': fisa(x[:'2024']), 'seif': fisa(x['2025':]), 'ani': {int(y): round(100 * v.sum(), 1) for y, v in x.groupby(x.index.year)}, 'regimuri': reg(x), 'brut_mediu': round(c.brut.mean(), 2), 'cost_marime_an': round(36500 * c.cost_marime.mean(), 2)}; a = R[f'{nume}: {et_}']; flx[nume, et_] = c
            print(f"   {et_:28s} TOT {a['tot']['net_an']:5.1f}% vol {a['tot']['vol']:4.1f} S {a['tot']['sharpe']:.2f} t {a['tot']['t']:.2f} DD {a['tot']['scadere']:4.1f} | DEV S {a['DEV']['sharpe']:.2f} DD {a['DEV']['scadere']:4.1f} | seif S {a['seif']['sharpe']:.2f} DD {a['seif']['scadere']:4.1f} | ani {a['ani']} | {a['regimuri']} | brut {a['brut_mediu']}")
        N, E = surse(cin, True); c = cont(N, E, FAM + [['finantare']], risc=[1., 1., .5]); a = fisa(c.net); R[f'{nume}: plus finantarea la jumatate de risc'] = {'tot': a, 'seif': fisa(c.net['2025':]), 'DEV': fisa(c.net[:'2024'])}; print('   + finantarea F7 la jumatate de risc', a, '| DEV', fisa(c.net[:'2024'])['sharpe'], 'seif', fisa(c.net['2025':])['sharpe'])
    json.dump(R, open(LC + 'rez_cont.json', 'w'), default=float, indent=1); pd.to_pickle(flx, LC + 'cont.pkl'); flx['cinstit', 'familii egale, 15%'].to_csv('/home/claude/orch/s_judecator/livrare/cont_comun/flux_cont_cinstit.csv', float_format='%.7f')
