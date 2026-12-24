"""Ruleaza cele 12 variante pe DEV (datele sunt taiate la 01.01.2025) si scrie rezultat.json. greu python3 ruleaza.py"""
from variante import *; from zilnic_a6 import *; import time
t0 = time.time(); X = pregateste(incarca()); R = {}; Z = {}
def pune(n, z, pm, zi1, coin=slice(2, None), info=None):
    r = rezumat(z, pm, coin); r1 = rezumat(zi1); net = (z.brut - z.cost + z.finantare); r['intarziere'] = {'net_prudent_an': r1['net_prudent_an'], 't': r1['t_net_prudent'], 'brut_an': r1['brut_an']}; f = fise('reziduuri', net); r['regimuri'] = f['regimuri']; r['btc'] = f['btc']; r['masura'] = f['masura']; r['regimuri_brut'] = pe_regim(z.brut); r['regimuri_asteptare'] = pe_regim(z.brut - z.cost_asteptare + z.finantare)
    if info: r['info'] = info
    R[n] = r; Z[n] = z; print(f"{n}: brut {r['brut_an']:+.1f} (t {r['t_brut']}) cost {r['cost_imediat_an']:.1f} fin {r['finantare_an']:.1f} NET {r['net_prudent_an']:+.1f} (t {r['t_net_prudent']}) | asteptare {r['net_asteptare_an']:+.1f} (t {r['t_net_asteptare']}) | intarziat {r1['net_prudent_an']:+.1f} | rot/zi {r['rotatie_pe_zi']} exp {r['expunere_medie']} | pb/$ {r['brut_pb_pe_dolar_tranzactionat']} vs {r['cost_pb_pe_dolar']} | intrari {r.get('intrari')} | ani {r['ani_net_prudent']} | lateral brut {r['regimuri_brut']['lateral']['net_an_pct']} net {r['regimuri']['lateral']['net_an_pct']}  [{time.time()-t0:.0f}s]", flush=True)
for n, f in (('A1', A1), ('A2', A2), ('A3', A3), ('A4', A4), ('A5', A5), ('B1', B1), ('B2', B2), ('C1', C1), ('C2', C2), ('D1', D1)):
    inf = {}; W = f(X, inf) if n in ('A5', 'B1', 'B2') else f(X); z, pm = ruleaza(X, W); z1, _ = ruleaza(X, W, 1); inf.pop('y', None); pune(n, z, pm, z1, slice(0, None) if n[0] in 'BCD' and n != 'C2' else slice(2, None), inf)
z, k, tr = C3(X); z1, _, _ = C3(X, 1); pune('C3', z, None, z1); R['C3']['intrari'] = k
Y = incarca_perp(); inf = {}; W = pune_a6(Y, inf); z, pm = ruleaza_zi(Y, W); z1, _ = ruleaza_zi(Y, W, 1); pune('A6', z, pm, z1, slice(2, None), {'coeficienti': inf['coeficienti']})
json.dump(R, open(LUCRU + 'rezultat_brut.json', 'w'), ensure_ascii=False, indent=1, default=str); pd.to_pickle(Z, LUCRU + 'zile_dev.pkl')
