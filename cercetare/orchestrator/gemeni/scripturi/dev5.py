"""DEV pe cotații adevărate: toate familiile Kraken, 6 variante, imediat și în așteptare (formula). Nu citește nimic din TEST."""
from incarca5 import *
import warnings, time; warnings.simplefilter('ignore')
INC = {'XAU': '2026-08-05', 'XAUT': '2026-08-05', 'PAXG': '2026-08-05', 'GLDX': '2026-08-05', 'US100': '2026-08-25', 'QQQX': '2026-08-05', 'SOXL': '2026-09-03', 'SOXS': '2026-09-03', 'EWY': '2026-10-15', 'SAMSUNG': '2026-09-03', 'SKHY': '2026-09-03', 'WTIOIL': '2026-08-20', 'BRENTOIL': '2026-08-20', 'MSTRX': '2026-08-05', 'COINX': '2026-08-05', 'XBT': '2026-08-05'}
def pregateste(fam, a, b, a0, b0, marcaj_=True):
    S = [a] + b.split('+'); a0 = max(a0, *(pd.Timestamp(INC[s]) for s in S)); t, P, B, su = grila(S, a0, b0, faza_cu=['XBT', 'XAU', 'QQQX', 'MSTRX', 'SOXL'], foloseste_marcaj=marcaj_); x, L, rd = construieste(fam, a, b, t, P, B, 300); return dict(fam=fam, a=a, b=b, S=S, t=t, P=P, B=B, x=x, L=L, rd=rd, su=su, luni=(b0 - a0).days / 30.4, MS={W: reper(t, x, W, 300) for W in (12, 48, 168)})
VAR = [(12, 2), (12, 4), (48, 2), (48, 4), (168, 2), (168, 4)]
def ruleaza_var(q, W, k, cost, **kw):
    m, s = q['MS'][W]; T = ruleaza(q['t'], q['x'], q['L'], W, k, 300, cost=cost, m=m, s=s, resetari=q['rd'], **kw); T['fam'] = q['fam']; T['per'] = q['a'] + '-' + q['b']; return T
if __name__ == '__main__':
    t0 = time.time(); Q = []
    for fam, a, b in FAM:
        b0 = DEV_FIN_COREEA if fam == '5_coreea' else DEV_FIN
        if any(cotatii(s, pd.Timestamp('2026-08-05'), b0) is None for s in [a] + b.split('+')): print(fam, a, b, 'fără cotații încă'); continue
        try: Q.append(pregateste(fam, a, b, pd.Timestamp('2026-08-05'), b0)); q = Q[-1]; ok = np.isfinite(q['x']); d = 1e4 * (q['x'] - q['MS'][48][0]); d = d[np.isfinite(d)]; print(f"{fam} {a}-{b}: {ok.sum()} momente din {len(ok)}, {q['su']}, |abatere| față de mediana 48 h: median {np.median(np.abs(d)):.1f} p99 {np.quantile(np.abs(d), .99):.0f} max {np.abs(d).max():.0f}; jumătăți de spread {[round(float(np.nanmedian(l.jum)), 1) for l in q['L']]}")
        except Exception as e: print(fam, a, b, 'fără date:', repr(e)[:150])
    pd.to_pickle(Q, LU + 'dev5_q.pkl'); TT = {}
    for cost in ('imediat', 'formula'):
        for W, k in VAR:
            L = [ruleaza_var(q, W, k, cost) for q in Q]; TT[cost, W, k] = pd.concat(L); g = pd.concat([x for x in L if len(x) and x.fam.iloc[0] in GEMENI] or [pd.DataFrame(columns=TT[cost, W, k].columns)]); print(f"\n{cost} W{W} k{k} | GEMENI la un loc: {({a_: (float(c) if isinstance(c, np.floating) else c) for a_, c in sumar(g, 1).items() if a_ in ('n', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau')})}")
            for q, x in zip(Q, L): s = sumar(x, q['luni']); print(f"   {q['fam']:11s} {q['a']}-{q['b']:13s}", {a_: (float(c) if isinstance(c, np.floating) else c) for a_, c in s.items() if a_ in ('n', 'pe_luna', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau', 'stopuri')})
    pd.to_pickle(TT, LU + 'dev5_t.pkl'); print(round(time.time() - t0), 's')
