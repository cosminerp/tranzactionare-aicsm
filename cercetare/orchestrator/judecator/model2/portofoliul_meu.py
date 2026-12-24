"""B1. Portofoliul MODEL2 rescris de mine: din scorurile lui (ARB_7, LIN_S) si masurile de risc din aux (verificate separat in trasaturi_proprii.py); preturi, volum, spread, finantare din fisierele brute.
Randul d = ce se stie la inchiderea zilei d; ponderile se executa la deschiderea zilei d+1 si castiga pretul(d+2)/pretul(d+1)-1."""
import sys, json, warnings, time
sys.path.insert(0, '/home/claude/orch/s_judecator/livrare')
from motorul_meu import *
warnings.filterwarnings('ignore'); M2 = '/home/claude/orch/s_model2/lucru/'; LM = '/home/claude/orch/s_judecator/lucru/m2/'
class Lume:
    def __init__(s):
        a = np.load(M2 + 'aux_v4.npz'); s.T = pd.DatetimeIndex(a['T']).as_unit('ns'); s.act = a['activ']; s.kr = a['kraken']; s.n, s.N = len(s.T), len(s.act); s.E = a['E'].astype(bool)
        for k in ('v60', 'b1', 'b2', 'bm', 'gama', 'R', 'fb'): setattr(s, k, a[k].astype(float))
        s.aux_kvm, s.aux_ko, s.aux_kc, s.aux_fk = a['kvm'].astype(float), a['ko'].astype(float), a['kc'].astype(float), a['fk'].astype(float)
        s.vol = np.maximum(s.v60, .01); s.btc, s.eth = list(s.act).index('BTC'), list(s.act).index('ETH')
        K = pd.read_pickle(L + 'kraken.pkl'); s.vii = set(K['vii']); s.scoase = K['scoase']
        def g(P): P = P.reindex(s.T); o = np.full((s.n, s.N), np.nan); c = {x: i for i, x in enumerate(P.columns)}; j = [(i, c[k]) for i, k in enumerate(s.kr) if k in c]; o[:, [i for i, _ in j]] = P.to_numpy(float)[:, [q for _, q in j]]; return o
        s.g = g; s.ko, s.kc, s.kv = g(K['k_o']), g(K['k_c']), g(K['k_vol']); s.usd = s.kv * s.kc; are = np.isfinite(s.kc)
        # fereastra in care piata Kraken si moneda exista amandoua in panou (moneda = Binance perp/spot)
        a_c = np.isfinite(s.aux_kc); s.ko[~a_c] = np.nan; s.kc[~a_c] = np.nan; s.usd[~a_c] = np.nan
        s.kvm = pd.DataFrame(s.usd).rolling(30, min_periods=20).median().to_numpy(); s.varsta = pd.DataFrame(a_c).cumsum().where(pd.DataFrame(a_c)).to_numpy(float); s.viu = pd.DataFrame(np.where(a_c, s.usd > 0, np.nan)).rolling(30, min_periods=1).sum().to_numpy()
        sp = pd.read_pickle(L + 'spread.pkl'); mid = (sp['bid'] + sp['ask']) / 2; q = (sp['ask'] - sp['bid']) / mid * 1e4; q = q.where((q >= 0) & (q < 2000)); m = q.rolling(30, min_periods=5).median().shift(1); m = m.reindex(pd.date_range('2022-03-23', m.index[-1])).ffill(limit=30).bfill(); sm = g(m); med = np.nanmedian(sm[:, :], axis=1); s.sp = np.where(np.isfinite(sm), sm, np.where(np.isfinite(med), med, 7.8)[:, None])
        f = pd.read_csv(D + 'finantare_zilnica_kraken.csv.gz', index_col=0, parse_dates=True); s.fk = np.nan_to_num(g(f))
        r = np.nan_to_num(s.R).clip(-1, 3); rb = r[:, s.btc]; gm = np.nan_to_num(s.gama, nan=1.); e = np.full(s.R.shape, np.nan); e[1:] = (r[1:] - np.nan_to_num(s.b1[:-1]) * rb[1:, None] - np.nan_to_num(s.b2[:-1]) * (r[1:, s.eth] - gm[:-1] * rb[1:])[:, None]) / s.vol[:-1]; e[~np.isfinite(s.R)] = np.nan; s.rezid = np.clip(e, -5, 5)
        s.sc = {}
        for m in ('ARB_7', 'LIN_S'):
            o = np.full((s.n, s.N), np.nan)
            for et in ('s4', 's4v'): q = np.load(M2 + f'{et}_{m}.npz'); k = np.isfinite(q['s']); o.ravel()[q['rows'][k]] = q['s'][k]
            s.sc[m] = o
