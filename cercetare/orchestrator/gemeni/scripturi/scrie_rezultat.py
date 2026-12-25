"""Adună totul în livrare/rezultat.json și tipărește tabelul pentru README."""
import warnings; warnings.simplefilter('ignore')
from rand_x import *
import glob
R = {}
for f in ('repr_1__2__3_.pkl', 'repr_4__5_.pkl', 'repr_6__7__8_.pkl'): R.update(pd.read_pickle(LU + f))
G4 = GEMENI; nume = {'1_aur': 'Aur: XAU, XAUT, PAXG (3 perechi)', '2_aur_fond': 'Aur, fond: GLDX–XAU', '3_nasdaq': 'Nasdaq: US100–QQQX', '4_sox': 'Oglinda: SOXL–SOXS', '5_coreea': 'Coreea: EWY–SAMSUNG+SKHY', '6_petrol': 'Petrol: WTI–Brent', '7_mstr': 'MSTRX–BTC', '8_coin': 'COINX–BTC'}
def cel_rau(k):
    T = rez['H1'][k]['imediat_T'][0]; T = T[T.net_pb.abs() < 700] if k.startswith('5_') else T; return float(np.nanmax(np.r_[T.z_rau.to_numpy(float), 0]))
fam = {}
for mod in ('imediat', 'in_asteptare'):
    for f in nume:
        L = [(k, x) for k, x in ((k.rsplit('|', 1)[0], x) for k, x in R.items() if k.endswith('|' + mod)) if k.startswith(f)]
        if not L: continue
        X = pd.concat([x for _, x in L]); q = QS[L[0][0].split('|')[1]]; v = rand_X(X, q['luni']); z = 0
        for k, x in L:
            T = rez['H1'][k][mod + '_T'][0]
            if len(T) == len(x): y = trasee(T, QS[k.split('|')[1]]); ex = pd.Series((x.net_pb.to_numpy() - T.net_pb.to_numpy()), index=pd.to_datetime(T.t_intrare, unit='s').dt.floor('D')).groupby(level=0).sum(); z = z + y.add(ex, fill_value=0.)
            else: z = None; break
        if z is not None: z = z['2026-11-15' if f == '5_coreea' else '2026-10-01':]; v['sharpe_an'] = sharpe(z)
        v['cel_mai_rau_abateri'] = round(max(cel_rau(k) for k, _ in L), 1) if mod == 'imediat' else None; v['cel_mai_rau_USD_la_50000_pe_picior'] = round(5 * v['cel_mai_rau_pb']); fam[f + '|' + mod] = v
    A = pd.concat([x for k, x in R.items() if k.endswith('|' + mod)]); fam['toate familiile 1–8|' + mod] = rand_X(A, 84 / 30.4); A = pd.concat([x for k, x in R.items() if k.endswith('|' + mod) and k.split('|')[0] in G4]); fam['gemenii 1–4|' + mod] = rand_X(A, 84 / 30.4)
