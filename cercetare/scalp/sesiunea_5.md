# TAI-SCALP-01 · sesiunea 5 (20.12.2026, 05:00–06:00) — dovada, mărimea în USD, perioada finală

Verdict provizoriu: **pierdere după costuri** pentru scalpingul la 1 și 5 minute pe crypto (cost 21 pb); **avantaj nedovedit** pentru modelul pe oră și pentru Micro Nasdaq. Niciun candidat nu trece pragul preînregistrat. Nimic nu intră în decizia aplicației.

Specificația a fost înghețată și urcată înainte de rulare (`preinregistrare_5.json`, commit 76a815c). Perioadele finale au fost deschise o singură dată (`studiu_dovada.py`, 98 s pe stație, numai citire). De acum nu mai pot servi ca dovadă independentă pentru o variantă nouă.

## Candidații, pe perioada finală
| Candidat | Final | Ferestrele dinainte | Trece? |
|---|---|---|---|
| C1 model pe oră (P+V), cele mai clare 10% | 1–19.12: 475 tranzacții, +19,9 pb net, +943 $ la 1.000 $/tranzacție, t 0,44, interval 95% [−151; +298] $/zi | sep −34,8 pb · oct −2,8 pb · nov +12,1 pb | NU (t < 2, intervalul trece prin zero, două ferestre pe minus; fără cele mai bune 3 zile: −1.475 $) |
| C2 Nasdaq 5 min, H1 cu volum, LONG | 19 tranzacții, +1,3 pb, t 0,15 | dezvoltare −1,2 pb · evaluare +26,9 pb | NU |
| C3 Nasdaq 5 min, regula din clip, LONG | 33 de tranzacții, +0,7 pb, t 0,10 | dezvoltare −5,0 pb · evaluare +9,8 pb | NU |

Corecția Holm peste cele 645 de teste de pe perioada finală: cel mai bun p = 0,072; pragul = 0,00008. Nimic nu trece.

## C1 față de martori (perioada finală, 19 zile)
- zero tranzacții: 0 $ · modelul: +49,6 $/zi
- pe dos: −61,9 pb · tendință simplă: −58,2 pb · revenire simplă: +16,2 pb (diferența față de model: +9 $/zi, t 0,35 — nedeosebit)
- selecție la întâmplare (50 de semințe): −16,3 pb în medie, niciuna peste model
- motorul actual al aplicației, aceleași zile: −502 $ din tranzacții închise pe 13 zile
- fără fiecare familie: fără P +72,4 pb · fără V +57,1 pb · toate +55,8 pb · numai P +36,8 pb — toate cu t între 0,4 și 1,3
- stres: cost +25% → +14,6 pb; +50% → +9,4 pb; o bară întârziere → +15,4 pb; fără cel mai bun instrument (ZEC) → +10,7 pb
- adâncime înjumătățită, prioritate pasivă, latență măsurată: neevaluabile (nu există carte de ordine)
- Brier mai prost decât reperul în toate ferestrele (0,28–0,32 față de 0,25): probabilitățile modelului nu sunt de încredere ca mărime.

Partea LONG a modelului a ieșit pe plus în 3 din 4 ferestre (sep +40,5 pb pe 85; oct −3,5 pe 678; nov +2,1 pe 342; dec +117,9 pe 138), cu t sub 1,4 peste tot. E o pistă, nu o dovadă.

## Regulile, pe perioada finală (toate la un loc, la piață)
| Scară | LONG | SHORT |
|---|---|---|
| 1 minut (18–19.12) | 10.221 · −20,1 pb (−2,01 $) | 8.814 · −22,1 pb (−2,21 $) |
| 5 minute | 2.146 · −8,3 pb | 1.713 · −30,2 pb |
| 1 oră (1–19.12) | 1.407 · −51,5 pb | 1.908 · +3,8 pb |
| Nasdaq 5 min (10 zile) | 219 · −1,2 pb | 167 · +2,1 pb |
| Nasdaq 1 oră (111 zile) | 176 · −8,4 pb | 179 · +10,1 pb |

Modelul la 1 minut pe final: SHORT 2.525 de tranzacții, −20,1 pb. Confirmă sesiunea 4.

## Tabelul puterii impulsului (model pe oră, sep–nov, 17.360 de prognoze)
| Claritatea prognozei | Prognoze | Corecte | Brut | Net | Avantaj / cost | Levier pe care l-ar primi |
|---|---|---|---|---|---|---|
| sub 50% | 8.686 | 50,2% | +0,2 pb | −20,8 | 0,01 | 1× |
| 50–70% | 3.296 | 51,6% | −2,2 | −23,2 | −0,10 | 1× |
| 70–80% | 1.601 | 53,9% | +6,3 | −14,7 | 0,30 | 2× |
| 80–90% | 1.698 | 51,8% | −9,7 | −30,7 | −0,46 | 1× |
| 90–95% | 923 | 51,8% | −8,5 | −29,5 | −0,40 | 1× |
| 95–99% | 853 | 53,0% | +2,5 | −18,5 | 0,12 | 1× |
| peste 99% | 303 | 72,9% | +112,6 | +91,6 | 5,36 | 10× — numai dacă ar fi validat |

