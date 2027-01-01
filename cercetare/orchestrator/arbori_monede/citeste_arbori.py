import sys; sys.path.insert(0, './arbori_monede/cod'); sys.path.insert(0, './strateg/cod')
from masoara2 import *
if __name__ == '__main__':
    D = date(); K = kraken(D); ani = range(2020, 2025); A = {}
    for fel, pas in (('N', 400), ('D', 60)): A[fel] = doua(D, K, fel, *scor(fel, ani, pas))
    eg = lambda x, y: x / x.std() + y.reindex(x.index).fillna(0) / y.std()
    azi = [eg(A['N'][k], A['D'][k]) for k in (0, 1)]; print('Strategul de azi   Binance', zi_(azi[0]), '| Kraken', zi_(azi[1]), '| media', round((cifre(azi[0])['sharpe'] + cifre(azi[1])['sharpe']) / 2, 2), flush=True)
    for h in sys.argv[1].split(','):
        Z = [np.load(f'./arbori_monede/lucru/arbori/G{h}_{an}.npz') for an in ani]; r, s = np.concatenate([z['rand'] for z in Z]), np.concatenate([z['s'] for z in Z])
        for a in (.3,) if len(sys.argv) < 3 else (.5, .3, .15):
            x = doua(D, K, 'N', r, s, a); m = [eg(azi[k], x[k]) for k in (0, 1)]; print(f"arbori h={h} a={a} Binance {zi_(x[0])} brut {cifre(x[2])['sharpe']} | Kraken {zi_(x[1])} brut {cifre(x[3])['sharpe']} | media {(cifre(x[0])['sharpe'] + cifre(x[1])['sharpe']) / 2:.2f}\n   corelație cu azi {np.corrcoef(x[0].reindex(azi[0].index).fillna(0), azi[0])[0, 1]:.2f} | AMESTEC Binance {zi_(m[0])} | Kraken {zi_(m[1])} | media {(cifre(m[0])['sharpe'] + cifre(m[1])['sharpe']) / 2:.2f}", flush=True)
