"""DEV-ul verilor (5–8) și DEV-ul lung orar, salvate pentru rezultat.json. Aceleași rulări ca dev5_fam.py și dev_ora.py."""
import sys, warnings; warnings.simplefilter('ignore')
from dev5 import *
from dev_ora import grila_ora
f = lambda s: {a: (float(v) if isinstance(v, (np.floating, np.integer)) else v) for a, v in s.items() if a in ('n', 'pe_luna', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau')}
O = {}
for fam in [f_ for f_ in ('5_coreea', '6_petrol', '7_mstr', '8_coin') if f_ in sys.argv[1:]]:
    q = pd.read_pickle(LU + f'dev5_{fam}.pkl')[0]
    for cost in ('imediat', 'formula'):
        for W, k in VAR: O[f"{q['a']}-{q['b']}|{cost}|W{W} k{k}"] = f(sumar(ruleaza_var(q, W, k, cost), q['luni']))
for fam, a, b, d0 in () if 'lung' not in sys.argv else (('2_aur_fond', 'GLDX', 'XAUT', '2025-12-22'), ('1_aur', 'XAUT', 'PAXG', '2025-09-12')):
    t, P, B = grila_ora([a, b], pd.Timestamp(d0), pd.Timestamp('2026-08-05')); x, L, rd = construieste(fam, a, b, t, P, B, 3600)
    for cost in ('imediat', 'formula'):
        for W, k in VAR: O[f'{a}-{b}|DEV lung, orar, până la 4.08.2026|{cost}|W{W} k{k}'] = f(sumar(ruleaza(t, x, L, W, k, 3600, cost=cost, max_intarziere_s=4 * 3600), len(t) / 24 / 30.4))
_f = LU + 'dev_veri_si_lung.json'; O = {**(json.load(open(_f)) if os.path.exists(_f) else {}), **O}; json.dump(O, open(_f, 'w'), ensure_ascii=False, indent=1); print(len(O))
