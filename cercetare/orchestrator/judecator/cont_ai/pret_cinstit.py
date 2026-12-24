"""Executia la inchiderea primei bare orare Kraken cu volum de DUPA semnal (00:00), in loc de deschiderea barei (= ultimul pret dinainte): trenduri, MODEL2 ca in aplicatie, contul intreg."""
import sys, io, contextlib, time; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/model2'); sys.path.insert(1, '/home/claude/orch/s_judecator/livrare/cont_comun'); sys.path.insert(2, '/home/claude/orch/s_judecator/livrare/cont_ai')
t0 = time.time()
with contextlib.redirect_stdout(io.StringIO()): import trenduri_mele as TM
from motorul_meu import Date, masura, nw_t, L, D
import numpy as np, pandas as pd, json
LCA = '/home/claude/orch/s_judecator/lucru/cont_ai/'; z = np.load(L + 'ore.npz'); X = Date(); v, c = z['vol'], z['c']; prima = np.full(v.shape[1:], np.nan); ora = np.full(v.shape[1:], np.nan)
for h in range(7): k = np.isnan(prima) & (np.nan_to_num(v[h]) > 0) & np.isfinite(c[h]); prima[k] = c[h][k]; ora[k] = h + 1
P = pd.DataFrame(prima, X.zile, X.k); print('prima bara cu volum dupa 00:00 se inchide la: 01:00 in %.1f%% din cazuri, 02:00 in %.1f%%, mai tarziu %.1f%%' % tuple(100 * np.mean(q) for q in ((ora[np.isfinite(ora)] == 1), (ora[np.isfinite(ora)] == 2), (ora[np.isfinite(ora)] > 2))))
R = {}
def arata(n, a, b, de='2022-07-13'):
    q = {k: {p: masura(x.net[u:w]) for p, u, w in (('seif', '2025', '2026'), ('DEV', de, '2024'), ('tot', de, '2026'))} for k, x in (('la deschidere', a), ('la prima bara de dupa', b))}; R[n] = q; print(n, '|', ' | '.join(f"{k}: seif {q[k]['seif']['net_an']:.1f} (S {q[k]['seif']['sharpe']:.2f}), DEV {q[k]['DEV']['net_an']:.1f} ({q[k]['DEV']['sharpe']:.2f}), tot {q[k]['tot']['net_an']:.1f} ({q[k]['tot']['sharpe']:.2f}, t {q[k]['tot']['t']:.2f})" for k in q))
PO = lambda KO: P.reindex(index=TM.T, columns=KO.columns).where(KO.notna()).fillna(KO)
KK = TM.KK; TIK = {d: {k: x[c_] for c_, k in zip(TM.SB, KK) if c_ in x} for d, x in TM.TI.items()}; a1 = TM.motor(TIK, TM.KO[KK], TM.KC[KK], TM.co, TM.fi, '2022-03-24'); b1 = TM.motor(TIK, PO(TM.KO[KK]), TM.KC[KK], TM.co, TM.fi, '2022-03-24'); arata('trend BTC/ETH (preturi Kraken)', a1, b1)
cs = ((6 + TM.SP.clip(0, 400) / 2) / 1e4).to_numpy(); b2 = TM.motor(TM.TI2, PO(TM.KO), TM.KC, cs, TM.FK.to_numpy(), '2022-03-31'); arata('trend saptamanal Kraken', TM.f2, b2)
b2z = TM.motor({d + 7: x for d, x in TM.TI2.items()}, TM.KO, TM.KC, cs, TM.FK.to_numpy(), '2022-04-07') if False else None
for n, f in (('trend_btc_eth', b1), ('trend_saptamanal', b2)): f.to_csv(LCA + f'cinstit_{n}.csv', float_format='%.7f')
# MODEL2 ca in aplicatie
from rapid_m2 import *; import importlib.util
W = Lume(); K0 = Rapid(W); q = np.full((W.n, W.N), np.nan); cx = {k: i for i, k in enumerate(X.k)}; t_ = X.zile.get_indexer(W.T)
for i, k in enumerate(W.kr):
    if k in cx: ok = t_ >= 0; q[ok, i] = prima[t_[ok], cx[k]]
