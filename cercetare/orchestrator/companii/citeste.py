"""Adună scorurile venite de pe calculator și le măsoară pe anii de alegere."""
import glob, os, re, sys; sys.path.insert(0, './companii/cod')
from masoara import *
SUS = './calculator/companii/r/'
FEL = [(2012, 2013, 2014), (2014, 2015, 2016), (2016, 2017, 2018), (2018, 2019, 2020), (2020, 2021, 2022)]
def strange(D, net, fel, pas, seminte=None, felii=FEL):
    """media scorurilor pe semințe, pe toate feliile; None dacă lipsește vreuna"""
    S = np.zeros(D['n'] * D['N'], np.float32); k = []
    for a, b, c in felii:
        f = sorted(x for x in glob.glob(f'{SUS}{net}{fel}_{a}_*.npz') if seminte is None or int(x.split('_')[-1][:-4]) in seminte)
        if not f: return None, k
        k.append(len(f)); q = None
        for x in f: z = np.load(x); s = z[f's{pas}'].astype(np.float32); rows = z['rows']; q = s if q is None else q + s
        S[rows] = q / len(f)
    return S.reshape(D['n'], D['N']), k
if __name__ == '__main__':
    D = date(); z = zile(D, '2013-01-01', '2022-12-31'); net = sys.argv[1].split(','); fel = sys.argv[2].split(','); pasi = [int(x) for x in sys.argv[3].split(',')]; aa = [float(x) for x in (sys.argv[4] if len(sys.argv) > 4 else '1,.3,.1,.05').split(',')]
    for m in net:
        for f in fel:
            for p in pasi:
                S, k = strange(D, m, f, p)
                if S is None: print(m, f, p, 'lipsesc felii', k); continue
                for a in aa: print(f"{m}{f} {p:5d} a={a:<4} rețele {k} larg {scurt(D, z, larg(D, S, z, a, fel=f), a == .1)} || Kraken {scurt(D, z, lista(D, S, z, a, fel=f), a == .1)}", flush=True)
