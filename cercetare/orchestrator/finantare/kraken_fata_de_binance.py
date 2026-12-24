"""Partea 4: finanțarea Kraken față de Binance pe aceleași monede, pe anul comun. Dă și a, b pentru costul de ținere pe Kraken înainte de 12.2025."""
from baza import *
def calcul(sursa='finantare'):
    FK = finantare_kraken(); FB = finantare_binance(sursa); bin_ = {moneda(s): s for s in e_cripto_binance()}; S = [s for s in FK.columns if e_moneda(s) and moneda(s) in bin_ and bin_[moneda(s)] in FB.columns]
    z = FK.index.intersection(FB.index)[1:]; K = FK.loc[z, S]; B = FB.loc[z, [bin_[moneda(s)] for s in S]].copy(); B.columns = S; ok = K.notna() & B.notna(); K, B = K.where(ok), B.where(ok)
    wk, wb = K.resample('W').mean(), B.resample('W').mean(); d = pd.DataFrame({'k': wk.stack(), 'b': wb.stack()}).dropna(); q = lambda x: x.clip(x.quantile(.01), x.quantile(.99)); k, b = q(d.k), q(d.b)
    pan = float(np.cov(k, b)[0, 1] / b.var()); a = float(k.mean() - pan * b.mean()); s = pd.Series(d.index.get_level_values(1)); sp = float(d.k.corr(d.b, method='spearman'))
    y = pd.DataFrame({'k': K.stack(), 'b': B.stack()}).dropna(); zk, zb = q(y.k), q(y.b); pz = float(np.cov(zk, zb)[0, 1] / zb.var())
    # panta în secțiune: abaterile față de media săptămânii (contează pentru un portofoliu LONG + SHORT)
    g = pd.DataFrame({'k': k, 'b': b}); g = g - g.groupby(level=0).transform('mean'); ps = float((g.k * g.b).sum() / (g.b ** 2).sum()); cs = float(g.k.corr(g.b))
    pi = json.load(open(D + 'cost_kraken.json'))['piete']; vol = {s: (pi.get(s) or {}).get('volum_median_30z_usd') or 0 for s in S}; o = sorted(S, key=lambda s: -vol[s]); T = {}
    for s in o:
        x, y = K[s].dropna() * 36500, B[s].dropna() * 36500
        if len(x) < 60: continue
        T[s] = {'volum_usd': vol[s], 'zile': len(x), 'kraken_media': round(float(x.mean()), 1), 'binance_media': round(float(y.mean()), 1), 'kraken_mediana': round(float(x.median()), 1), 'binance_mediana': round(float(y.median()), 1), 'diferenta_medie': round(float(x.mean() - y.mean()), 1), 'corelatie_sapt': round(float(wk[s].corr(wb[s])), 2)}
    t = pd.DataFrame(T).T; t['treapta'] = pd.cut(np.arange(len(t)), [-1, 4, 19, 39, 79, 1000], labels=['1-5', '6-20', '21-40', '41-80', 'peste 80']).astype(str); tr = t.groupby('treapta')[['kraken_media', 'binance_media', 'kraken_mediana', 'binance_mediana', 'diferenta_medie']].median().astype(float).round(1)
    dif = t.diferenta_medie.astype(float); R = {'perioada': [str(z[0].date()), str(z[-1].date())], 'monede': len(t), 'a_zi': a, 'a_an_pct': round(36500 * a, 1), 'b_brut': round(pan, 3), 'b': float(np.clip(pan, 0, 1)), 'b_zilnic': round(pz, 3), 'b_in_sectiune': round(ps, 3), 'corelatie_in_sectiune': round(cs, 3), 'corelatie_rang_monedă_saptamana': round(sp, 3),
        'mediana_kraken_an_pct': round(float(t.kraken_media.astype(float).median()), 1), 'mediana_binance_an_pct': round(float(t.binance_media.astype(float).median()), 1), 'monede_unde_kraken_e_mai_mic_pct': round(100 * float((dif < 0).mean())), 't_diferenta_pe_saptamani': round(nw_t((wk - wb).median(axis=1).dropna(), 4), 1), 'pe_trepte_de_volum': tr.T.to_dict()}
    return R, t
if __name__ == '__main__':
    sursa = sys.argv[1] if len(sys.argv) > 1 else 'finantare'; R, t = calcul(sursa); print(json.dumps(R, ensure_ascii=False, indent=0)); pd.set_option('display.width', 200); print(t.head(25).to_string())
    if sursa == 'finantare':
        json.dump(R, open(L + 'kraken_fata_de_binance.json', 'w'), ensure_ascii=False, indent=1); json.dump({**R, 'tabel_pct_pe_an': t.T.to_dict()}, open(V + 'kraken_fata_de_binance.json', 'w'), ensure_ascii=False, indent=1)