q = np.where(np.isfinite(q) & np.isfinite(W.ko), q, W.ko); inc = np.load(LM + 'inc_baza.npy'); K = Rapid(W, pret=q); K.inc = inc; b, H = K.fa(H=True); K0.inc = inc; o0, H0 = K0.fa(H=True); arata('MODEL2 publicat', o0, b); sp1 = np.load(LM + 'sp1k.npy'); d0, d1 = W.T.get_loc(pd.Timestamp('2022-07-13')), W.T.get_loc(pd.Timestamp('2026-12-23'))
def carte(H, K):
    cst = (6 + np.clip(sp1, 0, 400) / 2) / 1e4; w = np.zeros(W.N); O = []
    for t in range(d0, d1 + 1):
        ok = (W.kvm[t - 1] >= 5e4) & (W.sp[t] <= 60); T_ = H[t].astype(float); T_ = np.where(ok, T_, np.where(T_ * w <= 0, 0., np.sign(w) * np.minimum(np.abs(T_), np.abs(w)))); du = T_ - w; du = np.where((np.abs(du) * 1e4 * .23 < 10) & ~((T_ == 0) & (w != 0)), 0., du); n = w + du; n = np.where(np.isfinite(W.ko[t]) | (n == 0), n, 0.); r = K.r[t - 1]; O.append((W.T[t], (n * r).sum(), (np.abs(n - w) * cst[t]).sum(), -(n * W.fk[t]).sum(), np.abs(n).sum())); w = n * (1 + r)
    f = pd.DataFrame(O, columns=['zi', 'brut', 'cost', 'finantare', 'expunere']).set_index('zi'); f['net'] = f.brut - f.cost + f.finantare; return f
m0, m1 = carte(H0, K0), carte(H, K); arata('MODEL2 ca in aplicatie (prag, ordin real, minim 10 USD)', m0, m1); m1.to_csv(LCA + 'cinstit_model2.csv', float_format='%.7f')
# contul
import cont_meu as CM
def conte(tb, ts, m2_):
    N, E = CM.date_flux()
    for s, f in (('trend_btc_eth', tb), ('trend_saptamanal', ts), ('model2', m2_)): u = f.index[f.index >= '2022-07-13']; N.loc[u, s] = f.net[u]; E.loc[u, s] = f.expunere[u]
    return CM.cont(N, E), CM.cont(N, E, incepe_de_la_zero='2025-01-01')['2025':]
for n, a in (('contul la deschidere (preturi Kraken)', (a1, TM.f2, m0)), ('contul la prima bara de dupa', (b1, b2, m1))): t, s = conte(*a); R[n] = {'seif': CM.fisa(s.net), 'DEV': CM.fisa(t.net[:'2024']), 'tot': CM.fisa(t.net)}; x = R[n]; print(n, '| SEIF %.1f S %.2f t %.2f DD %.1f | DEV %.1f S %.2f DD %.1f | TOT %.1f S %.2f t %.2f DD %.1f' % (x['seif']['net_an'], x['seif']['sharpe'], x['seif']['t'], x['seif']['scadere'], x['DEV']['net_an'], x['DEV']['sharpe'], x['DEV']['scadere'], x['tot']['net_an'], x['tot']['sharpe'], x['tot']['t'], x['tot']['scadere'])); (pd.to_pickle({'tot': t, 'seif': s}, LCA + 'cont_cinstit.pkl') if 'dupa' in n else None)
json.dump(R, open(LCA + 'rez_pret_cinstit.json', 'w'), default=float, indent=1); print('timp', round(time.time() - t0, 1))