Până la treapta de 99% claritatea nu aduce avantaj. Treapta de sus (303 prognoze, 275 LONG) e singurul loc cu avantaj mare; e observată după rulare, nu preînregistrată, și prognozele din aceeași oră pe 40 de piețe nu sunt independente. Cere testul ei, pe date noi.

## Ce mișcare cer 1, 3 și 5 USD (cost 21 pb; stop 2 × amplitudinea medie; cel mult 30 de bare; direcție fără avantaj)
| Mărime | Țintă | Mișcare necesară | 1 minut: atinge ținta · net mediu | 1 oră: atinge ținta · net mediu |
|---|---|---|---|---|
| 100 $ | 1 $ | 121 pb | 7,8% · −0,16 $ | 60,4% · −0,26 $ |
| 100 $ | 3 $ | 321 pb | 0,9% · −0,15 $ | 34,3% · −0,16 $ |
| 100 $ | 5 $ | 521 pb | 0,3% · −0,15 $ | 19,4% · −0,15 $ |
| 500 $ | 1 $ | 41 pb | 30,5% · −0,93 $ | 79,9% · −1,41 $ |
| 500 $ | 3 $ | 81 pb | 14,6% · −0,84 $ | 69,0% · −1,34 $ |
| 500 $ | 5 $ | 121 pb | 7,8% · −0,80 $ | 60,4% · −1,28 $ |
| 1.000 $ | 1 $ | 31 pb | 37,0% · −1,94 $ | 83,3% · −2,84 $ |
| 1.000 $ | 3 $ | 51 pb | 25,0% · −1,81 $ | 76,9% · −2,77 $ |
| 1.000 $ | 5 $ | 71 pb | 17,4% · −1,72 $ | 71,4% · −2,72 $ |
| 2.500 $ | 1 $ | 25 pb | 41,4% · −5,03 $ | 85,4% · −7,16 $ |
| 2.500 $ | 3 $ | 33 pb | 35,5% · −4,82 $ | 82,5% · −7,13 $ |
| 2.500 $ | 5 $ | 41 pb | 30,5% · −4,64 $ | 79,9% · −7,06 $ |

Stop median: 15,7 pb la 1 minut, 213,6 pb la oră. Ținta se atinge des la oră, dar stopul e mare; fără avantaj de direcție netul mediu e costul (21 pb × mărimea), oricare ar fi ținta. O poziție mai mare face ținta mai ușor de atins și pierderea medie mai mare — mărimea și levierul nu schimbă semnul.

## Decizia LONG / SHORT / așteptare
`pariuai/scalp_decizie.py` + 6 teste: câștig așteptat LONG = (2p − 1) × mișcarea obișnuită − cost; SHORT oglinda; se intră numai dacă și varianta prudentă (p greșit cu 5 puncte) rămâne pe plus; date vechi sau acoperire slabă → așteptare; întoarcerea plătește închiderea. Explicația se dă în cifre. Nu e legată la motor.
Exemplu: la 1 minut, mișcare obișnuită 33 pb, cost 21 pb → ar trebui p ≥ 82% ca LONG să fie pe plus; modelul nimerește 53%.

## Reconcilierea cu registrul contabil (numai citire)
- Registrul se închide: capital 10.000 $ → numerar 9.257,71 $; ultima reconciliere: abatere 0,00 $, în regulă.
- Istoric: pe 5–19.12, 94 din 277 de reconcilieri au avut abatere (cel mult 1,05 $). Acum e zero; nu o declar problemă prezentă.
- Din ce e făcută pierderea de ~742 $: tranzacții brut −421 $; comisioane de intrare −96 $; de ieșire −85 $; finanțare +82 $; acoperirea cu Bitcoin −161 $ plus −68 $ comisioanele ei.
- Corecție la sesiunea 1: cifra de −440 $ venea din `trades.pnl`, care nu conține comisionul de intrare, finanțarea și acoperirea. Cifra completă e cea din registru.
- Costul măsurat de aplicație: execuția (spread + alunecare) 6,8 pb la intrare și 7,9 pb la ieșire, plus comision 5 + 5 → ~24,7 pb dus-întors. Reperul nostru de 21 pb e ușor optimist.

## Limite
- 19 zile de final la oră, 2 la minut, 10 la Nasdaq 5 min: puține.
- Costul Micro Nasdaq (1 pb) e estimat.
- Colectorul de cotații la secundă are câteva ore; regulile de carte și flux rămân neevaluabile.
