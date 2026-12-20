# TAI-SCALP-02 · comparația piețelor (20.12.2026, 17:45–18:20)

Preînregistrare: `preinregistrare_7.json` (urcată înainte de rulare). Studiu: `studiu_piete.py`, rulat pe stație numai-citire (27 s) → `studiu_piete_rezultat.json`. Fără conturi, fără ordine. Nu e o recomandare de investiție.

## Cost față de mișcare
| Piață | Cost dus-întors | Mișcare mediană în 30 min | Mișcare / cost |
|---|---|---|---|
| Micro Nasdaq (NQ) | ~0,4 pb (estimat) | 12,3 pb | 32 |
| Aur (GC) | ~0,8 pb (estimat) | 11,4 pb | 14 |
| Micro S&P (ES) | ~1,0 pb (estimat) | 7,3 pb | 7,4 |
| Petrol (CL) | ~3,9 pb (estimat) | 19,2 pb | 4,9 |
| Zcash (Kraken) | 12,2 pb (măsurat) | 43,9 pb | 3,6 |
| Bitcoin (Kraken) | 10,2 pb (măsurat) | 23,3 pb | 2,3 |
| Ethereum (Kraken) | 10,7 pb (măsurat) | 24,2 pb | 2,3 |
| Solana (Kraken) | 11,7 pb (măsurat) | 25,2 pb | 2,2 |
| XRP (Kraken) | 11,3 pb (măsurat) | 24,1 pb | 2,1 |
| EUR/USD | ~1,5 pb (estimat) | 2,3 pb | 1,5 |

- Kraken: spread măsurat din cotațiile la secundă ale colectorului (34 de piețe, de la 19.12 23:50 UTC) + comision 5 + 5 pb. Bitcoin are spread 0,22 pb, Ethereum 0,65 pb; piețele mici 5–23 pb. Costul mediu de 21–25 pb cu care am lucrat vine din piețele mici: pe Bitcoin și Ethereum costul real e ~10–11 pb, aproape tot comision.
- Celelalte piețe: cost = doi pași minimi de preț + comision estimat. Neverificat la un broker.

## Trece vreo regulă?
Nu. Din 558 de combinații (regulă × direcție × execuție × piață), niciuna nu are net pozitiv pe verificare cu t ≥ 2 și același semn pe perioada de lucru. Cel mai bun p = 0,0057 (Nasdaq, regula din clip, LONG: +10,2 pb pe verificare, dar −5,0 pb pe perioada de lucru și +1,3 pb pe final); pragul Holm = 0,00009.

Toate regulile la un loc, net pe tranzacție (perioada de lucru → verificare → final):
| Piață | LONG | SHORT |
|---|---|---|
| Bitcoin | −9,8 → −5,6 → −10,6 pb | −12,1 → −9,4 → −11,7 pb |
| Ethereum | −8,7 → −9,6 → −10,7 | −11,3 → −11,9 → −12,6 |
| Micro Nasdaq | −2,7 → +7,2 → +1,2 | +3,2 → −3,2 → +3,5 |
| Micro S&P | −0,9 → +1,7 → +0,6 | +1,0 → −3,1 → −1,2 |
| Aur | −2,0 → +4,1 → −2,4 | +3,0 → +0,4 → +1,8 |
| Petrol | −4,4 → +0,1 → −2,9 | −3,8 → −3,8 → −5,1 |
| EUR/USD | −1,9 → −2,1 → −1,8 | −0,9 → −1,8 → −0,1 |

Pe Kraken regulile pierd cât costul. Pe piețele ieftine ies în jurul lui zero, cu semn care se schimbă: costul nu mai omoară, dar regulile nu aduc avantaj.

## Dezechilibrul de volum de la primul nivel (R19), pe datele colectorului
8.626 de probe (sub o zi → date insuficiente): semnul dezechilibrului nimerește direcția următoarelor 60 s în 53,2% din cazuri, cu +0,77 pb în medie în sensul lui. Costul la piață e 10 pb și mai mult. Semnalul există, dar e de 13 ori mai mic decât costul; ar putea conta numai pentru alegerea momentului unui ordin limită.

## Ce ar însemna practic altă piață
- Micro Nasdaq, S&P, aur, petrol sunt contracte futures la CME: alt broker, alt program de conectare (aplicația vorbește acum numai cu Kraken), program ~23 de ore, 5 zile, pauză zilnică și weekend; un contract Micro Nasdaq înseamnă ~56.000 USD expunere (2 USD × 28.118 puncte), cu marjă.
- Pe Kraken, fără nicio mutare: restrângerea la Bitcoin și Ethereum înjumătățește costul (10–11 pb față de 21–25).
