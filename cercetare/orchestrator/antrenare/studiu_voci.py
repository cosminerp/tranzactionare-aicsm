"""P2: vocile din tabelul `predictions`. Protocol: protocol.json, sectiunea P2_voci."""
import json, sqlite3, sys
import numpy as np, pandas as pd
from scipy.stats import norm
from studiu_zilnic import nw_t
H = 3_600_000; LIM = pd.Timestamp('2026-12-24').value // 10**6; DB = '/home/claude/orch/date/extras.db'

def incarca():
    c = sqlite3.connect(f'file:{DB}?mode=ro&immutable=1', uri=True)
    p = pd.read_sql("SELECT ts, symbol, voice, horizon, signal, realized FROM predictions WHERE realized IS NOT NULL ORDER BY " + ("id" if any(r[1] == 'id' for r in c.execute("PRAGMA table_info(predictions)")) else "ts"), c)
    p = p.drop_duplicates(['ts', 'symbol', 'voice', 'horizon']); p = p[p.ts + (p.horizon + 1) * H <= LIM]
    k = pd.read_sql("SELECT symbol, ts, c, v FROM candles WHERE ts < ?", c, params=(LIM,)); C = k.pivot(index='ts', columns='symbol', values='c'); C = C.reindex(np.arange(C.index.min(), C.index.max() + H, H))
    U = (k.assign(u=k.c * k.v).pivot(index='ts', columns='symbol', values='u').reindex(C.index)).rolling(24, min_periods=12).sum()
    M = None
    try:
        q = pd.read_sql("SELECT symbol, ts, (bid+ask)/2 AS m FROM spread_istoric WHERE bid>0 AND ask>=bid AND (ask-bid)<0.05*bid", c); M = q.pivot_table(index='ts', columns='symbol', values='m', aggfunc='last')
    except Exception as e: print('fara mijloc:', e)
    return p, C, U, M

def pe_moment(p, col):
    """un rand pe (voce, orizont, ts): corelatie, nimerit, net dupa semn, net 20/20"""
    d = p[p[col].notna() & (p[col] != 0) & (p.signal != 0)]; o = []
    for (v, h, t), g in d.groupby(['voice', 'horizon', 'ts'], sort=False):
        if len(g) < 20: continue
        s, r = g.signal.to_numpy(), g[col].to_numpy(); a = np.argsort(-g.usd.to_numpy()); cost = np.full(len(g), 36e-4); cost[a[:5]] = 21e-4; fin = .10 * h / 8760
        rr = np.expm1(r); semn = np.sign(s); net = semn * rr - cost - fin * (semn > 0); x = [t, v, h, len(g), np.nan, (semn == np.sign(r)).mean(), (semn > 0).mean(), (semn * rr).mean() * 1e4, net.mean() * 1e4, np.nan, np.nan]
        if len(np.unique(s)) > 4:
            a, b = pd.Series(s).rank().to_numpy(), pd.Series(r).rank().to_numpy(); x[4] = np.corrcoef(a, b)[0, 1]
            q = max(int(.2 * len(g)), 1); i = np.argsort(s, kind='stable'); L, S = i[-q:], i[:q]; x[9] = (rr[L].mean() - rr[S].mean()) / 2 * 1e4; x[10] = x[9] - (cost[L].mean() + cost[S].mean() + fin) / 2 * 1e4
        o.append(x)
    return pd.DataFrame(o, columns=['ts', 'voce', 'h', 'n', 'ic', 'nimerit', 'pct_long', 'brut_semn', 'net_semn', 'brut_20', 'net_20'])

