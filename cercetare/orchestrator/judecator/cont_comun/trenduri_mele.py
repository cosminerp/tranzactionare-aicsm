"""Reproducere cu cod propriu a celor doua fluxuri de trend, din fisierele brute. Saptamana = joi 00:00 -> joi 00:00 UTC; decizie joi, executie la deschiderea de joi, pozitia creste cu pretul pana joia viitoare."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); from motorul_meu import *; import time
t0 = time.time(); LC = '/home/claude/orch/s_judecator/lucru/cont/'; import os; os.makedirs(LC, exist_ok=True); FX = '/home/claude/orch/comun/fluxuri/'
s = pd.read_csv(D + 'zilnic.csv.gz', usecols=['simbol', 'ts', 'o', 'c', 'vol_usd'], dtype={'simbol': 'category'}); s['zi'] = pd.to_datetime(s.ts, unit='ms').astype('datetime64[ns]'); s = s[(s.zi < TAIERE) & (s.vol_usd > 0)]; T = pd.date_range(s.zi.min(), '2026-12-23'); sp_ = lambda c: s.pivot(index='zi', columns='simbol', values=c).reindex(T); BO, BC, BV = sp_('o'), sp_('c'), sp_('vol_usd')
z = (T - pd.Timestamp('1970-01-01')).days.to_numpy(); joi = z % 7 == 0; K = pd.read_pickle(L + 'kraken.pkl'); kz = lambda c: K[c].reindex(T); KO, KC = kz('k_o'), kz('k_c'); KU = kz('k_vol') * KC; q = pd.read_pickle(L + 'spread.pkl'); mid = (q['bid'] + q['ask']) / 2; sp = (q['ask'] - q['bid']) / mid * 1e4; sp = sp.where((sp >= 0) & (sp < 2000)).rolling(30, min_periods=5).median().shift(1); sp = sp.reindex(pd.date_range('2022-03-23', '2026-12-23')).ffill(limit=30).bfill(); SP = sp.reindex(index=T, columns=KC.columns); SP = SP.T.fillna(SP.median(axis=1)).T.fillna(7.8); FK = pd.read_csv(D + 'finantare_zilnica_kraken.csv.gz', index_col=0, parse_dates=True).reindex(index=T, columns=KC.columns).fillna(0.)
def saptamani(c, v):                                                                        # {inceputul saptamanii (zi epoca): (inchidere, volum)} din barele zilnice
    ok = c.notna().to_numpy(); w = z[ok] // 7 * 7; cc, vv = c.to_numpy()[ok], v.to_numpy()[ok]; o = {}
    for a, x, y in zip(w, cc, vv): o[a] = (x, o.get(a, (0, 0.))[1] + (0. if y != y else y))
    return o
def semnal(b, t, istoric=26):                                                               # t = inceputul saptamanii incheiate
    if t not in b or sum(x <= t for x in b) < istoric: return None
    r = [b[t - 7 * k][0] / b[t - 7 * (k + 1)][0] - 1 for k in range(12) if t - 7 * k in b and t - 7 * (k + 1) in b]
    if len(r) < 10: return None
    sd = np.std(r); v = np.median([b[t - 7 * k][1] if t - 7 * k in b else 0. for k in range(8)]); y = [b[t][0] / b[t - 7 * k][0] if t - 7 * k in b else None for k in (2, 4, 8, 16)]
    if y[3] is None: return v, sd, 0.
    y = [x for x in y if x]; return v, sd, sum(int(x > 1) - int(x < 1) for x in y) / len(y)
def motor(TI, O_, C_, cost, fin, dela):
    """TI = {zi de joi: {coloana: pondere}}"""
    col = {c: i for i, c in enumerate(O_.columns)}; o, c = O_.to_numpy(), C_.to_numpy(); n, m = o.shape; urm = np.vstack([o[1:], np.full((1, m), np.nan)]); urm = np.where(np.isfinite(urm), urm, c); r = np.nan_to_num(urm / o - 1); w = np.zeros(m); R = []; are = np.isfinite(o)
    for d in range(T.get_loc(pd.Timestamp(dela)), n):
        nou = w
        if joi[d]:
            nou = np.zeros(m)
            for k, x in TI.get(d, {}).items(): nou[col[k]] = x
        nou = np.where(are[d], nou, 0.); tr = np.abs(nou - w); R.append((T[d], (nou * r[d]).sum(), (tr * cost[d]).sum(), -(nou * fin[d]).sum(), np.abs(nou).sum(), tr.sum())); w = nou * (1 + r[d])
    f = pd.DataFrame(R, columns=['zi', 'brut', 'cost', 'finantare', 'expunere', 'rotatie']).set_index('zi'); f['net'] = f.brut - f.cost + f.finantare; return f
def cmp(n, f):
    e = pd.read_csv(FX + n + '.csv', index_col=0, parse_dates=True); x = pd.concat([f.net, e.net], axis=1, keys=['eu', 'el']).dropna(); x = x[x.el.ne(0).cummax()]; print(f'{n}: corelatie {x.corr().iloc[0,1]:.4f} | eu {masura(x.eu)} | el {masura(x.el)} | brut {36500*f.brut[x.index].mean():.1f}/{36500*e.brut[x.index].mean():.1f} cost {36500*f.cost[x.index].mean():.1f}/{36500*e.cost[x.index].mean():.1f} fin {36500*f.finantare[x.index].mean():.1f}/{36500*e.finantare[x.index].mean():.1f}')
# 1) BTC/ETH: pret Binance spot (istorie lunga), cost si finantare Kraken
SB = {c: saptamani(BC[c], BV[c]) for c in ('BTCUSDT', 'ETHUSDT')}; TI = {}
for d in np.flatnonzero(joi):
    x = {}
    for c in SB:
        g = semnal(SB[c], z[d] - 7)
        if g and g[1] > 0: x[c] = g[2] * min(1, .10 / g[1]) / 2
    TI[d] = x
co = np.tile([(6 + .16 / 2) / 1e4, (6 + .55 / 2) / 1e4], (len(T), 1)); fi = np.stack([FK['PF_XBTUSD'], FK['PF_ETHUSD']], 1); f1 = motor(TI, BO[list(SB)], BC[list(SB)], co, fi, '2018-02-15'); cmp('trend_btc_eth', f1)
# aceeasi regula cu preturile perpetuelor Kraken (din 2022)
KK = ['PF_XBTUSD', 'PF_ETHUSD']; f1k = motor({d: {k: x[c] for c, k in zip(SB, KK) if c in x} for d, x in TI.items()}, KO[KK], KC[KK], co, fi, '2022-03-24'); print('   la preturile Kraken, din 07.2022:', masura(f1k.net['2022-07-13':]), '| Binance:', masura(f1.net['2022-07-13':]))
# 2) trend saptamanal pe contractele Kraken de atunci
med = KU.rolling(30, min_periods=20).median(); lich = (KC.notna() & KO.notna() & (med >= 5e4) & (SP <= 60)).to_numpy(); mon = {k: {'XBT': 'BTC', 'XDG': 'DOGE'}.get(k[3:-3], k[3:-3]) for k in KC.columns}; nemon = STABILE | ALTELE | set("XCU XPT XPD XALLOY OIL MU SNDK HOOD COIN MSTR CRCL SPCX META MSFT AMZN GOOGL NFLX AMD PLTR AVGO INTC ORCL US100 US500 GLD SLV EWY EWJ EWT EWZ IWM QQQX SPYX".split()); bin_ = {}
for c in BC.columns:
    m = c[:-4]
    for p in ('1000000', '10000', '1000', '1M'):
        if m.startswith(p) and len(m) > len(p) + 1: m = m[len(p):]; break
    bin_.setdefault(m, []).append(c)
SW = {}; bc = {c: BC[c].to_numpy() for c in BC.columns}; kc = {k: KC[k].to_numpy() for k in KC.columns}; TI2 = {}; np_ = []
def sap(tip, k):
    if (tip, k) not in SW: SW[tip, k] = saptamani(BC[k], BV[k]) if tip == 'b' else saptamani(KC[k], KU[k])
    return SW[tip, k]
for d in np.flatnonzero(joi):
    if T[d] < pd.Timestamp('2022-03-31'): continue
    S = []
    for j in np.flatnonzero(lich[d - 1]):
        k = KC.columns[j]
        if mon[k] in nemon or mon[k].endswith('X') and mon[k][:-1] in nemon | set('AAPL NVDA TSLA GOOGL AMZN META MSFT SPY QQQ GLD MSTR COIN HOOD CRCL SPC NFLX AMD PLTR AVGO TQQQ SLV IWM VTI TBLL OPENAI ANT'.split()): continue
        v = [c for c in bin_.get(mon[k], []) if np.isfinite(bc[c][d - 1]) and min(abs(np.log(kc[k][d - 1] / bc[c][d - 1] / 10. ** p)) for p in (-6, -3, 0, 3, 6)) < .05]; g = semnal(sap('b', v[0]) if v else sap('k', k), z[d] - 7)
        if g and g[0] >= 5e5 and g[1] > 0: S.append((g[0], k, g[1], g[2]))
    S = sorted(S, reverse=True)[:40]; np_.append(len(S)); TI2[d] = {k: tr * min(1., .10 / sd) / len(S) for _, k, sd, tr in S} if len(S) >= 5 else {}
f2 = motor(TI2, KO, KC, ((6 + SP.clip(0, 400) / 2) / 1e4).to_numpy(), FK.to_numpy(), '2022-03-31'); cmp('trend_saptamanal_kraken', f2); print('piete medii', np.mean(np_)); pd.to_pickle({'btc_eth': f1, 'btc_eth_kraken': f1k, 'sapt_kraken': f2}, LC + 'trenduri.pkl'); print('timp', round(time.time() - t0, 1))
