from motorul_meu import *
import gzip
from scipy.stats import spearmanr
REZ = {}
# 1) semnul finantarii Kraken: baza (perpetuu peste indice) din analitica Kraken fata de finantarea reala a aceleiasi zile
n = lambda x: float(x) if x not in (None, '') else np.nan; o = {}
for l in gzip.open(D + 'analitice/future-basis_86400.jsonl.gz', 'rt'):
    q = json.loads(l); d = {}
    for T, V in zip(q['T'], q['V']):
        for t, x in zip(T, V['basis']): d[t] = n(x)
    o[q['s']] = d
b = pd.DataFrame(o); b.index = pd.to_datetime(b.index, unit='s'); kf = pd.read_pickle(L + 'kfin.pkl')['kf_suma']; c = [s for s in b if s in kf]; z = b.index.intersection(kf.index); z = z[z < TAIERE]; x, y = b.loc[z, c].to_numpy(float), kf.loc[z, c].to_numpy(float); m = np.isfinite(x) & np.isfinite(y); r = spearmanr(x[m], y[m])[0]
pz = np.mean(np.sign(x[m & (np.abs(y) > .002)]) == np.sign(y[m & (np.abs(y) > .002)])); pe = [spearmanr(x[m[:, j], j], y[m[:, j], j])[0] for j in range(len(c)) if m[:, j].sum() > 60]; print('Kraken: baza perpetuu-indice cu finantarea platita de LONG: rho %.2f pe %d zile-piata; pe piete, mediana %.2f, pozitiva la %.0f%% din piete; acelasi semn cand finantarea trece de 0,2%% pe zi: %.0f%%' % (r, m.sum(), np.median(pe), 100 * np.mean(np.array(pe) > 0), 100 * pz)); REZ['semn_kraken'] = [r, float(np.median(pe)), float(pz)]
# 2) regula de oprire: blocuri de 10 zile din fluxul realist 2025-26 (si volatilitatea din DEV), cu Sharpe adevarat ales de mine
g = pd.read_pickle(L + 'realist.pkl').net; s = g['2025':].to_numpy(); dv = g['2022-04-22':'2024'].to_numpy(); rng = np.random.default_rng(5); NS = 6000; Z = 728
def drum(sh, x):
    e = x - x.mean(); vol = e.std(); k = Z // 10 + 1; i = rng.integers(0, len(e) - 10, (NS, k)); p = e[(i[..., None] + np.arange(10)).reshape(NS, -1)[:, :Z]]; return p + sh * vol / 365 ** .5
def reguli(p, dd, t26, t52, t104=None):
    c = p.cumsum(1); vf = np.maximum(np.maximum.accumulate(c, 1), 0); sc = (vf - c) >= dd; st = np.where(sc.any(1), sc.argmax(1), 10 ** 6)
    for zi, prag in ((182, t26), (364, t52)):
        rau = (c[:, zi - 1] < prag) & (st >= zi); st = np.where(rau, zi, st)
    return st, c
print('vol pe an: 2025-26 %.1f%%, DEV %.1f%%' % (100 * s.std() * 365 ** .5, 100 * dv.std() * 365 ** .5)); T = []
for vn, x in (('vol 2025-26', s), ('vol DEV', dv)):
    for sh in (-.5, 0, .3, .5, .7, 1.0, 2.0):
        p = drum(sh, x)
        for dd, a26, a52 in ((.08, -.02, .0), (.10, -.03, .0), (.12, -.03, .0), (.13, -1, .0)):
            st, c = reguli(p, dd, a26, a52); inainte = np.where(st < Z, c[np.arange(NS), np.minimum(st, Z - 1)], c[:, -1]); T.append((vn, sh, dd, a26, a52, 100 * (st <= 182).mean(), 100 * (st <= 364).mean(), 100 * np.median(inainte)))
T = pd.DataFrame(T, columns=['vol', 'Sharpe adevarat', 'scadere', 'prag 26s', 'prag 52s', 'oprit in 26s %', 'oprit in 52s %', 'rezultat median %']); print(T[(T.scadere.isin([.10, .12]))].round(1).to_string(index=False)); T.to_json(L + 'oprire.json', orient='records')
# 3) cum s-ar fi purtat regula pe istoria reala Kraken (pornita la inceputul fiecarei luni)
for nume, f in (('flux realist', g), ('flux finantare.csv', pd.read_csv('/home/claude/orch/comun/fluxuri/finantare.csv', index_col=0, parse_dates=True).net)):
    f = f['2022-04-22':]; R = []
    for a in pd.date_range('2022-05-01', '2026-01-01', freq='MS'):
        x = f[a:].to_numpy()[:Z][None, :]; 
        if x.shape[1] < 364: continue
        st, c = reguli(x, .10, -.03, .0); k = st[0]; R.append((str(a.date())[:7], int(k) if k < 10 ** 6 else None, round(100 * c[0, min(k, x.shape[1] - 1)], 1)))
    print(nume, '| porniri 2022-2023:', [q for q in R if q[0] < '2024'][::3], '| porniri 2024-2025:', [q for q in R if q[0] >= '2024'][::3]); q = [z for z in R if z[0] >= '2024-10']; print('   porniri din oct 2024 incoace oprite:', sum(z[1] is not None for z in q), 'din', len(q))
json.dump(REZ, open(L + 'rez_semn.json', 'w'), default=float)
