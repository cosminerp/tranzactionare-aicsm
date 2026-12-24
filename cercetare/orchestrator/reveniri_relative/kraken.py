"""Verificare: aceleasi reguli, neschimbate, pe perpetuele Kraken orare (23.03.2022 - 31.12.2024). Nu sunt variante noi. greu python3 kraken.py"""
from variante import *; import time
t0 = time.time(); X = pregateste(incarca('kraken')); print('piete eligibile pe an', {y: round(X['ok'][X['idx'].year == y].sum(1).mean(), 1) for y in (2022, 2023, 2024)}, f'{time.time()-t0:.0f}s', flush=True); R = {}
for n, f in (('A1', A1), ('A2', A2), ('A3', A3), ('A4', A4), ('A5', A5), ('B1', B1), ('B2', B2), ('C1', C1), ('C2', C2), ('D1', D1)):
    z, pm = ruleaza(X, f(X)); r = rezumat(z, pm, slice(0, None) if n[0] in 'BCD' and n != 'C2' else slice(2, None)); r['regimuri_brut'] = pe_regim(z.brut); r['regimuri'] = pe_regim(z.brut - z.cost + z.finantare); r['regimuri_asteptare'] = pe_regim(z.brut - z.cost_asteptare + z.finantare); R[n] = r
    print(f"{n}: brut {r['brut_an']:+.1f} (t {r['t_brut']}) cost {r['cost_imediat_an']:.1f} NET {r['net_prudent_an']:+.1f} (t {r['t_net_prudent']}) | asteptare {r['net_asteptare_an']:+.1f} | pb/$ {r['brut_pb_pe_dolar_tranzactionat']} vs {r['cost_pb_pe_dolar']} | intrari {r['intrari']} | ani {r['ani_net_prudent']} | lateral brut {r['regimuri_brut']['lateral']['net_an_pct']} [{time.time()-t0:.0f}s]", flush=True)
z, k, tr = C3(X); r = rezumat(z); r['intrari'] = k; R['C3'] = r; print('C3', r['brut_an'], r['t_brut'], 'NET', r['net_prudent_an'], r['t_net_prudent'], k, r['ani_net_prudent'])
json.dump(R, open(LUCRU + 'rezultat_kraken.json', 'w'), ensure_ascii=False, indent=1, default=str)
