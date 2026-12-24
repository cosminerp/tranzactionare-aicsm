"""P1. Contul comun refacut de mine din regula scrisa (P6_familii): risc egal pe familii, volatilitate 60 de zile cu podea 0,7, tinta 15%, o familie cel mult 60% din tinta, joia, banda 20%, jumatate din drum, 10 pb la mutarea marimii, frana -8/-13/-20, MODEL2 la jumatate."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); from motorul_meu import *
FX = '/home/claude/orch/comun/fluxuri/'; LM = '/home/claude/orch/s_judecator/lucru/m2/'; LCA = '/home/claude/orch/s_judecator/lucru/cont_ai/'; AN = 365 ** .5; fl = lambda f: pd.read_csv(f if f.startswith('/') else FX + f + '.csv', index_col=0, parse_dates=True)
S = ['trend_btc_eth', 'trend_saptamanal', 'model2']; FAM = {'trend': [0, 1], 'model': [2]}
def date_flux(m2=None, cost=1.0, trend='publicat'):
    """randamente nete si expuneri zilnice; inainte de primul contract Kraken al sursei, varianta Binance (pentru risc)"""
    idx = pd.date_range('2018-02-15', '2026-12-23'); N, E = pd.DataFrame(index=idx, columns=S, dtype=float), pd.DataFrame(index=idx, columns=S, dtype=float)
    for s, k, b in ((S[0], 'trend_btc_eth', None), (S[1], 'trend_saptamanal_kraken', 'trend_saptamanal'), (S[2], m2 or 'model2', 'model2_binance_dev')):
        x = fl(k); c = cost if s != 'model2' or m2 is None else 1.0; n = x.net - (c - 1) * x.cost; e = x.expunere
        if b: y = fl(b); u = y.index < x.index[0]; n = pd.concat([y.net[u] - (cost - 1) * y.cost[u], n]); e = pd.concat([y.expunere[u], e])
        if s == 'model2': n = n[n.index >= n.index[n.ne(0).to_numpy().argmax()]]
        N[s], E[s] = n.reindex(idx), e.reindex(idx)
    return N, E
sd = lambda x: float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
def marimi(R, tinta=.15):
    """multiplicatorii doriti, din randamentele de pana ieri"""
    a = np.flatnonzero((np.isfinite(R).sum(0) >= 90) & ((np.nan_to_num(R) != 0).sum(0) >= 30)); m = np.zeros(R.shape[1])
    if not len(a): return m
    H = R[:, a]; U = H[-60:]; H0, U0 = np.nan_to_num(H), np.nan_to_num(U); s = np.maximum(np.maximum(np.nanstd(U, 0, ddof=1), .7 * np.nanstd(H, 0, ddof=1)), .03 / AN); x = np.zeros(len(a)); gr = [[list(a).index(i) for i in g if i in a] for g in FAM.values()]; gr = [g for g in gr if g]
    for g in gr: y = 1 / s[g]; x[g] = y / max(sd(U0[:, g] @ y), .7 * sd(H0[:, g] @ y))
    com = np.isfinite(H).all(1); v = max(sd(U0 @ x), .7 * sd(H0[com] @ x) if com.sum() > 60 else 0.); x *= tinta / AN / v
    for g in gr: x[g] *= min(1., .6 * tinta / AN / max(sd(U0[:, g] @ x[g]), .7 * sd(H0[:, g] @ x[g])))
    m[a] = x; return m
def cont(N, E, reducere=(1., 1., .5), frana=True, de_la='2022-07-13', pana='2026-12-23', cost_mutare=10., incepe_de_la_zero=None, tinta=.15):
    """incepe_de_la_zero = ziua in care capitalul si varful pornesc de la 1 (seiful); marimile vin din toata istoria"""
    idx = N.index; R, X = N.to_numpy(float), E.to_numpy(float); z = (idx - pd.Timestamp('1970-01-01')).days.to_numpy(); red = np.array(reducere); m = np.zeros(3); O = []; v = varf = 1.; act = np.zeros(3); d0 = idx.get_loc(pd.Timestamp(de_la)); oprit = False; f = 1.
    for d in range(90, idx.get_loc(pd.Timestamp(pana)) + 1):
        if z[d] % 7 == 0:
            t = marimi(R[:d], tinta); e = np.nan_to_num(X[max(0, d - 60):d]).mean(0); t = np.minimum(t, 1. / np.maximum(e, .02)); n = np.where(np.abs(t - m) > .2 * np.maximum(m, 1e-12), m + .5 * (t - m), m); n = np.where(t == 0, 0., n); g = (n * e).sum(); m = n * 3. / g if g > 3. else n
        if d == d0 or (incepe_de_la_zero and idx[d] == pd.Timestamp(incepe_de_la_zero)): v = varf = 1.; oprit = False
        sc = 1 - v / varf if frana else 0.; f = 0. if oprit or sc >= .2 else .5 if sc >= .13 else .75 if sc >= .08 else 1.; oprit = oprit or sc >= .2
        nou = m * red * f; c = (np.abs(nou - act) * np.nan_to_num(X[d - 1])).sum() * cost_mutare / 1e4; act = nou; k = np.nan_to_num(R[d]) * act; r = k.sum() - c
        if d >= d0: O.append((idx[d], r, c, f, (act * np.nan_to_num(X[d])).sum(), *k, *act))
        v += r if d >= d0 else 0; varf = max(varf, v)
    return pd.DataFrame(O, columns=['zi', 'net', 'mutare', 'frana', 'brut'] + S + ['m_' + s for s in S]).set_index('zi')
def fisa(x): m = masura(x); m['vol'] = round(100 * x.std() * AN, 1); return {k: float(v) for k, v in m.items()}
if __name__ == '__main__':
    R = {}; el = json.load(open('/home/claude/orch/s_manager/livrare/cont_final.json')); sf = el.get('seif') or el.get('SEIF') or {}; print('chei cont_final:', [k for k in el if 'seif' in k.lower() or 'FINAL' in k][:6]); print('la el, seif:', json.dumps(sf, ensure_ascii=False)[:700])
    for nume, a in {'publicat': {}, 'publicat, cost x1,5': {'cost': 1.5}, 'MODEL2 realist (50.000 USD, 60 pb, ordin real)': {'m2': LM + 'flux_cinstit_m2.csv'}, 'MODEL2 ca in aplicatie (prag dupa portofoliu)': {'m2': LCA + 'flux_m2_ca_in_aplicatie.csv'}, 'realist + trenduri la cost x1,5': {'m2': LM + 'flux_cinstit_m2.csv', 'cost': 1.5}, 'MODEL2 realist la cost x1,5 + trenduri x1,5': {'m2': LM + 'flux_realist_m2.csv', 'cost': 1.5}}.items():
        N, E = date_flux(**a); t = cont(N, E); s = cont(N, E, incepe_de_la_zero='2025-01-01')['2025':]; R[nume] = {'seif': fisa(s.net), 'DEV': fisa(t.net[:'2024']), 'tot': fisa(t.net), 'brut_seif': round(s.brut.mean(), 2), 'marimi_medii_seif': {k: round(s['m_' + k].mean(), 3) for k in S}, 'contributii_seif_an': {k: round(36500 * s[k].mean(), 1) for k in S}}; q = R[nume]
        print(f"{nume:48s} SEIF {q['seif']['net_an']:5.1f} S {q['seif']['sharpe']:.2f} t {q['seif']['t']:.2f} DD {q['seif']['scadere']:.1f} vol {q['seif']['vol']} | DEV {q['DEV']['net_an']:5.1f} S {q['DEV']['sharpe']:.2f} DD {q['DEV']['scadere']:.1f} | TOT {q['tot']['net_an']:5.1f} S {q['tot']['sharpe']:.2f} t {q['tot']['t']:.2f} DD {q['tot']['scadere']:.1f} | brut {q['brut_seif']} | {q['contributii_seif_an']} m {q['marimi_medii_seif']}")
        if nume == 'publicat': pd.to_pickle({'tot': t, 'seif': s}, LCA + 'cont_meu.pkl')
        if nume.startswith('MODEL2 ca in'): pd.to_pickle({'tot': t, 'seif': s}, LCA + 'cont_meu_aplicatie.pkl')
    json.dump(R, open(LCA + 'rez_p1.json', 'w'), default=float, indent=1)
