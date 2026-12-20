# TAI-SCALP-01 · audit — fluxul real al datelor, nepotriviri, acoperire (20.12.2026)

## De unde vin datele și ce păstrează aplicația
| Flux | Unde ajunge | Ce are | Ce lipsește |
|---|---|---|---|
| Lumânări de 1 oră | `memorie.db` · `candles` | 6.06–19.12.2026, 196 de zile, 184 de piețe, complet | — |
| Lumânări de 1 minut | `memorie.db` · `candles_1m` | din 8.12.2026, 73–110 piețe; ajung în bază la ~12 s după închiderea barei (măsurat de registru: 0 bare sărite) | multe bare fără volum; nimic înainte de 8.12 |
| Cotații (bid/ask) | instantanee orare | spread mediu 52 pb pe toate piețele | nimic sub o oră până pe 20.12 |
| Cotații la secundă (L1) | `date/scalp/zi/*.db` (colectorul, din 20.12 01:50) | bid, ask, mărimi, ultimul preț, 20 de piețe; rânduri respinse numărate | adâncime (L2), tranzacții individuale |
| Finanțare | `memorie.db` | 922.912 rânduri | — |
| Execuții simulate | `executii`, `trades`, `jurnal_contabil`, `reconciliere` | preț de referință, preț executat, cost, fază | cotația completă din clipa deciziei |
| Poziționarea marilor traderi (Kraken public) | citită la cerere | 2 ani, zilnic | nu se păstrează local |

## Ce se poate evalua
- 15 s și 30 s: nu — nu există date sub un minut mai vechi de 20.12.
- 60–300 s: numai aproximativ, pe lumânări de 1 minut, 12 zile; fără spread și fără coadă.
- De la o oră în sus: da, 196 de zile.
- Reguli care cer carte de ordine sau flux de tranzacții (R11–R22 și altele): nu.

## Nepotriviri găsite
1. **Costul socotit diferit în două locuri.** Când cotația vine fără spread, decizia (`cost.scor_economic`) pune 5 pb, execuția simulată (`PaperBroker._fill`) pune 0: 21 pb față de 16 pb. Fixat într-un test (`test_scalp_redare`, t03); corectarea e o schimbare separată, de măsurat, pentru că mută pragul tuturor deciziilor.
2. **`trades.pnl` nu e netul complet.** Conține numai comisionul de ieșire. Comisionul de intrare, finanțarea și acoperirea cu Bitcoin sunt în `jurnal_contabil`. Cifra de −440 USD din sesiunea 1 era de aceea incompletă; cifra completă e −742 USD.
3. **Reconcilierea.** Acum: sold registru = numerar, abatere 0,00. Istoric (5–19.12): 94 din 277 de reconcilieri cu abatere, cel mult 1,05 USD. Nu e o problemă prezentă dovedită.
4. **Reperul de 21 pb e ușor optimist.** Aplicația măsoară 6,8 pb execuție la intrare + 7,9 pb la ieșire + 10 pb comision ≈ 24,7 pb.
5. **Rețelele neuronale rulează „în umbră”.** Prognoza lor nu intră în decizie; 189 din 256 de neuroni ai rețelei de minut nu au efect; plafonul de 256 e atins.
6. **Paginile din fișiere separate nu vedeau starea aplicației** (`monitor.js` e închis într-o funcție): „Rețeaua vie” nu se desena. Reparat cu o punte numai-citire.
7. **Vocile sunt aproape unanime**: 5 voci „în jos” pe 184 din 184 de piețe — nu deosebesc piețele între ele.

## Scurgeri de viitor căutate
- Regulile: test că semnalele și rezultatele nu se schimbă când apar bare noi (`test_scalp_reguli` t01).
- Registrul: predicția se scrie în minutul de după bară; bara întârziată cu peste 90 s nu se folosește; evaluarea numai după scadență; rândurile nu se pot modifica (`test_scalp_registru`).
- Modelele: normalizare numai din antrenare; rânduri din 5 în 5 bare; 8 bare de separare la granițe; perioada finală necitită până la înghețarea specificației.
- Selecția piețelor: după volumul din perioada de dezvoltare, nu după rezultat.

## Fără drum spre ordine
`scalp_reguli`, `scalp_redare`, `scalp_decizie`, `scalp_registru`, `scalp_colector` nu importă brokerul, bursa sau setările (teste dedicate). Poarta spre bani reali a rămas închisă; nicio limită, levier sau opțiune a proprietarului nu a fost schimbată în acest mandat (treptele de levier peste 3× au fost cerute separat de proprietar, numai în simulare).
