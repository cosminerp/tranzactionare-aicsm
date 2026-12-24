"""Verificarile variantei alese, numai DEV. python3 verificari.py ARB_7L LIN_S [eticheta] -> lucru/verificari.json"""
from runda import *
nume = [a for a in sys.argv[1:] if a.upper() == a or '_' in a]; M, S = incarca(); s = [S[k] for k in nume]; H = dict(H=7.); R = {}
def scurt(d): f = fisa(d); return {k: f[k] for k in ('net', 'sharpe', 't', 'scadere', 'brut', 'cost', 'fin', 'rotatie_zi_pct', 'sharpe_ani', 'net_ani', 'regim', 'beta_btc', 't_fara_btc')}
def r(et, pn='kraken', **k):
    d, W = M.ruleaza(s, pn, neted=1, **{**H, **k}); R.setdefault(et, {})[pn] = q = scurt(d); print(f"{et:34s} {pn:8s} net {q['net']:6.1f} Sh {q['sharpe']:5.2f} t {q['t']:5.2f} dd {q['scadere']:5.1f} | brut {q['brut']:5.1f} cost {q['cost']:4.1f} fin {q['fin']:5.1f} rot {q['rotatie_zi_pct']:4.1f} | {q['sharpe_ani']} | {q['regim']}", flush=True); return d, W
B = {}
for pn in ('kraken', 'binance'): B[pn] = r('de baza', pn)
for pn in ('kraken', 'binance'): r('o zi intarziere', pn, intarziere=1); r('cost x1,5', pn, stres=1.5); r('cost x2', pn, stres=2.); r('ordin care asteapta (masurat)', pn, fel='asteptare'); r('finantare fixa 10%/0', pn, fin='fix')
RK0 = M.RK; M.RK = np.where(np.isfinite(RK0), np.nan_to_num(M.R), np.nan); r('univers Kraken, preturi Binance'); M.RK = RK0
sg = np.vstack([M.vol[:1], M.vol[:-1]])
# numai supravietuitori (panoul vechi), ca sa se vada cat umfla
viu = set(kraken_zilnic(complet=False)['c'].columns); kv = np.array([k in viu for k in M.kraken]); rk0 = M.rk; M.rk = M.rang(np.where(M.kr & kv[None], M.kvm, np.nan)); r('numai contractele vii azi'); M.rk = rk0
# ce ramane dupa piata, BTC, volatilitate mica, trend
def univ(pn): return np.nan_to_num(M.rk if pn == 'kraken' else M.rb, nan=1e9) <= 100
def reg(y, X, L=4):
    X = np.column_stack([np.ones(len(y)), X]); XX = np.linalg.inv(X.T @ X); b = XX @ X.T @ y; u = (y - X @ b)[:, None] * X; Q = u.T @ u
    for k in range(1, L + 1): G = u[k:].T @ u[:-k]; Q += (1 - k / (L + 1)) * (G + G.T)
    V = XX @ Q @ XX; return b, b / np.sqrt(np.diag(V))
