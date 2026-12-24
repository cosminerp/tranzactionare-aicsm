"""E. Alegerea multipla: Sharpe micsorat (Bailey, Lopez de Prado) pe Kraken DEV, pe toata istoria Kraken si pe Binance DEV; apoi Sharpe-ul de asteptat dupa formula fixata dinainte."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/model2'); from portofoliul_meu import *
from scipy.stats import norm, skew, kurtosis
r = json.load(open('/home/claude/orch/s_model2/livrare/rezultat.json'))['variante_runda_finala_DEV']; sk = np.array([v['kraken']['sharpe'] for v in r.values()], float); sb = np.array([v['binance']['sharpe'] for v in r.values()], float)
partiale_k = [0., -.1, 0., .3, .2, .5, .62, .94, 1.0, 1.08, .19]                               # din protocolul lui: probele pe date partiale si formele de portofoliu cu cifra scrisa (net ~0 la MULTI; 0,62; 0,94-1,08 cu factori; LIN-S fara taiere)
print('imprastierea Sharpe intre incercari: Kraken DEV 12 finale %.2f, cu cele partiale %.2f | Binance %.2f' % (sk.std(ddof=1), np.r_[sk, partiale_k].std(ddof=1), sb.std(ddof=1)))
def emax(N, sd): g = .5772156649; return sd * ((1 - g) * norm.ppf(1 - 1 / N) + g * norm.ppf(1 - 1 / (N * np.e)))
def dsr(x, sr0):                                                                            # sansa ca Sharpe-ul adevarat (pe an) sa fie > 0 dupa scaderea pragului sr0
    x = x.dropna(); n = len(x); s = x.mean() / x.std(); z = (s - sr0 / 365 ** .5) * np.sqrt(n - 1) / np.sqrt(1 - skew(x) * s + (kurtosis(x, fisher=False) - 1) / 4 * s * s); return float(norm.cdf(z)), float(s * 365 ** .5)
b = pd.read_pickle(LM + 'repro.pkl')['f'].net; bd = pd.read_csv('/home/claude/orch/comun/fluxuri/model2_binance_dev.csv', index_col=0, parse_dates=True).net; OUT = {}
sdk, sdb = np.r_[sk, partiale_k].std(ddof=1), max(sb.std(ddof=1), .5); 
for N in (12, 40, 100):
    ek, eb = emax(N, sdk), emax(N, sdb); yd, ys = len(b[:'2024']) / 365, len(b['2025':]) / 365; s0 = ek * yd / (yd + ys); a = dsr(b[:'2024'], ek); t = dsr(b, s0); c = dsr(bd['2020':'2024'], eb); OUT[N] = {'prag_kraken_dev': ek, 'sansa_kraken_dev': a[0], 'prag_tot': s0, 'sansa_kraken_tot': t[0], 'prag_binance': eb, 'sansa_binance_dev': c[0], 'sharpe': [a[1], t[1], c[1]]}; print('N=%d: cel mai bun din noroc pe Kraken DEV %.2f (el: %.2f -> sansa %.0f%%); toata istoria Kraken, prag %.2f (el: %.2f -> %.0f%%); Binance DEV prag %.2f (el: %.2f -> %.1f%%)' % (N, ek, a[1], 100 * a[0], s0, t[1], 100 * t[0], eb, c[1], 100 * c[0]))
print('seiful singur, o singura incercare: Sharpe %.2f, sansa > 0 %.1f%%; daca il socotim ales din 6 teme: prag %.2f, sansa %.0f%%' % (dsr(b['2025':], 0)[1], 100 * dsr(b['2025':], 0)[0], emax(6, 1 / np.sqrt(722 / 365)), 100 * dsr(b['2025':], emax(6, 1 / np.sqrt(722 / 365)))[0]))
# Sharpe de asteptat
def bayes(m0, s0, x, se): w = 1 / s0 ** 2 + 1 / se ** 2; return (m0 / s0 ** 2 + x / se ** 2) / w, w ** -.5
sh = lambda x: x.mean() / x.std() * 365 ** .5; N = 40; ek, eb = emax(N, sdk), emax(N, sdb); 
for n, f in (('realist, cost x1,5', 'flux_realist_m2.csv'), ('realist, cost x1 (ordin de 1.000 USD)', 'flux_cinstit_m2.csv')):
    x = pd.read_csv(LM + f, index_col=0, parse_dates=True).net; yd, ys = len(x[:'2024']) / 365, len(x['2025':]) / 365; S = ((sh(x[:'2024']) - ek) * yd + sh(x['2025':]) * ys) / (yd + ys); se = (yd + ys) ** -.5; m1, d1 = bayes(.3, .5, S, se); SB = sh(bd['2020':'2024'] - .5 * pd.read_csv('/home/claude/orch/comun/fluxuri/model2_binance_dev.csv', index_col=0, parse_dates=True).cost['2020':'2024']) - eb; mb, db = bayes(.3, .5, SB, 5 ** -.5); m2, d2 = bayes(mb, (db ** 2 + .45 ** 2) ** .5, S, se)
    OUT['asteptat ' + n] = {'sharpe_kraken_brut': sh(x), 'dupa_micsorarea_DEV': S, 'formula_fixata': [m1, m1 - 1.28 * d1, m1 + 1.28 * d1], 'cu_binance': [m2, m2 - 1.28 * d2, m2 + 1.28 * d2], 'sansa_pe_plus': [float(norm.cdf(m1 / d1)), float(norm.cdf(m2 / d2))]}; print(n, '| Kraken tot %.2f, dupa micsorarea DEV %.2f -> formula fixata %.2f (%.2f..%.2f), sansa pe plus %.0f%% | Binance micsorat %.2f -> cu Binance %.2f (%.2f..%.2f), sansa %.0f%%' % (sh(x), S, m1, m1 - 1.28 * d1, m1 + 1.28 * d1, 100 * norm.cdf(m1 / d1), SB, m2, m2 - 1.28 * d2, m2 + 1.28 * d2, 100 * norm.cdf(m2 / d2)))
json.dump(OUT, open(LM + 'rez_e.json', 'w'), default=float, indent=1)
