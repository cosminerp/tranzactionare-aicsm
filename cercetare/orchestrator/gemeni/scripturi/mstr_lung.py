"""IPOTEZĂ NĂSCUTĂ DUPĂ TEST (nu e dovadă): MSTRX față de BTC, k = 4. Verificată înapoi, pe o perioadă la care nu mă uitasem cu cotații adevărate: 20.02–4.08.2026, orar (cotații Kraken la oră pentru MSTRX; BTC: marcajul orar ± 0,1 pb). Și W 168 h la COINX nu se poate: nu are istoric dinainte de 5.08."""
from perechi import *
import incarca5 as I, warnings; warnings.simplefilter('ignore')
def date_mstr(a, b):
    q = lambda z: int((z - pd.Timestamp(0)).total_seconds()); T = np.arange(q(a), q(b), 3600); x = pd.read_csv(I._cale('MSTRX', 'ora_cotatii')).drop_duplicates('ts'); x['ts'] = np.where(x.ts > 1e11, x.ts // 1000, x.ts); x = x.set_index('ts').reindex(T); bi, k = x.bid.to_numpy(float), x.ask.to_numpy(float); rau = ~((k - bi) / ((k + bi) / 2) <= .01); bi, k = np.where(rau, np.nan, bi), np.where(rau, np.nan, k)
    m = pd.read_csv(I._cale('XBT', 'mark_1h')).drop_duplicates('ts'); m['ts'] = np.where(m.ts > 1e11, m.ts // 1000, m.ts); c = m.set_index('ts').c.reindex(T).to_numpy(float); return T + 3600, {'MSTRX': (bi + k) / 2, 'XBT': c}, {'MSTRX': (bi, k), 'XBT': (c * (1 - 1e-5), c * (1 + 1e-5))}
if __name__ == '__main__':
    t, P, B = date_mstr(pd.Timestamp('2026-02-20'), pd.Timestamp('2026-08-05')); x, L, rd = construieste('7_mstr', 'MSTRX', 'XBT', t, P, B, 3600); print('ore bune', int(np.isfinite(x).sum()), 'din', len(x))
    for cost in ('imediat', 'formula'):
        for W, k in ((12, 2), (12, 4), (48, 2), (48, 4), (168, 2), (168, 4)):
            T = ruleaza(t, x, L, W, k, 3600, cost=cost, max_intarziere_s=4 * 3600); s = sumar(T, len(t) / 24 / 30.4); print('  ', cost, W, k, {a_: (float(c) if isinstance(c, np.floating) else c) for a_, c in s.items() if a_ in ('n', 'pe_luna', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau', 'stopuri')})
