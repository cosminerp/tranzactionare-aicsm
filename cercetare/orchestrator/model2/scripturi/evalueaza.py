"""Evaluarea variantelor pe DEV (pana la 31.12.2024): panourile Kraken si Binance, costuri, finantare, regimuri. Nimic de dupa 2024 nu se calculeaza aici fara argumentul explicit pana=..."""
import sys, os, json, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from date_m2 import *; from nucleu2 import *; from portofoliu import *; from comun import _C, _DUPA, _TREPTE
L = '/home/claude/orch/s_model2/lucru/'
class Lume:
    def __init__(s, et='v1', pana='2024-12-31'):
        s.et = et; x = np.load(L + f'aux_{et}.npz', allow_pickle=False); s.T = pd.DatetimeIndex(x['T']); s.k1 = int(np.searchsorted(s.T, pd.Timestamp(pana), side='right')); T = s.T; k = s.k1       # taierea: nimic dupa `pana`
        for q in x.files:
            if q not in ('T', 'activ', 'kraken', 'perp'): v = x[q]; setattr(s, q, v[:k])
        s.activ, s.kraken, s.perp = x['activ'], x['kraken'], x['perp']; s.T = T[:k]; s.N = len(s.activ); n = len(s.T)
        s.R = np.clip(s.R, -1, 5); s.RK = np.clip(s.RK, -1, 5); s.vol = np.maximum(s.v60, .01)
        # spreadul fiecarei piete si costurile
        sp = np.array([(_C.get(_DUPA.get(a.split('#')[0].split('~')[0])) or {}).get('spread_pb', np.nan) for a in s.activ], float); s.spread = sp
        # universuri
        kr = s.E & np.isfinite(s.kc) & (s.kvarsta >= 30) & (s.kviu >= 20); s.rk = s.rang(np.where(kr, s.kvm, np.nan)); s.kr = kr
        rs = s.rang(np.where(s.E, s.volm_s, np.nan)); bi = s.E & (np.isfinite(s.vp) | (rs <= 60)); s.rb = s.rang(np.where(bi, s.volm, np.nan)); s.bi = bi
        tr = np.array([r for r, _ in _TREPTE]); va = np.array([v for _, v in _TREPTE]); tp = lambda rg: np.where(np.isfinite(sp)[None], sp[None], va[np.minimum(np.searchsorted(tr, np.nan_to_num(rg, nan=1e8)), len(va) - 1)]).astype(np.float32)
        s.spb = {'kraken': tp(s.rk), 'binance': tp(s.rb)}                                          # spread masurat in 2026, altfel dupa rangul de volum
        q = spread_istoric_pb().reindex(index=s.T); H = np.full((len(s.T), s.N), np.nan, np.float32)                 # spreadul Kraken de atunci (mediana pe 30 de zile, cunoscuta la inceputul zilei)
        for j, k_ in enumerate(s.kraken):
            if k_ and k_ in q.columns: H[:, j] = q[k_].to_numpy()
        s.spb['kraken'] = np.where(np.isfinite(H), np.clip(H, 0, 400), s.spb['kraken'])
        q = pd.read_csv(D + 'finantare_zilnica_kraken.csv.gz', index_col=0, parse_dates=True).reindex(s.T); F = np.full((len(s.T), s.N), np.nan, np.float32)
        for j, k_ in enumerate(s.kraken):
            if k_ and k_ in q.columns: F[:, j] = q[k_].to_numpy()
        s.fkz = F
        z = np.flatnonzero(kr.sum(1) >= 20); s.d0k = int(z[0]); s.d0b = int(np.searchsorted(s.T, pd.Timestamp('2019-12-31')))
        while (bi[s.d0b] & np.isfinite(s.volm[s.d0b])).sum() < 20: s.d0b += 1
    @staticmethod
    def rang(x): y = np.where(np.isfinite(x), -x, np.inf); r = y.argsort(1).argsort(1).astype(np.float32) + 1; r[~np.isfinite(x)] = np.nan; return r
    def cost(s, fel='imediat', stres=1., panou='kraken'):
        spb = s.spb[panou]; im = 6 + spb / 2
        if fel == 'imediat': return stres * im / 1e4
        a = np.minimum(im, 2.85 + .40 * spb + .0065 * np.nan_to_num(s.vol, nan=.05) / 24 ** .5 * 1e4); return stres * np.where(spb > 18, im, a) / 1e4
    def scor(s, *fis, et='v1'):
        o = []; a1 = np.load(L + f'aux_{et}.npz')['activ']; poz = {a: i for i, a in enumerate(s.activ)}; hr = np.array([poz.get(a, -1) for a in a1])     # activele se potrivesc dupa nume
        for f in fis:
            z = np.load(f if '/' in f else L + f); m = np.full((len(s.T), s.N), np.nan, np.float32); r = z['rows']; zi, c = r // len(a1), hr[r % len(a1)]; q = (zi < len(s.T)) & (c >= 0); m[zi[q], c[q]] = z['s'][q]; o.append(m)
        return o
    def factor(s, panou):
        """incarcaturile zilnice pe factorul comun al reziduurilor, in universul largit al panoului (tinute pe disc)"""
        c = s.__dict__.setdefault('_fac', {})
        if panou not in c:
            f = L + f'factor_{s.et}_{panou}_{len(s.T)}.npy'
            if not os.path.exists(f):
                a = list(s.activ); e = np.clip(rezidual_zi(s.R, s.vol, s.b1, s.b2, s.gama, a.index('BTC'), a.index('ETH')), -5, 5); r = s.rk if panou == 'kraken' else s.rb; m = np.zeros(s.R.shape, np.float32)
                for d in range(s.d0k if panou == 'kraken' else s.d0b, len(s.T)): i = np.flatnonzero(np.nan_to_num(r[d], nan=1e9) <= 130); m[d, i] = factor_rezidual(e, i, d, s.vol)
                np.save(f, m)
            c[panou] = np.load(f)
        return c[panou]
    def ruleaza(s, S, panou='kraken', top=100, fel='imediat', stres=1., H=13., mod='PROP', fin='real', curata=None, **k):
        """S = lista de scoruri (1 = LIN sau ARB; 2 = MIX)."""
        r, R, d0 = (s.rk, s.RK, s.d0k) if panou == 'kraken' else (s.rb, s.R, s.d0b); U = np.nan_to_num(r, nan=1e9) <= top; UX = np.nan_to_num(r, nan=1e9) <= 1.3 * top
        neted = k.pop('neted', 7); Q = np.full(R.shape, np.nan)
        for d in range(max(0, k.get('d0', d0) - neted), len(s.T)):
            i = np.flatnonzero(UX[d]); x = [m[d, i].astype(float) for m in S]; ok = np.isfinite(sum(x))
            if ok.sum() < 5: continue
            i = i[ok]; z = amesteca(*[q[ok] for q in x])
            if curata is not None: A = np.column_stack([np.ones(len(i))] + [rangz(c[d, i]) for c in curata]); z = z - A @ np.linalg.lstsq(A, z, rcond=None)[0]
            Q[d, i] = standard(z)
        if neted > 1: Q = netezeste(Q, neted)
        Z = lambda d, i: Q[d, i]
        f = None
        if fin == 'real' and hasattr(s, 'fb'):
            f = s.fb if panou == 'binance' else np.where(np.isfinite(s.fkz), s.fkz, s.fb)      # Kraken: finantarea zilnica Kraken (reala din 17.12.2025, estimata inainte)
        O, W = simuleaza(Z, U, UX, R, s.vol, s.b1, s.bm, s.cost(fel, stres, panou), k.pop('d0', d0), len(s.T) - 1, H=H, f=f, mod=mod, b2=s.b2, inc=s.factor(panou), **k); d = pd.DataFrame(O, index=s.T, columns=COL).iloc[d0 + 1:]; d['net'] = d.brut - d.cost + d.fin; d['net_fix'] = d.brut - d.cost + d.fin_fix; return d, W
