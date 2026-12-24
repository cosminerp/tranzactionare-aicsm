"""Reproducere: semnal.tinte() zi cu zi, cu poziții purtate, trebuie să dea aceleași poziții ca motorul de studiu. Verifică numai poziții (nu randamente), pe zile din 2024, plus testul de viitor stricat."""
from motor import *
import semnal
def pregat(sursa='finantare'):
    K = kraken_zilnic(['o', 'c', 'vol']); P = pregateste(piata('kraken'), vmin=25000.); S = P['S']; Fb = finantare_binance(sursa); F = Fb.reindex(index=P['zile'], columns=P['sb']); F.columns = S
    return P, {'deschidere': K['o'][S].astype('float64'), 'inchidere': K['c'][S].astype('float64'), 'volum': K['vol'][S].astype('float64'), 'finantare': F}
if __name__ == '__main__':
    sursa = sys.argv[1] if len(sys.argv) > 1 else 'finantare'; var = sys.argv[2] if len(sys.argv) > 2 else semnal.VARIANTA; P, date = pregat(sursa); F = date['finantare'].to_numpy(); W = semnale(P, F)[var]; K = costuri(P); d = simuleaza(P, W, F, K); Poz = d.attrs['poz']; S = P['S']; r = np.nan_to_num(P['r']); Z = P['zile']
    t0 = Z.get_loc('2024-08-01'); n = Poz[t0 - 1].astype('float64'); ib = P['btc']; err = []
    be = np.nan_to_num(P['beta'], nan=1.); 
    # acoperirea BTC ținută la t0-1 = poziția totală BTC minus partea din portofoliu (reconstruită din motor)
    h = simuleaza.__globals__.get('_h', None); d2 = simuleaza(P, W, F, K, acopera=False); h = float(Poz[t0 - 1, ib] - d2.attrs['poz'][t0 - 1, ib])
    for t in range(t0, t0 + 60):
        n = n * (1 + r[t - 1]); h *= 1 + r[t - 1, ib]; q = dict(date); q['pozitii'] = {s: x for s, x in zip(S, n) if x}; q['acoperire'] = h; w = semnal.tinte(q, Z[t], var); h = q['acoperire_noua']; n = np.array([w.get(s, 0.) for s in S]); err.append(float(np.abs(n - Poz[t]).max()))
    print('diferenta maxima de pozitie pe 60 de zile:', max(err)); assert max(err) < 2e-5
    zi = Z[t0 + 30]; a = semnal.tinte(date, zi, var); st = {k: v.copy() for k, v in date.items()}
    for k in ('deschidere', 'inchidere', 'volum', 'finantare'): st[k].loc[zi:] = np.random.default_rng(1).random(st[k].loc[zi:].shape) * 1e3
    b = semnal.tinte(st, zi, var); assert a == b; print('viitor stricat: ținte identice;', len(a), 'piețe, expunere', round(sum(abs(x) for x in a.values()), 3)); print('TEST TRECUT', var)
