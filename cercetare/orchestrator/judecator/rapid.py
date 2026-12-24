"""Legătura Python -> motor.c și datele Binance pentru listele aleatorii."""
from repro import *
import ctypes
_l = ctypes.CDLL(L + 'motor.so'); _p = lambda a: None if a is None else a.ctypes.data_as(ctypes.c_void_p)
class Teren:
    """toate matricele gata de motorul rapid; pret = matricea de prețuri la ora deciziei"""
    def __init__(s, X, P, fin, cost, pret, volmin, extra=None):
        s.X, s.zile, s.T, s.S, s.btc = X, X.zile, X.T, X.S, X.btc; q = pret; urm = np.vstack([q[1:], np.full((1, s.S), np.nan)]); moare = ~np.isfinite(urm); urm = np.where(np.isfinite(urm), urm, X.c); rz = np.nan_to_num(urm / q - 1); s.rz = np.ascontiguousarray(rz)
        viu = np.isfinite(X.c) & np.isfinite(q); el = viu & np.isfinite(P['sem']) & np.isfinite(P['vz']) & (P['vz'] > 0) & np.isfinite(P['beta']) & (P['vm'] >= volmin); moare[s.T - 2:] = False
        if extra is not None: el = el & extra
        s.el, s.viu, s.moare = [np.ascontiguousarray(a.astype('uint8')) for a in (el, viu, moare)]; s.vm, s.vz, s.beta, s.sem = [np.ascontiguousarray(P[k].astype(float)) for k in ('vm', 'vz', 'beta', 'sem')]; s.cost = np.ascontiguousarray(np.nan_to_num(cost)); s.fin = np.ascontiguousarray(np.nan_to_num(fin))
    def fa(s, dela, pana, sem=None, perm=None, prio=None, nmax=None, el=None, topn=100, iesire=120, plafon=.10, banda=.5, norma=1.01169, stres=1.0, H=False, cost=None, fin=None):
        d0, d1 = s.zile.get_loc(pd.Timestamp(dela)), s.zile.get_loc(pd.Timestamp(pana)) + 1; o = np.zeros((d1 - d0, 7)); h = np.zeros((s.T, s.S)) if H else None; sem = s.sem if sem is None else np.ascontiguousarray(sem.astype(float)); el = s.el if el is None else np.ascontiguousarray(el.astype('uint8'))
        perm = None if perm is None else perm.astype('int32'); nmax = None if nmax is None else np.ascontiguousarray(nmax.astype('int32')); prio = None if prio is None else np.ascontiguousarray(prio.astype(float))
        c = ctypes.c_double; _l.ruleaza(d0, d1, s.S, s.btc, topn, iesire, _p(nmax), _p(prio), _p(perm), c(plafon), c(banda), c(norma), c(stres), 1, _p(el), _p(s.viu), _p(s.vm), _p(s.vz), _p(s.beta), _p(sem), _p(s.rz), _p(s.moare), _p(s.cost if cost is None else cost), _p(s.fin if fin is None else fin), _p(o), _p(h))
        r = pd.DataFrame(o, index=s.zile[d0:d1], columns=['brut', 'cost', 'finantare', 'expunere', 'rotatie', 'n', 'long']); r['net'] = r.brut - r.cost + r.finantare; return (r, h) if H else r
def teren_kraken(X=None, P=None, **k):
    X = X or Date(); P = P or pregateste(X); fin = finantare_tinere(X); sp = np.where(np.isfinite(X.sp), X.sp, 7.8); return Teren(X, P, fin, (6 + np.clip(sp, 0, 400) / 2) / 1e4, X.o, 25e3, **k)
if __name__ == '__main__':
    import time; t0 = time.time(); X = Date(); P = pregateste(X); K = teren_kraken(X, P); t1 = time.time(); o = K.fa('2022-03-23', '2026-12-23'); t2 = time.time(); R0 = type('R0', (Reg,), {'iesire': 120}); b = ruleaza(X, P, R0, finantare_tinere(X))
    d = (o.net - b.net).abs(); print('C fata de Python: diferenta maxima pe zi', d.max(), 'corelatie', np.corrcoef(o.net[b.index], b.net)[0, 1], '| C', masura(o.net['2025':]), 'Py', masura(b.net['2025':]), '| timp C', round(t2 - t1, 3))
