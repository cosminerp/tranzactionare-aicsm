"""Strange toate cifrele in rezultat.json si scrie fluxurile din folderul propriu (nu in comun/fluxuri: nimic nu a trecut)."""
import warnings; warnings.filterwarnings('ignore')
from familia_c import *
from ruleaza_c import preturi
from seif import finantare_pe_sedinte
from dupa_seif_c3_transe import transe
j = lambda f: json.load(open(LU + f)); A, B, C = j('rez_a_alegere.json'), j('rez_b_alegere.json'), j('rez_c_alegere.json'); V = {}
for k in ('A1', 'A2', 'A3', 'A4'): V[k] = A[k]
for k in ('B1', 'B2', 'B3', 'B4'): V[k] = B[k]
for k in ('C1', 'C2', 'C3', 'C4'): V[k] = C[k]
P = preturi(yahoo(None)); idx = panou_preturi({'a': P['SOXL'], 'b': P['SOXS']})[0].dropna().index; fn = (finantare_pe_sedinte('PF_SOXLUSD', idx), finantare_pe_sedinte('PF_SOXSUSD', idx)); c = {'C3': dublu_short(P, fin=fn), 'C3_5transe_DUPA_SEIF': transe(P, fin=fn)}
for k, d in c.items(): z = d[['brut', 'cost', 'finantare', 'expunere']]; z = z.reindex(pd.date_range(z.index.min(), z.index.max(), freq='D')); z[['brut', 'cost', 'finantare']] = z[['brut', 'cost', 'finantare']].fillna(0.0); z['expunere'] = z.expunere.ffill(); flux(LI + f'flux_{k}.csv', z.brut, z.cost, z.finantare, z.expunere)
R = {'tema': 'TRADITIONAL', 'verdict': 'NU TRECE NICIO SURSA', 'variante_numarate': 12, 'perioada_alegere': {'A, C1-C3': 'pana la 31.12.2024', 'B, C4': 'pana la 31.08.2026'}, 'variante': V, 'extra_alegere': {'B1 cu ordine care asteapta': B['B1_ordine_care_asteapta'], 'panta deschidere~abatere': {k[6:]: v for k, v in B.items() if k.startswith('panta')}, 'C3 stres SHORT pe SOXS plateste 5,6% pe an': C['C3_stres_SHORT_pe_SOXS_plateste_media_2026']},
     'seif': j('rez_seif.json'), 'dupa_seif_descriptiv': j('verificari_dupa_seif.json'), 'verificari_A': {**j('verificari_a1.json'), **j('verificari_a2.json')}, 'regimuri_btc_corelatii': j('regimuri.json'), 'ipoteza_noua_dupa_seif_NU_e_dovada': {'C3 in 5 transe': j('c3_transe.json'), '2025-2026 (vazut dupa seif)': {'net_an_pct': 21.6, 'sharpe': .85, 't': 1.37, 'scadere_max_pct': 21.9}, 'Kraken real 05.09-23.12.2026': {'suma_pct': 23.0, 'corelatie_saptamanala_cu_simularea': .94}}}
json.dump(R, open(LI + 'rezultat.json', 'w'), ensure_ascii=False, indent=1, default=float); print(len(json.dumps(R)), list(V))
