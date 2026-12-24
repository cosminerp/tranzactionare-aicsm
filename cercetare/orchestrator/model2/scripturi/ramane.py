"""Ce ramane din fluxul meu dupa scoaterea volatilitatii mici, a trendului si a fluxului de finantare (regresie saptamanala, erori HAC). python3 ramane.py dev | seif (seif numai dupa deschidere)"""
import sys, json, os, numpy as np, pandas as pd
FX = '/home/claude/orch/comun/fluxuri/'; L = '/home/claude/orch/s_model2/lucru/'
def ia(n): return pd.read_csv(FX + n + '.csv', index_col=0, parse_dates=True).net
def reg(y, X, Lg=4):
    X = np.column_stack([np.ones(len(y)), X]); XX = np.linalg.inv(X.T @ X); b = XX @ X.T @ y; u = (y - X @ b)[:, None] * X; Q = u.T @ u
    for k in range(1, Lg + 1): G = u[k:].T @ u[:-k]; Q += (1 - k / (Lg + 1)) * (G + G.T)
    V = XX @ Q @ XX; return b, b / np.sqrt(np.diag(V))
def masura(per, eu=None):
    eu = ia('model2') if eu is None else eu; a, z = per; o = {}
    S = {'vol_mica': ['vol_mica'], 'trend': ['trend_saptamanal_kraken', 'trend_btc_eth'], 'finantare': ['finantare'], 'model_A_kraken': ['model_A_kraken'], 'listari': ['listari'], 'vol_mica + trend + finantare': ['vol_mica', 'trend_saptamanal_kraken', 'trend_btc_eth', 'finantare']}
    for k, v in S.items():
        v = [q for q in v if os.path.exists(FX + q + '.csv')]
        if not v: continue
        j = pd.concat([eu.rename('eu')] + [ia(q).rename(q) for q in v], axis=1).loc[a:z].dropna().resample('W').sum(); b, t = reg(j.eu.to_numpy(), j[v].to_numpy())
        o[k] = {'saptamani': len(j), 'net_an': round(5214 * float(j.eu.mean()), 1), 'ramane_an': round(5214 * float(b[0]), 1), 't_ramane': round(float(t[0]), 2), 'beta': {q: round(float(x), 3) for q, x in zip(v, b[1:])}, 'corelatie': {q: round(float(j.eu.corr(j[q])), 2) for q in v}}
    return o
if __name__ == '__main__':
    per = {'dev': ('2022-07-13', '2024-12-31'), 'seif': ('2025-01-01', '2026-12-23')}[sys.argv[1]]
    if sys.argv[1] == 'seif': assert os.path.exists(L + 'seif_model2.json'), 'seiful nu e deschis'
    r = masura(per); json.dump(r, open(L + f'ramane_{sys.argv[1]}.json', 'w'), ensure_ascii=False, indent=1)
    for k, v in r.items(): print(k, v)
