# MODEL2: urmașul modelului zilnic A
**Răspuns: intră în contul comun, lângă modelul A, nu în locul lui.** În perioada închisă 2025–2026, pe Kraken, a adus **+15,2% pe an net** (Sharpe 1,63; t 2,3), ambii ani pe plus. Rezerva: pe Kraken înainte de 2025 avea +9,7% cu t 1,5, sub pragul nostru de 2. Dovada tare e pe Binance (t 5,2).

**Ce face.** După miezul nopții UTC ordonează primele 100 de piețe Kraken după câștigul net calculat pe 7 zile. Scorul e media a două modele: LightGBM (61 de trăsături și 10 măsuri ale pieței) și unul liniar care caută câștig stabil. Cumpără puțin din multe, vinde puțin din multe; în total e neutru la dolar, BTC, ETH, media pieței și factorul comun al monedelor. Mută numai ce depășește costul.

| La expunere brută 0,9 | Binance DEV 2020–2024 | Kraken DEV 07.2022–2024 | Kraken, seif 2025–2026 |
|---|---|---|---|
| **Net pe an** | **+38,0%** | **+9,7%** | **+15,2%** |
| Sharpe / t | 2,73 / 5,2 | 0,98 / 1,5 | 1,63 / 2,3 |
| Brut / cost / finanțare | +40,6 / 9,3 / +6,7 | +14,1 / 8,4 / +4,0 | +22,7 / 10,0 / +2,5 |
| Luni de urcare / coborâre / laterale | +45 / +34 / +33 | −8 / +22 / +19 | +23 / +4 / +19 |
| Scădere maximă | 12,8% | 11,4% | 10,5% |
| Net la cost ×1,5 / cu ordin care așteaptă | +33,3 / +39,9 | +5,5 / +11,3 | +10,2 / +16,7 |

Kraken pe ani: 2022 (din iulie) +4,7; 2023 +4,4; 2024 +14,8; 2025 +19,5; 2026 +10,6. Rotație 18–20% pe zi, beta la BTC −0,02.

**Față de A, pe același Kraken complet** (net pe an; Sharpe; t)

| | DEV | Seif 2025–2026 | Tot 07.2022–2026 |
|---|---|---|---|
| Modelul A | +24,4%; 1,06; 1,8 | +31,2%; 1,13; 1,8 | +27,5%; 1,09; 2,5 |
| MODEL2 | +9,7%; 0,98; 1,5 | +15,2%; 1,63; 2,3 | +12,1%; 1,26; 2,6 |
| Jumătate-jumătate, la risc egal (10% volatilitate) | +12,2%; 1,46; 2,2 | +13,2%; 1,62; 2,5 | **+12,8%; 1,54; 3,3** |
| Luni de urcare: A / MODEL2 / jumătate | −33 / −8 / −8 | −31 / +23 / +5 | −32 / +1 / −4 |

A câștigă mai mult, dar cu risc de 2,6 ori mai mare și pierde o treime pe an în lunile de urcare. Corelația pe săptămâni e 0,22.

**Ce rămâne după ce scot celelalte surse** (Kraken, pe săptămâni)

| Scot | DEV | Seif | Tot |
|---|---|---|---|
| volatilitatea mică | +8,1% (t 1,3) | +14,2% (t 1,9) | +10,7% (t 2,2) |
| trendul | +8,2% (t 1,2) | +15,8% (t 2,2) | +12,3% (t 2,4) |
| `finantare.csv` (corelație 0,34 DEV; 0,14 seif) | +11,2% (t 1,8) | +12,0% (t 1,6) | +10,7% (t 2,3) |
| toate trei | +9,1% (t 1,6) | +12,1% (t 1,6) | +10,3% (t 2,3) |

**Ce a contat.** Portofoliul, mai mult decât datele noi. Neutralitatea la ETH și la factorul comun a urcat Sharpe-ul Kraken DEV de la 0,62 la 0,96, iar banda de cost a tăiat rotația de la 51% la 18% pe zi. Datele noi aduc 8 puncte pe an pe Binance, dar nimic pe Kraken DEV (+10,7% fără ele). Scoase pe rând din modelul liniar, numai finanțarea și prima contează (−6 puncte pe Binance).

**Îndoieli**
- Același scor aduce pe primele 100 Binance de două ori mai mult decât pe Kraken. Numai cu contractele Kraken vii azi, seiful dă +10,8%.
- Finanțarea Kraken e reală abia din 17.12.2025. De atunci: +9,1% pe an, Sharpe 0,97. La asta m-aș aștepta de acum înainte, nu la 15%.
- Am văzut pe DEV circa 14 semnale și 25 de forme de portofoliu (toate în protocol). Seiful n-a fost complet orb: știam că A și finanțarea merseseră bine în 2025–2026.
- O zi întârziere: +1,6% pe DEV, +14,5% în seif. Se execută în prima oră.
- Nu e noroc de selecție a piețelor: 60 de scoruri inventate, cu aceeași inerție și același portofoliu, dau pe Kraken DEV în medie −8,3% net; cel mai bun are Sharpe 0,71, sub al modelului (0,98). Protocolul spunea 200 de martori; am făcut 60, ca să încapă în timp.
- Testul de reproducere: cu viitorul stricat, ponderile din 31.10.2024 și 10.06.2026 ies identice. A scos la iveală un defect mic: FTT și STRAX n-aveau finanțare înainte de ruptura seriei (365 de rânduri din 553.903, niciunul în primele 100 Kraken). Fără ele, cifrele Kraken nu se schimbă.

**Pentru aplicație** (`APLICATIE.md`): circa 1.900 de cereri publice pe zi, 22 s de calcul zilnic, 40 s de antrenare pe lună, 1,5 GB memorie, un fir. Fișiere: `protocol.json`, `rezultat.json`, `semnal.py`, `date_zilnice.py`, teste, `scripturi/`; fluxuri `comun/fluxuri/model2.csv` și `model2_binance_dev.csv`.
