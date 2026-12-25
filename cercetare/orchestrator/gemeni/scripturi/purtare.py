"""Regula C4 din studiul TRADIȚIONAL, neschimbată (14 zile / 30 de zile): SHORT geamănul cu finanțarea cea mai mare, LONG cel cu cea mai mică, 0,5 + 0,5; decizie la 00:00 UTC.
Aici cu marcaj la aceeași clipă, cotații reale la cost și finanțare orară. Randamentele sunt pe expunere totală 1."""
from incarca5 import *
import warnings; warnings.simplefilter('ignore')
GR = {'aur, 3 contracte': ['XAU', 'XAUT', 'PAXG'], 'aur, 4 contracte': ['XAU', 'XAUT', 'PAXG', 'GLDX'], 'Nasdaq': ['US100', 'QQQX']}
SPD = {k[3:-3]: (x.get('spread_pb') or 20) for k, x in C._C.items()}
def preturi(S, a, b):
    """Marcajul de la 00:00 UTC (minutul 23:59 închis), pe zile."""
    z = pd.date_range(a, b, freq='D'); o = {}
    for s in S:
        m = marcaj(s, a - pd.Timedelta(days=1), b + pd.Timedelta(days=1)); q = ((z - pd.Timestamp(0)).total_seconds() - 60).astype('int64'); o[s] = m.reindex(q).to_numpy() if m is not None else np.nan
    return pd.DataFrame(o, index=z)
def ruleaza_c4(S, a, b, fel='imediat', stres=1., fereastra=14, orizont=30):
    F = finantare(S); F.columns = [c[3:-3] for c in F.columns]; F = F[F.index < b]; FZ = F.resample('D').sum(min_count=20); med = FZ.rolling(fereastra, min_periods=fereastra).mean().shift(1); P = preturi(S, a, b); z = P.index
    cst = {s: stres * ((5 + 1 + SPD[s] / 2) if fel == 'imediat' else (2.85 + .4 * SPD[s] + .0065 * 40)) / 1e4 for s in S}; st = None; R = []; J = []
    for d0, d1 in zip(z[:-1], z[1:]):
        m = (med.loc[d0] if d0 in med.index else pd.Series(dtype=float)).where(P.loc[d0].notna()).dropna(); c = 0.
        if st and (st[0] not in m.index or st[1] not in m.index or m[st[0]] - m[st[1]] < 0): c += .5 * (cst[st[0]] + cst[st[1]]); J.append((d0, 'iese', st)); st = None
        if len(m) >= 2:
            s, l = m.idxmax(), m.idxmin(); dif = m[s] - m[l]
            if s != l and .5 * dif * orizont > cst[s] + cst[l] and (st is None or ((s, l) != st and .5 * (dif - (m[st[0]] - m[st[1]])) * orizont > sum(cst[x] for x in {s, l} ^ set(st)))):
                c += .5 * (sum(cst[x] for x in {s, l} ^ set(st)) if st else cst[s] + cst[l]); J.append((d0, 'schimba' if st else 'intra', (s, l), round(dif * 36500, 1))); st = (s, l)
        if st is None: R.append((d0, 0., 0., c, 0.)); continue
        s, l = st; g = .5 * (P.at[d1, l] / P.at[d0, l] - 1) - .5 * (P.at[d1, s] / P.at[d0, s] - 1); f = .5 * (FZ.at[d0, s] - FZ.at[d0, l]) if d0 in FZ.index else 0.; R.append((d0, g, f, c, 1.))
    r = pd.DataFrame(R, columns=['zi', 'pret', 'fin', 'cost', 'exp']).set_index('zi').fillna(0); r['net'] = r.pret + r.fin - r.cost; return r, J
def fisa(r):
    x = r[r.exp.cumsum() > 0]; n = len(x)
    if n < 5: return {'zile': n}
    return {'zile': n, 'zile_in_pozitie': int(x.exp.sum()), 'pret_an%': round(36500 * x.pret.mean(), 1), 'fin_an%': round(36500 * x.fin.mean(), 1), 'cost_an%': round(36500 * x.cost.mean(), 1), 'net_an%': round(36500 * x.net.mean(), 1), 'sharpe': round(x.net.mean() / x.net.std() * 365 ** .5, 2), 't': round(C.nw_t(x.net, 5), 2), 'scadere%': round(100 * float((x.net.cumsum().cummax().clip(lower=0) - x.net.cumsum()).max()), 2), 'suma%': round(100 * x.net.sum(), 2)}
if __name__ == '__main__':
    for g, S in GR.items():
        for fel in ('imediat', 'asteptare'):
            r, J = ruleaza_c4(S, pd.Timestamp('2026-08-06'), DEV_FIN - pd.Timedelta(days=1), fel); print(g, fel, fisa(r)); print('    ', [(str(j[0])[5:10],) + j[1:] for j in J][:12])
