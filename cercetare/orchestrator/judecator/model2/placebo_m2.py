from rapid_m2 import *
t0 = time.time(); W = Lume(); K = Rapid(W); K.inc = np.load(LM + 'inc_baza.npy'); b = K.fa(); N = int(sys.argv[1]); sd = int(sys.argv[2]); rng = np.random.default_rng(sd); P = []
for _ in range(N): f = K.fa(perm=rng.permutation(W.N)); P.append([36500 * x.mean() for x in (f.net, f.brut, f.net['2025':], f.net[:'2024'], f.rotatie / 365)] + [f.net.mean() / f.net.std() * 365 ** .5])
P = np.array(P); o = [36500 * x.mean() for x in (b.net, b.brut, b.net['2025':], b.net[:'2024'])]; R = {'N': N}
for j, n in enumerate(('net tot', 'brut tot', 'net seif', 'net DEV')): R[n] = {'adevarat': o[j], 'amestecat': P[:, j].mean(), 'sd': P[:, j].std(), 'p': (1 + (P[:, j] >= o[j]).sum()) / (N + 1)}
print({k: ({a: round(float(c), 4) for a, c in v.items()} if isinstance(v, dict) else v) for k, v in R.items()}, 'rotatie placebo', round(P[:, 4].mean(), 3), 'adevarat', round(b.rotatie.mean(), 3), '| timp', round(time.time() - t0, 1)); json.dump(R, open(LM + f'rez_placebo_{sd}.json', 'w'), default=float, indent=1)