def rangz(x): r = np.nan_to_num(x, nan=np.nanmedian(x) if np.isfinite(x).any() else 0.).argsort().argsort() / max(len(x) - 1, 1) - .5; return r
def fisa(d, scurt=True):
    """Fisa unei variante pe DEV."""
    r = d.net.loc[:DEV_PANA]; q = d.loc[:DEV_PANA]; m = masoara(r); an = {int(y): round(float(x.mean() / x.std() * 365 ** .5), 2) for y, x in r.groupby(r.index.year) if len(x) > 60}
    A = lambda x: round(36500 * float(x.mean()), 1); f = {'net': m['dev_total']['net_an_pct'], 'sharpe': m['dev_total']['sharpe'], 't': m['dev_total']['t'], 'scadere': m['dev_total']['scadere_max_pct'], 'brut': A(q.brut), 'cost': A(q.cost), 'fin': A(q.fin), 'rotatie_zi_pct': round(100 * float(q.rotatie.mean()), 1), 'expunere': round(float(q.expunere.mean()), 2), 'piete': round(float(q.piete.mean())), 'ordine_zi': round(float(q.ordine.mean()), 1), 'brut_long': A(q.brut_long), 'brut_short': A(q.brut_short), 'net_usd_mediu': round(float(q.net_usd.mean()), 3), 'sharpe_ani': an, 'net_ani': m['ani_net_pct'], 'regim': {k: (v['net_an_pct'], v['t']) for k, v in pe_regim(r).items()}, 'beta_btc': fata_de_btc(r)['beta'], 't_fara_btc': fata_de_btc(r)['t_fara_btc'], 'net_cost_x1.5': A(q.net - .5 * q.cost), 'net_finantare_fixa': A(q.net_fix)}
    return f
def nota(fk, fb):                                       # protocol: media Sharpe-ului pe an (5 Binance + 3 Kraken) minus jumatate din abatere
    x = np.array(list(fk['sharpe_ani'].values()) + list(fb['sharpe_ani'].values()), float); return round(float(x.mean() - .5 * x.std(ddof=1)), 3)
def arata(nume, f): print(f"{nume:26s} net {f['net']:6.1f} brut {f['brut']:6.1f} cost {f['cost']:5.1f} fin {f['fin']:5.1f} | Sh {f['sharpe']:5.2f} t {f['t']:5.2f} dd {f['scadere']:5.1f} rot {f['rotatie_zi_pct']:4.1f}% exp {f['expunere']:.2f} n {f['piete']:3d} | L {f['brut_long']:6.1f} S {f['brut_short']:6.1f} | ani {f['sharpe_ani']} | regim {f['regim']} | b {f['beta_btc']} x1.5 {f['net_cost_x1.5']}", flush=True)
