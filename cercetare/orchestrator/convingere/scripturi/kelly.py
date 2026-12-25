"""B. Portofoliul la 1/4 ... 2 x Kelly: crestere, oscilatie, sansa de injumatatire si de golire (protocol.json, partea B).   greu python3 -W ignore kelly.py"""
import json, sys; import numpy as np, pandas as pd
O = '<lucru>/s_convingere/lucru/'; z = np.load(O + 'portofoliu.npz'); r, jos, g = z['net'].astype(float), np.minimum(z['jos'], np.minimum(z['net'], 0)).astype(float), z['brut'].astype(float); AN = 365; sa = r.std() * AN ** .5; e = r - r.mean()
NS, ZI, BLOC, CR = 20000, 365, 20, 8e-4; MI = .05          # CR = costul pe latura la readucerea marimii; MI = marja de intretinere (Europa)
print(f'baza: {len(r)} zile, volatilitate {100 * sa:.1f}% pe an, Sharpe masurat {r.mean() / r.std() * AN ** .5:.2f}, cea mai rea zi {100 * r.min():.2f}%, cea mai rea clipa {100 * jos.min():.2f}%, expunere {g.mean():.2f}, kurtoza {float(((e / e.std()) ** 4).mean()):.1f}')


def drumuri(f, s_dim, s_adev, sigma=sa, seed=11, plafon=10., ns=NS, zile=ZI):
    """f = treapta (parte din Kelly), s_dim = puterea dupa care se dimensioneaza, s_adev = puterea adevarata (numar sau vector pe drumuri)"""
    rng = np.random.default_rng(seed); k = sigma / sa; m = f * s_dim / sigma; i = rng.integers(0, len(r) - BLOC, (ns, zile // BLOC + 1)); ix = (i[..., None] + np.arange(BLOC)).reshape(ns, -1)[:, :zile]; sv = np.broadcast_to(np.asarray(s_adev, float), (ns,)) * sigma / AN
    v = np.ones(ns); mn = np.ones(ns); viu = np.ones(ns, bool); lich = np.zeros(ns, bool); out = {}; osc, lev = [], []
    for d in range(zile):
        q = ix[:, d]; G = m * k * g[q]; mm = m * np.minimum(1, plafon / G); G = np.minimum(G, plafon); x = mm * (k * e[q] + sv); lo = mm * k * jos[q]; x = x - CR * G * np.abs(x); l = viu & (1 + lo <= MI * G); lich |= l; x = np.where(l, -.97, x); v = np.where(viu, v * np.maximum(1 + x, .0), v); mn = np.minimum(mn, np.where(viu, v * 1., mn)); mn = np.minimum(mn, np.where(viu, np.maximum(v / np.maximum(1 + x, 1e-9) * (1 + lo), 0), mn)); viu &= ~(v < .1) & ~l
        if d < 60: osc.append(x[viu].std())
        lev.append(G.mean())
        if d + 1 in (30, 90, 365): out[d + 1] = dict(sub_jumatate_pct=round(100 * float((mn <= .5).mean()), 1), golit_pct=round(100 * float(((mn <= .1) | lich).mean()), 2), minus_pct=round(100 * float((v < 1).mean()), 1), mediana=round(float(np.median(v)), 3), p10=round(float(np.quantile(v, .1)), 3), p90=round(float(np.quantile(v, .9)), 3), peste_dublu_pct=round(100 * float((v >= 2).mean()), 1))
    lv = np.log(np.maximum(v, 1e-4)); return dict(treapta=f, crestere_mediana_an_pct=round(100 * (float(np.median(v)) - 1), 1), medie_an_pct=round(100 * (float(v.mean()) - 1), 1), log_an=round(float(lv.mean()), 3), pe_zi_pct=round(100 * (np.exp(np.median(lv) / zile) - 1), 3), oscilatie_zi_pct=round(100 * float(np.mean(osc)), 2), levier_mediu=round(float(np.mean(lev)), 2), levier_max=round(float(min(plafon, m * k * g.max())), 2), lichidari_pct=round(100 * float(lich.mean()), 2), zile=out)


def tabel(titlu, s_dim, s_adev, **k):
    L = [drumuri(f, s_dim, s_adev, **k) for f in (.25, .5, 1., 1.5, 2.)]; print('\n' + titlu)
    for q in L: z_ = q['zile']; print(f"  {q['treapta']:4} Kelly | mediana {q['crestere_mediana_an_pct']:+6.0f}% pe an ({q['pe_zi_pct']:+.3f}% pe zi), medie {q['medie_an_pct']:+6.0f}% | oscilatie {q['oscilatie_zi_pct']:.1f}% pe zi, levier {q['levier_mediu']:.1f} (max {q['levier_max']:.1f}) | " + ' | '.join(f"{d}z: jum {w['sub_jumatate_pct']}%, golit {w['golit_pct']}%" for d, w in z_.items()) + f" | minus la un an {z_[365]['minus_pct']}%, 10-90%: x{z_[365]['p10']}..x{z_[365]['p90']}, dublu {z_[365]['peste_dublu_pct']}%", flush=True)
    return L


if __name__ == '__main__':
    R = {'baza': dict(zile=len(r), vol_an_pct=100 * sa, sharpe_masurat=float(r.mean() / r.std() * AN ** .5), expunere=float(g.mean()))}; rng = np.random.default_rng(3); inc = rng.normal(.66, .28, NS)
    R['0,66 sigur'] = tabel('Putere 0,66, stiuta exact', .66, .66); R['0,66 +- 0,28'] = tabel('Putere 0,66 cu nesiguranta ei (0,3 ... 1,0), marimea dupa 0,66', .66, inc)
    R['0,66 dimensionat, 0 adevarat'] = tabel('Marimea dupa 0,66, dar avantajul nu exista (0)', .66, 0.)
    for s in (.3, 1., 1.49, 1.9, 2.7): R[f'{s} sigur'] = tabel(f'Putere {s}', s, s)
    json.dump(R, open(O + 'kelly.json', 'w'), indent=1, ensure_ascii=False, default=float)