mar = {}
for x in json.load(open(LU + 'marimea_departarilor.json')): mar[x['per'] + '|' + x['perioada']] = x
def dev_var(p):
    TT = pd.read_pickle(LU + p); o = {}
    for (c, W, k), T in TT.items():
        for per, x in T.groupby('per'): s = sumar(x, 57 / 30.4); o[f'{per}|{c}|W{W} k{k}'] = {a: (float(v) if isinstance(v, (np.floating, np.integer)) else v) for a, v in s.items() if a in ('n', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau')}
        g = T[T.fam.isin(G4)]; s = sumar(g, 57 / 30.4); o[f'GEMENII 1–4|{c}|W{W} k{k}'] = {a: (float(v) if isinstance(v, (np.floating, np.integer)) else v) for a, v in s.items() if a in ('n', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't')}
    return o
h2 = {g: {fel: {a: v for a, v in d[fel].items() if a not in ('zile',)} for fel in d} for g, d in rez['H2'].items()}
J = {'tema': 'GEMENI', 'raspuns': 'NU: nicio familie nu trece pragul scris dinainte. De urmărit în umbră: GLDX–XAU (și, mai slab, US100–QQQX); plusul lor vine din finanțare, nu din închiderea depărtării.', 'test': '1.10–23.12.2026, varianta W 48 h, k 2 (aleasă pe DEV)', 'deschis': json.load(open(LU + 'test_deschis.json')),
     'H1_TEST_pe_familie': fam, 'H1_TEST_toate_variantele': json.load(open(LU + 'test_variante.json')), 'H1_DEV_toate_variantele': dev_var('dev5_t.pkl') if os.path.exists(LU + 'dev5_t.pkl') else {}, 'H2_TEST': h2, 'marimea_departarilor_fata_de_cost': mar, 'aur_fond_trei_perioade': json.load(open(LU + 'trei_perioade.json')), 'familia_9_doua_burse_TEST': json.load(open(LU + 'doua_burse_test.json')), 'martor_M2_gemeni_falsi_TEST': json.load(open(LU + 'm2_test.json')), 'martor_M1_pe_pereche': {k: {m: {a: r[m + '_motor'].get(a) for a in ('m1_medie', 'm1_loc_pct')} for m in ('imediat', 'in_asteptare')} for k, r in rez['H1'].items()},
     'M3_preturi_vechi': {'DEV orar, W 48 k 2, imediat, net pb: executat la același preț / la ora următoare': {'XAU–XAUT': [21.0, -29.4], 'XAU–PAXG': [20.8, -25.8], 'XAUT–PAXG': [26.3, -15.8], 'SOXL–SOXS': [144.1, -114.9], 'WTI–Brent': [10.3, -55.2]}, 'TEST, Kraken–OKX, 46 de contracte': [41.2, -39.3]}, 'alunecare_dupa_marime': json.load(open(LU + 'impact_real.json')), 'a_doua_lista': {'TEST': open(LU + 'ore_test.txt').read().strip().split('\n')},
     'ipoteza_dupa_TEST_cazuta': 'MSTRX–BTC cu k = 4: +77 pb pe TEST (35 de tranzacții, 86% pe plus), dar −29 pb pe 20.02–4.08.2026 cu cotații adevărate (32 de tranzacții, cea mai mare pierdere temporară 1.344 pb)', 'verificare': 'al doilea calcul, scris separat din fișierele brute: GLDX–XAU 26 din 26 de tranzacții la aceleași momente, 45,4 față de 45,5 pb; US100–QQQX 20 din 20, 24,2 față de 24,3', 'incercari': '6 variante alese o dată pentru 9 familii + 3 (H2) + 3 (a doua listă) + 1 ipoteză după TEST'}
json.dump(J, open(LI + 'rezultat.json', 'w'), ensure_ascii=False, indent=1, default=lambda v: float(v) if isinstance(v, (np.floating, np.integer)) else str(v))
print(pd.DataFrame(fam).T[['n', 'pe_luna', 'brut_pb', 'finantare_pb', 'cost_pb', 'net_pb', 'abatere_pb', 'plus_pct', 't', 'ore_median', 'cel_mai_rau_pb', 'cel_mai_rau_abateri', 'cel_mai_rau_USD_la_50000_pe_picior', 'net_cost_x1_5', 'fara_cea_mai_buna_zi', 'sharpe_an']].to_string())
J['H1_DEV_toate_variantele'].update(json.load(open(LU + 'dev_veri_si_lung.json')))
Xg = R['2_aur_fond|GLDX-XAU|imediat'].net_pb.to_numpy(); lo, hi = json.load(open(LU + 'trei_perioade.json'))['interval_90pct_TEST']; bani = {}
for N, al in ((5000, 1.6), (10000, 3.2)): bani[f'{N} USD pe picior'] = {'alunecare_in_plus_pb': al, 'net_pb': round(float(Xg.mean() - al), 1), 'USD_pe_luna': round(float((Xg - al).sum() * N / 1e4 / (84 / 30.4))), 'interval_90_USD_pe_luna': [round((z - al) * len(Xg) * N / 1e4 / (84 / 30.4)) for z in (lo, hi)], 'cea_mai_mare_pierdere_USD': round(float((Xg - al).min() * N / 1e4))}
J['aur_fond_in_bani_pe_TEST'] = dict(bani, nota='alunecarea = media ordinelor grăbite reale de aceeași mărime (dus-întors, amândouă picioarele); GLDX: interes deschis median 1,01 mil. USD, volum mediu 147.000 USD pe zi')
J['umbra_propusa'] = {'ce': 'GLDX–XAU, regula neschimbată (semnal.py), cel mult 5.000 USD pe picior, bani virtuali', 'pana_la': '31.03.2027 și cel puțin 25 de tranzacții noi', 'trece_daca': 'cele noi singure au cel puțin +20 pb în medie, iar TEST + umbră la un loc au t pe zile >= 2,5', 'se_opreste_daca': 'pierderea adunată trece de 300 pb sau o singură tranzacție pierde peste 200 pb'}
json.dump(J, open(LI + 'rezultat.json', 'w'), ensure_ascii=False, indent=1, default=lambda v: float(v) if isinstance(v, (np.floating, np.integer)) else str(v)); print(json.dumps(J['aur_fond_in_bani_pe_TEST'], ensure_ascii=False)); print(Xg.min())
_c = pd.read_json(LU + 'capacitate_test.json'); cap = {}
def _duce(s, lim=3.):
    y = [_c.at[s, k] for k in ('1k', '10k', '100k')]; y = [0 if not np.isfinite(y[0]) else y[0], y[1] if np.isfinite(y[1]) else 1e3, y[2] if np.isfinite(y[2]) else 1e3]; g = np.linspace(3, 5, 400); v = np.interp(g, [3, 4, 5], y); return int(round(10 ** g[np.flatnonzero(v <= lim)[-1]], -2)) if (v <= lim).any() else 0
for k_, S_ in {'1_aur': ['XAU', 'XAUT', 'PAXG'], '2_aur_fond': ['GLDX', 'XAU'], '3_nasdaq': ['US100', 'QQQX'], '4_sox': ['SOXL', 'SOXS'], '5_coreea': ['EWY', 'SAMSUNG', 'SKHY'], '6_petrol': ['WTIOIL', 'BRENTOIL'], '7_mstr': ['MSTRX', 'XBT'], '8_coin': ['COINX', 'XBT']}.items(): cap[k_] = {'pe_piata': {s: _duce(s) for s in S_}, 'USD_pe_picior': min(_duce(s) for s in S_)}
J['lichiditate_USD_pe_picior_la_3_pb'] = cap; json.dump(J, open(LI + 'rezultat.json', 'w'), ensure_ascii=False, indent=1, default=lambda v: float(v) if isinstance(v, (np.floating, np.integer)) else str(v)); print(json.dumps(cap, ensure_ascii=False))
J['corectura_dupa_deschidere'] = 'Readucerea SOXL/SOXS la închiderea bursei se pierdea când cotația din acel minut lipsea (spread peste 100 pb). Reparat și refăcut numai pentru familia 4: imediat de la −87,1 la −71,7 pb, în așteptare de la −86,1 la −74,4. Alegerea pe DEV rămâne aceeași. Rezultatul dinainte: scripturi/test_out_ORIGINAL.txt.'
json.dump(J, open(LI + 'rezultat.json', 'w'), ensure_ascii=False, indent=1, default=lambda v: float(v) if isinstance(v, (np.floating, np.integer)) else str(v))
