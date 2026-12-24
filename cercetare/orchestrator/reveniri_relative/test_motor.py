"""Probe independente: (1) al doilea cod, scris altfel, pentru A2, C1, D1; (2) martor pozitiv: revenire sadita in preturi, pe care metoda trebuie sa o gaseasca; (3) viitorul adaugat nu schimba deciziile."""
from variante import *; import time
t0 = time.time(); X = pregateste(incarca()); idx = X['idx']; O = pd.DataFrame(X['o'], idx, X['S']); C = pd.DataFrame(X['c'], idx, X['S']); V = pd.DataFrame(X['v'], idx, X['S']); r = np.log(C / C.shift(1)); ok = lambda a, b, e=1e-9: 'BINE' if np.nanmax(np.abs(np.asarray(a, float) - np.asarray(b, float))) < e else 'DIFERIT'
# (1a) reziduul, cu alta algebra (lstsq + SVD), pe 40 de zile alese la rand
dif = []; rz = r.to_numpy()
for d in range(1464, len(idx), 24 * 85):
    k = [i for i in range(2, len(X['S'])) if np.isfinite(rz[:d, i]).sum() >= 1440 and X['viu'][d - 1, i]]; w = rz[d - 1440:d]; F = w[:, :2]; A = np.column_stack([np.ones(1440), F]); co = np.linalg.lstsq(A, w[:, k], rcond=None)[0]; R = w[:, k] - A @ co; s = R.std(0); u, sv, vt = np.linalg.svd(R / s, full_matrices=False); V3 = vt[:3].T
    z = (rz[d:d + 24][:, k] - rz[d:d + 24, :2] @ co[1:]) / s; e2 = (z - z @ V3 @ V3.T) * s; dif.append(np.nanmax(np.abs(e2 - X['e'][d:d + 24][:, k])))
