"""Descriptiv, numai DEV (22.04.2022-31.12.2024): F7 pe 40 de liste aleatorii de monede Binance, de aceeași mărime cu universul Kraken din fiecare zi. Întreabă dacă minusul de pe Kraken e neobișnuit pentru liste atât de mici."""
from motor import *
Fb = finantare_binance(); P = pregateste(piata('binance')); F = aliniaza(P, Fb); K = costuri(P); Z = P['zile']; Kr = pregateste(piata('kraken'), vmin=25000.); nk = pd.Series(Kr['U'].sum(1), index=Kr['zile']).reindex(Z).fillna(0).astype(int).to_numpy()
i0, i1 = Z.get_loc('2022-04-01'), Z.get_loc('2025-01-01'); M7 = medie(F, 7)
for k in ('r', 'sig', 'beta', 'med', 'U', 'salt', 'ultim', 'o', 'c', 'v'): P[k] = P[k][i0:i1]
P['zile'] = Z[i0:i1]; F, K, M7, nk = F[i0:i1], K[i0:i1], M7[i0:i1], nk[i0:i1]; U0 = P['U'].copy(); ib = P['btc']; rng = np.random.default_rng(20261224); T, N = U0.shape; O = []
for q in range(int(sys.argv[1]) if len(sys.argv) > 1 else 40):
    pr = rng.random(N); pr[ib] = -1; U = np.zeros_like(U0)
    for t in range(T): j = np.where(U0[t])[0]; U[t, j[np.argsort(pr[j])[:max(nk[t], 10)]]] = True
    P['U'] = U; d = simuleaza(P, ponderi(rang(M7, U), P), F, K); x = d['2022-04-22':DEV_PANA]; g = float(x['exp'].mean()); n = pd.Series(((x.pret + x.fin - x.cost) / g).to_numpy(), index=x.index); O.append([36500 * float(n.mean()), nw_t(n)] + [100 * float(n[str(y)].sum()) for y in (2022, 2023, 2024)])
O = np.array(O); R = {'liste': len(O), 'net_an_medie': round(O[:, 0].mean(), 1), 'net_an_abatere': round(O[:, 0].std(ddof=1), 1), 't_mediu': round(O[:, 1].mean(), 2), 'liste_sub_-6.1_pct': round(100 * float((O[:, 0] < -6.1).mean())), 'liste_pe_plus_pct': round(100 * float((O[:, 0] > 0).mean())), 'pe_ani_medie': dict(zip(('2022', '2023', '2024'), O[:, 2:].mean(0).round(1).tolist())), 'pe_ani_abatere': dict(zip(('2022', '2023', '2024'), O[:, 2:].std(0, ddof=1).round(1).tolist()))}
print(R); json.dump(R, open(L + 'liste_aleatorii.json', 'w'), ensure_ascii=False, indent=1)
