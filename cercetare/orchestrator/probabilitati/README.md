# Probabilități: direcția și nivelurile atinse

**Răspunsul.** Nivelurile la 1 zi se calculează bine și TREC. Nivelurile la 7 zile sunt utile, dar NU TREC integral: sunt orientative. Direcția (urcă sau scade) NU TRECE: niciunul dintre cele 4 modele nu bate dovedit frecvența de bază.

**Ce am testat.** Binance zilnic, inclusiv monedele scoase din tranzacționare, volum peste 1 mil. USD pe zi. Fiecare an 2020–2026 e calculat numai cu date dinaintea lui. Pragurile au fost scrise înainte, în `protocol.json`.

| Niveluri | 1 zi | 7 zile |
|---|---|---|
| Câștig Brier față de frecvența de bază, 2020–2026 | 3,2% (t 11,3) | 2,2% (t 6,2) |
| Cea mai mare diferență spus–ieșit, din 2024 | 1,5 puncte | 4,4 puncte |
| La fel, 2025–2026 (limita: 3) | 1,8 puncte | **6,5 puncte** |
| Intervalul de 80%, 2025–2026: maxim / minim / rămâne între (limita: 77–83%) | 81,1 / 80,8 / 82,1% | 81,2 / **83,1** / **84,3%** |

Exemplu 2026, 1 zi: pentru +5% funcția spune 27,4% și iese 26,2%; pentru −5% spune 27,9% și iese 27,4%.
La 7 zile, +10%: spune 42,0%, iese 36,7%. Urcările au ieșit mai rar decât în anii de antrenare.

| Direcția | Câștig Brier | t | Pantă calibrare (ideal 1) |
|---|---|---|---|
| logistică, 1 zi | +0,23% | 0,8 | 0,55 |
| arbori, 1 zi | −0,07% | −0,2 | 0,46 |
| logistică, 7 zile | −0,56% | −0,8 | 0,09 |
| arbori, 7 zile | −1,01% | −1,2 | 0,23 |

Arbori la 1 zi: când spun circa 62%, iese 56–57%. După costuri, niciun model nu trece controlul economic.

**Pe Kraken** (179 de piețe, 134 de zile): probabilitățile la 1 zi sunt la cel mult 2 puncte de realitate, dar intervalul de 80% prinde numai 76% din maxime și 73% din minime. La 7 zile abaterea ajunge la 7 puncte.

**Limite**
- La 1 zi, probabilitățile peste 80% la pragurile de volatilitate sunt rare și prea mari (spune 83%, iese 71–73%).
- Acțiunile tokenizate sunt în afara testului principal; acolo intervalele acoperă mai puțin (68–77% la 1 zi).
- `p_sus` e o frecvență veche. La 7 zile funcția dă 47,4%, iar în 2026 a ieșit 38,9%.
- „Cine e atins întâi” iese la 1 zi la cel mult 2 puncte pe Binance orar 2026; lista de piețe e aleasă azi. La 7 zile, până la 5 puncte.
- Parametrii sunt antrenați până la 22.12.2025. 2026 e proba reală a fișierului livrat.

**Recomand.** Afișați nivelurile la 1 zi ca probabilități, cele la 7 zile cu eticheta „orientativ”, iar la direcție textul „fără avantaj dovedit”. Nimic de aici nu e semnal de cumpărare.

**De integrat:** `niveluri.py` și `niveluri_parametri.json` (în același folder), `test_niveluri.py`. Circa 0,5 ms pe piață. Dați `acum_ms`, ca bara zilei neînchise să fie lăsată deoparte. Referința e ultima închidere, nu prețul de acum.

**Refacere:** `baza.py`, `studiu_niveluri.py`, `studiu_directie.py`, `exporta_parametri.py`, `verifica_functia.py`, `verifica_orar_kraken.py`, `rezultat.py`.