print('reziduul, a doua implementare: diferenta maxima', max(dif))
# (1b) A2 pe tranzactii, cu bucle simple
e = pd.DataFrame(X['e'], idx, X['S']); z24 = e.rolling(24).sum() / (e.rolling(720, min_periods=600).std().shift(24) * 24 ** .5); med = V.where(X['viu']).rolling(720, min_periods=700).median().shift(24); a = np.log((V.rolling(24).sum() / 24).clip(lower=1e-9) / med.clip(lower=1e-9)); z_, a_ = z24.to_numpy(), a.to_numpy(); el = X['ok']; Op = O.to_numpy(); prag_zi = {}
for d in range(len(idx) // 24):
    b = slice(max(0, d - 180) * 24, d * 24); m = (np.abs(z_[b]) >= 2) & el[b] & np.isfinite(a_[b]); prag_zi[d] = np.median(a_[b][m]) if m.sum() >= 200 else -99
poz = {}; br = co = 0.; n = 0; T = len(idx); fel = .1
for t in range(1, T):
    for i in list(poz):
        s, t1 = poz[i]
        if not el[t, i] or t - t1 >= 48 or (np.isfinite(z_[t, i]) and -s * z_[t, i] <= .5): 
            P0, P1 = Op[t1 + 1, i], Op[t + 1, i] if t + 1 < T else np.nan
            if t + 1 < T: br += fel * s * (P1 / P0 - 1); co += fel * (1 + P1 / P0) * cost_latura(X['S'][i]) / 1e4
            else: br += fel * s * (X['c'][-1, i] / P0 - 1); co += fel * cost_latura(X['S'][i]) / 1e4
            del poz[i]
    c = sorted([i for i in range(2, len(X['S'])) if i not in poz and el[t, i] and np.isfinite(z_[t, i]) and np.isfinite(z_[t - 1, i]) and abs(z_[t, i]) >= 2 > abs(z_[t - 1, i]) and a_[t, i] < prag_zi[t // 24]], key=lambda i: -abs(z_[t, i]))
    for i in c[:max(0, 10 - len(poz))]:
        if t + 1 < T: poz[i] = (-np.sign(z_[t, i]), t); n += 1
for i, (s, t1) in poz.items(): br += fel * s * (X['c'][-1, i] / Op[t1 + 1, i] - 1); co += fel * cost_latura(X['S'][i]) / 1e4
_, pm = ruleaza(X, A2(X)); q = pm.iloc[2:]; print(f"A2 fara acoperire: motor brut {q.brut_LONG.sum()+q.brut_SHORT.sum():.6f} intrari {q.intrari.sum():.0f} | al doilea cod {br:.6f} intrari {n} | cost {(q.rotatie*X['ci'][2:]).sum():.6f} fata de {co:.6f}")
# (1c) C1 si D1 cu pandas
ri = r.iloc[:, :2].mean(axis=1); s = 1.4826 * ri.abs().rolling(720, min_periods=600).median().shift(1); vv = V.iloc[:, :2].sum(axis=1); ev = (ri <= -5 * s) & (vv >= 5 * vv.rolling(720, min_periods=700).median().shift(1)); on = ev.rolling(24, min_periods=1).max().shift(1).fillna(0).astype(bool); g = (O.shift(-1) / O - 1).iloc[:, :2]; g.iloc[-1] = (C / O - 1).iloc[-1, :2]
rez = 0.
for i in range(2):
    st = on & ~on.shift(1, fill_value=False); bl = st.cumsum()[on]; 
    for _, z in bl.groupby(bl): p0 = O.iloc[idx.get_loc(z.index[0]), i]; j = idx.get_loc(z.index[-1]); p1 = O.iloc[j + 1, i] if j + 1 < T else C.iloc[j, i]; rez += .5 * (p1 / p0 - 1)
zc, _ = ruleaza(X, C1(X)); print('C1 brut', ok([zc.brut.sum()], [rez]), round(zc.brut.sum(), 6), round(rez, 6)); h = idx.hour
x = ((O.iloc[:, :2].to_numpy()[23::24] / O.iloc[:, :2].to_numpy()[21::24] - 1).mean(1)).sum(); zd, _ = ruleaza(X, D1(X)); print('D1 brut', ok([zd.brut.sum()], [x]), round(zd.brut.sum(), 6), round(x, 6))
# (2) martor pozitiv: sadim in pret o revenire de 6% din reziduul ultimelor 24 h, intinsa pe 24 h; apoi rulam exact aceeasi conducta
def sadit(putere):
    Y = dict(X); e = np.nan_to_num(X['e']); r2 = np.nan_to_num(X['r']).copy(); s24 = np.nan_to_num(rul(e, 24)); r2[1:, 2:] += -putere / 24 * s24[:-1, 2:]; r2[~np.isfinite(X['r'])] = np.nan; lc = np.nancumsum(np.nan_to_num(r2), 0); base = np.nanmax(np.where(np.isfinite(X['c']), 0, 0)); c0 = np.array([X['c'][np.isfinite(X['c'][:, i])][0, ] [i] if False else X['c'][np.where(np.isfinite(X['c'][:, i]))[0][0], i] if np.isfinite(X['c'][:, i]).any() else np.nan for i in range(len(X['S']))])
    Cn = c0 * np.exp(lc); Cn[~np.isfinite(X['c'])] = np.nan; f = X['o'][1:] / X['c'][:-1]; On = X['o'].copy(); On[1:] = Cn[:-1] * f; Y['c'], Y['o'], Y['r'] = Cn, On, r2; Y['h'], Y['l'] = np.maximum(Cn, On), np.minimum(Cn, On); return pregateste(Y)
for p in (0., .06, .15):
    Y = sadit(p); o = []
    for n_, f in (('A1', A1), ('A5', A5)): z, pm = ruleaza(Y, f(Y)); q = rezumat(z, pm, slice(2, None)); o.append(f"{n_}: brut {q['brut_an']:+.1f} (t {q['t_brut']}) net {q['net_prudent_an']:+.1f} (t {q['t_net_prudent']})")
    print(f'revenire sadita {p:.0%}:', ' | '.join(o))
print(f'{time.time()-t0:.0f}s')
