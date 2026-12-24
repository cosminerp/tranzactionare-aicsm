"""Q2: perechea neutră lărgită. LONG spot xStock (Kraken) + SHORT pe bursa (Kraken sau OKX) cu finanțarea medie mai mare. Regula din protocol_neutru.json, neschimbată; se adaugă numai alegerea bursei."""
from doua_burse_date import *
A0, PLAF, LOC, MRJ, BANDA_M, RISC, AMORT = .35, .10, 5, .25, .30, .04, 90
SPLIT = {'SNDK': ('2026-11-20', 8.)}
def date_neutru(M, baze, vmin_spot=5e4, sp_max=20., spread_presupus=None, executie='la_00'):
    """Zilnic, coloane = baza. Perpetuele din datele orare, spotul din zilnicul xStock. executie='la_00': perpetuul la ultima tranzacție dinainte de 00:00, spotul la prima de după (picioare la câteva minute distanță; regula nu se uită la preț, deci nu profită de un preț vechi);
    'ora_1': perpetuul la închiderea primei ore (până la 59 de minute după spot), numai ca probă de sensibilitate."""
    z = pd.date_range('2026-08-20', INCH1); s = pd.read_csv(D + 'xstocks_zilnic.csv.gz'); s['t'] = pd.to_datetime(s.ts, unit='s'); s = s[s.t < TAIERE]; s['b'] = s.simbol.str.replace('xUSD', '', regex=False); s = s[s.simbol.str.endswith('xUSD') & s.b.isin(baze)]; g = lambda c: s.pivot(index='t', columns='b', values=c).reindex(index=z, columns=baze).astype('float64'); so, sc, sn = g('o'), g('c'), g('n'); sv = g('vol') * sc
    zi_o = lambda x: x.resample('D').first().reindex(z); zi_c = lambda x: x.ffill().resample('D').last().reindex(z); R = {'z': z, 'B': baze, 'so': so, 'sc': sc, 'sn': sn}
    for n, (o, c, v, f) in {'K': ('ko', 'kc', 'kv', 'fk'), 'O': ('oo', 'oc', 'ov', 'fo')}.items():
        pc = zi_c(M[c][baze]); po = pc.shift(1) if executie == 'la_00' else zi_o(M[c][baze].where(M[v][baze] > 0).bfill(limit=6))
        pc = pc.where(M[c][baze].resample('D').count().reindex(z).cumsum() > 0); fd = M[f].reindex(index=pd.date_range(z[0] - pd.Timedelta(days=40), z[-1]), columns=baze)
        for b, (zi, k) in SPLIT.items():
            if b in baze:
                for x in (po, pc): m = (x.index <= zi) & (x[b] / sc[b] > 4); x.loc[m, b] = x.loc[m, b] / k
        q = M[v][baze].resample('D').sum(min_count=1); q = q.fillna(0).where(q.notna().cummax()); R['p' + n + 'o'], R['p' + n + 'c'] = po.fillna(pc.shift(1)), pc; R['f' + n] = fd.reindex(z); R['l' + n] = (q.rolling(30, min_periods=10).median().shift(1).reindex(z) >= 1e5)
        for N in (14, 30): R[f'm{N}{n}'] = (fd.rolling(N, min_periods=N).mean().shift(1) * 365).reindex(z)
    vechi = pd.DataFrame({b: [(d - pd.Timestamp(int(XP[b]['listTime']), unit='ms')).days >= 14 if b in XP else False for d in z] for b in baze}, index=z); R['lO'] &= vechi; spr = {b: (spread_presupus if spread_presupus is not None and not SPS.get(b, np.nan) <= sp_max else SPS.get(b, np.nan)) for b in baze}
    R['ls'] = (sv.fillna(0).rolling(30, min_periods=20).median().shift(1) >= vmin_spot) & sc.shift(1).notna() & pd.DataFrame({b: [spr[b] <= max(sp_max, spread_presupus or 0)] * len(z) for b in baze}, index=z); R['cs'] = np.array([cost_spot(spr[b]) if spr[b] == spr[b] else np.nan for b in baze]); R['cK'] = np.array([cost_pf(SPK[b]) if b in SPK else np.nan for b in baze]); R['cO'] = np.array([cost_pf(SPO[b]) if b in SPO else np.nan for b in baze]); R['lK'] &= pd.DataFrame({b: [SPK.get(b, np.nan) <= 20] * len(z) for b in baze}, index=z); R['lO'] &= pd.DataFrame({b: [SPO.get(b, np.nan) <= 20] * len(z) for b in baze}, index=z); return R
