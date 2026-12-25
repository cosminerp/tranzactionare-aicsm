"""Q0, Q1, Q4. Perechea neutră refăcută de mine din fișierele brute, pe unități: q unități token LONG, q unități perpetuu SHORT; finanțarea în USD pe unitate (rata absolută), nu procent x preț mediu. Cont 1 (capital constant). Hotărâri la 00:00 UTC numai din zile încheiate; execuție la deschiderea zilei."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from preturi_ajustate import *; from plati_in_finantare import finantare
AMP = {'PF_SNDKUSD': (pd.Timestamp('2026-11-20'), 8.)}                       # împărțirea 8:1: perpetuul e în unități vechi până atunci
def date_brute():
    z = pd.date_range('2025-12-18', '2026-12-23'); S = spot('xstocks_zilnic.csv.gz'); t = pd.concat([x[x.simbol.isin(TOATE)] for x in [pd.read_csv(D + 'kraken_zilnic.csv.gz')]]); t['t'] = pd.to_datetime(t.ts, unit='ms'); t = t[t.t < TAIERE]; K = {k: t.pivot_table(index='t', columns='simbol', values=k, aggfunc='last') for k in ('o', 'c', 'vol')}; F = finantare(); r = lambda x: x.reindex(index=z, columns=TOATE).astype(float)
    n = F['rata'].resample('D').count(); fa, fr = F['rata'].copy(), F['rata_relativa']
    po, pc, pu = r(K['o']), r(K['c']), r(K['vol'] * K['c'])
    for p, (d, k) in AMP.items():
        for x in (po, pc): m = (x.index < d) | ((x.index == d) & (x[p] > 300)); x.loc[m, p] /= k
        lim = K['c'][p][:d - pd.Timedelta(days=1)].iloc[-1] / 2; pret = (F['rata'][p] / F['rata_relativa'][p].where(F['rata_relativa'][p].abs() > 1e-7)); vechi = (pret > lim).where(pret.notna()).ffill().fillna(True).astype(bool) & (fa.index < d + pd.Timedelta(days=1)); fa.loc[vechi, p] /= k
    ok = lambda x: r(x.resample('D').sum().where(n >= 20))
    tk = json.load(open(D + 'xstocks_ticker.json'))['ticker']; ck = json.load(open(D + 'cost_kraken.json'))['piete']; ss, sp = {}, {}
    for p in TOATE: a, b = float(tk[SP[p]]['a'][0]), float(tk[SP[p]]['b'][0]); ss[p] = (a - b) / (a + b) * 2e4; sp[p] = (ck.get(p) or {}).get('spread_pb') or 20.
    return dict(z=z, so=r(S['o']), sc=r(S['c']), n=r(S['n']).fillna(0), su=r(S['vol'] * S['c']).fillna(0), po=po, pc=pc, pu=pu.fillna(0), fa=ok(fa), fr=ok(fr), ss=ss, sp=sp)
def evenimente(B):
    """(zi, piata, D în USD pe unitate, partea din D aflată deja în prețul spot, impozit). SKHY: treapta se vede pe 01.12 (95 pb net dintr-un dividend de 1,9%)."""
    dv = pd.read_csv(LP + 'dividende.csv', parse_dates=['ex']); E = []
    for _, e in dv.iterrows():
        p = next((q for q in TOATE if baza(q) == e.actiune), None)
        if p and e.ex >= pd.Timestamp('2026-01-17'): E.append((e.ex, p, float(e.D), .7))
    z = pd.Timestamp('2026-12-01'); E.append((z, 'PF_SKHYUSD', .0190 * float(B['pc']['PF_SKHYUSD'][z - pd.Timedelta(days=1)]), .5)); return E
def ruleaza(B, com_spot=8., marja=.25, parte=.35, plafon=.10, sp_mult=1., fmul=1., frane=True, div=None, fara=(), intarziere=0):
    """div = None (ca în studiu) sau 'A', 'B', 'C'. Întoarce zilnicul și pozițiile."""
    z = B['z']; so, sc, po, pc = (B[k].to_numpy() for k in ('so', 'sc', 'po', 'pc')); fa = B['fa'].fillna(0).to_numpy() * fmul; m = B['fr'] * fmul; m30 = 365 * m.rolling(30, min_periods=30).mean().shift(1 + intarziere).to_numpy(); m14 = 365 * m.rolling(14, min_periods=14).mean().shift(1 + intarziere).to_numpy()
    lich = ((B['su'].rolling(30, min_periods=30).median().shift(1) >= 5e4) & (B['pu'].rolling(30, min_periods=30).median().shift(1) >= 1e5) & B['sc'].shift(1).notna() & B['pc'].shift(1).notna()).to_numpy(); N = len(TOATE); cs = np.array([com_spot + sp_mult * B['ss'][p] / 2 for p in TOATE]) / 1e4; cp = np.array([5 + sp_mult * B['sp'][p] / 2 + 1 for p in TOATE]) / 1e4; larg = np.array([B['ss'][p] > 20 or p in fara for p in TOATE]); prag = .04 + 2 * (cs + cp) * 365 / 90
    ev = {}
    for d, p, x, fi in evenimente(B): ev.setdefault(d, []).append((TOATE.index(p), x, fi))
    q = np.zeros(N); us, up = np.full(N, np.nan), np.full(N, np.nan); stop = False; R, P, Q, J = [], [], [], []
    for t in range(31, len(z)):
        o1, o2 = np.where(np.isfinite(so[t]), so[t], us), np.where(np.isfinite(po[t]), po[t], up); g = np.nan_to_num(q * ((o1 - us) - (o2 - up))) if q.any() else np.zeros(N); tin = q > 0; elig = lich[t] & ~larg & np.isfinite(m30[t])
        vrea = np.where(tin, elig & (m30[t] >= .04), elig & (m30[t] > prag))
        if frane:
            x = np.nan_to_num(m14[t], nan=-1.); vrea = np.where(tin, vrea & (x >= 0), vrea & (x > .04))
            if tin.any() and np.nanmean(m14[t][tin]) < .04: stop = True
            elif stop and vrea.any() and np.nanmean(m14[t][elig & (m30[t] > prag)]) > .04: stop = False
            if stop: vrea[:] = False
        merge = B['n'].to_numpy()[t] > 0; tine = np.where(merge, vrea, tin).astype(bool); k = tine.sum(); w = min(plafon, parte / max(5, k)) / (1 + marja) if k else 0.; nou = q.copy()
        for i in np.flatnonzero(merge):
            if tine[i]:
                if not tin[i] or abs(q[i] * o1[i] / w - 1) > .30: nou[i] = w / o1[i]
            else: nou[i] = 0.
            if tine[i] != tin[i]: J.append((str(z[t].date()), TOATE[i][3:-3], 'intra' if tine[i] else 'iese'))
        cost = np.abs(nou - q) * (np.nan_to_num(o1) * cs + np.nan_to_num(o2) * cp); q = nou; c1, c2 = np.where(np.isfinite(sc[t]), sc[t], o1), np.where(np.isfinite(pc[t]), pc[t], o2); g = g + np.nan_to_num(q * ((c1 - o1) - (c2 - o2))); f = q * fa[t]; dd = np.zeros(N)
        if div:
            for i, x, fi in ev.get(z[t], []): dd[i] -= q[i] * {'A': x, 'B': (1 - (.3 if fi == .7 else .5)) * x, 'C': x + fi * x}[div]
        us, up = c1, c2; pl = g + f - cost + dd; R.append((g.sum(), f.sum(), cost.sum(), dd.sum(), pl.sum(), (q * np.nan_to_num(c1)).sum(), (q > 0).sum())); P.append(pl); Q.append(q * np.nan_to_num(c1))
    I = z[31:]; d = pd.DataFrame(R, index=I, columns=['baza', 'fin', 'cost', 'div', 'net', 'spot', 'perechi']); return d, pd.DataFrame(P, index=I, columns=TOATE), pd.DataFrame(Q, index=I, columns=TOATE), J
def nw(x, L=10):
    x = np.asarray(x, float); n = len(x); e = x - x.mean(); s = (e * e).sum() + 2 * sum((1 - k / (L + 1)) * (e[k:] * e[:-k]).sum() for k in range(1, L + 1)); return x.mean() / (s / n / n) ** .5
def fisa(d, marja=.25, de_la='2026-08-01'):
    x = d[de_la:]; c = d.net.cumsum(); s = x.net.rolling(56).sum().min(); u = (x.spot * (1 + marja)).mean(); an = 36500 * x.net.mean(); return dict(pe_cont_an=round(an, 2), pe_capital_folosit_an=round(an / u, 1), capital_folosit=round(100 * u, 1), fin=round(36500 * x.fin.mean(), 2), baza=round(36500 * x.baza.mean(), 2), cost=round(36500 * x.cost.mean(), 2), dividende=round(36500 * x['div'].mean(), 2), scadere=round(100 * (c.cummax().clip(lower=0) - c).max(), 2), cele_mai_slabe_8_sapt=round(100 * s, 2), zile=len(x))
if __name__ == '__main__':
    B = date_brute(); d, P, Q, J = ruleaza(B); el = pd.read_csv('/home/claude/orch/s_finantare/livrare/flux_neutru_actiuni.csv', index_col=0, parse_dates=True); j = el.index.intersection(d.index); print('Q0 corelatie zilnica %.4f | din august corelatie %.4f' % (np.corrcoef(el.net[j], d.net[j])[0, 1], np.corrcoef(el.net['2026-08':], d.net['2026-08':])[0, 1])); f = lambda s: round(36500 * float(s['2026-08':].mean()), 2); print('el, din august: net', f(el.net), 'fin', f(el.finantare), 'cost', f(el.cost), 'capital', round(100 * el.capital_folosit['2026-08':].mean(), 1)); print('eu, ca in studiu:', fisa(d)); print('actiuni tinute', {p[3:-3]: int(n) for p, n in (Q > 0).sum().items() if n}); print('intrari/iesiri', len(J)); pd.to_pickle(dict(d=d, P=P, Q=Q, J=J), LP + 'baza.pkl')
    for e in evenimente(B):
        if e[0] in Q.index and Q[e[1]][e[0]] > 0: print('tinut la data ex', e[0].date(), e[1][3:-3], 'D %.3f' % e[2], 'pozitie %.1f%% din cont' % (100 * Q[e[1]][e[0]]), 'costa pe cont %.4f%%' % (100 * Q[e[1]][e[0]] / B['sc'][e[1]][e[0]] * e[2]))
