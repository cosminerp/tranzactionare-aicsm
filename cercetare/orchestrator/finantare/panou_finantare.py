"""Costul real de ținere pe Kraken, zi cu zi, pentru toate sursele. finantare_tinere() -> DataFrame zi UTC × PF_ = fracția din valoare plătită de LONG în ziua d (negativ = LONG încasează, SHORT plătește).
Câștigul din finanțare al unei poziții n (fracție din capital) în ziua d = -n × valoarea. Din 17.12.2025: rata Kraken reală. Înainte: finanțarea Binance a aceleiași monede + diferența medie Kraken - Binance a treptei de volum
(măsurată pe ultimul an; că era la fel înainte e o PRESUPUNERE). Fără perpetuu Binance: media Kraken a treptei."""
from baza import *
TREPTE = (5, 20, 40, 80, 10**9)
def finantare_tinere():
    f = V + 'finantare_zilnica_kraken.csv.gz'; t = pd.read_csv(f, index_col=0, parse_dates=True); return t
def construieste():
    K = kraken_zilnic(['c', 'vol']); S = list(K['c'].columns); z = pd.date_range(K['c'].index[0], K['c'].index[-1]); c = K['c'].reindex(z); v = (K['vol'].reindex(z) * c).astype('float64'); med = v.fillna(0).rolling(30, min_periods=5).median().shift(1).where(c.notna()); rg = med.rank(axis=1, ascending=False).to_numpy(); tr = np.digitize(np.nan_to_num(rg, nan=60.), [5.5, 20.5, 40.5, 80.5])
    FK = finantare_kraken().reindex(index=z, columns=S).astype('float64'); FB = finantare_binance(); bin_ = {moneda(s): s for s in e_cripto_binance()}; B = pd.DataFrame({s: FB[bin_[moneda(s)]] if moneda(s) in bin_ else np.nan for s in S}).reindex(z).astype('float64'); k, b = FK.to_numpy(), B.to_numpy(); q = lambda x: np.clip(x, -.004, .004)          # tăiere la ±146% pe an, ca o monedă în criză să nu mute media treptei
    dif = {i: float(np.nanmean((q(k) - q(b))[(tr == i) & ~np.isnan(k) & ~np.isnan(b)])) for i in range(5)}; niv = {i: float(np.nanmean(q(k)[(tr == i) & ~np.isnan(k)])) for i in range(5)}; D_, N_ = np.vectorize(dif.get)(tr), np.vectorize(niv.get)(tr)
    est = np.where(np.isnan(b), N_, b + D_); o = np.where(np.isnan(k), est, k); o[c.isna().to_numpy()] = np.nan; R = pd.DataFrame(o, index=z, columns=S); R.index.name = 'zi'; m = ~np.isnan(k) & ~np.isnan(b); e = (q(est) - q(k))[m]
    print('diferenta medie Kraken - Binance pe trepte, % pe an:', {n: round(36500 * dif[i], 1) for i, n in enumerate(('1-5', '6-20', '21-40', '41-80', 'peste 80'))}); print('media Kraken pe trepte, % pe an:', {n: round(36500 * niv[i], 1) for i, n in enumerate(('1-5', '6-20', '21-40', '41-80', 'peste 80'))}); print('verificare pe anul comun: eroare medie', round(36500 * float(e.mean()), 2), '% pe an'); return R
if __name__ == '__main__':
    R = construieste(); R.astype('float32').to_csv(V + 'finantare_zilnica_kraken.csv.gz', float_format='%.6g'); print(R.shape, round(os.path.getsize(V + 'finantare_zilnica_kraken.csv.gz') / 1e6, 1), 'MB'); x = finantare_tinere(); print('citire:', x.shape, x.index[0].date(), x.index[-1].date()); m = 36500 * x.median(axis=1); print('moneda mediana, % pe an platit de LONG:', m.groupby(m.index.year).mean().round(1).to_dict())
