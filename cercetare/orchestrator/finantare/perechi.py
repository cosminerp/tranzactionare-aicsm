"""12_PP (adăugat după, numai măsurătoare pe ultimul an): perechi de perpetue Kraken pe același activ. SHORT finanțare mare, LONG finanțare mică, marcat la prețurile Kraken."""
from neutru import *
GRUP = {'aur': ['PF_XAUUSD', 'PF_XAUTUSD', 'PF_PAXGUSD', 'PF_GLDXUSD'], 'nasdaq100': ['PF_US100USD', 'PF_QQQXUSD']}
F = finantare_kraken(); K = kraken_zilnic(['o', 'c', 'vol'], numai_monede=False); o = K['o'].astype('float64'); z = F.index[(F.index >= F.index[-1] - pd.Timedelta(days=364))]; sp = cost_istoric([s for g in GRUP.values() for s in g], z); R = {}; TOT = []
for g, S in GRUP.items():
    f = F.loc[z, S]; m = f.rolling(30, min_periods=30).mean().shift(1) * 365; r = (o[S].shift(-1) / o[S] - 1).reindex(z).fillna(0); poz = None; L_ = []; jur = []
    for d in z:
        x = m.loc[d].dropna(); cst = 0.; nou = poz
        if poz is not None and (poz[0] not in x or poz[1] not in x or x[poz[0]] - x[poz[1]] < .04): nou = None
        if nou is None and len(x) >= 2:
            a, b = x.idxmax(), x.idxmin(); c4 = 2 * (sp.at[d, a] + sp.at[d, b])
            if x[a] - x[b] > .04 + c4 * 365 / 90: nou = (a, b)
        if nou != poz:
            for q in (poz, nou):
                if q is not None: cst += sp.at[d, q[0]] + sp.at[d, q[1]]
            jur.append([str(d.date()), 'iesire' if nou is None else f'SHORT {nou[0]} / LONG {nou[1]}']); poz = nou
        pr = fi = 0.
        if poz is not None: pr = -r.at[d, poz[0]] + r.at[d, poz[1]]; fi = f.at[d, poz[0]] - f.at[d, poz[1]] if np.isfinite(f.at[d, poz[0]] - f.at[d, poz[1]]) else 0.
        L_.append((pr / 2, fi / 2, cst / 2, poz is not None))
    d_ = pd.DataFrame(L_, index=z, columns=['pret', 'fin', 'cost', 'activ']); n = d_.pret + d_.fin - d_.cost; k = int(d_.activ.sum()); a = n[d_.activ | (d_.cost > 0)]
    R[g] = {'zile_in_pozitie': k, 'pret_total_pct': round(100 * d_.pret.sum(), 2), 'finantare_total_pct': round(100 * d_.fin.sum(), 2), 'cost_total_pct': round(100 * d_.cost.sum(), 2), 'net_total_pct_la_expunere_1': round(100 * n.sum(), 2), 'net_an_cat_e_in_pozitie_pct': round(36500 * n.sum() / k / 1, 1) if k else None, 'vol_an_pct': round(100 * float(a.std()) * 365 ** .5, 1), 't': round(nw_t(a), 2), 'scadere_max_pct': round(100 * float((n.cumsum().cummax() - n.cumsum()).max()), 2), 'pe_luni_pct': {q.strftime('%y-%m'): round(100 * float(v), 2) for q, v in n.resample('ME').sum().items()}, 'jurnal': jur}; TOT.append(n); print(g, json.dumps(R[g], ensure_ascii=False))
json.dump(R, open(L + 'perechi.json', 'w'), ensure_ascii=False, indent=1)
