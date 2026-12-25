"""DEV lung, orar, pe cotații adevărate (ultima fotografie a orei, toate piețele deodată): aur fond–jeton și jeton–jeton, din septembrie/decembrie 2025 până la 4.08.2026. Execuție la ora următoare."""
from perechi import *
import incarca5 as I
def grila_ora(S, a, b):
    q = lambda z: int((z - pd.Timestamp(0)).total_seconds()); T = np.arange(q(a), q(b), 3600); P, B = {}, {}
    for s in S:
        x = pd.read_csv(I._cale(s, 'ora_cotatii')).drop_duplicates('ts'); x['ts'] = np.where(x.ts > 1e11, x.ts // 1000, x.ts); x = x.set_index('ts').reindex(T); bi, k = x.bid.to_numpy(float), x.ask.to_numpy(float); rau = ~((k - bi) / ((k + bi) / 2) <= I.SPREAD_MAX / 1e4); bi, k = np.where(rau, np.nan, bi), np.where(rau, np.nan, k); B[s] = (bi, k); P[s] = (bi + k) / 2
    return T + 3600, P, B
if __name__ == '__main__':
    import warnings; warnings.simplefilter('ignore')
    for fam, a, b, d0 in (('2_aur_fond', 'GLDX', 'XAUT', '2025-12-22'), ('1_aur', 'XAUT', 'PAXG', '2025-09-12')):
        t, P, B = grila_ora([a, b], pd.Timestamp(d0), pd.Timestamp('2026-08-05')); x, L, rd = construieste(fam, a, b, t, P, B, 3600); print(a, b, 'ore cu cotații bune pe amândouă:', int(np.isfinite(x).sum()), 'din', len(x))
        for cost in ('imediat', 'formula'):
            for W, k in ((12, 2), (12, 4), (48, 2), (48, 4), (168, 2), (168, 4)):
                T = ruleaza(t, x, L, W, k, 3600, cost=cost, max_intarziere_s=4 * 3600); s = sumar(T, len(t) / 24 / 30.4); print('  ', cost, W, k, {a_: (float(c) if isinstance(c, np.floating) else c) for a_, c in s.items() if a_ in ('n', 'pe_luna', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau', 'stopuri')})
