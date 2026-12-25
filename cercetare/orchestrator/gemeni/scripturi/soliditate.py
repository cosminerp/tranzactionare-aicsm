"""După TEST, descriptiv: cât de solid e plusul de la aur-fond și Nasdaq. Nimic de aici nu schimbă verdictul."""
import warnings; warnings.simplefilter('ignore')
from rand_x import *
import incarca5 as I5
def fuga(fam, a, b, t0, t1, plafon=None, spread=100., pas=1, W=48, k=2, cost='imediat'):
    I5.SPREAD_MAX = spread; q = pregateste_test(fam, a, b, t0, t1); I5.SPREAD_MAX = 100.
    if plafon:
        for l in q['L']: l.rata = np.clip(l.rata, -plafon / 1e4, plafon / 1e4); l.fmed = np.clip(l.fmed, -plafon / 1e4, plafon / 1e4)
    m, s = q['MS'][W]; T = ruleaza(q['t'], q['x'], q['L'], W, k, 300, cost=cost, m=np.where(q['t'] >= q['t0s'], m, np.nan), s=s, pas_exec=pas); return T, q
def scurt(T, q): s = sumar(T, q['luni']); return f"n {s['n']:3d} brut {s.get('brut', 0):+6.1f} fin {s.get('fin', 0):+6.1f} cost {s.get('cost', 0):5.1f} net {s.get('net', 0):+6.1f} (t {s.get('t', 0):+.2f}) plus {s.get('plus', 0)}%"
if __name__ == '__main__':
    P = (('DEV ', pd.Timestamp('2026-08-15'), DEV_FIN), ('TEST', pd.Timestamp('2026-10-01'), TEST_FIN))
    for nume, kw in (('de bază', {}), ('10 minute întârziere', dict(pas=2)), ('spread cel mult 50 pb', dict(spread=50.)), ('finanțarea tăiată la 10 pb/oră', dict(plafon=10.)), ('în așteptare, formula', dict(cost='formula'))):
        for et, t0, t1 in P:
            for fam, a, b in (('2_aur_fond', 'GLDX', 'XAU'), ('2_aur_fond', 'GLDX', 'XAUT'), ('2_aur_fond', 'GLDX', 'PAXG'), ('3_nasdaq', 'US100', 'QQQX')):
                t0_ = max(t0, pd.Timestamp('2026-08-29')) if a == 'US100' else t0; T, q = fuga(fam, a, b, t0_, t1, **kw); print(f'{nume:32s} {et} {a}-{b:5s}', scurt(T, q))
    T, X = rez['H1']['2_aur_fond|GLDX-XAU']['imediat_T']; print('GLDX, TEST: câștig net așteptat la intrare', round((T.asteptat_pb - T.cost_ast_pb).mean(), 1), 'pb; ieșit', round(X.net_pb.mean(), 1)); T, X = rez['H1']['3_nasdaq|US100-QQQX']['imediat_T']; print('Nasdaq: așteptat', round((T.asteptat_pb - T.cost_ast_pb).mean(), 1), 'ieșit', round(X.net_pb.mean(), 1))
