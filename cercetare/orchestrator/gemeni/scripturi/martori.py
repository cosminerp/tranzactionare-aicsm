"""M2: gemeni falși (piciorul B luat cu 1, 2, 3, 5, 8 zile mai devreme). M3: prețuri vechi (ultima tranzacție a orei). Plus celelalte cinci variante, numai pentru robustețe, după deschiderea TESTULUI."""
from test_final import *
def m2(fam, a, b, t0, t1, cost):
    q = pregateste_test(fam, a, b, t0 - pd.Timedelta(days=8), t1); S = q['S']; R = []
    for zile in (1, 2, 3, 5, 8):
        d = zile * 288; P = dict(q['P']); B = dict(q['B']); mut = lambda v: np.r_[np.full(d, np.nan), v[:-d]]
        for s in S[1:]: P[s] = mut(P[s]); B[s] = (mut(B[s][0]), mut(B[s][1]))
        x, L, rd = construieste(fam, a, b, q['t'], P, B, 300); m, s_ = reper(q['t'], x, W0, 300); m = np.where(q['t'] >= (t0 - pd.Timestamp(0)).total_seconds(), m, np.nan); R.append(ruleaza(q['t'], x, L, W0, K0, 300, cost=cost, m=m, s=s_, resetari=rd))
    return pd.concat(R)
if __name__ == '__main__':
    proba = '--proba' in sys.argv; O = {}
    for fam, a, b in FAM:
        if fam not in GEMENI and '--toate' not in sys.argv: continue
        if '--sox' in sys.argv and fam != '4_sox': continue
        t0, t1 = (pd.Timestamp('2026-09-14'), DEV_FIN) if proba else (T0K + pd.Timedelta(days=8) if fam == '5_coreea' else T0 + pd.Timedelta(days=9), T1)
        for cost in ('imediat', 'formula'):
            try: T = m2(fam, a, b, t0, t1, cost); s = sumar(T, 5 * (t1 - t0).days / 30.4); O[f'{fam}|{a}-{b}|{cost}'] = {k: (float(v) if isinstance(v, np.floating) else v) for k, v in s.items() if k in ('n', 'brut', 'fin', 'cost', 'net', 't', 't_brut', 'plus')}; print(fam, a, b, cost, O[f'{fam}|{a}-{b}|{cost}'])
            except Exception as e: print(fam, a, b, repr(e)[:150])
    _f = LU + ('m2_proba.json' if proba else 'm2_test.json'); O = {**(json.load(open(_f)) if os.path.exists(_f) and '--sox' in sys.argv else {}), **O}; json.dump(O, open(_f, 'w'), indent=1)
