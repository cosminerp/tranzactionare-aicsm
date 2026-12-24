"""Descriptiv, numai DEV: de ce merge pe Binance și nu pe Kraken. F7 pe Binance: toate monedele / numai cele aflate azi pe Kraken / numai cele din universul Kraken al zilei / trepte de lichiditate; aceeași perioadă ca pe Kraken."""
from motor import *
from comun import _DUPA
Fb = finantare_binance(); P = pregateste(piata('binance')); F = aliniaza(P, Fb); K = costuri(P); Z = P['zile']; U0 = P['U'].copy(); R = {}
Kr = pregateste(piata('kraken'), vmin=25000.); uk = pd.DataFrame(Kr['U'], index=Kr['zile'], columns=Kr['sb']).reindex(index=Z, columns=P['S'], fill_value=False).fillna(False).to_numpy(bool); med = np.nan_to_num(P['med']); rg = np.where(U0, (-np.where(U0, med, -1)).argsort(1, kind='stable').argsort(1, kind='stable') + 1, 9999); azi = np.array([moneda(s) in _DUPA for s in P['S']])
def fa(U, nume):
    P['U'] = U; z = rang(medie(F, 7), U); d = simuleaza(P, ponderi(z, P), F, K); y = fisa(d, 'binance'); g = norma(d, 'binance'); n = (d.pret + d.fin - d.cost) / g; n = pd.Series(n.to_numpy(), index=d.index); x = n['2022-04-22':DEV_PANA]; v = n['2020':DEV_PANA]; b10 = v.drop(v.nlargest(10).index); f21 = v[v.index.year != 2021]
    R[nume] = {k: y[k] for k in ('pret_an', 'finantare_an', 'cost_an', 'net_an', 't', 'piete_medii')} | {'ani': y['masura']['ani_net_pct'], 'din_04_2022': [round(36500 * float(x.mean()), 1), round(nw_t(x), 2)], 'fara_10_cele_mai_bune_zile': [round(36500 * float(b10.mean()), 1), round(nw_t(b10), 2)], 'fara_2021': [round(36500 * float(f21.mean()), 1), round(nw_t(f21), 2)]}; print(nume, R[nume], flush=True)
fa(U0, 'toate (top 100)'); fa(U0 & azi, 'numai monede aflate azi pe Kraken'); fa(U0 & uk, 'numai din universul Kraken al zilei'); fa(U0 & (rg <= 40), 'locurile 1-40 dupa volum'); fa(U0 & (rg > 40), 'locurile 41-100')
json.dump(R, open(L + 'diagnostic2.json', 'w'), ensure_ascii=False, indent=1)
