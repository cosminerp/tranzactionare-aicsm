"""Probe sintetice: motorul găsește o revenire sădită, pierde exact costul pe un mers la întâmplare și nu se uită în viitor."""
import numpy as np, pandas as pd
from motor import *
def lume(n=20000, theta=.05, sd=8., sd_com=15., hs=1.0, seed=0, fals=False):
    r = np.random.default_rng(seed); com = np.cumsum(r.normal(0, sd_com, n)) / 1e4; u = np.zeros(n)
    for i in range(1, n): u[i] = (1. if fals else 1 - theta) * u[i - 1] + r.normal(0, sd)
    a, b = 100 * np.exp(com + u / 2e4), 100 * np.exp(com - u / 2e4); t = np.arange(n) * 300 + 1.79e9; z = np.zeros(n)
    return t, np.log(a / b), [Picior('A', a * (1 - hs / 1e4), a * (1 + hs / 1e4), z, z, 1.), Picior('B', b * (1 - hs / 1e4), b * (1 + hs / 1e4), z, z, -1.)]
for nume, kw in (('revenire sădită', {}), ('mers la întâmplare', dict(fals=True, sd=4.))):
    S = []
    for sd in range(6):
        t, x, L = lume(seed=sd, **kw); S.append(ruleaza(t, x, L, 48, 2, 300))
    T = pd.concat(S); print(nume, sumar(T, 6 * 20000 / 288 / 30.4))
# contabilitate: netul = suma banilor pe picioare, calculată separat
t, x, L = lume(seed=3); T = ruleaza(t, x, L, 48, 2, 300); r = T.iloc[5]; e, q, p = int(r.e), int(r.q), r.p
g = p * ((L[0].mij[q] / L[0].mij[e] - 1) - (L[1].mij[q] / L[1].mij[e] - 1)) * 1e4; c = sum(12 + y.jum[e] + y.jum[q] for y in L); print('contabilitate', round(r.net_pb - (g - c), 9))
# viitorul schimbat nu mișcă trecutul
y = x.copy(); y[12000:] += .05; T2 = ruleaza(t, y, L, 48, 2, 300); lim = t[11990]; a, b = T[T.t_iesire < lim], T2[T2.t_iesire < lim]; print('trecut identic', len(a) == len(b) and np.allclose(a.net_pb, b.net_pb))
# finanțarea: LONG A plătește 1 pb/oră, nimic altceva
n = 3000; t = np.arange(n) * 300 + 1.79e9; o = np.ones(n); L = [Picior('A', 100 * o, 100 * o, 1e-4 * o, 0 * o, 1.), Picior('B', 100 * o, 100 * o, 0 * o, 0 * o, -1.)]
T = ruleaza(t, 0 * o, L, 12, 2, 300, m=0 * o, s=1e-4 * o, intrari=[(10, 1, 120), (400, -1, 240)]); print('finanțare', T[['p', 'ore', 'finantare_pb', 'cost_pb', 'net_pb']].to_string())
