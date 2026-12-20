# TAI-SCALP-01 · sesiunea 4 (20.12.2026, 03:00–04:00) — regulile din bibliotecă, H1–H3 și modelele simple, măsurate

Verdict de etapă: **pierdere după costuri** pe crypto la 1 minut și la 5 minute; **avantaj nedovedit** pe oră și pe Micro Nasdaq.
Nicio regulă nu intră în decizia aplicației. Numai citire; nicio comandă, nicio setare schimbată.

## Ce s-a făcut
- Preînregistrare urcată pe GitHub ÎNAINTE de rulare: `preinregistrare.json` (commit 3383897).
- `pariuai/scalp_reguli.py`: 13 reguli în cod — R01–R08 din cărți, H1, H1 cu volum, H2, regula din clip (VW), martorul de tendință. Fiecare dă LONG sau SHORT numai din barele de până atunci. `tests/test_scalp_reguli.py`: 7 teste (fără privit în viitor, fără drum spre ordine, stopul întâi, limita cinstită).
- `studiu_reguli.py` rulat pe stație prin executor (55 s, 49 s procesor): 40 de piețe; 554.588 de bare de 1 minut (8–17.12), 170.360 de bare de o oră (6.06–30.11). Perioada finală (minut: 18.12→; oră: 1.12→) NU a fost citită.
- Micro Nasdaq (date publice Yahoo, NQ=F): 5 minute pe 60 de zile, o oră pe 2 ani; ultimele 15% necitite.

## Rezultate (după costuri; „la piață” = 21 pb dus-întors; USD la 1.000 USD pe tranzacție)

| Scară | Perioadă | LONG: tranzacții · net/tranz. | SHORT: tranzacții · net/tranz. |
|---|---|---|---|
| 1 minut | dezvoltare (6 zile) | 28.234 · −20,9 pb (−2,09 $) | 29.358 · −20,9 pb (−2,09 $) |
| 1 minut | evaluare (2 zile) | 10.785 · −18,7 pb (−1,87 $) | 9.111 · −21,3 pb (−2,13 $) |
| 5 minute | dezvoltare | 5.427 · −23,5 pb (−2,35 $) | 5.661 · −24,9 pb (−2,49 $) |
| 5 minute | evaluare | 2.470 · −3,6 pb (−0,36 $) | 1.592 · −28,1 pb (−2,81 $) |
| 1 oră | dezvoltare (117 zile) | 10.753 · −8,8 pb (−0,88 $) | 10.308 · −41,6 pb (−4,16 $) |
| 1 oră | evaluare (30 de zile) | 2.108 · −112,3 pb (−11,23 $) | 3.254 · +46,3 pb (+4,63 $) |
| Nasdaq 5 min (cost 1 pb) | dezvoltare (37 zile) | 594 · −2,8 pb (−0,28 $) | 682 · 0,0 pb |
| Nasdaq 5 min | evaluare (16 zile) | 223 · +6,0 pb (+0,60 $) | 215 · +1,4 pb (+0,14 $) |
| Nasdaq 1 oră | evaluare (183 zile) | 339 · −8,5 pb (−0,85 $) | 261 · −10,6 pb (−1,06 $) |

(Toate regulile din cărți la un loc, fără martor. Tabelul pe fiecare regulă, direcție și fel de execuție: `studiu_reguli_rezultat.json`.)

- **Câte trec pragul preînregistrat** (net pozitiv pe evaluare cu t ≥ 2 pe zile ȘI același semn în dezvoltare): **0 din 650** de combinații regulă × direcție × execuție × scară.
- **La 1 minut mișcarea brută a tuturor regulilor e între −3 și +6 pb**; costul e 21. În dezvoltare toate au t între −2,6 și −26,7. Regula și regula pe dos pierd la fel: direcția nu contează, costul hotărăște.
- **SHORT pe oră în noiembrie (+46 pb)** nu e meritul regulilor: martorul „tendință simplă” face la fel (+53 pb), iar în dezvoltare aceleași reguli pierd 41,6 pb. A fost o lună de scădere.
- **Nasdaq 5 minute**: două combinații au ieșit pozitive pe evaluare (H1 cu volum LONG +26,9 pb, 14 tranzacții; VW LONG +9,8 pb, 31 de tranzacții), dar în dezvoltare amândouă sunt negative și evaluarea are 16 zile (< 20). Nu trec. Costul de 1 pb e estimarea noastră, neverificată la un broker.

