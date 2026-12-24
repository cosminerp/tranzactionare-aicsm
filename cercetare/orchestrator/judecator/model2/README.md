# Judecătorul: MODEL2, varianta 12 (25.12.2026)
**Verdict: REAL, DAR FRAGIL. Pondere: jumătate, cu regula de oprire de mai jos.** Nu am găsit nicio scurgere care să atingă 2025–2026, iar cifrele lui ies identice cu cod propriu. Îi lipsește un singur prag de sus: în seif are 5 trimestre din 8 pe plus, nu 6. E mai solid decât finanțarea (F7): aceeași regulă merge și pe Binance, în toți cei 7 ani.
**De hotărât de coordonator:** regula 6 cere t ≥ 2 pe DEV. Pe Kraken are 1,5, pe Binance 5,2. Ținută strict pe Kraken, ponderea e 0. Propun jumătate ca excepție, din trei motive pe care F7 nu le avea: DEV Kraken e pe plus, toată istoria Kraken are t 2,6 (F7: 0,9), iar pe Binance 2025–2026 are t 4,2 (F7: 1,3).

| Ce am verificat | Rezultat | Prag | |
|---|---|---|---|
| **Scurgeri:** datele tăiate la zi, luna reantrenată, 5 date | 4 date identice, printre ele toate cele 3 din seif (diferențe sub 0,000002); una explicată mai jos | identic | trece |
| Pauza dintre antrenare și test | 9 zile; ultima țintă se închide cu o zi înainte de prima zi prezisă | ≥ 0 | trece |
| Universul: „ultima zi cu volum” din viitor? | da, dar atinge 10 zile-piață; netul rămâne +15,2% | ≥ 75% | trece |
| 20 de trăsături refăcute din fișierele brute | corelație medie 1,000, minimum 0,97 | ≥ 0,99 | trece |
| **Reproducere:** portofoliul cu cod propriu | corelație 0,9999; +15,2% și +15,2% | ≥ 0,97 | trece |
| LightGBM antrenat de mine (alte zile, alte semințe), 28 de luni, dintre care toate cele 24 din 2025–2026 | corelație medie 0,84, minimum 0,79 (3 luni între 0,786 și 0,791); putere 95% din a lui | ≥ 0,80 și ≥ 75% | trece în medie |
| Seiful cu modelul antrenat de mine | +14,7% (Sharpe 1,59) față de +15,2% | – | la fel |

| Net pe an, Kraken (Sharpe) | DEV 07.2022–2024 | Seif 2025–2026 | Tot |
|---|---|---|---|
| Publicat = reprodus | +9,5% (0,96) | +15,2% (1,63) | **+12,1% (1,25; t 2,6)** |
| Execuție între 01:00 și 02:00 | +8,6% | +14,7% | +11,3% (1,16) |
| O zi întârziere | +1,5% | +13,7% | +6,9% (0,72) |
| Cost ×2 | +2,5% | +8,6% | +5,2% (0,55) |
| Spreadul unui ordin de 1.000 USD | +9,1% | +13,9% | +11,2% (1,17) |
| Finanțarea cea mai proastă dintre surse | +6,7% | +7,1% | +6,9% (0,71) |
| Prag 50.000 USD și 60 pb, loturi, ordin real, 01:00–02:00 | +1,7% | +20,0% | +9,8% (1,03) |
| **Toate deodată, plus cost ×1,5** | **−1,5%** | **+16,0% (1,69)** | **+6,3% (0,66)** |

- **Placebo:** scorurile amestecate între piețe (500 de rulări) dau −8,7% net; niciuna nu ajunge la +12,1% (p sub 0,005).
- **După factorii cunoscuți și finanțare:** +9,3% pe an, t 2,2 (numai seiful: +7,8%, t 1,2). Corelație sub 0,31 cu orice altă sursă.
- **Regimuri, pe tot:** lateral +18,6%, coborâre +10,4%, urcare +0,8%. Fără cele mai bune 10 zile: +8,2%. Fără cele mai bune 5 monede: +10,8%.
- **Al doilea martor, Binance 2025–2026,** cu motorul meu: **+33,3% pe an, Sharpe 2,84, t 4,2**. Kraken e constant mai greu: peste 95% din listele aleatorii Binance de aceeași mărime îl bat, și pe DEV, și în seif.
- **LIN_S:** ponderile se reestimează lunar, numai din trecut (din 06.2018). Lista de trăsături a fost însă aleasă privind 2020–2024, deci DEV e umflat; seiful nu.
- **Data care diferă (17.05.2023):** FTT și STRAX nu au finanțare înainte de ruptura seriei. 367 de rânduri din 718.813, niciunul în primele 100 Kraken, niciunul după 2025.

**Alegerea multiplă.** Cu 40 de încercări, cel mai bun rezultat din noroc pe Kraken DEV ar avea Sharpe 0,94; al lui e 0,96. Deci **DEV Kraken singur nu dovedește nimic**. Pe toată istoria Kraken, după micșorare, șansa ca avantajul să existe e 93%. Pe Binance DEV, peste 99,9%.
**Ce așteptăm pe Kraken:** Sharpe 0,2–0,4 după formula fixată dinainte, 0,45–0,65 cu Binance 2020–2024 ca martor, 0,6–0,8 dacă socotim și Binance 2025–2026 (adăugat după). Adică **+4…+7% pe an** la expunerea ei de 0,9, nu +15%.

**Oprire, la expunerea ei naturală:** scădere de 12% din vârf, oricând; sub −3% la 26 de săptămâni; sub 0 la 52. Într-un an oprește o sursă moartă în 58% din cazuri și una bună (Sharpe 1,5) în 13%.
**Pondere întreagă:** la 13 săptămâni se verifică execuția (cost pe latură cel mult 1,5 × studiul, corelație zilnică ≥ 0,9 cu fluxul calculat); la 26 de săptămâni, dacă și netul e pe plus, partea devine întreagă.
**Corectare (după ce am citit codul aplicației):** aplicația pune pragul de siguranță (50.000 USD, 60 pb) după portofoliu, nu înainte. Cifrele de folosit pentru ea sunt deci DEV +6,9%, seif +16,6%, tot +11,2% (`../cont_ai/flux_model2_ca_in_aplicatie.csv`), nu rândul „Prag 50.000 USD”.
**Fișiere:** `protocol.json`, `rezultat.json`, `portofoliul_meu.py`, `motor_m2.c`, `scurgeri.py`, `antrenarea_mea.py`, `teste_*.py`.
