"""Fisa perioadei inchise, numai DUPA deschiderea seifului (nu se mai schimba nimic). Ruleaza: nice -n 5 python3 dupa_seif.py"""
from final import *
import ramane as Q
assert os.path.exists(L + 'seif_model2.json'), 'seiful nu e deschis'
M, nm, nume, q, o, dk, db, Wk, Wb = construieste('12'); s = scoruri(M, nume); R = {}
def f(d, nume_, a='2025-01-01', b=CH):
    x = d.loc[a:b]; r = x.net; c = r.cumsum(); m = pe_regim(r, pana=pd.Timestamp(CH)); A = lambda y: round(36500 * float(y.mean()), 1); bt = fata_de_btc(r, pana=pd.Timestamp(CH)); R[nume_] = v = {'zile': len(r), 'net': A(r), 'sharpe': round(float(r.mean() / r.std() * 365 ** .5), 2), 't': round(nw_t(r), 2), 'scadere': round(100 * float((c.cummax().clip(lower=0) - c).max()), 1), 'brut': A(x.brut), 'cost': A(x.cost), 'fin': A(x.fin), 'rotatie_zi_pct': round(100 * float(x.rotatie.mean()), 1), 'piete': round(float(x.piete.mean())), 'ordine_zi': round(float(x.ordine.mean())), 'expunere': round(float(x.expunere.mean()), 2), '2025': A(r['2025':'2025']) if a < '2026' else None, '2026': A(r['2026':]), 'regim': {k: (y['zile'], y['net_an_pct'], y['t']) for k, y in m.items()}, 'beta_btc': bt['beta'], 'net_cost_x1.5': A(r - .5 * x.cost), 'saptamani_plus_pct': round(100 * float((r.resample('W').sum() > 0).mean()), 1), 'brut_long': A(x.brut_long), 'brut_short': A(x.brut_short)}; print(nume_, json.dumps(v, ensure_ascii=False), flush=True); return d
f(dk, 'Kraken, varianta aleasa'); f(db, 'Binance top 100 (numai orientativ)')
H = {**q}
f(M.ruleaza(s, 'kraken', neted=1, **{**H, 'fel': 'asteptare'})[0], 'Kraken, ordin care asteapta'); f(M.ruleaza(s, 'kraken', neted=1, intarziere=1, **H)[0], 'Kraken, o zi intarziere'); f(M.ruleaza(s, 'kraken', neted=1, stres=1.5, **H)[0], 'Kraken, cost x1,5 (banda refacuta)')
R['ramane_dupa_celelalte_surse_seif'] = Q.masura(('2025-01-01', CH)); R['ramane_dupa_celelalte_surse_dev'] = Q.masura(('2022-07-13', '2024-12-31')); R['ramane_tot'] = Q.masura(('2022-07-13', CH))
for a in ('dev', 'seif', 'tot'):
    k = 'ramane_dupa_celelalte_surse_' + a if a != 'tot' else 'ramane_tot'
    for c, v in R[k].items(): print(a, c, v)
r = dk.net; R['Kraken, toata istoria'] = {'net': round(36500 * float(r.mean()), 1), 'sharpe': round(float(r.mean() / r.std() * 365 ** .5), 2), 't': round(nw_t(r), 2), 'ani': {int(y): round(100 * float(x.sum()), 1) for y, x in r.groupby(r.index.year)}}; print(R['Kraken, toata istoria'])
json.dump(R, open(L + 'dupa_seif.json', 'w'), ensure_ascii=False, indent=1, default=float)
