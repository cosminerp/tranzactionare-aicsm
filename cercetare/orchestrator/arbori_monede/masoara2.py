"""Rețelele pe șiruri (placa video) lângă Strategul de azi, aceeași măsură, numai 2020–2024."""
import glob, sys; sys.path.insert(0, './strateg/cod')
from runda2 import *
SUS = './calculator/cripto/r/'
def scor_s(D, net, fel, ani, pas, seminte=None):
    """media rețelelor pe an; (rânduri, scoruri) în ordinea tabelului"""
    r, s, k = [], [], []
    for an in ani:
        f = sorted(x for x in glob.glob(f'{SUS}{net}{fel}_{an - 1}_*.npz') if '.tmp' not in x and (seminte is None or int(x.split('_')[-1][:-4]) in seminte))
        if not f: return None
        Z = [np.load(x) for x in f]; r.append(Z[0]['rows']); s.append(np.mean([z[f's{pas}'].astype(np.float32) for z in Z], 0)); k.append(len(f))
    return np.concatenate(r), np.concatenate(s), k
def doua(D, K, fel, r, s, a=.3):
    s = lin(D, r, s, a); f, w, (y, p, *_, br, ne, tu) = portofoliu(D, fel, r, s, D['rg'] < 100); T = D['T'][f.z0:f.z0 + f.nz]; B = pd.Series(y, T); Bb = pd.Series(p, T)
    if (D['T'][D['zi'][np.searchsorted(D['rows'], r)]] >= '2022-07-12').sum() == 0: return B, None, Bb, None
    g, wk, (yk, pk, *_) = portofoliu(D, fel, r, s, K['sel'] & (D['T'][D['zi']] >= '2022-07-12'), ret=K['ret'], fin=K['fin'], cost=K['cost']); Tk = D['T'][g.z0:g.z0 + g.nz]; return B, pd.Series(yk, Tk), Bb, pd.Series(pk, Tk)
def zi_(x): return f"{cifre(x)['sharpe']:5.2f} (t {cifre(x)['t']:4.1f}) ani " + str({int(a): cifre(x[x.index.year == a])['sharpe'] for a in sorted(set(x.index.year))})
if __name__ == '__main__':
    D = date(); K = kraken(D); ani = [int(x) for x in sys.argv[1].split(',')]; V = {}
    for fel, pas in (('N', 400), ('D', 60)): r, s = scor(fel, ani, pas); V['azi' + fel] = doua(D, K, fel, r, s); print('Strategul', fel, 'Binance', zi_(V['azi' + fel][0]), '| Kraken', zi_(V['azi' + fel][1]) if V['azi' + fel][1] is not None else '-', flush=True)
    for fel in sys.argv[2].split(','):
        for pas in ((100, 200, 400, 800) if fel == 'N' else (50, 100, 200, 400)):
            q = scor_s(D, 'S', fel, ani, pas)
            if q is None: print('lipsește', fel); break
            x = doua(D, K, fel, q[0], q[1]); V[f'S{fel}{pas}'] = x; c = np.corrcoef(x[0].reindex(V['azi' + fel][0].index).fillna(0), V['azi' + fel][0])[0, 1]; m = x[0] / x[0].std() + V['azi' + fel][0] / V['azi' + fel][0].std(); print(f"S{fel} {pas} rețele {q[2]} Binance {zi_(x[0])} brut {cifre(x[2])['sharpe']} | Kraken {zi_(x[1]) if x[1] is not None else '-'} | corelație cu azi {c:.2f} | amestec Binance {zi_(m)}", flush=True)