## H3 — felul execuției (aceleași semnale)
| Scară | La piață: brut | Limită: brut · câte se execută |
|---|---|---|
| 1 minut | +0,5 pb | −6,3 pb · 63,7% |
| 5 minute | +0,1 pb | −8,7 pb · 83,2% |
| 1 oră | −2,0 pb | −12,3 pb · 95,1% |

Ordinul limită economisește 8,5 pb de comision și pierde 7–10 pb pentru că se execută mai ales când prețul vine împotrivă (selecție adversă). Câștig net: 2–4 pb din 21 — nu schimbă semnul. Intrarea amânată și refuzul țintelor sub 2 × cost nu schimbă nici ele semnul. Stopul mutat la intrare (R32): fără efect măsurabil.

## Cât se mișcă prețul față de cost (R10, R23, R30)
În 30 de bare de 1 minut mișcarea mediană e 33 pb; trece de 42 pb (2 × cost) în 41% din ferestre și de 121 pb (cât cere 10 $ net la 1.000 $) în 10,5%. Micro Nasdaq la 5 minute: mediană 27,5 pb — aceeași mișcare, dar cost de ~1 pb în loc de 21. Diferența dintre noi și clipurile cu Nasdaq e costul pieței, nu regula.

## Modele
- Reper fără predicție, apoi regresie logistică pe familii adăugate pe rând (P preț și regim; V volum; C Bitcoin/Ethereum). L1/L2: neevaluabil (colectorul a pornit pe 20.12 la 01:50; scrie — 4,6 MB în prima oră).
- 1 minut, ținta 5 bare: procent corect 52,7 / 52,4 / 53,6% (P / P+V / P+V+C), dar Brier MAI PROST decât reperul (0,268–0,270 față de 0,249): modelul e prea sigur pe el. Selecția celor mai clare 10%: LONG 135 de tranzacții, −17,5 pb; SHORT 2.332, −17,7 pb (−4.128 $ la 1.000 $ noțional pe 2 zile). Aproape numai SHORT.
- 1 oră, ținta 5 bare: selecția P+V a dat SHORT +23,4 pb (301 tranzacții) și LONG +2,1 pb (342) pe noiembrie; „mereu SHORT” a dat +1,3 pb. Brier tot mai prost decât reperul. O singură lună; se verifică în sesiunea 5 (ferestre care avansează, blocuri, Holm). Nu e dovadă.
- Cuantilele 10/50/90 ale mărimii mișcării: acoperire pe evaluare 84–94% la q90 (ținta 90%) — utilizabile pentru ținte și stopuri.

## Limite spuse direct
- Evaluarea la minut are 2 zile; orice semn acolo e „date insuficiente”. Concluzia la minut vine din mărimea costului față de mișcarea brută (toate cele 6 zile de dezvoltare, 57.592 de tranzacții), nu din cele 2 zile.
- H2 folosește partea agresivă INFERATĂ din semnul barei, nu observată.
- R04 și R07 sunt aproximări pe bare de timp (autorii folosesc linii trasate de mână / bare de 70 de tranzacții).
- Regulile care cer carte de ordine sau flux de tranzacții (R11–R22 etc.) rămân neevaluabile până strânge colectorul câteva zile.

## Pentru sesiunea 5
Walk-forward pe oră, martori cu selecție la întâmplare, blocuri, Holm peste cele 650 de combinații, stres pe cost (+25/+50%), tabelul 1/3/5 USD la 100/500/1.000/2.500, tabelul puterii impulsului, deschiderea o singură dată a perioadei finale, reconcilierea cu jurnalul contabil.
