"""Corectură după deschidere: readucerea SOXL/SOXS la închiderea bursei se pierdea când cotația din acel minut lipsea (spread peste 100 pb). Se refac numai cifrele familiei 4; alegerea pe DEV e neschimbată."""
import warnings; warnings.simplefilter('ignore')
from rand_x import *
from executie import *
rez, QS = pd.read_pickle(LU + 'test_ORIGINAL.pkl'); k = '4_sox|SOXL-SOXS'; q = QS['SOXL-SOXS']; TR = {s: Tranz(s) for s in q['S']}; R = pd.read_pickle(LU + 'repr_4__5_.pkl')
for mod, cost, mm in (('imediat', 'imediat', 'imediat'), ('in_asteptare', 'formula', 'asteptare')):
    T0, X0 = rez['H1'][k][mod + '_T']; T, X = ruleaza_test(q, W0, K0, cost, mm, TR); print(mod, 'înainte: n', len(X0), 'net', round(X0.net_pb.mean(), 1), 't', round(t_pe_zile(X0), 2), 'cea mai rea', round(X0.cel_mai_rau_pb.min()), '| după: n', len(X), 'net', round(X.net_pb.mean(), 1), 't', round(t_pe_zile(X), 2), 'cea mai rea', round(X.cel_mai_rau_pb.min()), 'pe plus', round(100 * (X.net_pb > 0).mean()), '% brut', round(X.brut_pb.mean(), 1)); rez['H1'][k][mod + '_T'] = (T, X); rez['H1'][k][mod + '_motor'] = fisa_fam(T, q); R[k + '|' + mod] = X
pd.to_pickle((rez, QS), LU + 'test.pkl'); pd.to_pickle(R, LU + 'repr_4__5_.pkl')
V = json.load(open(LU + 'test_variante.json'))
for cost in ('imediat', 'formula'):
    for W, kk in VAR: T = rand(q, W, kk, cost, 1); s = sumar(T, q['luni']); V[f'4_sox|SOXL-SOXS|{cost}|W{W} k{kk}'] = {a: (float(v) if isinstance(v, (np.floating, np.integer)) else v) for a, v in s.items()}; print(cost, W, kk, s['n'], round(float(s['net']), 1), s['t'])
json.dump(V, open(LU + 'test_variante.json', 'w'), indent=1)