def neutru(R, N=30, burse=('K', 'O'), A=A0, stres=1., fmul=1., din=DEV0, pana=None, stare0=None):
    z, B = R['z'], R['B']; n = len(B); cs = R['cs'] * stres; cv = {v: R['c' + v] * stres for v in 'KO'}; X = {k: R[k].to_numpy() for k in R if isinstance(R[k], pd.DataFrame)}; m = {v: X[f'm{N}{v}'] * fmul for v in 'KO'}; m14 = {v: X['m14' + v] * fmul for v in 'KO'}; q = np.zeros(n); ven = np.array([''] * n, dtype=object); Z = []; jur = []; oprit = False; PN = np.zeros((len(z), n)); W = np.zeros((len(z), n)); VV = np.full((len(z), n), '', dtype=object)
    lsc = pd.DataFrame(X['sc']).ffill().shift(1).to_numpy(); lp = {v: pd.DataFrame(X[f'p{v}c']).ffill().shift(1).to_numpy() for v in 'KO'}
    for t in range(len(z)):
        if z[t] < din or (pana is not None and z[t] > pana): Z.append((0, 0, 0, 0, 0, 0, 0, 0)); continue
        des = np.nan_to_num(X['sn'][t]) > 0; el = {v: (X['l' + v][t] & ~np.isnan(m[v][t]) & X['ls'][t] & ~np.isnan(X[f'p{v}o'][t])) if v in burse else np.zeros(n, bool) for v in 'KO'}; mv = {v: np.where(el[v], m[v][t], -9.) for v in 'KO'}; best = np.where(mv['O'] > mv['K'], 'O', 'K'); tinta = np.array([''] * n, dtype=object); tin = q != 0
        if tin.any():
            x = [m14[ven[i]][t, i] for i in np.where(tin)[0]]; x = [y for y in x if np.isfinite(y)]
            if x and np.mean(x) < RISC: oprit = True
        for i in range(n):
            intra = {v: mv[v][i] > RISC + 2 * (cs[i] + cv[v][i]) * 365 / AMORT and np.nan_to_num(m14[v][t, i], nan=-1) > RISC for v in 'KO'}; b = best[i]
            if tin[i]:
                v = ven[i]; w = 'O' if v == 'K' else 'K'; ok = el[v][i] and m[v][t, i] >= RISC and np.nan_to_num(m14[v][t, i], nan=-1) >= 0
                if ok: tinta[i] = w if (el[w][i] and m[w][t, i] - m[v][t, i] > (cv[v][i] + cv[w][i]) * 365 / AMORT and np.nan_to_num(m14[w][t, i], nan=-1) > RISC) else v
                elif intra[w]: tinta[i] = w
            elif intra[b]: tinta[i] = b
        if oprit:
            c14 = [m14[tinta[i]][t, i] for i in range(n) if tinta[i]]
            if not tin.any() and c14 and np.mean(c14) > RISC: oprit = False
            else: tinta[:] = ''
        tinta = np.where(des, tinta, np.where(tin, ven, '')); nn = int((tinta != '').sum()); w_ = min(PLAF, A / max(LOC, nn)) / (1 + MRJ) if nn else 0.; so = np.where(np.isnan(X['so'][t]), lsc[t], X['so'][t]); esc = np.where(np.isnan(X['sc'][t]), so, X['sc'][t]); g = f_ = c_ = sh = 0.
        for i in range(n):
            if not tin[i] and not tinta[i]: continue
            v0, v1 = ven[i], tinta[i]; po = {v: X[f'p{v}o'][t, i] for v in 'KO'}; pc = {v: X[f'p{v}c'][t, i] if np.isfinite(X[f'p{v}c'][t, i]) else po[v] for v in 'KO'}; pn = 0.
            if tin[i]: a = q[i] * ((so[i] - lsc[t, i]) - (po[v0] - lp[v0][t, i])); a = a if np.isfinite(a) else 0.; pn += a; g += a; y = -q[i] * (po[v0] - lp[v0][t, i]); sh += y if np.isfinite(y) else 0.
            tq = 0. if not v1 else (w_ / so[i] if (q[i] == 0 or abs(q[i] * so[i] / w_ - 1) > BANDA_M) and des[i] else q[i]); dq = abs(tq - q[i]); cst = dq * so[i] * cs[i]
            if v0 == v1: cst += dq * po[v0] * cv[v0][i]
            else: cst += (q[i] * po[v0] * cv[v0][i] if v0 else 0.) + (tq * po[v1] * cv[v1][i] if v1 else 0.)
            if v0 != v1: jur.append((str(z[t].date()), B[i], (v0 or '-') + '->' + (v1 or '-'), round(100 * float(m[v1 or v0][t, i]), 1)))
            q[i] = tq; ven[i] = v1
            if v1: a = tq * ((esc[i] - so[i]) - (pc[v1] - po[v1])); a = a if np.isfinite(a) else 0.; fi = tq * po[v1] * np.nan_to_num(X['f' + v1][t, i]) * fmul; g += a; f_ += fi; pn += a + fi; y = -tq * (pc[v1] - po[v1]); sh += y if np.isfinite(y) else 0.
            c_ += cst; PN[t, i] = pn - cst; W[t, i] = tq * esc[i]; VV[t, i] = v1
        Z.append((g, f_, c_, (q != 0).sum(), W[t].sum(), sum(W[t, i] for i in range(n) if ven[i] == 'O'), (ven == 'O').sum(), sh))
    d = pd.DataFrame(Z, index=z, columns=['baza', 'fin', 'cost', 'perechi', 'notional', 'pe_okx', 'nr_okx', 'short_pl']); d['net'] = d.baza + d.fin - d.cost; d['pret'] = d.baza; d['rot'] = 0.; return d, {'jurnal': jur, 'pn': pd.DataFrame(PN, z, B), 'W': pd.DataFrame(W, z, B), 'bursa': pd.DataFrame(VV, z, B)}
