"""Setul complet de tranzacții a sosit după deschidere. Aceleași tranzacții ale motorului (momentele din test.pkl nu se schimbă), executate din nou pe toate tranzacțiile publice. XBT nu are tranzacții în set: acolo se ia prima cotație de după semnal (spread 0,1 pb), numai la imediat."""
import warnings; warnings.simplefilter('ignore')
from rand_x import *
from incarca5 import _cale
class FaraTranz:
    def imediat(s, *a, **k): return None
    def prin(s, *a, **k): return None
def cap(s): x = pd.read_csv(_cale(s, 'executii'), usecols=['ts']).ts; return f"{len(x)} rânduri, {str(pd.to_datetime(x.min(), unit='ms'))[5:16]} → {str(pd.to_datetime(x.max(), unit='ms'))[5:16]}"
if __name__ == '__main__':
    TR = {}; O = {}
    for k, r in rez['H1'].items():
        if len(sys.argv) > 1 and not any(k.startswith(a) for a in sys.argv[1:]): continue
        q = QS[k.split('|')[1]]
        for s in q['S']:
            if s not in TR: TR[s] = Tranz(s) if _cale(s, 'executii') else FaraTranz(); print(s, cap(s) if _cale(s, 'executii') else 'fără tranzacții: cotații')
        for mod, mm in (('imediat', 'imediat'), ('in_asteptare', 'asteptare')):
            if mm == 'asteptare' and any(isinstance(TR[s], FaraTranz) for s in q['S']): continue
            T, X0 = r[mod + '_T']; X = repretuieste(T, q['L'], q['S'], q['t'], q['B'], TR, mm)
            if k.startswith('5_coreea'):
                a, b = [(pd.Timestamp(z) - pd.Timestamp(0)).total_seconds() for z in ('2026-12-14', '2026-12-17')]; X = X[~((X.t_intrare < b) & (X.t_iesire > a) & (X.net_pb.abs() > 500))]
            O[k + '|' + mod] = X; v = rand_X(X, q['luni']); vechi = None if X0 is None else round(float(X0.net_pb.mean()), 1); print(f"{k:32s} {mod:13s} n {v['n']:3d} brut {v['brut_pb']:+6.1f} fin {v['finantare_pb']:+6.1f} cost {v['cost_pb']:5.1f} net {v['net_pb']:+6.1f} (t {v['t']:+.2f}) plus {v['plus_pct']}% | la deschidere, pe tranzacții: {vechi}")
    pd.to_pickle(O, LU + 'repr_' + '_'.join(sys.argv[1:]) + '.pkl')