SV = [np.where(M.E, -M.vol, np.nan)]; ST = [np.where(M.E, M.r30, np.nan)]
for pn in ('kraken', 'binance'):
    d = B[pn][0]; RR = M.RK if pn == 'kraken' else M.R; ew = pd.Series(np.nanmean(np.where(univ(pn), np.clip(RR, -1, 2), np.nan), 1), M.T); btc = pd.Series(np.nan_to_num(M.R[:, list(M.activ).index('BTC')]), M.T); lv, _ = M.ruleaza(SV, pn, neted=1, **H); tr, _ = M.ruleaza(ST, pn, neted=1, **H)
    lvb, _ = M.ruleaza(SV, pn, neted=1, mod='2020', **H); w = pd.concat([d.net, ew, btc, lv.brut, lvb.brut, tr.brut], axis=1).loc[d.index[0]:].fillna(0).resample('W').sum(); b, t = reg(w.iloc[:, 0].to_numpy(), w.iloc[:, 1:].to_numpy()); R.setdefault('alfa saptamanala dupa factori', {})[pn] = {'net_an': round(5214 * w.iloc[:, 0].mean(), 1), 'alfa_an': round(5214 * b[0], 1), 't': round(t[0], 2), 'beta': dict(zip(('piata', 'BTC', 'vol_mica_neutra', 'vol_mica_20_20', 'trend30'), np.round(b[1:], 3).tolist())), 't_beta': np.round(t[1:], 2).tolist()}; print('factori', pn, R['alfa saptamanala dupa factori'][pn])
    R.setdefault('volatilitate mica singura (neutra)', {})[pn] = scurt(lv); R.setdefault('trend 30 zile singur', {})[pn] = scurt(tr); print('  vol mica neutra: net', R['volatilitate mica singura (neutra)'][pn]['net'], 'Sh', R['volatilitate mica singura (neutra)'][pn]['sharpe'], '| trend30: net', R['trend 30 zile singur'][pn]['net'], 'Sh', R['trend 30 zile singur'][pn]['sharpe'])
# concentrare
for pn in ('kraken', 'binance'):
    d, W = B[pn]; p = (W * np.nan_to_num(M.RK if pn == 'kraken' else M.R))[:len(M.T)]; c = p.sum(0); o = np.sort(c)[::-1]; x = d.net; R.setdefault('concentrare', {})[pn] = {'monede': int((c != 0).sum()), 'monede_pe_plus_pct': round(100 * float((c[c != 0] > 0).mean()), 1), 'cota_primele_5_din_brut': round(float(o[:5].sum() / c.sum()), 2), 'fara_cele_mai_bune_1pct_zile_net_an': round(36500 * float(x[x < x.quantile(.99)].mean()), 1), 'fara_1pct_bune_si_1pct_rele': round(36500 * float(x[(x < x.quantile(.99)) & (x > x.quantile(.01))].mean()), 1)}; print('concentrare', pn, R['concentrare'][pn])
# corelatii cu celelalte surse
fx = '/home/claude/orch/comun/fluxuri/'; of = pd.concat([B['binance'][0].net.loc[:M.T[M.d0k]], B['kraken'][0].net]); of = of[~of.index.duplicated(keep='last')]; R['flux oficial DEV'] = {'masura': masoara(of), 'regim': pe_regim(of), 'btc': fata_de_btc(of)}; print('OFICIAL', json.dumps(R['flux oficial DEV'], ensure_ascii=False))
R['corelatii'] = {}
for f in sorted(os.listdir(fx)):
    if f.endswith('.csv') and not f.startswith('model2'): g = pd.read_csv(fx + f, index_col=0, parse_dates=True).net; j = pd.concat([of, g], axis=1).dropna().loc[:DEV_PANA]; R['corelatii'][f[:-4]] = {'zi': round(float(j.corr().iloc[0, 1]), 2), 'saptamana': round(float(j.resample('W').sum().corr().iloc[0, 1]), 2), 'zile': len(j)}
print('corelatii', R['corelatii'])
def dupa(y, g, nm):
    j = pd.concat([y, g], axis=1).dropna().loc[:DEV_PANA].resample('W').sum(); b, t = reg(j.iloc[:, 0].to_numpy(), j.iloc[:, 1:].to_numpy()); return {'saptamani': len(j), 'net_an': round(5214 * float(j.iloc[:, 0].mean()), 1), 'ramane_an': round(5214 * b[0], 1), 't': round(t[0], 2), 'beta': np.round(b[1:], 3).tolist(), 'corelatie': round(float(j.corr().iloc[0, 1]), 2)}
g = pd.read_csv(fx + 'finantare.csv', index_col=0, parse_dates=True).net; R['fata de fluxul finantare'] = {'Kraken DEV': dupa(B['kraken'][0].net, g, 'k')}; print('fata de finantare', R['fata de fluxul finantare'])
json.dump({'modele': nume, **R}, open(L + 'verificari.json', 'w'), ensure_ascii=False, indent=1, default=float)
