"""A. Castigul net pe trepte de tarie a semnalului (protocol.json, partea A).   greu python3 -W ignore trepte.py"""
import json, warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
P = '<lucru>/s_convingere/lucru/p/'; H = 7; DEV = np.datetime64('2024-12-31')
CE = [('A', 'A_bin', 'x', 'zi'), ('A', 'A_kr', 'x', 'zi'), ('M2', 'M2_bin', 'x', 'zi'), ('M2', 'M2_kr', 'x', 'zi'), ('F7', 'F7_bin', 'x', 'zi'), ('F7', 'F7_kr', 'x', 'zi'), ('F7b', 'F7_bin', 'x2', 'prag'), ('F7b', 'F7_kr', 'x2', 'prag'),
      ('TS', 'TS_bin', 'x', 'trepte'), ('TS', 'TS_kr', 'x', 'trepte'), ('TS2', 'TS_bin', 'x2', 'prag'), ('TS2', 'TS_kr', 'x2', 'prag'), ('TB', 'TB', 'x', 'trepte'), ('TB2', 'TB', 'x2', 'prag')]
rng = np.random.default_rng(7)


def tranzactii(f, camp='x', laturi=2.):
    z = np.load(P + f + '.npz'); u, s, x, r, c, fi, v = (z[k].astype(float) if k != 'u' else z[k] for k in ('u', 's', camp, 'r', 'c', 'f', 'v')); n, m = u.shape
    cs = np.vstack([np.zeros(m), np.cumsum(np.log1p(np.clip(np.nan_to_num(r), -.99, 20)), 0)]); cf = np.vstack([np.zeros(m), np.cumsum(np.nan_to_num(fi), 0)]); R = np.full((n, m), np.nan); R[:n - H + 1] = np.expm1(cs[H:] - cs[:n - H + 1]) - (cf[H:] - cf[:n - H + 1])      # randament pe 7 zile minus finantarea platita de LONG
    ok = u & np.isfinite(R) & np.isfinite(x) & np.isfinite(v) & (v > 0) & np.isfinite(c); d, j = np.nonzero(ok); y = R[d, j]
    if bool(z['neutru']): me = np.where(ok, R, np.nan); hz = np.nanmean(np.where(ok.any(1)[:, None], me, 0), 1); y = y - hz[d]
    b = s[d, j] * y; net = b - laturi * c[d, j]; sg = np.maximum(v[d, j], .005) * H ** .5
    return pd.DataFrame({'d': d, 'zi': z['zile'][d], 'x': x[d, j], 'brut': b, 'net': net, 's7': sg, 'g': net / sg, 'gb': b / sg, 'sens': s[d, j], 'j': j})


def panta(t, col='g', nb=2000):
    """panta lui g fata de x / media lui x, cu reesantionare pe blocuri de 28 de zile"""
    if len(t) < 50 or t.x.std() == 0: return dict(panta=np.nan, t=np.nan)
    x = (t.x / t.x.mean()).to_numpy(); g = t[col].to_numpy(); b = ((t.d - t.d.min()) // 28).to_numpy(); nbl = b.max() + 1; S = np.stack([np.bincount(b, w, nbl) for w in (np.ones(len(x)), x, g, x * g, x * x)], 1); S = S[S[:, 0] > 0]
    def pt(a): n, sx, sg, sxg, sxx = np.moveaxis(a, -1, 0); return (n * sxg - sx * sg) / (n * sxx - sx * sx)
    q = pt(S[rng.integers(0, len(S), (nb, len(S)))].sum(1)); p = float(pt(S.sum(0))); return dict(panta=round(p, 4), t=round(p / float(np.std(q)), 2), interval80=[round(float(a), 4) for a in np.quantile(q, (.1, .9))])


def grupe(t, fel):
    if fel == 'zi': r = t.groupby('d').x.rank(method='first', pct=True); return np.minimum((r * 5 - 1e-9).astype(int), 4) + 1
    if fel == 'trepte': return t.x.round(2)
    p = t.x[t.zi <= DEV].quantile([.2, .4, .6, .8]).to_numpy(); return pd.Series(np.searchsorted(p, t.x.to_numpy(), side='right') + 1, t.index)


def linie(q): return dict(n=len(q), plus_pct=round(100 * float((q.net > 0).mean()), 1), net_pb=round(1e4 * float(q.net.mean()), 1), brut_pb=round(1e4 * float(q.brut.mean()), 1), abatere_pb=round(1e4 * float(q.net.std())), net_pe_risc=round(float(q.g.mean()), 4), brut_pe_risc=round(float(q.gb.mean()), 4), abatere_pe_risc=round(float(q.g.std()), 2))


if __name__ == '__main__':
    out = {}
    for sursa, f, camp, fel in CE:
        t = tranzactii(f, camp); t['gr'] = grupe(t, fel); t['an'] = pd.DatetimeIndex(t.zi).year; dev = t[t.zi <= DEV]; vaz = t[t.zi > DEV]; o = {}
        o['trepte_dev'] = {str(k): {'tarie_medie': round(float(q.x.mean()), 3), **linie(q)} for k, q in dev.groupby('gr')}; o['trepte_2025_2026'] = {str(k): {'tarie_medie': round(float(q.x.mean()), 3), **linie(q)} for k, q in vaz.groupby('gr')}
        o['panta_dev'], o['panta_2025_2026'], o['panta_dev_brut'] = panta(dev), panta(vaz), panta(dev, 'gb'); an = {int(a): panta(q, nb=200)['panta'] for a, q in t.groupby('an') if len(q) > 200 or f == 'TB' and len(q) > 50}; o['panta_pe_ani'] = an; o['ani_pozitivi_pct'] = round(100 * float(np.mean([v > 0 for v in an.values()])))
        o['pe_ani_net_pe_risc'] = {int(a): {str(k): round(float(w.g.mean()), 3) for k, w in q.groupby('gr')} for a, q in t.groupby('an')}; out[f'{sursa}|{f}'] = o
        print(f"\n{sursa:4s}{f:7s} panta pana la 2024: {o['panta_dev']} | brut {o['panta_dev_brut']['panta']} (t {o['panta_dev_brut']['t']}) | 2025-26: {o['panta_2025_2026']} | ani + {o['ani_pozitivi_pct']}% {an}")
        for et, k in (('pana 2024', 'trepte_dev'), ('2025-2026', 'trepte_2025_2026')): print('   ', et, ' | '.join(f"{g}: n {q['n']}, +{q['plus_pct']}%, net {q['net_pb']:+.0f} pb (brut {q['brut_pb']:+.0f}), ab {q['abatere_pb']}, pe risc {q['net_pe_risc']:+.3f}" for g, q in o[k].items()), flush=True)
    json.dump(out, open('<lucru>/s_convingere/lucru/trepte.json', 'w'), indent=1, ensure_ascii=False, default=float)
