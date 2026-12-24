"""Antrenarea mergand inainte. Exemplu: greu python3 antreneaza.py --tablou lucru/tablou_v1.npz --aux lucru/aux_v1.npz --model ARB --tinta MULTI --grupuri toate --pana 2024-12-31 --iesire lucru/scor_ARB_MULTI.npz --fire 2"""
import argparse, json, os, sys, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd; from nucleu2 import *
a = argparse.ArgumentParser(); a.add_argument('--tablou', required=True); a.add_argument('--aux', required=True); a.add_argument('--model', default='ARB'); a.add_argument('--tinta', default='MULTI'); a.add_argument('--grupuri', default='toate'); a.add_argument('--fara', default='')
a.add_argument('--de_la', default='2020-01-01'); a.add_argument('--pana', default='2024-12-31'); a.add_argument('--iesire', required=True); a.add_argument('--fire', type=int, default=2); a.add_argument('--seminte', default='1,2'); o = a.parse_args(); t0 = time.time()
z = np.load(o.tablou, allow_pickle=False); x = np.load(o.aux, allow_pickle=False); T = pd.DatetimeIndex(x['T']); N = len(x['activ']); nume = list(z['nume']); G = json.loads(str(z['G'])); Cn = list(z['Cn']); rows = z['rows']; zi = rows // N
f = T[zi] <= pd.Timestamp(o.pana); rows, zi = rows[f], zi[f]; X = z['X'][f]                       # nimic de dupa --pana nu intra
gr = [g for g in (list(G) + ['G6_context'] if o.grupuri == 'toate' else o.grupuri.split(',')) if g not in o.fara.split(',')]
H = {'7': (7,), '7L': (7,), 'MULTI': (3, 7, 14, 28)}[o.tinta]; cap = luni(T, o.de_la, o.pana); pz = max(H) + 2; Y = [z[f'y{h}'][f] for h in H] if o.tinta != '7L' else [np.load(o.tablou.replace('tablou_', 'y7L_').replace('.npz', '.npy'))[f]]; y = np.mean(Y, 0) if len(H) > 1 else Y[0]
w = greutati(rows, N, X[:, nume.index('rangvol')]); j, cx = alege_coloane(nume, G, gr, Cn); print(o.model, o.tinta, gr, X.shape, len(cap) - 1, 'luni, pauza', pz, flush=True)
if o.model == 'LIN': M = matrice_lin(X, zi, nume, z['CZ'], j, cx); del X; s, co = scor_lin(M, y, w, zi, cap, pz)
else: M = np.concatenate([X[:, j], z['C'][zi][:, cx]], 1); del X; s = scor_arb(M, y, w, zi, cap, pz, seminte=tuple(int(q) for q in o.seminte.split(',')), fire=o.fire, vorbeste=lambda t, n, d: print(T[t].date(), n, round(d, 1), round(time.time() - t0), flush=True))
np.savez(o.iesire, rows=rows, s=s); import resource; print('gata', o.iesire, round(time.time() - t0, 1), 's, MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
