"""A4. 'Ultima zi cu volum' din comun.py e luata din viitor? Refac cu barele brute pana la data oficiala a scoaterii (inclusiv zilele inghetate, fara volum)."""
from rapid_m2 import *
import csv
t0 = time.time(); W = Lume(); K = Rapid(W); K.inc = np.load(LM + 'inc_baza.npy'); b, H = K.fa(H=True); print(linie('BAZA', fisa(b)))
k = pd.read_csv(D + 'kraken_scoase_zilnic.csv.gz', usecols=['simbol', 'ts', 'o', 'c', 'vol']); k['zi'] = pd.to_datetime(k.ts, unit='ms'); sc = {r[0]: pd.Timestamp(r[1]) for r in csv.reader(open(D + 'kraken_scoase.csv')) if len(r) > 1 and r[0].startswith('PF_')}; vii = W.vii; k = k[~k.simbol.isin(vii)]; k['scos'] = k.simbol.map(sc); k = k[(k.zi <= k.scos.fillna(pd.Timestamp('2030-01-01'))) & (k.zi < TAIERE)]
uv = k[k.vol > 0].groupby('simbol').zi.max(); ub = k.groupby('simbol').zi.max(); d = (ub - uv.reindex(ub.index)).dt.days; print('contracte scoase: %d; zile inghetate intre ultimul volum si data scoaterii: mediana %.0f, p90 %.0f, maxim %.0f; cu cel putin o zi inghetata: %d' % (len(d), d.median(), d.quantile(.9), d.max(), (d > 0).sum()))
g = lambda c: k.pivot_table(index='zi', columns='simbol', values=c, aggfunc='last'); o_, c_, v_ = g('o'), g('c'), g('vol'); poz = {x: i for i, x in enumerate(W.kr) if x}; W2 = Lume(); nr = 0; prelungite = []
for s in c_.columns:
    if s not in poz: continue
    i = poz[s]; f = np.flatnonzero(np.isfinite(W2.kc[:, i])); 
    if not len(f): continue
    a, z = f[0], f[-1]; fin = W.T.get_loc(ub[s]) if ub[s] in W.T else z
    if fin > z: x = slice(z + 1, fin + 1); W2.ko[x, i] = o_[s].reindex(W.T[x]).to_numpy(float); W2.kc[x, i] = c_[s].reindex(W.T[x]).to_numpy(float); W2.usd[x, i] = (v_[s] * c_[s]).reindex(W.T[x]).to_numpy(float); nr += fin - z; prelungite.append((s, int(fin - z), bool(H[z, i] != 0)))
ac = np.isfinite(W2.kc); W2.kvm = pd.DataFrame(W2.usd).rolling(30, min_periods=20).median().to_numpy(); W2.varsta = pd.DataFrame(ac).cumsum().where(pd.DataFrame(ac)).to_numpy(float); W2.viu = pd.DataFrame(np.where(ac, W2.usd > 0, np.nan)).rolling(30, min_periods=1).sum().to_numpy(); print('zile-piata adaugate:', nr, 'la', len(prelungite), 'contracte; din care tinute in ultima zi cu volum:', [p for p in prelungite if p[2]][:20])
K2 = Rapid(W2).factor(); r2, H2 = K2.fa(H=True); print(linie('A4 univers cu zilele inghetate pana la scoatere', fisa(r2)), '| corelatie', round(r2.net.corr(b.net), 4)); e = (H2 != 0) & ~np.isfinite(W.ko); print('zile-piata cu pozitie intr-o piata inghetata:', int(e.sum()), 'expunere medie %.4f' % np.abs(H2[e]).mean() if e.any() else '')
# in plus: la iesirea dintr-o piata scoasa, inca 10% pierdere
mort = np.isfinite(W2.ko) & ~np.isfinite(np.vstack([W2.ko[1:], np.full((1, W.N), 0.)])); mort[-2:] = False; pen = pd.Series((np.where(mort & (H2 != 0), np.abs(H2), 0).sum(1) * .10), W.T); r3 = r2.copy(); r3['net'] = r3.net - pen.reindex(r3.index).fillna(0); print(linie('   + 10% pierdere la fiecare scoatere', fisa(r3)), '| scoateri cu pozitie', int((mort & (H2 != 0)).sum()))
json.dump({'baza': fisa(b), 'A4': fisa(r2), 'A4_penalizare': fisa(r3), 'zile_adaugate': int(nr)}, open(LM + 'rez_a4.json', 'w'), default=float, indent=1); print('timp', round(time.time() - t0, 1))