def zs(x, t=2.5): z = (x - x.mean()) / (x.std() + 1e-12); z = np.clip(z, -t, t); return z - z.mean()
def factor1(e, d, i, vol):
    x = e[max(0, d - 119):d + 1][:, i]; ok = np.isfinite(x).sum(0) >= 45; o = np.zeros(len(i))
    if ok.sum() < 20: return o
    x = np.nan_to_num(x[:, ok]); x = x - x.mean(1, keepdims=True); C = x.T @ x; w, V = np.linalg.eigh(C); o[ok] = V[:, -1] * np.sqrt(ok.sum()); return o * vol[d, i]
def proiecteaza(w, G, D):                                                       # scoate din w partea care incalca G'w=0, in metrica 1/vol
    A = G.T @ (G * D[:, None]); return w - D * (G @ np.linalg.solve(A + 1e-9 * np.trace(A) * np.eye(G.shape[1]), G.T @ w))
def ruleaza_m2(W, scor=None, pret=None, stres=1.0, top=100, sp=None, fk=None, intarziere=0, dela='2022-07-12', pana='2026-12-22', volmin=0, spread_max=None, cap=None, lot=None, minim=0.0, viu_plus=None, detalii=False, plafon=3.0, factor=True, elig=None):
    """un pas pe zi; intoarce fluxul zilnic. pret = (T x N) pretul la ora executiei (implicit deschiderea Kraken)"""
    q = W.ko if pret is None else pret; urm = np.vstack([q[1:], np.full((1, W.N), np.nan)]); urm = np.where(np.isfinite(urm), urm, W.kc); rk_ = np.where(np.isfinite(q) & (q > 0), urm / q - 1, np.nan); sp = W.sp if sp is None else sp; fk = W.fk if fk is None else fk
    S = W.sc if scor is None else scor; w = np.zeros(W.N); O = []; H = np.zeros((W.n, W.N), 'float32') if detalii else None; d0, d1 = W.T.get_loc(pd.Timestamp(dela)), W.T.get_loc(pd.Timestamp(pana)); tin = {}
    for d in range(d0, d1 + 1):
        t = d + 1; r = rk_[t] if t < W.n else np.full(W.N, np.nan); c = (6 + np.clip(sp[min(t, W.n - 1)], 0, 400) / 2) / 1e4 * stres
        kr = W.E[d] & np.isfinite(W.kc[d]) & (W.varsta[d] >= 30) & (W.viu[d] >= 20) & (W.kvm[d] >= volmin)
        if viu_plus is not None: kr &= viu_plus[d]
        if spread_max: kr &= sp[min(t, W.n - 1)] <= spread_max
        if elig is not None: kr &= elig[d]
        i = np.flatnonzero(kr); o = i[np.argsort(-W.kvm[d, i], kind='stable')]; rg = np.full(W.N, 10 ** 9); rg[o] = np.arange(1, len(o) + 1)
        def tinta(d):
            j = np.flatnonzero((rg <= 1.3 * top) & np.isfinite(S['ARB_7'][d] + S['LIN_S'][d])); 
            if len(j) < 5: return None
            z = np.full(W.N, np.nan); z[j] = zs(zs(S['ARB_7'][d, j]) + zs(S['LIN_S'][d, j])); u = np.flatnonzero(np.isfinite(z) & ((rg <= top) | (w != 0)))
            if len(u) < 20: return None
            j2 = np.flatnonzero(rg <= 1.3 * top); inc = np.zeros(W.N); inc[j2] = factor1(W.rezid, d, j2, W.vol) if factor else 0
            v = W.vol[d, u]; G = np.stack([np.ones(len(u)), np.nan_to_num(W.b1[d, u], nan=1.), np.nan_to_num(W.bm[d, u], nan=1.), np.nan_to_num(W.b2[d, u]), inc[u]], 1)[:, :5 if factor else 4]; D_ = 1 / v; zz = zs(z[u]); x = proiecteaza(D_ * zz, G, D_); g = np.abs(x).sum(); k = 1 / g; x = x / g; pl = plafon / len(u)
            for _ in range(4): x = np.clip(x, -pl, pl); x = proiecteaza(x, G, D_); g = np.abs(x).sum(); x /= g; k /= g
            return u, np.clip(x, -1.05 * pl, 1.05 * pl), k, v
        tin[d] = tinta(d); T_ = tin.get(d - intarziere); nou = np.zeros(W.N)
        if T_ is not None:
            u, x, k, v = T_; b = (1.5 * c[u] * .016 / (v * .05 / np.sqrt(7.))) ** (1 / 3) * k / v; df = x - w[u]; y = np.where(np.abs(df) > b, x - np.sign(df) * b, w[u])
            if cap is not None: un = np.where(np.isfinite(lot[u]), lot[u], 0) * q[min(t, W.n - 1), u] / cap; y = np.where(np.isfinite(un) & (un > 0), np.round(y / np.where(un > 0, un, 1)) * un, y); mic = np.abs(y - w[u]) * cap < minim; y = np.where(mic & (y != 0), w[u], y)
            nou[u] = y
        if intarziere and T_ is not None: nou = np.where(np.isfinite(r), nou, 0)
        nou = np.where(np.isfinite(r) | (nou == 0), nou, 0); tr = np.abs(nou - w); r0 = np.nan_to_num(r); O.append((W.T[t] if t < W.n else W.T[d] + pd.Timedelta(days=1), (nou * r0).sum(), (tr * c).sum(), -(nou * fk[min(t, W.n - 1)]).sum(), np.abs(nou).sum(), tr.sum(), (nou != 0).sum(), (tr > 0).sum()))
        if detalii and t < W.n: H[t] = nou
        w = nou * (1 + r0); mort = (w != 0) & ~np.isfinite(q[t + 1] if t + 1 < W.n else np.full(W.N, 1.))
        if mort.any(): O[-1] = O[-1][:2] + (O[-1][2] + (np.abs(w[mort]) * c[mort]).sum(),) + O[-1][3:]; w[mort] = 0
    f = pd.DataFrame(O, columns=['zi', 'brut', 'cost', 'finantare', 'expunere', 'rotatie', 'piete', 'ordine']).set_index('zi'); f['net'] = f.brut - f.cost + f.finantare; return (f, H, rk_) if detalii else f