def pe_zile(m):
    z = m.assign(zi=m.ts // (24 * H)).groupby('zi')[['ic', 'nimerit', 'pct_long', 'brut_semn', 'net_semn', 'brut_20', 'net_20']].mean(); return z

def masuri(z):
    f = lambda c: (round(float(z[c].mean()), 4), round(nw_t(z[c].dropna(), 3), 2) if z[c].notna().sum() > 5 else None); return {c: f(c) for c in ('ic', 'nimerit', 'net_semn', 'brut_20', 'net_20')} | {'zile': len(z)}

if __name__ == '__main__':
    p, C, U, M = incarca(); print(len(p), p.voice.value_counts().to_dict(), p.horizon.unique(), pd.to_datetime([p.ts.min(), p.ts.max()], unit='ms'), p.symbol.nunique())
    def la(T, dt):
        k = pd.MultiIndex.from_arrays([p.ts.to_numpy() + dt, p.symbol.to_numpy()]); s = T.stack(); return s.reindex(k).to_numpy()
    p['usd'] = la(U, 0); hh = p.horizon.to_numpy() * H; p['r1'] = np.log(la(C, hh + H) / la(C, H)); p['mij'] = np.nan
    if M is not None: p['mij'] = np.log(la(M, hh) / la(M, 0))
    toate = pe_moment(p.assign(usd=p.usd.fillna(0)), 'realized'); b = p[p.usd >= 250_000]; lic = pe_moment(b, 'realized'); r1 = pe_moment(b, 'r1'); mj = pe_moment(b, 'mij')
    zile = np.sort(lic.ts.unique() // (24 * H)); zile = np.unique(zile); jum = zile[len(zile) // 2]; t1, t2 = zile[len(zile) // 3], zile[2 * len(zile) // 3]; rez, pv = {}, {}
    for (v, h), m in lic.groupby(['voce', 'h']):
        z = pe_zile(m)
        if len(z) < 8: rez[f'{v}|{h}'] = dict(zile=len(z), stare='prea putine zile'); continue
        x = masuri(z); x['momente'] = len(m); x['piete'] = round(float(m.n.mean())); x['pct_long'] = round(float(m.pct_long.mean()), 3)
        for nume, q in (('toate_pietele', toate), ('mutat_1_bara', r1), ('pe_mijloc', mj)):
            qq = q[(q.voce == v) & (q.h == h)]; x[nume] = {k: w for k, w in masuri(pe_zile(qq)).items() if k in ('ic', 'nimerit', 'net_20', 'zile')} if len(qq) > 50 else None
        a, c = z[z.index < t1].ic.dropna(), z[z.index >= t2].ic.dropna()
        if len(a) > 4 and len(c) > 4:
            d = c.mean() - a.mean(); se = np.hypot(a.mean() / nw_t(a, 2), c.mean() / nw_t(c, 2)); zz = z.ic.dropna(); b_ = np.polyfit(zz.index - zz.index.min(), zz, 1)[0]
            x['invatare'] = dict(prima_treime=round(a.mean(), 4), ultima_treime=round(c.mean(), 4), dif=round(d, 4), t=round(d / se, 2), panta_pe_30_zile=round(30 * b_, 4), nimerit_prima=round(z[z.index < t1].nimerit.mean(), 4), nimerit_ultima=round(z[z.index >= t2].nimerit.mean(), 4), invata=bool(d / se >= 2 and c.mean() > 0))
        A, B = z[z.index < jum], z[z.index >= jum]; ma, mb = masuri(A), masuri(B); ta = ma['ic'][1]
        dec = 'fara ordine intre piete' if ta is None or not np.isfinite(ta) else 'inverseaza' if ta <= -2 else 'opreste' if ta < 2 or ma['net_20'][0] <= 0 else 'pastreaza'
        x['jumatatea_1'], x['jumatatea_2'], x['decizie_din_prima'] = ma, mb, dec
        if mb['ic'][1] is not None and np.isfinite(mb['ic'][1]):
            cost = B.brut_20.mean() - B.net_20.mean(); x['inversat_a_doua'] = dict(ic=-mb['ic'][0], t=-mb['ic'][1], net_20=round(-B.brut_20.mean() - cost, 2)); pv[f'{v}|{h}'] = 1 - norm.cdf(abs(mb['ic'][1]))
            x['confirmat'] = bool(dec == 'inverseaza' and -mb['ic'][1] >= 2 and x['inversat_a_doua']['net_20'] > 0) if dec == 'inverseaza' else bool(mb['ic'][1] >= 2 and mb['net_20'][0] > 0) if dec == 'pastreaza' else bool(not (mb['ic'][1] >= 2 and mb['net_20'][0] > 0))
        rez[f'{v}|{h}'] = x
    o = sorted(pv, key=pv.get); 
    for i, k in enumerate(o): rez[k]['p_holm_a_doua'] = round(min(1, 2 * pv[k] * (len(o) - i)), 4)
    lic.to_csv('../lucru/voci_momente.csv', index=False); json.dump(dict(jumatate=str(pd.to_datetime(jum * 24 * H, unit='ms').date()), zile=len(zile), voci=rez), open('../lucru/rezultat_voci.json', 'w'), indent=1, default=float)
    print('zile', len(zile), 'jumatate', pd.to_datetime(jum * 24 * H, unit='ms')); print(f"{'voce':22}{'zile':>5}{'IC':>8}{'t':>6}{'nim%':>7}{'netsemn':>9}{'net20':>8}{'t':>6}{'IC+1b':>8}{'ICmij':>8}{'t1/3':>8}{'t3/3':>8}{'tinv':>6} {'decizie':12}{'IC2':>8}{'t2':>6}{'net2':>7} conf")
    for k, x in rez.items():
        if 'ic' not in x: print(k, x); continue
        g = lambda d, *a: (d or {}).get(a[0]) if len(a) == 1 else ((d or {}).get(a[0]) or [None]*2)[a[1]]; f = lambda v: '' if v is None or v != v else (f'{v:.3f}' if abs(v) < 1 else f'{v:.1f}')
        print(f"{k:22}{x['zile']:>5}" + ''.join(f'{f(v):>8}' for v in (x['ic'][0], x['ic'][1], x['nimerit'][0], x['net_semn'][0], x['net_20'][0], x['net_20'][1], g(x['mutat_1_bara'], 'ic', 0), g(x['pe_mijloc'], 'ic', 0), g(x.get('invatare'), 'prima_treime'), g(x.get('invatare'), 'ultima_treime'), g(x.get('invatare'), 't'))) + f"  {x['decizie_din_prima'][:11]:12}" + ''.join(f'{f(v):>8}' for v in (x['jumatatea_2']['ic'][0], x['jumatatea_2']['ic'][1], x['jumatatea_2']['net_20'][0])), x.get('confirmat'))
