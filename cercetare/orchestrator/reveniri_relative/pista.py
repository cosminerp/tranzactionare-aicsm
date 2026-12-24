"""PISTA, nu varianta (adaugat dupa, descriptiv, numai DEV, fara seif): ce urmeaza dupa o urcare relativa de 3 zile cu volum de peste 3 ori normalul, pe panouri cu tot cu monedele scoase. Pe ani si pe felul lunii."""
import runpy, io, contextlib
with contextlib.redirect_stdout(io.StringIO()): S_ = runpy.run_path('supravietuire.py')
from zilnic_a6 import *
tz, L = S_['tz'], regim_luni(); L.index = L.index.to_period('M'); J = {}
for nume, X, idx in (('Binance perpetue, cu cele scoase', S_['X'], S_['X']['idx']), ('Kraken perpetue, cu cele scoase', S_['K'], S_['idx'])):
    e, beta, sg = rezid_zi(X); T, N = e.shape; O = X['o']; Z = np.repeat(np.arange(T)[:, None], N, 1); an = idx.year.to_numpy(); rg = np.array([L.get(p) for p in idx.to_period('M')], dtype=object); z = rul(e, 3) / (intarzie(sg, 2) * 3 ** .5); vr = np.log(np.maximum(rul(X['v'], 3) / 3, 1e-9) / np.maximum(intarzie(X['mv'], 3), 1e-9)); y = {}
    for H in (1, 3): q = np.full((T, N), np.nan); q[:T - H - 1] = O[1 + H:] / O[1:T - H] - 1; y[H] = q - beta[..., 0] * q[:, :1] - beta[..., 1] * q[:, 1:2]
    a = {}
    for sn, sg_ in (('urcare relativa', 1), ('cadere relativa', -1)):
        m = X['top'] & np.isfinite(z) & (sg_ * z >= 2.5) & (vr >= np.log(3)); a[sn] = {'toate': {f'{H}z': tz(y[H][m], Z[m]) for H in y}} | {str(k): {f'{H}z': tz(y[H][m & (an == k)[:, None]], Z[m & (an == k)[:, None]]) for H in y} for k in sorted(set(an))} | {str(k): {f'{H}z': tz(y[H][m & (rg == k)[:, None]], Z[m & (rg == k)[:, None]]) for H in y} for k in ('urcare', 'coborare', 'lateral')}
        # t care tine seama de suprapunere: media pe zi a castigului pe 1 zi, pentru monedele cu semnal in ultimele 3 zile (fara cost)
        on = np.nan_to_num(rul(m.astype(float), 3, 'max', 1)) > 0; d = np.array([np.nanmean(y[1][t][on[t]]) if (on[t] & np.isfinite(y[1][t])).any() else np.nan for t in range(T)]); k = np.isfinite(d); a[sn]['portofoliu egal pe zi, fara cost'] = {'pb_pe_zi': round(1e4 * float(d[k].mean()), 1), 't_NW': round(nw_t(d[k]), 2), 'zile': int(k.sum()), 'monede_pe_zi': round(float(on[k].sum(1).mean()), 1)}
    J[nume] = a
json.dump(J, open(LUCRU + 'pista.json', 'w'), ensure_ascii=False, indent=1)
for a, b in J.items():
    print('##', a)
    for c, d in b.items():
        for f, g in d.items(): print('  ', c, '|', f, '|', g)