def fisa(f): return {'seif': masura(f.net['2025':]), '2025': round(100 * f.net['2025':'2025'].sum(), 1), '2026': round(100 * f.net['2026':].sum(), 1), 'DEV': masura(f.net[:'2024']), 'tot': masura(f.net)}
def linie(k, a): s, d, t = a['seif'], a['DEV'], a['tot']; return f"{k:56s} seif {s['net_an']:5.1f} S {s['sharpe']:5.2f} t {s['t']:5.2f} DD {s['scadere']:4.1f} (25: {a['2025']:5.1f}, 26: {a['2026']:5.1f}) | DEV {d['net_an']:5.1f} S {d['sharpe']:5.2f} t {d['t']:5.2f} | TOT {t['net_an']:5.1f} S {t['sharpe']:5.2f} t {t['t']:5.2f} DD {t['scadere']:4.1f}"
if __name__ == '__main__':
    t0 = time.time(); W = Lume(); print('incarcat', round(time.time() - t0, 1), W.n, W.N); f, H, rk = ruleaza_m2(W, detalii=True); print(linie('REPRODUCERE', fisa(f)), '| timp', round(time.time() - t0, 1)); el = pd.read_csv('/home/claude/orch/comun/fluxuri/model2.csv', index_col=0, parse_dates=True); print(linie('AL LUI', fisa(el)))
    z = pd.concat([f.net, el.net], axis=1, keys=['eu', 'el']).dropna(); print('corelatie seif %.4f DEV %.4f | rotatie %.3f expunere %.3f / %.3f' % (z['2025':].corr().iloc[0, 1], z[:'2024'].corr().iloc[0, 1], f.rotatie.mean(), f.expunere.mean(), el.expunere.mean()))
    for k in ('brut', 'cost', 'finantare'): print(k, 'eu %.1f el %.1f (seif, pe an)' % (36500 * f[k]['2025':].mean(), 36500 * el[k]['2025':].mean()), '| DEV eu %.1f el %.1f' % (36500 * f[k][:'2024'].mean(), 36500 * el[k][:'2024'].mean()))
    pd.to_pickle({'f': f, 'H': H, 'rk': rk}, LM + 'repro.pkl')
