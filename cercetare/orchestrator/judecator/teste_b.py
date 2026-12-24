from repro import *
import time
R0 = type('R0', (Reg,), {'iesire': 120}); t0 = time.time(); X = Date(); P = pregateste(X); FIN = finantare_tinere(X); REZ = {}
def an(o): return {'2025-26': masura(o.net['2025':]), '2025': round(100 * o.net['2025':'2025'].sum(), 1), '2026': round(100 * o.net['2026':].sum(), 1), 'DEV': masura(o.net['2022-04-22':'2024'])}
def scrie(k, o, f=print):
    a = an(o); REZ[k] = a; s = a['2025-26']; f(f"{k:58s} net {s['net_an']:6.1f}  S {s['sharpe']:5.2f}  t {s['t']:5.2f}  DD {s['scadere']:4.1f} | 25: {a['2025']:5.1f} 26: {a['2026']:5.1f} | DEV {a['DEV']['net_an']:6.1f} t {a['DEV']['t']:5.2f}")
b0, H, rz, cost = ruleaza(X, P, R0, FIN, detalii=True); scrie('BAZA (reproducere)', b0)
c = b0['2025':].mean() * 36500; d = b0['2022-04-22':'2024'].mean() * 36500; print('pe an 2025-26: brut %.1f cost %.1f finantare %.1f | DEV brut %.1f cost %.1f finantare %.1f | n mediu pe ani %s' % (c.brut, c.cost, c.finantare, d.brut, d.cost, d.finantare, b0.n.groupby(b0.index.year).mean().round(0).to_dict()))
an_ = b0.groupby(b0.index.year)[['brut', 'cost', 'finantare', 'net']].sum() * 100; print(an_.round(1).to_string())
# B1: semnal fara plata de la 00:00 fix
sem1 = dat(np.round(rulare(X.finantare_zi(X.F, True), 7, 7, 'mean'), 9)); scrie('B1 semnal fara plata de la 00:00', ruleaza(X, P, R0, FIN, sem=sem1))
sem2 = dat(np.round(rulare(X.fzi, 7, 7, 'mean'), 9), 2); scrie('B1b semnal vechi de inca o zi (pana la d-1)', ruleaza(X, P, R0, FIN, sem=sem2))
# B2: preturile Binance
bo = np.where(np.isfinite(X.bo), X.bo, np.nan); scrie('B2 aceleasi pozitii, preturi Binance (motor)', ruleaza(X, P, R0, FIN, pret=bo))
rb = np.vstack([bo[1:], np.full((1, X.S), np.nan)]) / bo - 1; rb = np.where(np.isfinite(rb), rb, np.nan_to_num(rz)); i = [X.zile.get_loc(z) for z in b0.index]
o2 = b0.copy(); o2['brut'] = np.nansum(H[i] * rb[i], 1) / R0.norma; o2['net'] = o2.brut - o2.cost + o2.finantare; scrie('B2b exact aceleasi pozitii x randament Binance', o2)
# B3: 01:00 si 02:00 (numai contracte cu date orare = vii); aceleasi piete la 00:00 pentru comparatie
z = np.load(L + 'ore.npz'); oo, vv = z['o'].astype(float), z['vol'].astype(float); are = np.isfinite(oo[1]) & np.isfinite(oo[2]) & np.isfinite(oo[0])
scrie('B3 numai piete cu date orare, la 00:00', ruleaza(X, P, R0, FIN, pret=np.where(are, X.o, np.nan)))
for h in (1, 2, 3, 6): scrie(f'B3 aceleasi piete, executie la 0{h}:00', ruleaza(X, P, R0, FIN, pret=np.where(are, oo[h], np.nan)))
# toate pietele: cele scoase raman la pretul Binance de la 00:00 (nu au ore)
print('ponderea pietelor scoase in expunere 2025-26: %.1f%%' % (100 * np.abs(H[i][-722:][:, [k not in X.vii for k in X.k]]).sum() / np.abs(H[i][-722:]).sum()))
# B4: finantarea de tinere
scrie('B4 finantare zero', ruleaza(X, P, R0, finantare_tinere(X, 'zero'))); scrie('B4 finantare Binance neschimbata', ruleaza(X, P, R0, finantare_tinere(X, 'binance')))
fb = finantare_tinere(X, 'binance'); f_rau = np.where(H > 0, np.maximum(FIN, fb), np.minimum(FIN, fb)); o4 = b0.copy(); o4['finantare'] = -np.nansum(H[i] * f_rau[i], 1) / R0.norma; o4['net'] = o4.brut - o4.cost + o4.finantare; scrie('B4 cea mai proasta dintre surse, pe fiecare pozitie', o4)
# B5: potrivirea monedelor, zi de zi: raportul Kraken/Binance de ieri la 5% de o putere a lui 10
rap = np.log10(X.bc / X.c); ab = np.abs(rap - np.round(rap)) * np.log(10); bun = dat((ab < .05).astype(float)) == 1; med = dat(rulare(np.where(np.isfinite(ab), ab, np.nan), 30, 10, 'median')); bun2 = med < .02
scrie('B5 fara perechi cu pret diferit peste 5% ieri', ruleaza(X, P, R0, FIN, elig_extra=bun)); scrie('B5 fara perechi cu abatere mediana 30z peste 2%', ruleaza(X, P, R0, FIN, elig_extra=bun2))
el = (np.abs(H) > 0); j = [n for n in range(X.S) if el[-722:, n].sum() > 0 and (~bun[-722:, n] & el[-722:, n]).mean() > .02]; print('perechi des nepotrivite in 2025-26:', [(X.k[n], int((~bun[-722:, n] & el[-722:, n]).sum())) for n in j])
# B6: contracte scoase cu penalizare 10% la iesire
moarte = np.isfinite(X.c) & ~np.isfinite(np.vstack([X.c[1:], np.full((1, X.S), 0.0)])); q = [(X.zile[d], X.k[n], round(H[d, n], 4)) for d, n in zip(*np.nonzero(moarte & el))]; print('pozitii tinute in ultima zi a contractului:', len(q), 'din care 2025-26:', len([x for x in q if x[0] >= SEIF]), [x[1:] for x in q if x[0] >= SEIF][:40])
o6 = b0.copy(); pen = np.nansum(np.where(moarte & el, np.abs(H), 0), 1) * .10; o6['net'] = o6.net - pen[i] / R0.norma; scrie('B6 contracte scoase: inca 10% pierdere la iesire', o6)
json.dump(REZ, open(L + 'rez_b.json', 'w'), default=float, indent=1); pd.to_pickle({'baza': b0, 'H': H, 'rz': rz, 'cost': cost, 'FIN': FIN}, L + 'baza.pkl'); print('timp', round(time.time() - t0, 1))
