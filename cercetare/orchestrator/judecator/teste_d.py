from rapid import *
from teste_comune import an, linie
import time, sys
sys.path.insert(0, '/home/claude/orch/comun')
t0 = time.time(); X = Date(); P = pregateste(X); K = teren_kraken(X, P); b, H = K.fa('2022-03-23', '2026-12-23', H=True); REZ = {}
A, Z = '2025-01-01', '2026-12-23'; s = b['2025':]
# trimestre
q = s.net.resample('QE').sum() * 100; REZ['trimestre'] = {str(k.date())[:7]: round(v, 1) for k, v in q.items()}; print('trimestre:', REZ['trimestre'], '| pe plus', int((q > 0).sum()), 'din', len(q)); m = s.net.resample('ME').sum() * 100; print('luni pe plus', int((m > 0).sum()), 'din', len(m), '| cea mai rea', round(m.min(), 1), 'cea mai buna', round(m.max(), 1)); REZ['luni_plus'] = [int((m > 0).sum()), len(m)]
# regimuri dupa BTC (Binance spot luna calendaristica, aici perpetuul Binance BTC din datele mele)
btc = pd.Series(X.bc[:, X.btc], X.zile).dropna(); mm = btc.resample('ME').last().pct_change(); et = mm.map(lambda x: 'urcare' if x > .10 else 'coborare' if x < -.10 else 'lateral'); et.index = et.index.to_period('M')
def reg(r): e = pd.Series(r.index.to_period('M'), index=r.index).map(et.to_dict()); return {k: (int((e == k).sum()), round(36500 * r[e == k].mean(), 1), round(nw_t(r[e == k]), 2)) for k in ('urcare', 'lateral', 'coborare')}
REZ['regimuri'] = reg(s.net); print('regimuri 2025-26 (zile, net pe an, t):', REZ['regimuri']); print('regimuri DEV:', reg(b.net['2022-04-22':'2024']))
rb = (btc.shift(-1) / btc - 1).reindex(s.index); be = np.cov(s.net, rb)[0, 1] / rb.var(); print('beta fata de BTC %.3f, corelatie %.3f, net fara BTC %.1f, t %.2f' % (be, np.corrcoef(s.net, rb)[0, 1], 36500 * (s.net - be * rb).mean(), nw_t(s.net - be * rb))); REZ['beta_btc'] = be
# LONG si SHORT separat (fiecare acoperit cu BTC dupa beta folosita de regula)
i = np.array([K.zile.get_loc(z) for z in s.index]); h = H[i]; rz = K.rz[i]; f = K.fin[i]; bet = np.nan_to_num(P['beta'][i], nan=1.0); hb = h.copy()
for nume, mk in (('LONG', h > 0), ('SHORT', h < 0)):
    x = np.where(mk, h, 0); x[:, X.btc] = 0 if False else x[:, X.btc]; g = (x * rz).sum(1); fi = -(x * f).sum(1); bb = (x * bet).sum(1); ac = g - bb * rz[:, X.btc]; ew = np.array([np.nanmean(np.where(K.el[k] == 1, K.rz[k], np.nan)) for k in i]); ap = g - bb * ew; REZ[nume] = {'pret': 36500 * g.mean(), 'pret_dupa_btc': 36500 * ac.mean(), 't_dupa_btc': nw_t(ac), 'pret_dupa_piata': 36500 * ap.mean(), 't_dupa_piata': nw_t(ap), 'finantare': 36500 * fi.mean()}
    print(nume, {k: round(float(v), 2) for k, v in REZ[nume].items()})
# fara cele mai bune zile / monede
y = s.net.sort_values(); REZ['fara_10_zile'] = masura(s.net.drop(y.index[-10:])); REZ['fara_10_bune_si_10_rele'] = masura(s.net.drop(y.index[-10:]).drop(y.index[:10])); print('fara cele mai bune 10 zile:', REZ['fara_10_zile'], '| fara 10 bune si 10 rele:', REZ['fara_10_bune_si_10_rele'])
pp = pd.DataFrame(np.abs(np.diff(np.vstack([np.zeros((1, K.S)), h]), axis=0)), columns=X.k); ct = h * rz - h * f - pp.to_numpy() * K.cost[i]; ap = pd.Series(ct.sum(0) * 100 / 1.01169, X.k).sort_values(ascending=False); print('cele mai bune 10 monede (puncte din capital, 2 ani):', ap.head(10).round(2).to_dict()); print('cele mai rele 10:', ap.tail(10).round(2).to_dict()); print('monede pe plus: %d din %d' % ((ap > 0).sum(), (ap != 0).sum()))
for n in (5, 10): bune = [X.k.index(k) for k in ap.index[:n]]; e = K.el.copy(); e[:, bune] = 0; r = K.fa('2022-03-23', Z, el=e); REZ[f'fara_{n}_monede'] = masura(r.net['2025':]); print(f'fara cele mai bune {n} monede (scoase din univers):', REZ[f'fara_{n}_monede'], '| scazand doar castigul lor:', round((s.net.sum() * 100 - ap.head(n).sum()) / 722 * 365, 1))
# placebo: aceeasi permutare fixa a finantarii intre monede, aceeasi rotatie
rng = np.random.default_rng(1); N = 1000; pl = np.zeros((N, 5)); rot = []
for k in range(N):
    r = K.fa('2024-11-15', Z, perm=rng.permutation(K.S)).loc[A:]; pl[k] = r.net.mean() * 36500, r.net.mean() / r.net.std() * 365 ** .5, (r.brut).mean() * 36500, r.finantare.mean() * 36500, r.rotatie.mean()
adv = K.fa('2024-11-15', Z).loc[A:]; ob = adv.net.mean() * 36500; os_ = adv.net.mean() / adv.net.std() * 365 ** .5; og = adv.brut.mean() * 36500; ofi = adv.finantare.mean() * 36500
REZ['placebo'] = {'N': N, 'net_adevarat': ob, 'net_mediu': pl[:, 0].mean(), 'net_p99': np.quantile(pl[:, 0], .99), 'p_net': (1 + (pl[:, 0] >= ob).sum()) / (N + 1), 'p_sharpe': (1 + (pl[:, 1] >= os_).sum()) / (N + 1), 'pret_adevarat': og, 'pret_mediu': pl[:, 2].mean(), 'pret_sd': pl[:, 2].std(), 'p_pret': (1 + (pl[:, 2] >= og).sum()) / (N + 1), 'finantare_adevarat': ofi, 'finantare_medie': pl[:, 3].mean(), 'rotatie_adevarat': adv.rotatie.mean(), 'rotatie_placebo': pl[:, 4].mean()}
print('PLACEBO', {k: round(float(v), 4) for k, v in REZ['placebo'].items()}); json.dump(REZ, open(L + 'rez_d.json', 'w'), default=float, indent=1); pd.to_pickle({'baza': b, 'H': H}, L + 'baza_c.pkl'); print('timp', round(time.time() - t0, 1))
