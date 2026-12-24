from portofoliul_meu import *
import ctypes
_l = ctypes.CDLL(LM + 'motor_m2.so'); _p = lambda a: None if a is None else a.ctypes.data_as(ctypes.c_void_p); _c = lambda a, t='float64': np.ascontiguousarray(a.astype(t))
class Rapid:
    """toate matricele pregatite; `kr` = masca pietelor permise in ziua deciziei"""
    def __init__(s, W, kr=None, pret=None, sp=None, fk=None, volmin=0, spread_max=None, top=100):
        s.W, s.top = W, top; n, N = W.n, W.N; sp = W.sp if sp is None else sp; fk = W.fk if fk is None else fk; q = W.ko if pret is None else pret
        k = W.E & np.isfinite(W.kc) & (W.varsta >= 30) & (W.viu >= 20) & (W.kvm >= volmin); k = k if kr is None else k & kr; s1 = np.vstack([sp[1:], sp[-1:]]); k = k & (s1 <= spread_max) if spread_max else k; s.k = k
        rg = np.full((n, N), 10 ** 9, 'int32'); m = np.where(k, -W.kvm, np.inf); o = np.argsort(m, axis=1, kind='stable'); np.put_along_axis(rg, o, np.broadcast_to(np.arange(1, N + 1, dtype='int32'), (n, N)).copy(), axis=1); rg[~k] = 10 ** 9; s.rg = np.ascontiguousarray(rg)
        urm = np.vstack([q[1:], np.full((1, N), np.nan)]); mo = ~np.isfinite(urm) & np.isfinite(q); urm = np.where(np.isfinite(urm), urm, W.kc); r = np.where(np.isfinite(q) & (q > 0), urm / q - 1, np.nan); u1 = lambda x, g: np.vstack([x[1:], np.full((1, N), g)]); r1 = u1(r, np.nan); s.are = _c(np.isfinite(r1), 'uint8'); s.r = _c(np.nan_to_num(r1)); mo1 = u1(mo, 0).astype(bool); mo1[W.n - 2:] = False; s.moare = _c(mo1, 'uint8'); s.cost = _c((6 + np.clip(s1, 0, 400) / 2) / 1e4); s.fk = _c(np.nan_to_num(u1(fk, 0)))
        s.vol, s.b1, s.bm, s.b2 = _c(np.nan_to_num(W.vol, nan=1.)), _c(np.nan_to_num(W.b1, nan=1.)), _c(np.nan_to_num(W.bm, nan=1.)), _c(np.nan_to_num(W.b2)); s.sA, s.sL = _c(W.sc['ARB_7']), _c(W.sc['LIN_S']); s.inc = None
    def factor(s, dela='2022-07-12'):
        W = s.W; o = np.zeros((W.n, W.N)); 
        for d in range(W.T.get_loc(pd.Timestamp(dela)), W.n - 1):
            i = np.flatnonzero(s.rg[d] <= 1.3 * s.top)
            if len(i): o[d, i] = factor1(W.rezid, d, i, W.vol)
        s.inc = _c(o); return s
    def fa(s, dela='2022-07-12', pana='2026-12-22', perm=None, stres=1.0, lag=0, H=False, sA=None, sL=None, cost=None, fk=None, plafon=3.0):
        W = s.W; d0, d1 = W.T.get_loc(pd.Timestamp(dela)), W.T.get_loc(pd.Timestamp(pana)); o = np.zeros((d1 - d0 + 1, 6)); h = np.zeros((W.n + 1, W.N), 'float32') if H else None; c = ctypes.c_double
        _l.m2(d0, d1, W.N, s.top, lag, c(plafon), _p(s.rg), _p(s.sA if sA is None else sA), _p(s.sL if sL is None else sL), _p(None if perm is None else perm.astype('int32')), _p(s.vol), _p(s.b1), _p(s.bm), _p(s.b2), _p(s.inc), _p(s.r), _p(s.are), _p(s.moare), _p(s.cost if cost is None else cost), c(stres), _p(s.fk if fk is None else fk), _p(o), _p(h))
        f = pd.DataFrame(o, index=W.T[d0 + 1:d1 + 2], columns=['brut', 'cost', 'finantare', 'expunere', 'rotatie', 'piete']); f['net'] = f.brut - f.cost + f.finantare; return (f, h[:W.n]) if H else f
if __name__ == '__main__':
    t0 = time.time(); W = Lume(); K = Rapid(W).factor(); np.save(LM + 'inc_baza.npy', K.inc); t1 = time.time(); f, H = K.fa(H=True); t2 = time.time(); b = pd.read_pickle(LM + 'repro.pkl')['f']; print('C fata de Python: dif max', (f.net - b.net).abs().max(), 'corelatie', np.corrcoef(f.net, b.net)[0, 1], '| timp pregatire', round(t1 - t0, 1), 'rulare', round(t2 - t1, 3)); print(linie('C', fisa(f)))
