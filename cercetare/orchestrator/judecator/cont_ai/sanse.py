"""P4. Sharpe-ul cinstit al contului, sansa de minus la 4/13/26/52 de saptamani si regulile de oprire, prin simulare pe blocuri de 20 de zile din fluxul cinstit al contului (executie dupa semnal), cu frana -8/-13/-20 aplicata pe fiecare drum."""
import sys, json; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); from motorul_meu import *; from scipy.stats import norm
LCA = '/home/claude/orch/s_judecator/lucru/cont_ai/'; A = json.load(open('/home/claude/orch/s_judecator/lucru/cont/rez_asteptari.json'))['surse']; C = pd.read_pickle(LCA + 'cont_cinstit.pkl')['tot']; S = ['trend_btc_eth', 'trend_saptamanal', 'model2']; r = C[S].std().to_numpy() * 365 ** .5; K = C[S].corr().to_numpy(); vol = float(np.sqrt(r @ K @ r)); mu = np.array([A['btc_eth'][0], A['saptamanal'][0], A['model2'][0]]); sdm = np.array([A['btc_eth'][1], A['saptamanal'][1], A['model2'][1]])
Sh = float(mu @ r / vol); D_ = float(np.sqrt((sdm[0] * r[0] + sdm[1] * r[1]) ** 2 * .8 + (sdm[2] * r[2]) ** 2) / vol); print('risc pe surse', r.round(3), 'corelatii', K.round(2)[np.triu_indices(3, 1)], '| volatilitatea contului %.1f%% | Sharpe asteptat %.2f +- %.2f (80%%: %.2f..%.2f), sansa sa fie peste zero %.0f%% | castig asteptat %.1f%% pe an | masurat: %.2f' % (100 * vol, Sh, D_, Sh - 1.28 * D_, Sh + 1.28 * D_, 100 * norm.cdf(Sh / D_), 100 * Sh * vol, C.net.mean() / C.net.std() * 365 ** .5))
rng = np.random.default_rng(12); x = C.net.to_numpy(); e = (x - x.mean()) / x.std() * vol / 365 ** .5; NS, Z = 20000, 364
def drumuri(sh):
    """sh = Sharpe adevarat pe fiecare drum; intoarce castigul cumulat pe zile, cu frana si oprirea la -20%"""
    i = rng.integers(0, len(e) - 20, (NS, Z // 20 + 1)); p = e[(i[..., None] + np.arange(20)).reshape(NS, -1)[:, :Z]] + (np.broadcast_to(sh, (NS,)) * vol / 365)[:, None]; v = np.ones(NS); vf = v.copy(); O = np.zeros((NS, Z)); st = np.zeros(NS, bool); dd = np.zeros((NS, Z))
    for d in range(Z): s = 1 - v / vf; st |= s >= .2; f = np.where(st, 0, np.where(s >= .13, .5, np.where(s >= .08, .75, 1.))); v = v + f * p[:, d]; vf = np.maximum(vf, v); O[:, d] = v - 1; dd[:, d] = 1 - v / vf
    return O, dd, st
R = {'sharpe': Sh, 'abatere': D_, 'vol': vol, 'castig_an': Sh * vol}; W = {4: 28, 13: 91, 26: 182, 52: 364}
for n, sh in (('cinstit (Sharpe %.2f, cu nesiguranta lui)' % Sh, rng.normal(Sh, D_, NS)), ('fara avantaj (Sharpe 0)', 0.), ('ca in trecut (Sharpe 1,17)', 1.17)):
    O, dd, st = drumuri(sh); R[n] = {f'{w} sapt': {'minus_pct': 100 * float((O[:, d - 1] < 0).mean()), 'p10_pct': 100 * float(np.quantile(O[:, d - 1], .1)), 'mediana_pct': 100 * float(np.median(O[:, d - 1])), 'p90_pct': 100 * float(np.quantile(O[:, d - 1], .9))} for w, d in W.items()}; R[n]['scadere_maxima_intr_un_an'] = {'mediana': 100 * float(np.median(dd.max(1))), 'p95': 100 * float(np.quantile(dd.max(1), .95)), 'ating_8': 100 * float((dd.max(1) >= .08).mean()), 'ating_13': 100 * float((dd.max(1) >= .13).mean()), 'ating_20': 100 * float(st.mean())}
    print(n, '|', ' | '.join(f"{w}: minus {q['minus_pct']:.0f}%, intre {q['p10_pct']:+.1f} si {q['p90_pct']:+.1f} (mijloc {q['mediana_pct']:+.1f})" for w, q in R[n].items() if 'sapt' in w), '| scadere', {a: round(b, 1) for a, b in R[n]['scadere_maxima_intr_un_an'].items()})
# reguli de oprire pentru cont, peste frana
G = [(a26, a52, dmax) for a26 in (-.04, -.05, -.06) for a52 in (-.02, 0.) for dmax in (.12, .15, .20)]; T = []
for sh in (-.5, 0., .3, Sh, 1.17):
    O, dd, _ = drumuri(sh)
    for a26, a52, dm in G: T.append((round(sh, 2), a26, a52, dm, 100 * ((O[:, 181] < a26) | (dd.max(1) >= dm) | (O[:, 363] < a52)).mean(), 100 * ((O[:, 181] < a26) | (dd[:, :182].max(1) >= dm)).mean()))
T = pd.DataFrame(T, columns=['Sharpe', 'la26', 'la52', 'scadere', 'oprit_1an', 'oprit_26s']); print(T.pivot_table(index=['la26', 'la52', 'scadere'], columns='Sharpe', values='oprit_1an').round(0).to_string()); R['reguli'] = T.to_dict('records'); json.dump(R, open(LCA + 'rez_sanse.json', 'w'), default=float, indent=1)
