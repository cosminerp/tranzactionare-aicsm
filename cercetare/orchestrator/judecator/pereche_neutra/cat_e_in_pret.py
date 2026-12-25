"""Q3, măsurat: ln(token/acțiune) la ziua t = - fi x suma dividendelor viitoare (D/P). fi = partea din dividend aflată deja în istoricul prețului spot. A doua cale: treapta raportului perpetuu / token la data ex (amândouă pe Kraken, aceeași clipă)."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from preturi_ajustate import *
Y, K, S = yahoo(), kraken(), spot('xstocks_zilnic.csv.gz'); dv = pd.read_csv(LP + 'dividende.csv', parse_dates=['ex']); X, Yv, G = [], [], []
def raport_spot(p):
    b = baza(p); y = Y['c'][b].dropna(); u = y[y.index.hour >= 20].groupby(y[y.index.hour >= 20].index.normalize()).last(); c = S['c'][p].where(S['n'][p] > 20); return (c.reindex(u.index) / u).dropna()
R = {}
for p in TOATE:
    b = baza(p); q = dv[dv.actiune == b]
    if b not in Y['c'] or b in ('SNDK', 'SOXL'): continue
    r = raport_spot(p); r = 1e4 * np.log(r[r.index >= '2026-01-17']); r = r[(r - r.rolling(15, center=True, min_periods=5).median()).abs() < 60]
    if len(r) < 25: continue
    x = pd.Series([float(q.pb[q.ex > t].sum()) for t in r.index], index=r.index); X.append(x.to_numpy()); Yv.append(r.to_numpy()); G += [p] * len(r)
    if x.max() > 0: R[p[3:-3]] = dict(fi=round(-float((x * r).sum() / (x * x).sum()), 2), rest_pb=round(float((r + float(-(x * r).sum() / (x * x).sum()) * x).median()), 1), zile=len(r), dividende_pb=round(float(x.max()), 1))
    else: R[p[3:-3]] = dict(fi=None, rest_pb=round(float(r.median()), 1), zile=len(r), dividende_pb=0)
print(pd.DataFrame(R).T.to_string()); g = np.array(G); m = g != 'PF_EWYUSD'; x, y = np.concatenate(X), np.concatenate(Yv); print('fi pe toate, fara EWY: %.3f' % -((x * y)[m].sum() / (x * x)[m].sum()))
k = K['c'].where(K['vol'] > 0).resample('D').last(); O = []
for _, e in pd.concat([dv, pd.DataFrame([dict(actiune='SKHY', ex=pd.Timestamp('2026-11-26'), D=np.nan, pret_ieri=np.nan, pb=189.9)])]).iterrows():
    p = next((q for q in TOATE if baza(q) == e.actiune), None)
    if p is None or e.ex < pd.Timestamp('2026-06-01'): continue
    r = 1e4 * np.log((k[p] / S['c'][p].where(S['n'][p] > 5)).dropna()); a, b_ = r[(r.index < e.ex) & (r.index >= e.ex - pd.Timedelta(days=12))], r[(r.index >= e.ex) & (r.index < e.ex + pd.Timedelta(days=12))]
    if len(a) > 3 and len(b_) > 2: O.append((p[3:-3], str(e.ex.date()), round(e.pb, 1), round(a.median(), 1), round(b_.median(), 1), round(a.median() - b_.median(), 1), round((a.median() - b_.median()) / e.pb, 2)))
T = pd.DataFrame(O, columns=['pf', 'ex', 'D/P pb', 'perp/token inainte', 'dupa', 'treapta', 'treapta/(D/P)']); print(T.to_string()); u = T[(T['D/P pb'] < 500) & (T.pf != 'SKHY')]; print('treapta pe toate: %.2f din D/P' % (float((u.treapta * u['D/P pb']).sum() / (u['D/P pb'] ** 2).sum())))
z = (k['PF_SKHYUSD'] / S['c']['PF_SKHYUSD'])['2026-11-14':'2026-12-05']; print('SKHY perp/token pb', (1e4 * (z - 1)).round(0).to_dict()); print('SKHY pret', S['c']['PF_SKHYUSD']['2026-11-23':'2026-11-30'].to_dict())
