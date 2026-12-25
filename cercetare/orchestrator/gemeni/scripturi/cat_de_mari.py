"""Cât de mari sunt depărtările și cât țin, pe toată perioada cu cotații (DEV și TEST separat): din mijlocul cotațiilor (nu din marcaj), la 5 minute, față de mediana pe 48 h; comparate cu costul celor patru laturi imediate."""
from viteza import *
def tabel(q, eticheta):
    L = q['L']; ok = np.isfinite(q['x']) & (q['t'] >= q.get('t0s', 0))
    if q['rd'] is not None: x, _, _, _ = sox_x(q['t'], L[0].mij, L[1].mij)
    elif q['fam'] in ('5_coreea', '7_mstr', '8_coin'): x = q['x']
    else: x = np.log(L[0].mij) - np.log(L[1].mij)
    m, s = reper(q['t'], x, 48, 300); d = 1e4 * (x - m); ok &= np.isfinite(d); d = d[ok]; cost = 2 * sum(np.abs(l.w) * (6 + l.jum) for l in L)[ok]; semi = sum(np.abs(l.w) * l.jum for l in L)[ok]
    pe = np.abs(d) > cost; ep = int(((~pe[:-1]) & pe[1:]).sum()); n = len(d); dur = pe.sum() / max(ep, 1) * 5
    a = np.abs(d); f = pd.Series(d); r1 = float(np.polyfit(d[:-12], d[12:], 1)[0]); r5 = float(np.polyfit(d[:-1], d[1:], 1)[0])
    return dict(per=q['a'] + '-' + q['b'], perioada=eticheta, median=round(float(np.median(a)), 1), p90=round(float(np.quantile(a, .9)), 1), p99=round(float(np.quantile(a, .99)), 1), maxim=round(float(a.max())), cost_4_laturi=round(float(np.median(cost)), 1), pct_timp_peste_cost=round(100 * float(pe.mean()), 2), episoade_pe_luna=round(ep / (n * 300 / 86400 / 30.4), 1), minute_pe_episod=round(dur), ramane_dupa_5min=round(r5, 2), ramane_dupa_1h=round(r1, 2))
if __name__ == '__main__':
    DV = {q['a'] + '-' + q['b']: q for q in pd.read_pickle(LU + 'dev5_q.pkl')}; R = []
    for per, q in QS.items():
        if per in DV: R.append(tabel(DV[per], 'DEV'))
        R.append(tabel(q, 'TEST'))
    T = pd.DataFrame(R); print(T.to_string(index=False)); T.to_json(LU + 'marimea_departarilor.json', orient='records', indent=1)
