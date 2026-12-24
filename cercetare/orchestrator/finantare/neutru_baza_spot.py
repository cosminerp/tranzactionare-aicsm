"""Punctul 1: cât se depărtează perpetuul de spotul xStock (bază = perpetuu / spot - 1, pb), zilnic pe tot anul și orar pe ultimele ~700 de ore; pe sesiuni și la mișcări mari."""
from neutru_date import *
Z = zilnic(); H = orar(); sp = spread_spot(); R = {'zilnic': {}, 'orar': {}}
lich = (Z['sv'].rolling(30, min_periods=20).median().shift(1) >= 5e4) & (Z['pv'].rolling(30, min_periods=20).median().shift(1) >= 1e5); b = ((Z['pc'] / Z['sc'] - 1) * 1e4).where((Z['sn'] > 0))
for pf in PERECHI:
    x = b[pf][lich[pf]].dropna(); u = b[pf].tail(90).dropna()
    if len(x) < 20: continue
    R['zilnic'][pf] = {'zile_lichide': len(x), 'mediana': round(x.median(), 1), 'p05': round(x.quantile(.05), 1), 'p95': round(x.quantile(.95), 1), 'min': round(x.min(), 1), 'max': round(x.max(), 1), 'raport_pret_median': round(float((Z['pc'][pf] / Z['sc'][pf]).median()), 4), 'spread_spot_pb': round(sp[pf], 2)}
print(pd.DataFrame(R['zilnic']).T.to_string())
t = H['z']; ny = t.tz_localize('UTC').tz_convert('America/New_York') + pd.Timedelta(hours=1); m = ny.hour * 60 + ny.minute; wd = ny.dayofweek; ses = np.where(((wd == 5) | (wd == 6) | ((wd == 4) & (ny.hour >= 20)) | ((wd == 6) & (ny.hour < 20))), 'weekend', np.where((m > 9 * 60 + 30) & (m <= 16 * 60), 'bursa deschisă', np.where((m >= 4 * 60) & (m <= 20 * 60), 'înainte/după bursă', 'noapte')))
sarb = {'2026-11-26', '2026-12-24', '2026-12-25'}; ses = np.where([str(d.date()) in sarb for d in ny], 'sărbătoare', ses)
bh = ((H['pc'] / H['sc'] - 1) * 1e4); ok = [p for p in PERECHI if sp[p] <= 20 and H['sn'][p].gt(0).mean() > .45]; bh = bh[ok]; proaspat = H['sn'][ok].rolling(2, min_periods=1).sum() > 0; bh = bh.where(proaspat)
for s in ('bursa deschisă', 'înainte/după bursă', 'noapte', 'weekend', 'sărbătoare'):
    x = bh[ses == s].stack().dropna(); 
    if len(x): R['orar'][s] = {'ore': int((ses == s).sum()), 'mediana_abs_pb': round(x.abs().median(), 1), 'p95_abs': round(x.abs().quantile(.95), 1), 'p99_abs': round(x.abs().quantile(.99), 1), 'max_abs': round(x.abs().max(), 1), 'mediana': round(x.median(), 1)}
print(pd.DataFrame(R['orar']).T.to_string())
rs = H['pc'][ok].pct_change().abs(); big = rs > .02; x = bh.where(big).stack().dropna(); y = bh.where(rs <= .005).stack().dropna(); R['miscari_mari'] = {'ore_cu_miscare_peste_2pct': len(x), 'baza_abs_mediana_pb': round(x.abs().median(), 1), 'p95': round(x.abs().quantile(.95), 1), 'max': round(x.abs().max(), 1), 'ore_linistite_mediana_abs': round(y.abs().median(), 1)}; print(R['miscari_mari'])
w = bh.stack().dropna(); w = w[w.abs() > 100]; R['ore_cu_baza_peste_1pct'] = {'numar': len(w), 'pe_piata': w.groupby(level=1).size().to_dict()}; print('ore cu baza peste 1%:', R['ore_cu_baza_peste_1pct'], 'din', int(bh.notna().sum().sum()))
dz = b.where(lich).stack().dropna(); q = dz[dz.abs() > 200]; print('zile cu baza la închidere peste 2%:', len(q), 'din', len(dz)); print(q.round(0).tail(25).to_dict())
# cea mai mare urcare a perpetuului într-o zi și într-o oră (pentru marjă), pe tot anul, numai piețe lichide
up = (Z['ph'] / Z['pc'].shift(1) - 1).where(lich); upc = (Z['pc'] / Z['pc'].shift(1) - 1).where(lich); R['urcari'] = {'max_zi_varf_pct': {k: round(100 * float(v), 1) for k, v in up.max().dropna().sort_values(ascending=False).head(8).items()}, 'max_zi_inchidere_pct': {k: round(100 * float(v), 1) for k, v in upc.max().dropna().sort_values(ascending=False).head(8).items()}, 'max_zi_media_tuturor_pct': round(100 * float(upc.mean(axis=1).max()), 1)}; print(R['urcari'])
json.dump(R, open(L + 'neutru_baza_spot.json', 'w'), ensure_ascii=False, indent=1)
