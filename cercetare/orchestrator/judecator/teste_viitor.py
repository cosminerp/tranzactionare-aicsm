from rapid import *
import time, copy
t0 = time.time(); X = Date(); P = pregateste(X); K = teren_kraken(X, P); R0 = type('R0', (Reg,), {'iesire': 120}); FIN = finantare_tinere(X); REZ = {}
# 1) taierea viitorului: sterg tot ce e dupa 00:00 in ziua d si refac tinta zilei d; trebuie sa iasa identic
def tinte_zi(X, P, d):
    el = np.isfinite(P['sem'][d]) & np.isfinite(P['vz'][d]) & (P['vz'][d] > 0) & np.isfinite(P['beta'][d]) & (P['vm'][d] >= R0.volmin); e = np.flatnonzero(el); o = e[np.argsort(-P['vm'][d, e], kind='stable')][:100]; o = np.sort(o); return dict(zip(o, tinta(P['sem'][d, o], P['vz'][d, o], P['beta'][d, o], .10)))
rng = np.random.default_rng(3); mx = 0; zl = rng.choice(np.arange(X.zile.get_loc(pd.Timestamp('2025-01-01')), X.T - 2), 12, replace=False)
for d in zl:
    Y = copy.copy(X); 
    for a in ('o', 'c', 'vol', 'fzi', 'bo', 'bc', 'bv'): m = getattr(X, a).copy(); m[d:] = np.nan; setattr(Y, a, m)
    lim = int(X.zile[d].timestamp() // 60); Y.fzi = X.finantare_zi(X.F[X.F['min'] <= lim]); a, b = tinte_zi(X, P, d), tinte_zi(Y, pregateste(Y), d); assert set(a) == set(b); mx = max(mx, max(abs(a[k] - b[k]) for k in a))
print('taierea viitorului pe 12 zile alese la intamplare: diferenta maxima a ponderilor', mx); REZ['taierea_viitorului_dif_max'] = mx
# 2) semnul finantarii: prima (perpetuu peste spot) pozitiva trebuie sa mearga cu finantare pozitiva
pr = pd.read_csv(D + 'binance_prima_zilnic.csv.gz', usecols=['simbol', 'ts', 'o', 'c']); pr['zi'] = pd.to_datetime(pr.ts, unit='ms'); pr = pr[(pr.zi >= '2025-01-01') & (pr.zi < TAIERE)]; q = ((pr.o + pr.c) / 2).to_numpy(); pp = pd.DataFrame({'zi': pr.zi, 's': pr.simbol, 'q': q}).pivot_table(index='zi', columns='s', values='q').reindex(index=X.zile, columns=X.b).to_numpy(); m = np.isfinite(pp) & np.isfinite(X.fzi); m[:X.zile.get_loc(pd.Timestamp('2025-01-01'))] = False
from scipy.stats import spearmanr; r1 = spearmanr(pp[m], X.fzi[m])[0]; m2 = np.isfinite(X.kf) & np.isfinite(X.fzi) & np.isfinite(X.bc) & np.isfinite(X.c); bz = X.c / X.bc; bz = np.log(bz / 10.0 ** np.round(np.log10(bz))); r2 = spearmanr(X.kf[m2], X.fzi[m2])[0]; r3 = spearmanr(bz[m2], X.kf[m2])[0]; print('semnul: prima Binance cu finantarea Binance rho %.2f | finantarea Kraken cu cea Binance rho %.2f | pretul Kraken peste Binance cu finantarea Kraken rho %.2f' % (r1, r2, r3)); REZ['semn'] = [r1, r2, r3]
# 3) dubluri: doua contracte Kraken vii deodata, in univers, cu randamente aproape identice
ret = P['ret'][-722:]; u = K.el[-722:] == 1; ks = np.flatnonzero(u.sum(0) > 30); du = []
for i in range(len(ks)):
    for j in range(i + 1, len(ks)):
        w = u[:, ks[i]] & u[:, ks[j]]
        if w.sum() > 30: r = np.corrcoef(np.nan_to_num(ret[w, ks[i]]), np.nan_to_num(ret[w, ks[j]]))[0, 1]; (du.append((X.k[ks[i]], X.k[ks[j]], round(r, 3), int(w.sum()))) if r > .97 else None)
print('perechi de contracte cu corelatie peste 0,97 tinute deodata:', du); REZ['dubluri'] = du; print('acelasi contract Binance folosit de doua contracte Kraken:', len(X.b) - len(set(X.b)))
# 4) placebo pe DEV si pe toata istoria
for nume, (w, a, z, N) in {'DEV': ('2022-03-23', '2022-04-22', '2024-12-31', 300), 'toata istoria': ('2022-03-23', '2022-04-22', '2026-12-23', 200)}.items():
    b = K.fa(w, z)[a:]; ob = b.net.mean() * 36500, b.brut.mean() * 36500; pl = []
    for _ in range(N): r = K.fa(w, z, perm=rng.permutation(K.S))[a:]; pl.append((r.net.mean() * 36500, r.brut.mean() * 36500))
    pl = np.array(pl); REZ['placebo ' + nume] = {'N': N, 'net': ob[0], 'net_amestecat': pl[:, 0].mean(), 'p_net': (1 + (pl[:, 0] >= ob[0]).sum()) / (N + 1), 'pret': ob[1], 'pret_amestecat': pl[:, 1].mean(), 'p_pret': (1 + (pl[:, 1] >= ob[1]).sum()) / (N + 1)}; print('placebo', nume, {k: round(float(v), 3) for k, v in REZ['placebo ' + nume].items()}, round(time.time() - t0))
json.dump(REZ, open(L + 'rez_viitor.json', 'w'), default=float, indent=1)
