"""Scrie pariuai/cont_ai/istoric_surse.json (netul zilnic inghetat al surselor, numai pentru volatilitate si corelatii) si dovezile din surse.json.
A facut fisierele versiunii 1. Nu se mai ruleaza peste un pachet livrat: un .json livrat nu se schimba niciodata, iar fisele surselor stau acum in fise.py.
Ruleaza dupa fluxuri_baza.py si fluxuri_baza.py aplicatie: python3 -W ignore exporta_istoric.py <real|fragil> (verdictul judecatorului despre model2). Dovezile sunt DEV (pana la 31.12.2024), pe contracte Kraken pentru modele; unde seiful sursei e deja deschis de agentul ei, se adauga si el."""
from cont_final import *
PK = '/home/claude/orch/s_manager/copie/pariuai/cont_ai/'
NUME = {'trend_btc_eth': 'trend_btc_eth', 'trend_saptamanal': 'trend_saptamanal_kraken', 'model2': 'model2_realist', 'model': 'model_A_aplicatie', 'finantare': 'finantare'}
TEXT = {'trend_btc_eth': ('Trend Bitcoin și Ethereum', 'trend', 1.0, 'in_cont', 'Merge în sensul în care Bitcoin și Ethereum s-au mișcat în ultimele 2–16 săptămâni; se mută o dată pe săptămână.', 'Bitcoin și Ethereum au o direcție clară, în sus sau în jos'),
        'trend_saptamanal': ('Trend săptămânal', 'trend', 1.0, 'in_cont', 'Cumpără ce urcă și vinde ce coboară, pe cele mai tranzacționate 40 de piețe Kraken, o dată pe săptămână.', 'piețele au direcție'),
        'model2': ('Modelul zilnic 2', 'model', 1.0, 'in_cont', 'În fiecare noapte ordonează cele mai lichide 100 de piețe după câștigul calculat pe 7 zile. Cumpără puțin din multe și vinde puțin din multe, fără să depindă de încotro merge piața.', 'monedele se despart între ele; în lunile de urcare puternică stă aproape pe zero'),
        'model': ('Modelul zilnic A', 'model', 1.0, 'in_exercitiu', 'Ordonează zilnic cele mai tranzacționate 40 de piețe după ce a învățat din tot istoricul: LONG în frunte, SHORT în coadă, fiecare alegere ținută 7 zile.', 'piața stă sau scade; pierde de obicei când urcă totul'),
        'finantare': ('Finanțarea', 'finantare', 0.5, 'in_exercitiu', 'Ține LONG unde poziția e plătită sau costă puțin și SHORT unde mulțimea plătește mult, fără risc de piață.', 'mulțimea e înghesuită într-un sens; contează puțin încotro merge piața'),
        'formator': ('Formator de piață', 'formator', 1.0, 'in_exercitiu', 'Pune ordine de ambele părți și câștigă diferența dintre ele, de sute de ori pe zi.', 'piața stă pe loc și se tranzacționează mult')}
SEIF = {'finantare': 21.6, 'model2': 20.0}                   # net pe an 2025-2026, seifuri deschise de agentii lor; model2: la pragurile contului, masurat de judecator (publicat: +15,2)
REGULI = {'trend_btc_eth': 'Se mută numai joia.', 'trend_saptamanal': 'Se mută numai joia.', 'model2': 'Verdictul judecătorului: real, dar fragil. De aceea intră la jumătate din mărime, iar restul rămâne neinvestit. Mărimea devine întreagă după 26 de săptămâni, numai dacă netul e pe plus și execuția de la 13 săptămâni e bună: cost pe latură cel mult 1,5 × studiul și corelație zilnică de cel puțin 0,9 cu fluxul calculat.', 'model': 'Regula e înghețată la 24.12.2026. Lucrează numai în exercițiu.', 'finantare': 'Verdictul judecătorului: real, dar fragil. Lucrează numai în exercițiu; dacă intră în cont, ia jumătate din partea unei surse.', 'formator': 'Lucrează numai în exercițiu, cu motorul lui separat.'}


def main(verdict):
    G = date_toate(); H, S = {}, []; rot = lambda x, n: round(float(x), n); cota = dict(zip(('trend_saptamanal', 'trend_btc_eth', 'model2'), COTE[verdict]))
    for k, f in NUME.items():
        d = G[f]; z0 = (d.index[0] - pd.Timestamp('1970-01-01')).days; idx = pd.date_range(d.index[0], d.index[-1]); d = d.reindex(idx); assert str(idx[-1].date()) == '2026-12-23', (k, idx[-1])
        H[k] = {'de_la': z0, 'net': [rot(x, 6) for x in d.net.fillna(0)], 'expunere': [rot(x, 3) for x in d.expunere.fillna(0)]}
    for k, (nume, fam, parte, stare, ce, cand) in TEXT.items():
        dv = {'net_an_pct': None, 'sharpe': None, 't': None, 'inchis_net_an_pct': SEIF.get(k), 'scadere_max_pct': None, 'ani': None}; x = {'id': k, 'nume': nume, 'familie': fam, 'parte': parte, 'reducere': cota.get(k, 1.0), 'stare': stare, 'reguli': REGULI[k], 'ce_face': ce, 'castiga_cand': cand, 'dovada': dv, 'vol_zi': rot(np.std(H[k]['net'][-365:], ddof=1), 5) if k in H else None}
        if k in NUME:
            r = G[NUME[k]].net; r = r['2022-07-13':] if k == 'model2' else r['2023-02-06':] if k == 'model' else r; m = C.masoara(r)['dev_total']; dv.update({q: m[q] for q in ('net_an_pct', 'sharpe', 't', 'scadere_max_pct')}, ani=round(m['zile'] / 365, 2))
            if k in SEIF: s = float(r.mean() / r.std() * AN); x['baza'] = {'sharpe': rot(s, 2), 'ani': round(len(r) / 365, 2)}      # seiful lor e deschis: pornirea sceptica foloseste tot istoricul de pe Kraken, nu numai anii buni
        S.append(x)
    r, M, idx, R, E, de, st, _ = un_cont(G, SURSE, COTE[verdict]); m = masura(r[KR[0]:DEV_PANA]); print('contul final,', verdict, ', DEV numai Kraken:', {q: m[q] for q in SC}, 'zile', m['zile'])
    q = json.load(open(os.path.join(A, 'cont_final.json'))).get('seif (deschis o singura data)')
    if q: m = q['toata fereastra Kraken, 13.07.2022-23.12.2026']                # seiful contului e deschis: siguranta porneste din toata fereastra Kraken, nu numai din anii buni
    json.dump(H, open(PK + 'istoric_surse.json', 'w', encoding='utf-8', newline='\n'), separators=(',', ':'))
    json.dump({'nota': 'Starea si marimea se pot schimba fara instalare din date/cont_ai/surse.json, de exemplu {"model2": {"stare": "in_cont", "reducere": 0.5}, "model": "in_cont"}. Dovezile: net pe an pana la 31.12.2024, la expunerea naturala a sursei, dupa costuri si finantare; la modele, numai pe contracte Kraken.', 'cont': {'sharpe': m['sharpe'], 'ani': round(m['zile'] / 365, 2)}, 'surse': S}, open(PK + 'surse.json', 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1, default=float)
    for x in S: print(x['id'], x['dovada'], x.get('baza'), x['vol_zi'], x['reducere'])


if __name__ == '__main__': main(sys.argv[1])
