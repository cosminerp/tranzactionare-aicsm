"""Martori (DEV): scoruri inventate, cu aceeasi inertie ca scorul modelului (autocorelatie zilnica), trecute prin acelasi portofoliu, aceleasi piete, aceeasi banda. Se compara brutul + finantarea si netul. python3 martori.py 200 ARB_7L LIN_S"""
from runda import *
n_ = int(sys.argv[1]); M, S = incarca(); s = [S[k] for k in sys.argv[2:]]; O = {}
for pn in ('kraken', 'binance'):
    d, W = M.ruleaza(s, pn, neted=1, H=7.); a = float((d.brut + d.fin).mean() * 36500); b = float(d.net.mean() * 36500); rot = float(d.rotatie.mean()); d0 = M.d0k if pn == 'kraken' else M.d0b
    def inventat(g, rho):
        z = np.zeros((len(M.T), M.N), np.float32); z[d0] = g.normal(size=M.N)
        for t in range(d0 + 1, len(M.T)): z[t] = rho * z[t - 1] + (1 - rho ** 2) ** .5 * g.normal(size=M.N)
        return [np.where(M.E, z, np.nan)]
    rho = min((.80, .85, .88, .91, .94), key=lambda r: abs(M.ruleaza(inventat(np.random.default_rng(1), r), pn, neted=1, H=7.)[0].rotatie.mean() - rot)); X = []
    for q in range(n_): x, _ = M.ruleaza(inventat(np.random.default_rng(100 + q), rho), pn, neted=1, H=7.); X.append((36500 * (x.brut + x.fin).mean(), 36500 * x.net.mean(), x.net.mean() / x.net.std() * 365 ** .5))
    X = np.array(X); sh = float(d.net.mean() / d.net.std() * 365 ** .5); O[pn] = {'martori': n_, 'inertia': rho, 'model_brut_cu_finantare': round(a, 1), 'martor_mediu': round(X[:, 0].mean(), 1), 'martor_p95': round(float(np.quantile(X[:, 0], .95)), 1), 'bate_pct_brut': round(100 * float((X[:, 0] < a).mean()), 1), 'model_net': round(b, 1), 'martor_net_mediu': round(X[:, 1].mean(), 1), 'martor_net_p95': round(float(np.quantile(X[:, 1], .95)), 1), 'bate_pct_net': round(100 * float((X[:, 1] < b).mean()), 1), 'sharpe_model': round(sh, 2), 'sharpe_martor_max': round(float(X[:, 2].max()), 2)}; print(pn, O[pn], flush=True)
json.dump(O, open(L + 'martori.json', 'w'), ensure_ascii=False, indent=1)
