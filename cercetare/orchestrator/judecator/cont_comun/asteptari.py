"""Ce asteptam cinstit de la contul comun: Sharpe-ul fiecarei surse micsorat, apoi contul, apoi scaderea prin simulare pe blocuri de 20 de zile."""
from cont import *
rng = np.random.default_rng(9); R = {}; sh = lambda x: x.mean() / x.std() * 365 ** .5
def bayes(m0, s0, x, se): w = 1 / s0 ** 2 + 1 / se ** 2; return (m0 / s0 ** 2 + x / se ** 2) / w, w ** -.5
def emax(N, sd): g = .5772156649; return sd * ((1 - g) * norm.ppf(1 - 1 / N) + g * norm.ppf(1 - 1 / (N * np.e)))
b, tl, tk = fl(FX + 'trend_btc_eth.csv'), fl(FX + 'trend_saptamanal.csv'), fl(FX + 'trend_saptamanal_kraken.csv'); nb, nl = (x.net - .5 * x.cost for x in (b, tl)); a8 = len(nb) / 365; prag8 = emax(8, .5)          # imprastierea Sharpe intre cele 8 stiluri: circa 0,5 (fara cele doua cu rotatie uriasa)
s1 = bayes(.3, .5, sh(nb) - prag8, a8 ** -.5); s2 = bayes(.3, .5, sh(nl), (len(nl) / 365) ** -.5); s1b = bayes(.3, .5, sh(nb), a8 ** -.5); e = json.load(open(LM + 'rez_e.json')); m = e['asteptat realist, cost x1 (ordin de 1.000 USD)']; s3 = (m['cu_binance'][0], (m['cu_binance'][2] - m['cu_binance'][0]) / 1.28)
print('Sharpe micsorat: BTC/ETH %.2f +- %.2f (istoric %.2f, prag 8 stiluri %.2f; fara prag ar fi %.2f) | saptamanal %.2f +- %.2f (istoric lung %.2f) | MODEL2 %.2f +- %.2f' % (*s1, sh(nb), prag8, s1b[0], *s2, sh(nl), *s3)); R['surse'] = {'btc_eth': s1, 'saptamanal': s2, 'model2': s3}
F = pd.read_pickle(LC + 'cont.pkl')
for nume in ('publicat', 'cinstit'):
    c = F[nume, 'familii egale, 15%']; S = ['btc_eth', 'saptamanal', 'model2']; ris = c[S].std() * 365 ** .5; C = c[S].corr().to_numpy(); r = ris.to_numpy(); tot = np.sqrt(r @ C @ r); mu = np.array([s1[0], s2[0], s3[0]]) * r; sd = np.array([s1[1], s2[1], s3[1]]) * r; Se = mu.sum() / tot; De = np.sqrt((sd[0] + sd[1]) ** 2 * .8 + sd[2] ** 2) / tot                          # trendurile: aceeasi nesiguranta, aproape comuna
    print(nume, 'risc pe surse', ris.round(3).to_dict(), '| contul: volatilitate %.1f%%, Sharpe asteptat %.2f (80%%: %.2f..%.2f), masurat %.2f' % (100 * tot, Se, Se - 1.28 * De, Se + 1.28 * De, sh(c.net))); R[nume] = {'sharpe_asteptat': Se, 'jos': Se - 1.28 * De, 'sus': Se + 1.28 * De, 'vol_realizata': tot, 'sharpe_masurat': sh(c.net)}
x = F['cinstit', 'familii egale, 15%'].net.to_numpy(); xp = F['publicat', 'familii egale, 15%'].net.to_numpy(); Se = (R['publicat']['sharpe_asteptat'] + R['cinstit']['sharpe_asteptat']) / 2
def dd(x, sharpe, vol, zile, NS=4000):
    e = (x - x.mean()) / x.std() * vol / 365 ** .5; k = zile // 20 + 1; i = rng.integers(0, len(e) - 20, (NS, k)); p = e[(i[..., None] + np.arange(20)).reshape(NS, -1)[:, :zile]] + sharpe * vol / 365; c = p.cumsum(1); return (np.maximum(np.maximum.accumulate(c, 1), 0) - c).max(1) * 100, c[:, -1] * 100
for eticheta, vol in (('tinta 15% asa cum e (realizat 19%)', R['publicat']['vol_realizata']), ('volatilitate realizata 15%', .15), ('volatilitate realizata 12%', .12), ('volatilitate realizata 10%', .10)):
    for s in (Se, 0., 1.2):
        d1, r1 = dd(xp, s, vol, 365); d4, r4 = dd(xp, s, vol, 1625); R[f'{eticheta}, Sharpe {s:.2f}'] = {'castig_an': 100 * s * vol, 'dd_1an_mediana': np.median(d1), 'dd_1an_p95': np.quantile(d1, .95), 'dd_4_5ani_mediana': np.median(d4), 'dd_4_5ani_p95': np.quantile(d4, .95), 'sansa_dd20_1an': 100 * (d1 >= 20).mean(), 'sansa_an_pe_minus': 100 * (r1 < 0).mean()}; print(f"{eticheta}, Sharpe adevarat {s:.2f}: castig {100*s*vol:.0f}% pe an; scadere pe 1 an: mediana {np.median(d1):.0f}%, p95 {np.quantile(d1,.95):.0f}%; pe 4,5 ani: {np.median(d4):.0f}% / {np.quantile(d4,.95):.0f}%; sansa de scadere 20% intr-un an {100*(d1>=20).mean():.0f}%, an pe minus {100*(r1<0).mean():.0f}%")
json.dump(R, open(LC + 'rez_asteptari.json', 'w'), default=float, indent=1)
