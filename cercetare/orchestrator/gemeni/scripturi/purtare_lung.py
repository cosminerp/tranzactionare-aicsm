"""H2 pe tot DEV-ul (22.12.2025–30.09.2026): prețul la 00:00 = mijlocul fotografiei zilnice Kraken (cotații adevărate, toate piețele deodată). Cotațiile cu spread peste 100 pb se sar (se ține ultima bună)."""
from purtare import *
from zilnic_bbo import bbo_zilnic
def preturi_bbo(S, a, b, fin=DEV_FIN):
    B = bbo_zilnic(S, fin); z = pd.date_range(a, b, freq='D'); o, sp = {}, {}
    for s in S:
        x = B[s]; w = 1e4 * (x.a - x.b) / ((x.a + x.b) / 2); m = ((x.a + x.b) / 2).where(w <= 100); m.index = m.index + pd.Timedelta(days=1); w.index = m.index; o[s] = m.reindex(z).ffill(limit=5); sp[s] = w.where(w <= 100).reindex(z).ffill(limit=5)
    return pd.DataFrame(o), pd.DataFrame(sp)
def c4(S, a, b, fel='imediat', stres=1., fereastra=14, orizont=30, P=None, SPR=None, fin=DEV_FIN):
    if P is None: P, SPR = preturi_bbo(S, a, b, fin)
    F = finantare(S); F.columns = [c[3:-3] for c in F.columns]; F = F[F.index < b]; FZ = F.resample('D').sum(min_count=20); med = FZ.rolling(fereastra, min_periods=fereastra).mean().shift(1); st = None; R, J = [], []; z = P.index; med_sp = SPR.rolling(30, min_periods=5).median().shift(1).bfill()
    f_c = (lambda sp: 5 + 1 + sp / 2) if fel == 'imediat' else (lambda sp: 2.85 + .4 * sp + .0065 * 40)
    for d0, d1 in zip(z[:-1], z[1:]):
        m = (med.loc[d0] if d0 in med.index else pd.Series(dtype=float)).where(P.loc[d0].notna()).dropna(); ce = {s: stres * f_c(med_sp.at[d0, s]) / 1e4 for s in S}; cr = {s: stres * f_c(SPR.at[d0, s]) / 1e4 for s in S}; c = 0.      # ce = costul așteptat (hotărâre), cr = costul plătit
        if st and (st[0] not in m.index or st[1] not in m.index or m[st[0]] - m[st[1]] < 0): c += .5 * (cr[st[0]] + cr[st[1]]); J.append((str(d0)[:10], 'iese', st)); st = None
        if len(m) >= 2:
            s, l = m.idxmax(), m.idxmin(); dif = m[s] - m[l]
            if s != l and .5 * dif * orizont > ce[s] + ce[l] and (st is None or ((s, l) != st and .5 * (dif - (m[st[0]] - m[st[1]])) * orizont > sum(ce[x] for x in {s, l} ^ set(st)))):
                c += .5 * (sum(cr[x] for x in {s, l} ^ set(st)) if st else cr[s] + cr[l]); J.append((str(d0)[:10], 'schimba' if st else 'intra', (s, l), round(float(dif) * 36500, 1))); st = (s, l)
        if st is None: R.append((d0, 0., 0., c, 0., '')); continue
        s, l = st; g = .5 * (P.at[d1, l] / P.at[d0, l] - 1) - .5 * (P.at[d1, s] / P.at[d0, s] - 1); f = .5 * (FZ.at[d0, s] - FZ.at[d0, l]) if d0 in FZ.index else 0.; R.append((d0, g, f, c, 1., s + '/' + l))
    r = pd.DataFrame(R, columns=['zi', 'pret', 'fin', 'cost', 'exp', 'per']).set_index('zi'); r[['pret', 'fin', 'cost']] = r[['pret', 'fin', 'cost']].fillna(0); r['net'] = r.pret + r.fin - r.cost; return r, J
if __name__ == '__main__':
    a, b = pd.Timestamp('2025-12-20'), DEV_FIN - pd.Timedelta(days=0)
    for g, S in GR.items():
        for fel in ('imediat', 'asteptare'):
            r, J = c4(S, a, b, fel); print(g, fel, fisa(r)); q = r.groupby(r.index.to_period('M'))[['pret', 'fin', 'cost', 'net']].sum() * 100
            if fel == 'imediat': print(q.round(2).T.to_string()); print('    ', J[:25])
