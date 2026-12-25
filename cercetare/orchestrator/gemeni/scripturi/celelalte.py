"""După TEST: celelalte cinci variante, numai pentru robustețe (alegerea nu se schimbă)."""
from viteza import *
if __name__ == '__main__':
    O = {}
    for cost in ('imediat', 'formula'):
        for per, q in QS.items():
            L = []
            for W, k in VAR: T = rand(q, W, k, cost, 1); s = sumar(T, q['luni']); O[f'{q["fam"]}|{per}|{cost}|W{W} k{k}'] = {a: (float(v) if isinstance(v, (np.floating, np.integer)) else v) for a, v in s.items()}; L.append(f"W{W}k{k}: {s['n']} × {s.get('net', 0):+.0f} (t {s.get('t', 0):+.1f}, {s.get('plus', 0)}%)")
            print(f'{cost:8s} {per:18s}', ' | '.join(L))
    json.dump(O, open(LU + 'test_variante.json', 'w'), indent=1)
