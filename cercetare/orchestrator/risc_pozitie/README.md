# Un plafon de risc pe poziție, și ce urmează după o zi mare

**1. Plafonul (`risc.py`, `risc.json`).** Regula „Direcția”, zi de zi, 13.07.2022–23.12.2026, după costuri și finanțare. Regula de hotărâre e scrisă în capul fișierului, dinaintea cifrelor.

| Variantă | Sharpe | Din 2025 | Scădere maximă | Cea mai rea zi | Trece |
|---|---|---|---|---|---|
| fără plafon (regula de până acum) | 1,68 | 2,34 | 55% | −17,0% | baza |
| **plafon 3% pe poziție** | 1,71 | 2,38 | 40% | −14,2% | da |
| plafon 2% | 1,69 | 2,27 | 32% | −12,6% | nu |
| stop la −1% din cont | 1,29 | 1,74 | 51% | −21,7% | nu |
| stop la −2% din cont | 1,57 | 2,27 | 50% | −17,8% | nu |
| plafon 2% și stop −1% | 1,22 | 1,54 | 37% | −15,8% | nu |
| plafon 2% și stop −2% | 1,53 | 2,04 | 35% | −13,1% | nu |

S-a instalat plafonul de 3%. La început aștepta banda obișnuită (o poziție se mută numai dacă diferența trece de 30% și de 100 USD), deci una ținută putea rămâne puțin peste. Regula scrisă înainte: tăierea fără bandă intră dacă Sharpe-ul nu scade cu peste 0,03 și scăderea maximă nu crește. Cu Strategul alături: 1,83 → 1,82 pe tot, 2,85 → 2,83 în 2025–2026, scădere maximă 41% → 40%, o tăiere în plus la două săptămâni. Intră: de cum trece cu o zecime peste plafon, se taie. Un stop pe poziție strică: închide exact mișcările care se întorc. Lista companiilor e cea de azi, deci partea lor e privită din viitor.

**2. Ce urmează după o zi mare (`dupa_o_zi.py`, `dupa_o_zi.json`).** Numai descriere. Mișcarea zilei se măsoară în oscilații obișnuite (30 de zile dinainte); se arată din 100 de cazuri câte au mers mai departe a doua zi.

| Mișcarea zilei | Sensul | Ultimele 7 zile | Monede | Companii |
|---|---|---|---|---|
| 0,5–1 | în sus | cu ultimele 7 zile | 45,9 (−9 pb) | 49,4 (−5 pb) |
| 0,5–1 | în sus | împotriva lor | 45,4 (−22 pb) | 51,3 (13 pb) |
| 0,5–1 | în jos | cu ultimele 7 zile | 47,8 (−18 pb) | 48,2 (−23 pb) |
| 0,5–1 | în jos | împotriva lor | 51,5 (6 pb) | 48,1 (−23 pb) |
| 1–2 | în sus | cu ultimele 7 zile | 47,2 (27 pb) | 51,9 (13 pb) |
| 1–2 | în sus | împotriva lor | 44,3 (−27 pb) | 52,0 (9 pb) |
| 1–2 | în jos | cu ultimele 7 zile | 46,0 (−40 pb) | 48,4 (−22 pb) |
| 1–2 | în jos | împotriva lor | 51,1 (5 pb) | 49,4 (−4 pb) |
| peste 2 | în sus | cu ultimele 7 zile | 42,2 (11 pb) | 54,9 (34 pb) |
| peste 2 | în sus | împotriva lor | 42,9 (6 pb) | 50,9 (−40 pb) |
| peste 2 | în jos | cu ultimele 7 zile | 40,8 (−116 pb) | 50,0 (4 pb) |
| peste 2 | în jos | împotriva lor | 52,0 (24 pb) | 43,6 (−52 pb) |

O zi oarecare urcă de 47,6 ori din 100 la monede și de 51,1 la companii. Deci „a urcat azi” nu e un motiv de cumpărare: la monede, după o zi de urcare a urmat încă una mai rar decât la întâmplare. Tabelul e pus în instrucțiunile lui Claude, traderul contului curajos.
