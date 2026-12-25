"""DUPĂ TEST (descriptiv, nu e dovadă): cât s-ar câștiga executând chiar la fotografia semnalului (întârziere ~0) față de 5 minute mai târziu. Pragul de intrare rămâne același."""
import warnings; warnings.simplefilter('ignore')
from test_final import *
rez, QS = pd.read_pickle('test.pkl')
def rand(q, W, k, cost, pe, **kw):
    T, _ = None, None; m, s = q['MS'][W]; mm = np.where(q['t'] >= q.get('t0s', 0), m, np.nan); T = ruleaza(q['t'], q['x'], q['L'], W, k, 300, cost=cost, m=mm, s=s, resetari=q['rd'], pas_exec=pe, **kw); return T
if __name__ == '__main__':
    DV = {q['a'] + '-' + q['b']: q for q in pd.read_pickle(LU + 'dev5_q.pkl')} if os.path.exists(LU + 'dev5_q.pkl') else {}
    for per, q in QS.items():
        for nume, Q in (('DEV', DV.get(per)), ('TEST', q)):
            if Q is None: continue
            for cost in ('imediat', 'formula'):
                r = []
                for pe in (0, 1): s = sumar(rand(Q, 48, 2, cost, pe), Q['luni']); r.append(f"n {s['n']:3d} brut {s.get('brut', 0):+6.1f} fin {s.get('fin', 0):+6.1f} cost {s.get('cost', 0):5.1f} net {s.get('net', 0):+6.1f} (t {s.get('t', 0):+5.2f}) plus {s.get('plus', 0):3.0f}%")
                print(f'{per:20s} {nume:4s} {cost:8s} la aceeași fotografie: {r[0]}  || la următoarea: {r[1]}')
