"""Q1, Q4, stricările și capitalul. Tot ce e aici pornește din pereche_mea.ruleaza."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from pereche_mea import *
B = date_brute(); R = {}; Q4 = dict(com_spot=10., marja=.35)
def r(nume, **k):
    a = {**Q4, **k}; d, P, Q, J = ruleaza(B, **a); f = {x: float(v) for x, v in fisa(d, a['marja']).items()}; R[nume] = f; print(f"{nume:58s} pe cont {f['pe_cont_an']:5.2f} | pe capital {f['pe_capital_folosit_an']:5.1f} | fin {f['fin']:5.2f} baza {f['baza']:5.2f} cost {f['cost']:4.2f} div {f['dividende']:5.2f} | scadere {f['scadere']:.2f} | 8 sapt {f['cele_mai_slabe_8_sapt']:5.2f}"); return d, P, Q, J
if __name__ == '__main__':
    r('ca in studiu (8 pb, 25%)', com_spot=8., marja=.25); r('8 pb, rezerva 35%', com_spot=8.); r('10 pb, rezerva 25%', marja=.25); r('10 pb, rezerva 35%, fara dividende'); dA, PA, QA, JA = r('Q4 + dividende A (SHORT brut)', div='A'); r('Q4 + dividende B (net)', div='B'); r('Q4 + dividende C (SHORT brut, spotul nimic)', div='C')
    print('--- stricari, toate cu 10 pb, 35%, dividende A'); r('spread x3', div='A', sp_mult=3.); r('finantare la jumatate', div='A', fmul=.5); r('semnal cu o zi intarziere', div='A', intarziere=1); r('fara frane', div='A', frane=False)
    s = PA['2026-08-01':].sum().sort_values(ascending=False); s = s[s != 0]; print('pe actiune, % din cont:', (100 * s).round(3).to_dict()); print('actiuni pe plus', int((s > 0).sum()), 'din', len(s), '| cea mai mare parte %.0f%%' % (100 * s.max() / s.sum())); b2 = list(s.index[:2]); r('fara cele mai bune 2 (' + ', '.join(x[3:-3] for x in b2) + ')', div='A', fara=b2)
    R['actiuni'] = {k[3:-3]: round(100 * float(v), 4) for k, v in s.items()}; m = 100 * dA.net.resample('ME').sum(); print('pe luni', {i.strftime('%y-%m'): round(v, 2) for i, v in m.items() if v}); R['luni_pct'] = {i.strftime('%y-%m'): round(float(v), 3) for i, v in m.items() if v}
    x = dA['2026-08-01':]; w = x.net.resample('W').sum(); print('t pe zile (Newey-West 10)', round(nw(x.net), 2), '| saptamani pe plus %d din %d' % ((w > 0).sum(), len(w)))
    # finantarea pe capital, pe luni: scade?
    y = (36500 * dA.fin / (1.35 * dA.spot)).replace([np.inf, -np.inf], np.nan); print('finantarea pe capitalul folosit, pe luni, % pe an', y.resample('ME').mean().dropna().round(1).set_axis([i.strftime('%y-%m') for i in y.resample('ME').mean().dropna().index]).to_dict()); n = (36500 * dA.net.rolling(30).sum() / 30 / (1.35 * dA.spot.rolling(30).mean())); print('netul pe capital, ultimele 30 de zile %.1f, 60 %.1f, 90 %.1f' % tuple(36500 * dA.net.tail(k).mean() / (1.35 * dA.spot.tail(k).mean()) for k in (30, 60, 90)))
    json.dump(R, open(LP + 'rez.json', 'w'), ensure_ascii=False, indent=1)
