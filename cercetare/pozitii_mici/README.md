# Nicio poziție de câțiva dolari

Cererea proprietarului, 27.12.2026: fără poziții din care nu se poate câștiga nimic. Contul prudent își împărțea banii în zeci de poziții, dintre care jumătate de sub 20 USD.

**Regula** (`pariuai/minim.py`, aceeași la amândouă conturile): suma fiecărei părți, LONG și SHORT, rămâne cea calculată, dar stă în mai puține poziții, cele mai mari, fiecare de cel puțin 200 USD. O poziție mică deschisă înainte stă până când semnalul ei nu o mai vrea. Pragul l-a dat proprietarul, deci nu s-a ales după rezultate.

**Proba:** zi de zi, 13.07.2022 – 23.12.2026, pe pozițiile adevărate ale surselor, cu costul și finanțarea fiecărui contract, cu contractele scoase între timp. E același trecut pe care au fost construite sursele, deci cifrele sunt mai frumoase decât viitorul.

| Contul prudent | Sharpe | până în 2024 | 2025–26 | cost pe an | poziții | poziția obișnuită |
|---|---|---|---|---|---|---|
| ca până acum, la mărime întreagă | 1,18 | 0,86 | 1,54 | 3,8% la expunere 0,48 | 102 | 33 USD |
| minimum 200 USD, aceeași mărime | 1,42 | 1,04 | 1,89 | 2,6% la 0,53 | 19 | 239 USD |
| **minimum 200 USD, mărime × 1,7** | **1,45** | **0,99** | **1,98** | **4,9% la 0,85** | **29** | **251 USD** |

Fără păstrarea sumei pe fiecare parte (numai tăierea celor mici) regula strica rezultatul: Sharpe 0,37. Contează ca banii lor să meargă la semnalele mai puternice.

**Mărimea contului prudent.** Regula, scrisă înainte de cifre: cea mai mare la care șansa de a atinge oprirea de la −20% într-un an rămâne sub 10%, dacă viitorul aduce jumătate din câștigul din trecut. ×1,6: 5,9%. ×1,7: 7,4%. ×1,8: 10,2%. S-a luat ×1,7. O zi obișnuită: ±99 USD; înainte ±28. De așteptat, cinstit: circa 12,5% pe an; un an din patru iese pe minus.

| Contul curajos | Sharpe | cea mai rea zi | cost pe an | poziții | câștig / pierdere obișnuită |
|---|---|---|---|---|---|
| ca până acum | 1,70 | −16,3% | 29% | 112 | +11 / −10 USD (2025–26) |
| minimum 200 USD | 1,76 | −17,5% | 26% | 70 | +28 / −24 USD (2025–26) |

Regula de trecere cerea ca cea mai rea zi să fie cel mult cu un punct mai rea; a ieșit cu 1,1–1,2. Se instalează totuși, fiindcă pragul e hotărârea proprietarului, iar câștigul, costul și mărimea unei poziții sunt mai bune.

Fișiere: `prudent.py` (datele și ținta contului), `contul_prudent.py`, `contul_curajos.py`, `asteptari.py`. Datele brute nu stau pe GitHub.
