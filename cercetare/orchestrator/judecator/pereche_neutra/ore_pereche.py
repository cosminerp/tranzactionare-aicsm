"""Execuția cinstită pe ore (24.11-23.12, atât are Kraken pentru spot): ordinele de la 00:00 se dau la prima oră cu volum pe AMÂNDOUĂ părțile, la închiderea acelei ore. Diferența față de prețul studiului, pe fiecare ordin. Și: cât din volumul spot al zilei ia un ordin."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from pereche_mea import *
B = date_brute(); d, P, Q, J = ruleaza(B, com_spot=10., marja=.35, div='A'); H, K = spot('xstocks_orar.csv.gz'), kraken(); U = Q / B['sc'].loc[Q.index]; U = U.where(Q > 0, 0.); dU = U.diff().fillna(U); O = []
for z in dU.index[(dU.index >= '2026-11-25')]:
    for p in dU.columns:
        x = dU.at[z, p]; vechi = U[p].shift(1).get(z, 0.) or 0.
        if abs(x) < 1e-12 or (vechi and U.at[z, p] and abs(x / vechi) < .02): continue
        h = H['c'].index[(H['c'].index >= z) & (H['c'].index < z + pd.Timedelta(hours=24))]; v = [(t) for t in h if H['n'][p].get(t, 0) > 0 and K['vol'][p].get(t, 0) > 0]
        so, po = B['so'].at[z, p], B['po'].at[z, p]
        if not v: O.append((z, p, x, None, None, None)); continue
        t = v[0]; k = 8. if p == 'PF_SNDKUSD' and z < pd.Timestamp('2026-11-20') else 1.; s1, k1 = H['c'][p][t], K['c'][p][t] / k; O.append((z, p, x, (t - z).total_seconds() / 3600 + 1, 1e4 * (po / so - 1), 1e4 * (k1 / s1 - 1)))
T = pd.DataFrame(O, columns=['zi', 'pf', 'unitati', 'ore', 'baza_studiu_pb', 'baza_ore_pb']); T['usd_la_10000'] = [abs(x) * B['so'].at[z, p] * 1e4 for z, p, x in zip(T.zi, T.pf, T.unitati)]; T['pierdere_pb'] = np.sign(T.unitati) * (T.baza_studiu_pb - T.baza_ore_pb); print(T.round(1).to_string()); print('fara ora cu volum pe amandoua:', int(T.ore.isna().sum()), 'din', len(T)); y = T.dropna(); tot = float((y.pierdere_pb / 1e4 * y.usd_la_10000).sum()); print('pierdere totala fata de studiu, USD la 10.000, in 29 de zile: %.2f = %.2f puncte pe an pe cont' % (tot, tot / 1e4 * 365 / 29 * 100), '| pe ordin, mediana %.1f pb' % y.pierdere_pb.median())
vol = B['su'].rolling(30).median(); r = (dU.abs() * B['so'].loc[dU.index] * 1e4 / vol.loc[dU.index]); r = r[dU.abs() > 0].stack(); print('ordin / volum spot median pe zi: mediana %.2f%%, p95 %.2f%%, maxim %.2f%%' % tuple(100 * q for q in (r.median(), r.quantile(.95), r.max()))); print('pozitie maxima pe pereche %.1f%% din cont, SHORT total maxim %.1f%%' % (100 * Q.max().max(), 100 * Q.sum(1).max()))
json.dump({'puncte_pe_an_pe_cont': tot / 1e4 * 365 / 29 * 100, 'ordine': len(T), 'ordin_din_volum_max_pct': 100 * float(r.max()), 'short_total_max_pct': 100 * float(Q.sum(1).max())}, open(LP + 'rez_ore.json', 'w'))
