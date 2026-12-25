"""Aur-fond, regula aleasă, pe trei perioade care nu se suprapun; la un loc. Prima: orar, GLDX–XAUT; celelalte două: 5 minute, GLDX–XAU."""
import warnings; warnings.simplefilter('ignore')
from rand_x import *
from dev_ora import grila_ora
t, P, B = grila_ora(['GLDX', 'XAUT'], pd.Timestamp('2025-12-22'), pd.Timestamp('2026-08-05')); x, L, rd = construieste('2_aur_fond', 'GLDX', 'XAUT', t, P, B, 3600); A = ruleaza(t, x, L, 48, 2, 3600, cost='imediat', max_intarziere_s=4 * 3600)
D1 = pd.read_pickle('dev5_t.pkl') if os.path.exists('dev5_t.pkl') else pd.read_pickle('dev5_t_v1.pkl'); Bd = D1['imediat', 48, 2]; Bd = Bd[Bd.fam == '2_aur_fond']; X = rez['H1']['2_aur_fond|GLDX-XAU']['imediat_T'][1]
S = pd.concat([u[['t_intrare', 'net_pb']] for u in (A, Bd, X)]); O = {}
for n, u in (('22.12.2025–4.08.2026, orar', A), ('5.08–30.09.2026', Bd), ('TEST 1.10–23.12.2026', X), ('la un loc', S)): O[n] = dict(n=len(u), net_pb=round(float(u.net_pb.mean()), 1), t=round(float(t_pe_zile(u)), 2), plus_pct=round(100 * float((u.net_pb > 0).mean()))); print(n, O[n])
r = np.random.default_rng(0); v = S.net_pb.to_numpy(); m = np.array([r.choice(v, len(v)).mean() for _ in range(20000)]); O['interval_90pct_la_un_loc'] = [round(float(np.quantile(m, .05)), 1), round(float(np.quantile(m, .95)), 1)]; v = X.net_pb.to_numpy(); m = np.array([r.choice(v, len(v)).mean() for _ in range(20000)]); O['interval_90pct_TEST'] = [round(float(np.quantile(m, .05)), 1), round(float(np.quantile(m, .95)), 1)]; print(O); json.dump(O, open(LU + 'trei_perioade.json', 'w'), ensure_ascii=False, indent=1)
