"""Date mai bune, aceleasi variante si aceleasi decizii: costul din spreadul istoric Kraken (cost_istoric) si finantarea reala Binance (LONG plateste, SHORT incaseaza). Numai DEV. greu python3 date_bune.py"""
from variante import *; from zilnic_a6 import *; J = {}
def pune(k, n, z):
    r = rezumat(z); a = z.brut - z.cost_asteptare + z.finantare; J.setdefault(n, {})[k] = {q: r[q] for q in ('brut_an', 'cost_imediat_an', 'cost_asteptare_an', 'finantare_an', 'net_prudent_an', 't_net_prudent', 'net_asteptare_an', 't_net_asteptare', 'ani_net_prudent')} | {'lateral_asteptare': pe_regim(a)['lateral'], 'lateral_imediat': pe_regim(z.brut - z.cost + z.finantare)['lateral']}
    print(f"{k:8s} {n}: brut {r['brut_an']:+.1f} | cost istoric imediat {r['cost_imediat_an']:.1f}, asteptare {r['cost_asteptare_an']:.1f} | finantare reala {r['finantare_an']:+.1f} | NET {r['net_prudent_an']:+.1f} (t {r['t_net_prudent']}) | asteptare {r['net_asteptare_an']:+.1f} (t {r['t_net_asteptare']}) | lateral asteptare {J[n][k]['lateral_asteptare']}", flush=True)
for k in ('binance', 'kraken'):
    X = pregateste(incarca(k)); ci, ca = costuri_istorice(X); fr = finantare_reala(X)
    for n, f in (('A1', A1), ('A2', A2), ('A3', A3), ('A4', A4), ('A5', A5), ('B1', B1), ('B2', B2), ('C1', C1), ('C2', C2), ('D1', D1)): pune(k, n, ruleaza(X, f(X), 0, ci, ca, fr)[0])
    pune(k, 'C3', C3(X, ci_=ci, ca_=ca, fr=fr)[0])
Y = incarca_perp(); ci, ca = costuri_istorice(Y); pune('binance', 'A6', ruleaza_zi(Y, pune_a6(Y), 0, ci, ca, finantare_reala(Y))[0]); json.dump(J, open(LUCRU + 'date_bune.json', 'w'), ensure_ascii=False, indent=1, default=str)
