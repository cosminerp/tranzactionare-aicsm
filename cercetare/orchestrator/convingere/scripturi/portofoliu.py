"""Pozitiile nete ale contului de trei surse pe contracte Kraken (multiplicatorii Contului AI, fara frana) si drumul lui din ora in ora: pe zi, randamentul net, cea mai proasta clipa si expunerea.   greu python3 -W ignore portofoliu.py"""
import sys, warnings; warnings.filterwarnings('ignore'); sys.path.insert(0, '<lucru>/comun')
import numpy as np, pandas as pd, comun as C
L = '<lucru>/s_manager/lucru/'; J = '<lucru>/s_judecator/lucru/cont_ai/'; O = '<lucru>/s_convingere/lucru/'
t = pd.read_pickle(J + 'cont_cinstit.pkl')['tot']; idx = t.index; S = ['trend_btc_eth', 'trend_saptamanal', 'model2']; M = pd.DataFrame({s: t['m_' + s] / t.frana for s in S}); R = pd.DataFrame({s: t[s] / t.frana for s in S}); net = R.sum(1) - t.mutare
def poz(f, nume):
    z = np.load(L + f, allow_pickle=True); d = pd.DataFrame(z['V'], pd.DatetimeIndex(z['idx']), nume(z)); return d.reindex(idx).fillna(0.)
def m2():
    z = np.load('<lucru>/s_model2/lucru/W_final.npz'); k = z['kraken'] != ''; d = pd.DataFrame(z['W'][:, k], pd.DatetimeIndex(z['T']), z['kraken'][k]).T.groupby(level=0).sum().T; return d.reindex(idx).fillna(0.)
W = {'trend_btc_eth': poz('poz_trend_btc_eth.npz', lambda z: ['PF_XBTUSD' if 'BTC' in s else 'PF_ETHUSD' for s in z['sim']]), 'trend_saptamanal': poz('poz_trend_saptamanal_kraken.npz', lambda z: z['nume']), 'model2': m2()}
sim = sorted(set().union(*[w.columns for w in W.values()])); A = {s: W[s].reindex(columns=sim).fillna(0).to_numpy(float) for s in S}; T = sum(A[s] * M[s].to_numpy()[:, None] for s in S)
P, Q = C.panou('kraken_orar.csv.gz', ['o', 'c']), C.panou('kraken_scoase_orar.csv.gz', ['o', 'c']); c = pd.concat([P['c'], Q['c'][[x for x in Q['c'].columns if x not in P['c'].columns]]], axis=1); lipsa = [s for s in sim if s not in c.columns]
ore = pd.date_range(idx[0] - pd.Timedelta(hours=1), idx[-1] + pd.Timedelta(hours=23), freq='h'); c = c.reindex(index=ore, columns=sim).ffill(limit=48).to_numpy('float32'); n = len(idx); jos, sfarsit, sus = np.zeros(n), np.zeros(n), np.zeros(n)
for d in range(n):
    p = c[d * 24:d * 24 + 25]; x = np.nan_to_num(p[1:] / p[0] - 1) @ T[d]; jos[d], sus[d], sfarsit[d] = min(0, x.min()), max(0, x.max()), x[-1]
g = np.abs(T).sum(1); print('contracte', len(sim), 'fara ore', len(lipsa), '| corelatia zilnica drum orar - randament zilnic', round(float(np.corrcoef(sfarsit, net)[0, 1]), 3), '| expunere bruta medie', round(float(g.mean()), 3), 'maxima', round(float(g.max()), 2))
np.savez_compressed(O + 'portofoliu.npz', zile=idx.values.astype('datetime64[D]'), net=net.to_numpy(), jos=jos, sus=sus, sfarsit=sfarsit, brut=g, netusd=T.sum(1), T=T.astype('float32'), sim=np.array(sim), surse=np.array(S), R=R.to_numpy(), M=M.to_numpy(), **{'W_' + s: A[s].astype('float32') for s in S})
