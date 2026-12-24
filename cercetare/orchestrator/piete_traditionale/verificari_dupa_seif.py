"""Dupa deschiderea seifului: numai descriere, nimic nu se mai schimba. C3 pe perpetuele Kraken reale; cazurile B4; panta abaterii in seif."""
from familia_c import *
from ruleaza_c import preturi
from seif import c3
import familia_b as fb
o = {}
def m(n, an=365): n = n.dropna(); c = n.cumsum(); return {'zile': len(n), 'suma_pct': round(100 * float(n.sum()), 1), 'net_an_pct': round(100 * an * float(n.mean()), 1), 'vol_an_pct': round(100 * float(n.std()) * an ** .5, 1), 'sharpe': round(float(n.mean() / n.std() * an ** .5), 2), 't': round(nw_t(n), 2), 'scadere_max_pct': round(100 * float((c.cummax().clip(lower=0) - c).max()), 1)}
# 1) C3: Yahoo (inchidere oficiala) fata de Kraken (00:00 UTC, pret de tranzactie, finantare reala), 04.09-23.12.2026, aceeasi regula
d = c3(); n = pe_zile(d.net); o['C3 2025'] = m(n['2025':'2025']); o['C3 2026'] = m(n['2026':]); o['C3 Yahoo din 08.09.2026'] = m(n['2026-09-08':])
K = orar_kraken(); F = finantare_orara(); zi = pd.date_range('2026-09-05', '2026-12-23', freq='D'); S = ['PF_SOXLUSD', 'PF_SOXSUSD']; p = K['o'][S].where(K['vol'][S] > 0).combine_first(K['c'][S].shift(1).ffill()).reindex(zi); R = p.pct_change().shift(-1); FZ = F[S].resample('D').sum().reindex(zi).fillna(0)
w = np.array([-.5, -.5]); out = []; dw = np.array([.5, .5])
for t in zi[:-1]:
    if len(out) and t.weekday() == 3 and np.abs(w + .5).max() > .1: dw = np.abs(w + .5); w = np.array([-.5, -.5])
    r = R.loc[t].fillna(0).to_numpy(); out.append((t, float((w * r).sum()), float((dw * np.array(COST_SOX)).sum()), float((-w * FZ.loc[t].to_numpy()).sum() * 1.0))); dw = np.zeros(2); w = w * (1 + r)
k = pd.DataFrame(out, columns=['zi', 'brut', 'cost', 'finantare']).set_index('zi'); k['net'] = k.brut - k.cost + k.finantare; o['C3 Kraken real din 05.09.2026'] = m(k.net); o['C3 Kraken: brut / cost / finantare, suma %'] = [round(100 * float(k[c].sum()), 2) for c in ('brut', 'cost', 'finantare')]
# 2) B4 in seif: cate cazuri, cate pe plus, pe weekenduri; panta abaterii in seif
E = pd.read_pickle(LU + 'evenimente_b.pkl'); V = E[E.zi_out >= '2026-09-01']; e, x = fb.B4(V); x['castig'] = x.poz * (x.p_ies / x.p_int - 1); o['B4 seif'] = {'cazuri': len(x), 'weekenduri': int(x.zi_out.nunique()), 'cazuri pe plus %': round(100 * float((x.castig > 0).mean()), 1), 'castig brut mediu pe caz pb': round(1e4 * float(x.castig.mean()), 1), 'cost mediu pe caz pb': round(2e4 * float(x.simbol.map(fb.COST).mean()), 1), 'pe weekend, net %': {str(a)[:10]: round(100 * float(v), 2) for a, v in (e.brut - e.cost + e.finantare).items()}}
def panta(q):
    q = q[q.lichid & q.p_sem.notna() & q.p_int.notna() & q.p_ies.notna()].copy(); q['d'] = q.p_sem / q.p_inch - 1; q['r'] = q.p_ies / q.p_int - 1; q = q[q.d.abs() < .3]; b = float((q.d * q.r).sum() / (q.d ** 2).sum()); u = (q.d * (q.r - b * q.d)).groupby(q.zi_out).sum(); return {'cazuri': len(q), 'nopti': int(q.zi_out.nunique()), 'panta': round(b, 2), 't': round(b / float((u ** 2).sum() ** .5 / (q.d ** 2).sum()), 2), 'abatere_medie_pct': round(100 * float(q.d.abs().mean()), 2)}
o['panta weekend, seif'] = panta(V[V.weekend]); o['panta seara, seif'] = panta(V[~V.weekend]); json.dump(o, open(LU + 'verificari_dupa_seif.json', 'w'), ensure_ascii=False, indent=1, default=float)
for a, v in o.items(): print(a, v)
