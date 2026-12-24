"""Evaluarea finală pe DEV (până la 31.12.2024): variantele 1-10 pe Binance și Kraken (univers complet, spread istoric), plus măsurătorile descriptive din protocol. Scrie lucru/dev_final_<sursa>.json."""
from aglomerare import *
import time
sursa = sys.argv[1] if len(sys.argv) > 1 else 'finantare'; t0 = time.time(); Fb = finantare_binance(sursa); f_ab = L + 'kraken_fata_de_binance.json'
ab = json.load(open(f_ab)) if os.path.exists(f_ab) and sursa == 'finantare' else {'a_zi': 0., 'b': 1.}; REZ = {'sursa': sursa, 'finantare_kraken_inainte_de_12_2025': {k: ab[k] for k in ('a_zi', 'b')}}
OIK = kraken_analitica(['interes_deschis'])['interes_deschis'].astype('float64')
def rand(loc, k, y): print(f"{loc[:3]} {k:7s} pret {y['pret_an']:6.1f} fin {y['finantare_an']:6.1f} cost {y['cost_an']:5.1f} net {y['net_an']:6.1f} t {y['t']:5.2f} (pret {y['t_pret']:5.2f}; brut {y['t_brut']:5.2f}) rot {y['rotatie_zi']:.3f}", *( (f"n {y['piete_medii']:5.1f} dd {y['masura']['dev_total']['scadere_max_pct']} ani {list(y['masura']['ani_net_pct'].values())} beta {y['btc']['beta']}",) if 'masura' in y else ()), flush=True)
LOCURI = [sys.argv[2]] if len(sys.argv) > 2 else ['binance', 'kraken']; f_out = L + f'dev_final_{sursa}.json'
if len(LOCURI) == 1 and os.path.exists(f_out): REZ = {**json.load(open(f_out)), **REZ}
for loc in LOCURI:
    P = pregateste(piata(loc), vmin=25000. if loc == 'kraken' else 0.); F = aliniaza(P, Fb); K = costuri(P); Ka = costuri(P, fel='asteptare'); Fp = F if loc == 'binance' else ab['a_zi'] + ab['b'] * F; REZ[loc] = {}
    x = pd.Series(P['U'].sum(1), index=P['zile'])[ANDEV[loc]:DEV_PANA]; REZ[loc]['univers_pe_an'] = x.groupby(x.index.year).mean().round(1).to_dict(); cu = pd.Series((P['U'] & ~np.isnan(F)).sum(1), index=P['zile'])[ANDEV[loc]:DEV_PANA]; print(loc, 'univers', REZ[loc]['univers_pe_an'], 'cu semnal', cu.groupby(cu.index.year).mean().round(1).to_dict(), round(time.time() - t0, 1), flush=True)
    W = semnale(P, F); V_ = {}; E, g = evenimente(P, F, None); OI = incarca_oi(P); sursa_oi = 'Bybit'
    if OI is None and loc == 'kraken': OI = OIK.reindex(index=P['zile'], columns=P['S']).to_numpy('float64'); sursa_oi = 'Kraken (din 03.2023, numai contracte vii azi)'
    if OI is not None: E, g = evenimente(P, F, OI); Eo = np.where(g > 0, E, 0.)
    else: Eo = E; sursa_oi = 'fara'
    REZ[loc]['sursa_interes_deschis'] = sursa_oi; ib = P['btc']; ie = P['S'].index('ETHUSDT' if loc == 'binance' else 'PF_ETHUSD'); W['9_A1'] = port_ev(P, Eo); E2 = np.zeros_like(Eo); E2[:, [ib, ie]] = Eo[:, [ib, ie]]; W2 = np.zeros_like(E2)
    for j in range(7): W2[j:] += .5 * E2[:len(E2) - j] / 7
    W['10_A2'] = W2
    for k, w in W.items():
        ev = k in ('9_A1', '10_A2'); d = simuleaza(P, w, Fp, K, banda_abs=.005 if ev else None, acopera=k != '10_A2'); y = fisa(d, loc); V_[k] = d; da = simuleaza(P, w, Fp, Ka, banda_abs=.005 if ev else None, acopera=k != '10_A2'); ya = fisa(da, loc, detaliu=False); y['cu_ordin_care_asteapta'] = {q: ya[q] for q in ('cost_an', 'net_an', 't')}
        if loc == 'kraken': dz = simuleaza(P, w, F, K, banda_abs=.005 if ev else None, acopera=k != '10_A2'); y['cu_finantarea_binance_neschimbata'] = {q: v for q, v in fisa(dz, loc, detaliu=False).items() if q in ('finantare_an', 'net_an', 't')}
        REZ[loc][k] = y; rand(loc, k, y)
    REZ[loc]['tabel_aglomerare'] = {'monede_minus_btc': tabel(P, Fp, E, g, loc), 'btc_eth': tabel(P, Fp, E, g, loc, numai=[ib, ie], neutru=False)}
    print(loc, 'gata', round(time.time() - t0, 1), flush=True); del W, V_
json.dump(REZ, open(f_out, 'w'), ensure_ascii=False, indent=1, default=str)
C = {}
for k in list(REZ['binance']) if 'binance' in REZ and 'kraken' in REZ else []:
    if k[0].isdigit(): b, q = REZ['binance'][k], REZ['kraken'][k]; C[k] = {'t_binance': b['t'], 't_kraken': q['t'], 'scor': round((b['t'] + q['t']) / 2, 3), 'net_binance': b['net_an'], 'net_kraken': q['net_an'], 'rotatie_kraken': q['rotatie_zi'], 'pozitiv_pe_amandoua': b['net_an'] > 0 and q['net_an'] > 0}
print(pd.DataFrame(C).T.to_string())
