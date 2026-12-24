"""Pragul de siguranta (50.000 USD, 60 pb) pus DUPA portofoliu, ca in aplicatie (piata refuzata: nici intrare, nici adaugare; pozitia veche se poate numai micsora), fata de pus INAINTE (fluxul meu realist)."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/model2'); from rapid_m2 import *
W = Lume(); K = Rapid(W); K.inc = np.load(LM + 'inc_baza.npy'); b, H = K.fa(H=True); LCA = '/home/claude/orch/s_judecator/lucru/cont_ai/'; sp1 = np.load(LM + 'sp1k.npy'); d0, d1 = W.T.get_loc(pd.Timestamp('2022-07-13')), W.T.get_loc(pd.Timestamp('2026-12-23')); R = {}
def carte(H, prag_v=5e4, prag_s=60., sp=W.sp, minim=0.0, scala=1.0, cost_sp=None):
    """H = ponderile sursei (ziua executiei); pozitia contului = tinta filtrata; costul la spreadul dat; ordin minim in USD la 10.000 USD x scala"""
    cs = (6 + np.clip(sp1 if cost_sp is None else cost_sp, 0, 400) / 2) / 1e4; w = np.zeros(W.N); O = []; P = np.zeros((W.n, W.N), 'float32')
    for t in range(d0, d1 + 1):
        ok = (W.kvm[t - 1] >= prag_v) & (sp[t] <= prag_s); T = H[t].astype(float); T = np.where(ok, T, np.where(T * w <= 0, 0., np.sign(w) * np.minimum(np.abs(T), np.abs(w)))); du = T - w
        if minim: du = np.where((np.abs(du) * 1e4 * scala < minim) & ~((T == 0) & (w != 0)), 0., du)
        n = w + du; n = np.where(np.isfinite(W.ko[t]) | (n == 0), n, 0.); r = K.r[t - 1]; O.append((W.T[t], (n * r).sum(), (np.abs(n - w) * cs[t]).sum(), -(n * W.fk[t]).sum(), np.abs(n).sum(), np.abs(n - w).sum(), (n != 0).sum(), n.sum(), (n * np.nan_to_num(W.b1[t - 1])).sum())); P[t] = n; w = n * (1 + r)
    f = pd.DataFrame(O, columns=['zi', 'brut', 'cost', 'finantare', 'expunere', 'rotatie', 'piete', 'net_usd', 'beta_btc']).set_index('zi'); f['net'] = f.brut - f.cost + f.finantare; return f, P
def arata(k, f): R[k] = fisa(f); print(linie(k, R[k]), '| expunere %.2f, dolari neti |%.3f|, beta BTC |%.3f|, piete %.0f' % (f.expunere['2025':].mean(), f.net_usd['2025':].abs().mean(), f.beta_btc['2025':].abs().mean(), f.piete['2025':].mean()))
f0, _ = carte(H, 0, 1e9); arata('fara prag (ordin real de 1.000 USD)', f0); f1, P1 = carte(H); arata('prag DUPA portofoliu, ca in aplicatie', f1); f2, _ = carte(H, minim=10., scala=.23); arata('la fel, ordin minim 10 USD la marimea din cont (0,23)', f2)
g = pd.read_csv(LM + 'flux_cinstit_m2.csv', index_col=0, parse_dates=True); print(linie('prag INAINTE (flux_realist_model2.csv)', fisa(g))); print('corelatii zilnice in seif: dupa-inainte %.2f, dupa-publicat %.2f' % (f1.net['2025':].corr(g.net['2025':]), f1.net['2025':].corr(b.net['2025':])))
i = slice(W.T.get_loc(pd.Timestamp('2025-01-01')), d1 + 1); ok = (W.kvm[i.start - 1:i.stop - 1] >= 5e4) & (W.sp[i] <= 60); e = np.abs(H[i]); print('partea din expunerea modelului pe piete refuzate: seif %.0f%%, ultimele 90 de zile %.0f%%; piete refuzate pe zi %.0f din %.0f' % (100 * (e * ~ok).sum() / e.sum(), 100 * (e * ~ok)[-90:].sum() / e[-90:].sum(), ((e > 0) & ~ok).sum(1).mean(), (e > 0).sum(1).mean()))
f1[['brut', 'cost', 'finantare', 'net', 'expunere']].to_csv(LCA + 'flux_m2_ca_in_aplicatie.csv', float_format='%.7f'); json.dump(R, open(LCA + 'rez_filtru.json', 'w'), default=float, indent=1)
