"""Strânge toate cifrele în livrare/rezultat.json (toate variantele, și cele ratate)."""
from baza import *
j = lambda n: json.load(open(L + n)) if os.path.exists(L + n) else None
R = j('dev_final_finantare.json'); p = json.load(open(V + 'protocol.json')); N = j('neutru.json'); o = {}
o['verdict'] = {'portofoliu_relativ': 'NU TRECE după protocol (Kraken DEV t -0,64 < 2), deși pe Binance DEV t 3,55 și în seif Sharpe 2,38', 'aglomerare': 'NU TRECE', 'neutru_monede': 'NU (comisionul spot mănâncă finanțarea)', 'neutru_actiuni_tokenizate': 'PROMIȚĂTOR, un singur an de date, cere picior spot', 'perechi_pe_acelasi_activ': 'NU (tot câștigul vine din PF_GLDXUSD, volum median 11.000 USD pe zi)', 'kraken_fata_de_binance': 'finanțarea Kraken e sistematic mai mică; la monedele mici plătește SHORT'}
o['aleasa'] = p['aleasa']; o['dev'] = {k: R[k] for k in ('binance', 'kraken')}; o['finantare_kraken_inainte_de_12_2025'] = R['finantare_kraken_inainte_de_12_2025']; o['de_ce_difera_binance_de_kraken_dev'] = {'pozitii_si_preturi': j('diagnostic_3_F7.json'), 'universuri_pe_binance': j('diagnostic2.json')}
AB = j('aglomerare_bybit.json'); R0 = j('dev_final_vechi.json') or R          # R0 = cifrele dinainte de sosirea fișierului Bybit
for loc in ('binance', 'kraken'):
    for k in ('9_A1', '10_A2'): o['dev'][loc][k] = {**AB[loc][k], 'interes_deschis': 'Bybit', 'cu_ordin_care_asteapta': R[loc][k].get('cu_ordin_care_asteapta'), 'inainte_de_bybit': {q: R0[loc][k][q] for q in ('net_an', 't')}}
    o['dev'][loc]['tabel_aglomerare'] = AB[loc]['tabel']; o['dev'][loc]['sursa_interes_deschis'] = 'Bybit'; o['dev'][loc]['acoperire_interes_deschis_pe_an'] = AB[loc]['acoperire']
o['liste_aleatorii_de_marimea_universului_kraken'] = j('liste_aleatorii.json')
o['seif'] = j('seif.json'); o['descriere_dupa_seif'] = j('dupa_seif.json'); o['verificari_contabilitate_seif'] = j('verificari_seif.json') | {'a_doua_contabilitate_unitati_si_numerar_pct': {'dev': [-16.3, -16.59], 'seif': [42.95, 42.89]}}
o['neutru_11_N'] = {'presupuneri': N['presupuneri'], 'sumar_regula': N['sumar_regula'], 'marcat_la_actiunea_reala': j('neutru_baza.json'), 'monede_marcat_la_spot_binance_an_pct': {'ordin_care_asteapta': 4.1, 'imediat': 1.4, 'fara_primele_5_monede_total_pct': [-1.06, -5.47]}, 'piete': N['piete']}; o['perechi_12_PP_adaugat_dupa'] = {'masura': j('perechi.json'), 'fara_PF_GLDXUSD_net_total_pct': -0.1, 'intarziere_o_zi_net_total_pct': 20.4, 'volum_median_GLDX_usd_pe_zi': 10865}; o['kraken_fata_de_binance'] = j('kraken_fata_de_binance.json')
json.dump(o, open(V + 'rezultat.json', 'w'), ensure_ascii=False, indent=1, default=str); print(os.path.getsize(V + 'rezultat.json'))
for k in o['dev']['binance']:
    if k[0].isdigit(): a, b = R['binance'][k], R['kraken'][k]; print(k, '| B net', a['net_an'], 't', a['t'], 'sh', a['sharpe'], 'dd', a['masura']['dev_total']['scadere_max_pct'], 'x1.5', a['net_cost_x1.5'], '| K net', b['net_an'], 't', b['t'], 'x1.5', b['net_cost_x1.5'], 'pret', b['pret_an'], 'fin', b['finantare_an'], 'cost', b['cost_an'], 'ast', b.get('cu_ordin_care_asteapta', {}).get('net_an'))
