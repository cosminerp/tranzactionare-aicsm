"""Doua burse, partea 3, ORIENTATIV: listele de azi pe 2024-2026, cu preturi si finantare Binance si costul de azi. Factorul comun se reface la 5 zile (nu zilnic), ca sa fie rapid."""
from doua_burse import *
a = '2024-01-01'; d0 = int(np.searchsorted(M.T, pd.Timestamp('2023-12-31'))); d1 = int(np.searchsorted(M.T, pd.Timestamp('2026-12-22'))); K0 = np.array([bool(M.kraken[j]) and viu[j] and nm[j] in C['kraken'] for j in range(N)]); O0 = np.array([viu[j] and nm[j] in C['okx'] for j in range(N)]); cKs, cOs = 6 + np.where(K0, spKs, np.nan) / 2, 6 + np.where(O0, spO, np.nan) / 2; print('monede cu scor: Kraken azi', int(K0.sum()), 'OKX azi', int(O0.sum()), 'uniunea', int((K0 | O0).sum()))
S = {}; Z = {}
def una(n, lista, cost, top):
    r = np.nan_to_num(Lume.rang(np.where(M.E & lista[None], M.volm, np.nan)), nan=1e9); U, UX = r <= top, r <= 1.3 * top; inc = np.zeros((len(M.T), N), np.float32); Q = np.full(M.R.shape, np.nan, np.float32); f = None
    for d in range(d0, d1):
        i = np.flatnonzero(UX[d]); s = np.stack([x[d, i] for x in SC]).astype(float); ok = np.isfinite(s.sum(0))
        if ok.sum() >= 20: Q[d, i[ok]] = standard(amesteca(s[0][ok], s[1][ok]))
        if (d - d0) % 5 == 0: f = np.zeros(N); f[i] = factor_rezidual(e5, i, d, M.vol)
        inc[d] = f
    O, _ = simuleaza(lambda d, i: Q[d, i], U, UX, M.R, M.vol, M.b1, M.bm, np.broadcast_to((np.nan_to_num(cost, nan=25.) / 1e4)[None], M.R.shape), d0, d1, H=7., f=M.fb, b2=M.b2, inc=inc); q = pd.DataFrame(O, M.T, COL).loc[a:'2026-12-22']; q['net'] = q.brut - q.cost + q.fin; Z[n] = q; A = lambda y: round(36500 * float(y.mean()), 1); sh = lambda y: round(float(y.mean() / y.std() * 365 ** .5), 2)
    S[n] = {'net': A(q.net), 'sharpe': sh(q.net), 't': round(nw_t(q.net), 2), 'brut': A(q.brut), 'cost': A(q.cost), 'fin': A(q.fin), 'piete': round(float(q.piete.mean())), 'ani': {int(y): (A(x), sh(x)) for y, x in q.net.groupby(q.index.year)}}; print(n, S[n], flush=True)
cu = np.fmin(cKs, cOs); una('Kraken azi, primele 100', K0, cKs, 100); una('uniunea azi, primele 100', K0 | O0, cu, 100); una('uniunea azi, primele 150', K0 | O0, cu, 150); una('uniunea azi, primele 200', K0 | O0, cu, 200); una('OKX azi, primele 100', O0, cOs, 100); una('Kraken azi la costul celei mai ieftine', K0, np.where(K0, cu, np.nan), 100)
b = Z['Kraken azi, primele 100'].net
for n in list(Z)[1:]: e = Z[n].net - b; s = 36500 * float(e.mean()); t = nw_t(e); S[n]['fata_de_Kraken'] = {'diferenta': round(s, 1), 't': round(t, 2), 'ani': {int(y): round(36500 * float(x.mean()), 1) for y, x in e.groupby(e.index.year)}}; print(n, 'fata de Kraken azi:', S[n]['fata_de_Kraken'])
h = (Z['Kraken azi, primele 100'].net + Z['OKX azi, primele 100'].net) / 2; e = h - b; S['Kraken 100 + OKX 100, jumatate-jumatate (adaugat)'] = {'net': round(36500 * float(h.mean()), 1), 'sharpe': round(float(h.mean() / h.std() * 365 ** .5), 2), 't': round(nw_t(h), 2), 'ani': {int(y): round(36500 * float(x.mean()), 1) for y, x in h.groupby(h.index.year)}, 'fata_de_Kraken': {'diferenta': round(36500 * float(e.mean()), 1), 't': round(nw_t(e), 2)}}; print('jumatate-jumatate', S['Kraken 100 + OKX 100, jumatate-jumatate (adaugat)'])
t = int(np.searchsorted(M.T, pd.Timestamp('2026-12-22'))); top = np.nan_to_num(Lume.rang(np.where(M.E & np.isfinite(M.vp), M.volm, np.nan))[t], nan=1e9) <= 100; ac = {'primele 100 Binance la 22.12.2026: la Kraken': int((top & K0).sum()), 'la OKX': int((top & O0).sum()), 'la cel putin una': int((top & (K0 | O0)).sum())}; print(ac); S['acoperire'] = ac
json.dump(S, open(L + 'burse_lung.json', 'w'), ensure_ascii=False, indent=1, default=float)
