# Judecătorul: portofoliul pe finanțare, varianta F7 (24.12.2026)
**Verdict: REAL, DAR FRAGIL. Pondere: cel mult jumătate, cu regula de oprire de mai jos.** Nu am găsit nicio greșeală care să explice câștigul din 2025–2026. Dar pe toată istoria Kraken netul e de numai +5,7% pe an (t 0,91), iar minusul din 2022–2024 nu se explică prin numărul mic de piețe.
**De hotărât de coordonator:** regula 6 cere t ≥ 2 pe DEV, iar pe Kraken t e −0,58. Ținută strict, ponderea e 0. Eu propun jumătate, ca excepție: pe Binance 2020–2024 regula are t 3,8, corelația cu celelalte surse e sub 0,2, iar oprirea limitează paguba.

**Reproducere** (cod propriu, din fișierele brute): corelație zilnică 0,993; net +21,1% față de +21,6%; Sharpe 2,33 față de 2,38. Diferențele vin din detalii (plafonul de beta, banda pe acoperirea cu BTC).

| Test, 2025–2026, net pe an | Rezultat | Prag | |
|---|---|---|---|
| Semnal fără plata de la 00:00 | +21,1% | ≥ 15,8 | trece |
| Aceleași poziții la prețuri Binance | +19,7% (t 3,0) | ≥ 10,6 | trece |
| Execuție la 01:00 / 02:00 (toate piețele, și cele scoase) | +21,5 / +20,2% | ≥ 12,7 | trece |
| **Finanțare de ținere zero** | **+8,6% (t 1,34)**; numai 2025: +9,9 din +22,7 | ≥ 10,6 | **pică** |
| Cea mai proastă dintre sursele de finanțare | +12,1% (t 1,84) | ≥ 12,7 | pică puțin |
| O zi întârziere / cost ×2 | +17,5 / +13,8% | ≥ 10,6 / > 0 | trece |
| Toate deodată: 01:00, cost ×1,5, volum 50.000, 60 pb, fără SHORT sub 60 de zile, loturi | +20,3%, Sharpe 2,18 | Sharpe ≥ 1 | trece |
| Trimestre pe plus | 6 din 8 | ≥ 6 | trece |
| Fără cele mai bune 10 zile / 5 monede | +13,7 / +12,1% (t 1,81) | > 0; t ≥ 1,5 | trece |
| Finanțarea amestecată între monede (1.000 de ori) | p = 0,001; numai prețul p = 0,004 | ≤ 0,01 | trece |
| După factorii cunoscuți | +17,8% (t 2,91) | t ≥ 2 | trece |
| **Toată istoria Kraken** | **+5,7% (t 0,91), scădere 51%** | t ≥ 2 | **pică** |

- **Finanțarea zero nu e o eroare**, deși pragul meu scris o numea așa. Finanțarea încasată e reală: în 2026, pe aceleași poziții, Kraken a plătit 9,5% pe an față de 10,3% estimat. Testul arată însă că fără ea câștigul nu e dovedit.
- **Fără informație din viitor:** ponderile refăcute cu datele tăiate la 00:00 ies identice. Fără monede dublate.
- **Regimuri 2025–2026, pe an:** coborâre +30,1%, lateral +23,3%, urcare −1,2%. LONG și SHORT, față de media pieței: +20,5% și −4,3%.

**De ce minus în 2022–2024 și plus după?** Nu din cauza numărului de piețe. 300 de liste aleatorii Binance de aceeași mărime dau median +12,7% pe an; numai una e mai slabă decât Kraken. Contează lista: aceleași poziții la prețuri Binance pierd la fel. T4 2023–T1 2024 a adus singur −30 de puncte, când monedele vândute SHORT au urcat cel mai tare. Nici valul de urcare nu e însă o explicație sigură: în T4 2024 (media monedelor +37%) regula a câștigat 26 de puncte, iar în T3 2026 (+48%) a ieșit −1,1. În 2025–2026 e invers: lista Kraken bate toate cele 400 de liste Binance, iar Binance întreg pierde 2,9% în 2026. **Deci cauza e lista de monede, iar când îi merge bine nu putem ști dinainte.**
**Din ce e făcut câștigul, pe toată istoria Kraken, pe an:** finanțare +10,3, preț +2,6 (t 0,42), cost −7,2.

**Ce așteptăm cinstit:** Sharpe 0,3 (interval 80%: −0,15…0,7) după formula fixată dinainte; 0,6 (0,15…1,05) dacă socotim și Binance. Nu 2,4.
**Oprire, la expunere 1:** scădere de 10% din vârf, oricând; sub −3% la 26 de săptămâni; sub 0 la 52. Ar fi oprit toate cele 20 de porniri lunare din 2022–2023 (median −9,5%), 5 din 9 în ianuarie–septembrie 2024 și niciuna din cele 15 din octombrie 2024 încoace. Într-un an oprește o sursă moartă în 59% din cazuri și una cu Sharpe 2 în 5%. Pondere întreagă: se rejudecă după 52 de săptămâni cu cel puțin +10%.

**De corectat în live:** (1) contractele Binance moarte publică mai departe finanțare fixă (RAY, REN, CVX): semnal numai dacă au volum și preț la cel mult 5% de Kraken; efect mic, +0,5 puncte; (2) `cost_istoric` ia 11,7 pb spread, dar un ordin de 1.000 USD plătește 16,3 pb (−1,2 puncte pe an); (3) mărimea se socotește la volatilitate de 13%, nu 9%.
**Limite:** finanțarea Kraken din 2025 e estimată, nu măsurată. (Orarul contractelor scoase a sosit după prima versiune; testul 01:00/02:00 e refăcut cu el.)
**Fișiere:** `protocol.json`, `rezultat.json`, `repro.py`, `motor.c`, `teste_*.py`, `flux_realist_finantare.csv` (varianta „toate deodată”, pentru mărime).
