"""Partea 3, verificare: neutrul pe acțiuni tokenizate marcat zilnic cu acțiunea REALĂ (Yahoo orar) la ora 16:00 New York, nu numai cu finanțarea adunată.
Întrebarea: finanțarea încasată se pierde înapoi prin bază (perpetuul care urcă față de acțiune)? Fără alegere: aceeași regulă fixă din protocol, aceleași piețe."""
from neutru import *
T = pd.read_csv(D + 'actiuni_orar_yahoo.csv.gz', usecols=['simbol', 'ts', 'o']); T['t'] = pd.to_datetime(T.ts, unit='s'); T = T[(T.t < TAIERE) & (T.t >= '2025-12-15')]
H = panou('kraken_orar.csv.gz', ['o'])['o'].astype('float64'); H = H[H.index < TAIERE]; tk = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'category'}); tk['ts'] = pd.to_datetime(tk.ts, utc=True).dt.tz_localize(None); HF = tk[tk.ts < TAIERE].pivot(index='ts', columns='simbol', values='rata_relativa')
J = json.load(open(L + 'neutru.json')); X = [s for s, r in J['piete'].items() if r['clasa'] == 'xstock' and r['volum_usd'] >= 1e5]; R = {}; ZB = {}
for pf in X:
    a = moneda(pf)[:-1]; x = T[T.simbol == a]
    if not len(x): print('fara actiune:', pf); continue
    ny = x.t.dt.tz_localize('UTC').dt.tz_convert('America/New_York'); x = x[(ny.dt.hour == 16) & (ny.dt.minute == 0)].set_index('t').o; x = x[~x.index.duplicated()]
    d = pd.DataFrame({'s': x, 'p': H[pf].reindex(x.index)}).dropna(); d = d[d.index >= H[pf].first_valid_index() + pd.Timedelta(days=30)]
    if len(d) < 30: print('prea putin:', pf, len(d)); continue
    cf = HF[pf].fillna(0).cumsum(); f = cf.reindex(d.index, method='ffill').diff().fillna(0); bz = (d.p / d.s - 1) * 1e4; tot = d.s.pct_change().fillna(0) - d.p.pct_change().fillna(0) + f; e = tot.abs() > .05
    y = tot.tail(125); an = 252; R[pf] = {'zile_bursa': len(d), 'baza_mediana_pb': round(float(bz.median()), 1), 'baza_p05_p95_pb': [round(float(bz.quantile(.05)), 1), round(float(bz.quantile(.95)), 1)], 'ultimele_6_luni_an_pct': {'finantare': round(100 * float(f.tail(125).mean()) * an, 1), 'baza': round(100 * float((tot - f).tail(125).mean()) * an, 1), 'total': round(100 * float(y.mean()) * an, 1), 'vol': round(100 * float(y.std()) * an ** .5, 1)}, 'cea_mai_rea_saptamana_pct': round(100 * float(y.rolling(5).sum().min()), 2), 'beta_fata_de_actiune': round(float(np.polyfit(d.s.pct_change().fillna(0).tail(125), y, 1)[0]), 3)}
    ZB[pf] = tot; print(pf, R[pf])
# regula fixă, cu baza marcată: aceleași intrări și ieșiri ca în neutru.py
F = finantare_kraken(); u = F.index[-1]; an_ = F.loc[u - pd.Timedelta(days=364):]; out = {}
for fel in ('asteptare', 'imediat'):
    P, Z = {}, {}
    for s in ZB:
        x = an_[s].dropna(); p, c = regula(x, cost_dus_intors(s, fel, 'xstock')); g = ZB[s].copy(); g.index = g.index.floor('D'); p0 = p.reindex(g.index).fillna(0); P[s] = p0; Z[s] = p0 * g - c.reindex(g.index, fill_value=0) - 0; Z[s] = Z[s].sub(c[~c.index.isin(g.index)].groupby(lambda t: g.index[min(np.searchsorted(g.index, t), len(g) - 1)]).sum(), fill_value=0)
    P, Z = pd.DataFrame(P).fillna(0), pd.DataFrame(Z).fillna(0); n = P.sum(axis=1); r = Z.sum(axis=1) / n.clip(lower=5) / (1 + MARJA); r = r[r.index >= '2026-04-01']; c = r.cumsum()
    out[fel] = {'din': str(r.index[0].date()), 'zile_bursa': len(r), 'net_pe_capital_an_pct': round(100 * float(r.mean()) * 252, 1), 'vol_an_pct': round(100 * float(r.std()) * 252 ** .5, 1), 't': round(nw_t(r, 5), 2), 'scadere_max_pct': round(100 * float((c.cummax().clip(lower=0) - c).max()), 2), 'pe_luni_pct': {k.strftime('%y-%m'): round(100 * float(v), 2) for k, v in r.resample('ME').sum().items()}, 'pozitii_medii': round(float(n[r.index].mean()), 1)}
    print(fel, out[fel])
json.dump({'pe_piata': R, 'regula_cu_baza': out}, open(L + 'neutru_baza.json', 'w'), ensure_ascii=False, indent=1)
