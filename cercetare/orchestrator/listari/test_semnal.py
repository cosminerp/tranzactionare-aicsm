"""Reproduce fluxul motorului numai cu semnal.py, pe universul Kraken corectat, cu datele TĂIATE la fiecare zi (dovada că nu se uită înainte). Numai DEV."""
import sys, time; sys.path.insert(0, '/home/claude/orch/s_listari/livrare'); from motor import *; import semnal
def ruleaza(var, de_la='2024-01-01', pana='2024-12-31', F=None):
    F = F or Fata('KC'); v = VAR[var]; p = dict(semnal.PARAM, a=v['a'], b=v['b']); C = pd.DataFrame(F.C, index=F.zile, columns=F.S); V = pd.DataFrame(np.where(F.viu, F.V, np.nan), index=F.zile, columns=F.S)
    A, _ = nasteri(); nast = {x: A.get(m, pd.Timestamp('2018-01-01')) for x, m in zip(F.S, F.M)}; poz = {}; net = []; loc = {x: i for i, x in enumerate(F.S)}; Z = F.zile[(F.zile >= de_la) & (F.zile <= pana)]
    for z in Z:
        t = F.zile.get_loc(z); d = {'c': C[:z - pd.Timedelta(days=1)], 'vol_usd': V[:z - pd.Timedelta(days=1)], 'nasteri': nast, 'btc': 'PF_XBTUSD', 'eth': 'PF_ETHUSD'}      # nimic din ziua z
        nou = {x: a for x, a in semnal.pas(d, z, poz, p).items() if F.exista[t, loc[x]]}; cost = sum(abs(nou.get(x, 0) - poz.get(x, 0)) * F.cost[t, loc[x]] for x in set(nou) | set(poz))
        net.append(sum(a * F.R[t, loc[x]] - a * (F.Flong if a > 0 else F.Fshort)[t, loc[x]] for x, a in nou.items()) - cost); poz = {x: a * (1 + F.R[t, loc[x]]) for x, a in nou.items()}
    m = simuleaza(F, v, de_la=pd.Timestamp(de_la), pana=pd.Timestamp(pana)).net; r = pd.Series(net, index=Z); return r, m
if __name__ == '__main__':
    t0 = time.time(); F = Fata('KC')
    for var in sys.argv[1:] or ['F14_90']:
        r, m = ruleaza(var, F=F); dif = float((r - m).abs().max()); print(var, 'zile', len(r), 'diferența maximă pe zi', dif, 'suma semnal', round(100 * r.sum(), 3), 'suma motor', round(100 * m.sum(), 3), round(time.time() - t0, 1), 's'); assert dif < 1e-6, 'semnalul NU reproduce motorul'
    print('OK: semnalul reproduce fluxul')
