"""Verificarile cerute de protocol pentru varianta cu t cel mai mare (C1), numai DEV, plus pragul de cost la care fiecare varianta ar iesi pe zero. greu python3 verifica_aleasa.py"""
from variante import *
from variante import _tine
R = json.load(open(LUCRU + 'rezultat_brut.json')); Z = pd.read_pickle(LUCRU + 'zile_dev.pkl'); J = {}
X = pregateste(incarca()); W = C1(X); z, pm = ruleaza(X, W); net = z.brut - z.cost + z.finantare; b = rezumat(z, pm); J['de_baza'] = {k: b[k] for k in ('brut_an', 'net_prudent_an', 't_net_prudent', 'net_cost_x1_5_an', 'net_asteptare_an', 't_net_asteptare', 'intrari', 'ani_net_prudent', 'expunere_medie')}
z1, _ = ruleaza(X, W, 1); J['o_ora_intarziere'] = {k: rezumat(z1)[k] for k in ('net_prudent_an', 't_net_prudent')}
zl, n, _ = C3(X, 0, 0., 6); q = rezumat(zl); J['ordin_care_asteapta_strict (limita la inchiderea socului, umplere numai sub pret cu 0,1%, 6 ore)'] = {'net_an': q['net_prudent_an'], 't': q['t_net_prudent'], 'intrari_BTC_ETH': n, 'din': int(pm.intrari.sum())}
J['fara_cele_mai_bune_10_zile_net_an'] = round(36500 * float(net.drop(net.nlargest(10).index).sum()) / b['zile'], 1); J['fara_cele_mai_rele_10_zile_net_an'] = round(36500 * float(net.drop(net.nsmallest(10).index).sum()) / b['zile'], 1)
rng = np.random.default_rng(7); W2 = c_(W[:, :2]); m = []
for _ in range(1000): o, _p = castig(np.roll(W2, int(rng.integers(720, len(W2) - 720)), 0), X['o'][:, :2], X['c'][:, :2], X['ci'][:2], X['ca'][:, :2]); m.append(o[:, 0].sum() - o[:, 1].sum() + o[:, 3].sum())
J['martor_1000_deplasari'] = {'bate_pct': round(100 * float((net.sum() > np.array(m)).mean()), 1), 'martor_mediu_an': round(36500 * float(np.mean(m)) / b['zile'], 1), 'abatere': round(36500 * float(np.std(m)) / b['zile'], 1)}
J['btc'] = fata_de_btc(net); J['regimuri'] = pe_regim(net)
ev, zz, vv = soc_piata(X); st = ev & ~_tine(np.concatenate([[False], ev[:-1]]), 24); J['episoade'] = {'ore_cu_semnal': int(ev.sum()), 'episoade_separate': int(st.sum()), 'pe_an': {int(a): int(st[X['idx'].year == a].sum()) for a in (2021, 2022, 2023, 2024)}}
P = {}
for n, z_ in Z.items():
    z_ = z_[z_.expunere.ne(0).idxmax():]; g = z_.brut + z_.finantare; k = 2e-4 * z_.rotatie; P[n] = {'net_la_2_pb_pe_latura_an': round(36500 * float((g - k).mean()), 1), 't_la_2_pb': round(nw_t(g - k), 2), 'cost_la_care_iese_zero_pb': round(1e4 * float(g.sum() / z_.rotatie.sum()), 1), 'cost_imediat_mediu_pb': R[n]['cost_pb_pe_dolar'], 't_brut': R[n]['t_brut'], 'net_prudent_an': R[n]['net_prudent_an']}
J['nici_executia_ideala_nu_ajunge (2 pb = numai comisionul)'] = P; from scipy.stats import norm
p = sorted((2 * norm.sf(abs(R[n]['t_net_prudent'])) if R[n]['t_net_prudent'] > 0 else 1., n) for n in R); h = {}; mx = 0.
for i, (a, n) in enumerate(p): mx = max(mx, min(1., (12 - i) * a)); h[n] = round(mx, 3)
J['p_Holm_12_variante (castig pozitiv)'] = h
C = pd.DataFrame({n: (z_.brut - z_.cost + z_.finantare) for n, z_ in Z.items()}); C[C == 0] = np.nan; T_ = {f: pd.read_csv('/home/claude/orch/comun/fluxuri/%s.csv' % f, index_col=0, parse_dates=True).net for f in ('trend_btc_eth', 'trend_saptamanal')}; J['corelatie_cu_trendul (net zilnic, DEV)'] = {n: {f: round(float((Z[n].brut - Z[n].cost + Z[n].finantare)[:DEV_PANA].corr(s[:DEV_PANA])), 2) for f, s in T_.items()} for n in Z}
json.dump(J, open(LUCRU + 'verificari_aleasa.json', 'w'), ensure_ascii=False, indent=1, default=str)
for k, v in J.items(): print(k, '\n   ', json.dumps(v, ensure_ascii=False, default=str))
