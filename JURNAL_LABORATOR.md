# Jurnal laborator — Tranzacționare AI (PariuAI)

Culoarul Laborator (:59) completează acest jurnal. Mai jos, propunerile primite de la alte culoare.

## Rulări

### Rularea 1 — 8.12, 09:08 (ora României) — tipuri de strategie: D1 și D2 rulează live
- Starea găsită: 3 strategii (Producție, Prag 0,30, Ținere 36 h), toate variante de parametri. În 2 zile: 0 tranzacții (pragul 0,35 cu consens nu lasă nimic să treacă). Nicio rulare [LAB] anterioară.
- Schimbarea, doar în `laborator.py`: „tipuri de strategie”. 9 brațe noi, pornite odată, fiecare cu cont propriu de 10.000 USD, același flux și același model de execuție (comision 5 pb, alunecare 3 pb, spreadul real, funding):
  - D1 (2×2, intrările producției):
    - control înghețat: acoperire da, ieșire actuală (parametrii de azi, copiați o singură dată);
    - fără acoperire, ieșire actuală;
    - acoperire da, ieșire fixă 24 h (stop inițial, fără urmărire și fără ieșire la inversare);
    - fără acoperire, ieșire fixă 24 h.
  - D2 (selecție relativă):
    - la 00/06/12/18 UTC, primele 40 de altcoins după mediana volumului USD pe 14 zile, cu minimum 14 zile de istoric (fără BTC, stablecoins, aur tokenizat, mărfuri);
    - 2 LONG + 2 SHORT, ponderi invers volatilității (σ pe 168 h), expunere brută țintă 1×, redusă de riscul pe tranzacție și de bugetul zilei;
    - acoperire BTC (beta țintă 0); la rebalansare se execută doar schimbarea, deci un simbol rămas în țintă nu se închide și nu se redeschide;
    - brațe: comparatorul B04 rezidual (24 h, fără ultima oră, beta 336 h), B04 brut, rangul AI (`semnal_rang`, propunerile [AI] 01:35 și 06:11), B05 (reversia șocului pe 3 h, [AI] 06:11), control aleator (seed 20261207 + ora).
  - Raport pe braț, în `ranking()` (se vede în panou):
    - numărul natural de tranzacții; LONG și SHORT separat (număr, P&L); cost în USD;
    - P&L pe tranzacție și la numărul de tranzacții al controlului aleator;
    - percentila față de controlul aleator la același număr de tranzacții (bootstrap din tranzacțiile controlului);
    - ponderea celor mai bune 5 zile.
  - Experimentele nu se promovează automat (nu au echivalent în setări); verdictul lor trece prin validarea statistică, care urmează. Nu se retrag automat. Restul promovării rămâne neschimbat.
- Studiu exploratoriu pe setul de dezvoltare: 167 de zile (6.06–8.12), lumânări orare Kraken, aceleași costuri plus spreadul mediu real pe piață; fără stopuri, fără acoperire, expunere brută fixă 1×:

| braț | tranzacții/zi | P&L/tranzacție | LONG | SHORT | cost | ferestre de 14 zile pozitive |
|---|---:|---:|---:|---:|---:|---:|
| B04 rezidual | 8,1 | −9,09 USD | −8.487 | −3.862 | 11.719 | 3/12 |
| B04 brut | 8,2 | −9,12 USD | −10.163 | −2.292 | 11.754 | 2/12 |
| B05 | 14,5 | −5,73 USD | −8.966 | −4.978 | 18.180 | 3/12 |
| aleator (mediana a 20 de seed-uri) | 15,2 | −6,70 USD | | | 17.614 | |

  - Costul (~30 pb pe dus-întors) mănâncă tot. B04 iese mai slab decât aleatorul pe tranzacție (momentumul are semnul greșit la 6 h, cum a găsit [AI]); rămâne doar comparatorul cerut de protocol. B05 are brut +4.235 USD (~+7 pb pe tranzacție), sub cost. Rangul AI nu se poate testa pe trecut (umbra există de la 8.12 01:35), de aceea rulează live.
- Cifra înainte/după: brațe care pot tranzacționa 3 (0 tranzacții în 2 zile) → 12. Fiecare braț D2 ar trebui să facă 8–15 tranzacții închise/zi (studiul de mai sus); înainte, laboratorul avea 0.
- Verificat pe datele reale (bara 05:00 UTC): universul are 40 de altcoins, clasamentul durează 1,2 s.
  - B04: LONG STRK, XMR / SHORT HYPE, ZEC.
  - Rang AI: LONG FET, INJ / SHORT AAVE, XRP.
- Prima rebalansare live: 12:00 UTC (14:00 ora României), dacă actualizarea e instalată.
- Registru, încercare respinsă: B04 ca braț candidat (−9,09 față de −6,70 USD/tranzacție la aleator, 3/12 ferestre). Rămâne comparator.
- Rularea următoare: verific instalarea și primele intrări D2. Apoi registrul tuturor încercărilor (DSR, PBO) și regula nouă de promovare (Holm/SPA, bootstrap staționar pe blocuri de 5 zile).
- Test: `tests/test_lab_01.py` (13 verificări; pică pe codul vechi, unde laboratorul nu avea `EXPERIMENTE`).

### Rularea 2 — 8.12, 09:30 (ora României) — brațele nu mai amuțesc la 9% sub maxim
- Context: două rulări [LAB] au pornit în paralel. Prima a instalat D1/D2 la 09:12 (3f9ea146b765). Varianta mea, aproape identică, nu am încărcat-o; am reluat pe codul instalat doar ce lipsea.
- Găsit la reluarea pe 90 de zile (9.09 → 8.12, lumânări Kraken orare, codul `laborator.py` instalat, același model de execuție: comision 5 pb, alunecare 3 pb, spreadul real, funding, stopuri, acoperire BTC): toate cele 4 brațe D2 de preț amuțeau pentru totdeauna după 13–29 de zile cu tranzacții (ultima tranzacție între 21.09 și 7.10).
- Cauza: de la 90% din stopul total (−9% față de maxim) laboratorul nu mai deschide nimic. Fără poziții, capitalul nu mai poate nici crește, nici atinge −10% (stopul total care reia contul a doua zi). Același blocaj îl aveau și Producția, ideile și variantele.
- Reparația, doar în `laborator.py`: la −9% fără poziții deschise se notează un stop total, contul stă o zi, apoi se reia de la capitalul de atunci (exact ca la −10%). Un braț care la −9% mai are poziții nu e atins. `ranking()` arată acum `stopuri_totale` pe fiecare braț.
- Cifra (aceleași 90 de zile, același cod, înainte → după):

| braț D2 | tranzacții | zile active | stopuri totale | rezultat 90 de zile | pb pe tranzacție |
|---|---:|---:|---:|---:|---:|
| B04 rezidual (comparator) | 261 → 805 | 29 → 91 | 0 → 2 | −8,6% → −20,4% | −21,1 → −15,4 |
| B04 brut | 188 → 793 | 21 → 89 | 0 → 3 | −9,3% → −24,5% | −16,9 → −14,7 |
| B05 | 183 → 1.255 | 13 → 88 | 0 → 5 | −9,0% → −41,7% | −22,3 → −12,9 |
| aleator (control) | 279 → 1.256 | 20 → 88 | 0 → 6 | −9,5% → −43,6% | −8,2 → −19,6 |

  - Total: 911 → 4.109 tranzacții (2,0–3,1 → 8,7–13,8 pe zi și braț).
  - „Înainte” pierdea mai puțin doar pentru că nu mai tranzacționa.
  - Rezultatul pe 90 de zile e acum măsurabil pe toată perioada, iar triajul de la 30 de zile și testul de 90 de zile au date.
- Ce arată reluarea despre D2 de preț (exploratoriu, set de dezvoltare): niciun braț nu acoperă costul.
  - B04 rezidual pierde cel mai puțin: −24,6 pb/zi, față de −62,3 la aleator. Pe tranzacție însă diferența e mică (−15,4 față de −19,6 pb), iar câștigul vine mai ales din rulajul mai mic: 8,8 față de 13,8 tranzacții/zi.
  - B05: SHORT +6 USD, LONG −2.906 USD.
  - LCB 95% (HAC, L=5) negativ la toate: între −41,5 și −78,7 pb/zi.
- Încercare respinsă (pentru registru), varianta mea paralelă D1/D2, cu brațul suplimentar „rangul vocii ml”: dublură a celei instalate, deci neîncărcată. Pe cele 5 rebalansări live cu ml disponibil (7.12 00:00 → 8.12 00:00 UTC), coșul 2+2 după ml a dat −26,7 pb net pe poziție, după B04 brut +36,8, după B05 +29,9. Sunt 5 puncte, deci zgomot; fără concluzie.
- Test: `tests/test_lab_02.py` (4; pică pe codul instalat: brațul la −9,5% fără poziții rămâne mut).
- Rularea următoare:
  - verific primele rebalansări D2 live (12:00 UTC) și cifrele din `ranking()`;
  - registrul tuturor încercărilor (DSR, PBO) și regula nouă de promovare;
  - brațul „D2 · rangul vocii ml” (propunerea [AI] 06:11), cu aceleași ore și același control aleator.

### Rularea 3 — 8.12, 10:00 (ora României) — D4 (funding și bază) rulează live
- Verificat rularea 2: instalată (3118d6634c05, „merge bine” la 09:54). Primele 9 brațe D1/D2 s-au înregistrat la bara 07:00 UTC (procesată 10:00:32), cu 10.000 USD fiecare, fără erori; nicio rebalansare D2 încă (prima: 12:00 UTC). Efectul pe datele live nu se poate măsura încă: 0 tranzacții închise.
- Schimbarea: D4 (B06) în `laborator.py`, două brațe noi cu cont propriu, același coș 2 LONG + 2 SHORT la 00/06/12/18 UTC ca D2. Rangul de preț B04 rezidual e scalat în [−1, 1], plus un supliment de ±1 (protocol, D4):
  - „funding singur” (ablația cerută): z_168(funding) > 1,5 → SHORT, < −1,5 → LONG; z robust (mediana și MAD din trecut, fereastra se termină la t−1, minimum 120 de valori). Rata e cea cunoscută la închiderea barei (eticheta ts + 1 bară din `funding`).
  - „funding și bază”: în plus z_168(bază) > 1 și Δb pe 3 h < 0 (simetric pentru LONG). Baza b = 10.000·ln(mijlocul cotației perp / indexul spot Kraken).
  - Comparatorul fără supliment e brațul D2 „B04 rezidual” (aceleași ore, univers, execuție).
- Baza nu exista în date (nici indexul spot). Acum laboratorul o salvează la fiecare bară în tabelul nou `lab_baza` (30 de zile), din cotațiile REST. Atins în afara culoarului: `exchange.py` (2 rânduri: `mid` și `index` din `indexPrice`) și `engine.py` (1 rând: `lab.step(..., tickers=...)`). Suplimentul de bază pornește după 120 de ore de index (≈ 13.12); până atunci brațul e identic cu comparatorul.
- Raportul pe braț are acum și `funding_usd` (încasat +/plătit −) și `intrari_cos` (protocol: „preț, funding, cost, înlocuiri în coș”).
- Studiu exploratoriu (set de dezvoltare, fără informații din viitor, costuri reale). Prima măsurătoare, pe oportunități pereche: 678 de rebalansări, 21.06 → 7.12, coș 2+2 acoperit, expunere brută 1×, ținere 6 h. Unitatea e pb/zi:

| braț | intrări/zi | brut | funding | cost | net | LCB 95% (HAC) | ferestre de 14 zile pozitive |
|---|---:|---:|---:|---:|---:|---:|---:|
| B04 rezidual (comparator) | 8,1 | +21,7 | −8,0 | 65,4 | −51,8 | −105,9 | 4/13 |
| B04 + funding singur | 12,0 | −19,3 | +3,7 | 85,3 | −100,9 | −129,8 | 1/13 |
| B04 + funding + compresia fundingului (Δf 3 h) | 9,3 | +25,5 | −4,1 | 72,9 | −51,6 | −100,4 | 5/13 |
| B05 | 14,4 | +23,2 | +1,3 | 97,9 | −73,4 | −109,8 | 3/13 |
| B05 + funding singur | 14,3 | +7,8 | +7,1 | 94,8 | −79,9 | −108,8 | 1/13 |
| funding singur (fără preț) | 13,4 | −17,4 | +11,9 | 88,2 | −93,7 | −118,7 | 0/13 |
| aleator | 14,9 | −12,0 | +0,1 | 95,7 | −107,7 | −129,6 | 0/13 |

  - A doua măsurătoare, cu capital (aceleași 91 de zile ca în rularea 2, 9.09 → 8.12): codul `laborator.py` nou, stopuri, acoperire BTC, funding orar real.
    - B04 rezidual: 793 de tranzacții, −21,7%, funding −22 USD, percentila față de aleator 63,6.
    - B04 + funding singur: 1.105 tranzacții, −37,3%, funding +129 USD, percentila 32,6. LONG −2.480 / SHORT −456 USD.
    - Aleator: 1.289 de tranzacții, −40,5%.
  - Concluzia: suplimentul de funding aduce bani din funding (+151 USD), dar strică selecția de preț. Un funding extrem vine după mișcări în sensul momentumului, așa că suplimentul inversează exact pozițiile B04. Rămâne live doar ca ablație. „Funding și bază” e nemăsurabil istoric (fără index); varianta cu compresia fundingului e egală cu baza (−51,6 față de −51,8 pb/zi).
- Verificat live, pe bara 07:00 UTC: clasamentul D4 durează 0,33 s. Nicio piață din univers nu avea |z_funding| > 1,5, deci ținta D4 era identică cu B04 (LONG XMR, RIVER / SHORT HYPE, NIGHT). În istoric, 9% din piețe trec pragul pe fiecare sens.
- Registru, încercări (toate pentru DSR/PBO; set de dezvoltare, exploratoriu):
  - D4 funding singur pe B04: −100,9 față de −51,8 pb/zi (slabă);
  - pe B05: −79,9 față de −73,4 (slabă);
  - compresia fundingului pe B04: −51,6 (egal);
  - funding singur fără preț: −93,7 (slabă).
- Cifra înainte/după: brațe-experiment 9 → 11; serii de bază perp–index 0 → ~170 de piețe pe bară.
- Test: `tests/test_lab_03.py` (9; pică pe codul vechi: tabelul `lab_baza` și brațele D4 lipsesc). `tests/test_lab_01.py`: numărul de brațe 9 → 11. Toate cele 25 de suite trec cu cp1252.
- Rularea următoare: prima rebalansare D2/D4 live (12:00 UTC) și dacă `lab_baza` se umple pe calculator (indexPrice prezent în cotații). Apoi D5 (SHORT după salt eșuat): OI există orar în `inregistrari` din 6.12. Apoi registrul încercărilor și regula de promovare.

### Rularea 4 — 8.12, 11:00 (ora României) — D5 (SHORT după salt eșuat) rulează live
- Verificat rularea 3: instalată (710131b8175e, „merge bine” la 10:33). Pe calculator `lab_baza` se umple: 175 de piețe la bara 08:00 UTC (indexPrice vine în cotații). Cele 11 brațe au câte 10.000 USD, 0 tranzacții, nicio eroare în log. Prima rebalansare D2/D4 e la 12:00 UTC, deci efectul live nu se poate măsura încă.
- Schimbarea: D5 (B07) în `laborator.py`, două brațe noi pe coșul D2 B04 rezidual, fiecare cu cont propriu:
  - „b07”: salt pe 3 h > 2σ√3 la t−1 (σ orar pe 168 h, dinaintea saltului), z_168(log(1 + volum USD)) > 2 la t−1, Δlog(OI, 3 h) > 0 (instantaneele OI din `inregistrari`), închiderea t sub minimul barei t−1, spreadul de acum sub percentila 75 proprie (168 h). Fără OI pentru simbol, condiția nu e îndeplinită.
  - „salt” (ablația „același salt fără confirmare”): saltul la t, SHORT la închiderea lui.
  - La orice oră, evenimentul intră SHORT în locul shortului cel mai slab din coș (cel mai puțin negativ în clasament), cu același risc în USD. Dacă simbolul era LONG în coș, poziția se închide întâi. Ținere 6 h sau stopul comun; maximum un eveniment pe simbol în 24 h. La rebalansare, evenimentul încă deschis ocupă locul shortului înlocuit.
  - Comparatorul pereche: shortul înlocuit, pe aceeași fereastră. Raportul brațului are `d5`: semnale, intrări, LONG-uri întoarse, P&L, câștigul incremental (pb), squeeze-ul maxim (pb). Comparatorul pentru tot brațul: B04 rezidual (D2).
- Prima măsurătoare (oportunități; 167 de zile, 6.06–8.12; fără OI, care are istoric doar de la 6.12; costul real pe piață; 6 h):

| eveniment (prag 2) | univers | n | pe zi | brut pb | net pb | net acoperit pb | față de aceeași oră pb |
|---|---|---:|---:|---:|---:|---:|---:|
| B07, cu confirmare | top 40 | 26 | 0,16 | +80,1 | +51,6 | −8,4 | +23,1 |
| salt fără confirmare | top 40 | 459 | 2,74 | +22,4 | −2,8 | −22,0 | −1,0 |
| B07, cu confirmare | toate altcoins | 83 | 0,50 | +59,4 | 0,0 | −24,0 | −11,5 |
| salt fără confirmare | toate altcoins | 1.562 | 9,32 | +30,6 | −19,5 | −27,3 | +27,0 |

  - Doar ~6% din salturi sunt confirmate. t ≤ 0,73 peste tot: zgomot. Squeeze-ul în 6 h după intrare (B07, top 40): mediana 117 pb, p90 316 pb, maximum 669 pb.
- A doua măsurătoare (cu capital; 90 de zile, 9.09–8.12; codul nou, stopuri, acoperire BTC, funding orar real; fără condiția OI):

| braț | tranzacții | rezultat 90 de zile | evenimente | față de shortul înlocuit | P&L evenimente | squeeze maxim |
|---|---:|---:|---:|---:|---:|---:|
| B04 rezidual (comparator) | 788 | −22,77% | – | – | – | – |
| D5 b07 | 829 | −22,54% | 40 (0,44/zi) | +12,6 pb (15/28 pozitive) | +83,7 USD | 2.746 pb |
| D5 salt (ablația) | 961 | −26,96% | 196 (2,2/zi) | −26,3 pb (46/94) | −408,1 USD | 1.642 pb |
| aleator | 1.279 | −43,53% | | | | |

  - Diferența zilnică față de comparator: b07 +0,01 USD/zi (t 0,0); salt −5,3 USD/zi (t −0,64).
  - Confirmarea contează: fără ea, același salt pierde 26,3 pb față de shortul pe care îl înlocuiește.
  - 8 din 40 de evenimente b07 (21 din 196 la salt) au întors un LONG din coș: B04 cumpără exact ce tocmai a sărit.
  - Live, cu OI obligatoriu, b07 va fi și mai rar: verdictul vine în luni, nu în zile. Ablația dă date de ~5 ori mai repede.
- Registru (D5, set de dezvoltare, exploratoriu), net pb pe eveniment (n):
  - prag 1,5: top 40 cu confirmare +12,7 (34), fără −1,7 (601); toate cu confirmare −55,5 (121), fără −25,9 (2.184);
  - prag 2: top 40 cu confirmare +51,6 (26), fără −2,8 (459); toate cu confirmare 0,0 (83), fără −19,5 (1.562);
  - prag 3: top 40 cu confirmare +106,8 (14), fără −2,6 (267); toate cu confirmare −17,7 (44), fără −14,1 (820);
  - acoperit cu BTC, toate negative, cu excepția pragului 3 / top 40 / cu confirmare (+1,0; 14 evenimente);
  - reluările cu capital: b07 −22,54%, salt −26,96% (față de −22,77%).
- Cifra înainte/după: brațe-experiment 11 → 13. În reluarea de 90 de zile: 788 de tranzacții la comparator, 829 la b07 (+41), 961 la salt (+173).
- Test: `tests/test_lab_04.py` (7; pică pe codul vechi: brațele D5 lipsesc). `test_lab_01.py`, `test_lab_03.py`: numărul de brațe 11 → 13. Toate cele 28 de suite trec cu cp1252.
- Instalată: 2a62ecde9d26 la 11:32, „merge bine” la 11:43 (ora României). Brațele D5 se înregistrează la bara 09:00 UTC (procesată la 12:00 ora României). Pe copia live (bara 08:00 UTC): clasamentul cu D5 durează 0,33 s, OI există pentru 40/40 de simboluri din univers; în ultimele 30 de bare, 0 semnale D5 (niciun simbol cu salt z > 2 și volum z > 2 în aceeași oră: piață liniștită).
- Rularea următoare: primele rebalansări D2/D4/D5 live (12:00 UTC) și primele semnale D5 cu OI. Apoi D10 (dimensionare după volatilitate), apoi registrul încercărilor și regula de promovare.

### Rularea 5 — 8.12, 12:00 (ora României) — D10 (dimensionare după volatilitate) rulează live
- Verificat rularea 4: instalată (2a62ecde9d26, „merge bine” la 11:43). Brațele D5 s-au înregistrat la bara 09:00 UTC, fără erori în log. `lab_tranzactii` are încă 0 rânduri: D1 nu are semnale ≥ 0,35 cu consens, iar D2/D4/D5 așteaptă prima rebalansare (12:00 UTC). Efectul live nu se poate măsura încă.
- Schimbarea: D10 (B19) în `laborator.py`, două brațe noi cu cont propriu, aceleași semnale și stopuri (coșul D2 B04 rezidual, 2 LONG + 2 SHORT la 00/06/12/18 UTC, stopul comun). Diferă doar mărimea:
  - „stop” (controlul): N = ρ·E / (distanța stopului + costul ieșirii + gap 10 pb), ρ = riscul laboratorului (0,5%);
  - „stop_vol”: aceeași mărime, apoi × min(1; 0,5% / σ_p zilnic). σ_p = √(24·wᵀΣw), cu Σ covarianța EWMA a randamentelor orare (timp de înjumătățire 72 h), acoperirea BTC inclusă (h = −Σ w·β).
  - Ambele: brut ≤ 2× (cu acoperirea) și risc pe grup corelat ≤ 0,5% (complete linkage, ρ ≥ 0,70 pe 336 h, același sens). Bugetul grupului se împarte între membrii lui din țintă, ca niciun simbol din țintă să nu fie tăiat.
- Raportul fiecărui braț are acum și: scăderea maximă pe equity orar, ES 95% pe zile, media și Sharpe-ul zilnic, expunerea brută medie, costul pe capital; la D10 și scala medie, σ_p mediu și de câte ori a fost strâns grupul.
- Cifra: reluare cu capital pe 90 de zile (9.09 → 8.12), codul nou, spreadul real orar Kraken, funding orar, stopuri, acoperire BTC, setările de acum (levier 3, risc 0,5%):

| braț | tranzacții | rezultat | MDD zilnic / orar | ES 95% zi | Sharpe zi | expunere | cost/capital |
|---|---:|---:|---:|---:|---:|---:|---:|
| D2 B04 rezidual (comparator) | 806 | −19,49% | 22,44 / 23,22% | −2,16% | −0,251 | 0,51× | 26,9% |
| D10 stop (control) | 811 | −19,18% | 22,59 / 23,11% | −2,04% | −0,255 | 0,48× | 25,9% |
| D10 stop_vol | 815 | −8,62% | 11,35 / 11,93% | −1,02% | −0,228 | 0,24× | 13,8% |
| aleator | 1.278 | −40,83% | 41,58 / 41,82% | −2,53% | −0,575 | 0,65× | 42,8% |

  - Scala medie 0,486 (σ_p la mărimea după stop: 1,19%/zi). La același număr de tranzacții, scalarea înjumătățește MDD-ul, ES 95% și costul.
  - La același risc (scalat la σ zilnic al controlului): −0,205% față de −0,230% pe zi. Pe 3 ferestre de 30 de zile, MDD-ul scade de la 9,6 / 6,1 / 9,0% la 4,4 / 2,6 / 4,8%; Sharpe-ul e mai bun în 2 din 3.
  - Pe tranzacție: −15,5 față de −14,8 pb. Dimensionarea nu creează câștig, cum spune și B19; coșul B04 tot pierde după cost. Diferența zilnică vol − stop: +0,13% (LCB HAC +0,03%) vine numai din mărimea mai mică.
  - LONG/SHORT: stop_vol −481 / −117 USD; stop −1.076 / −457 USD.
- Verificat: brațele existente nu se schimbă. Reluarea pe 21 de zile cu codul vechi și cu cel nou (B04 rezidual, B05, aleator) dă aceleași 768 de tranzacții și același P&L (−2.557,70 USD).
- Registru (D10, set de dezvoltare, exploratoriu), rezultat pe 90 de zile / MDD:
  - stop −19,18% / 22,59%; stop_vol −8,62% / 11,35%.
  - Încercare respinsă: plafonul de grup ca „spațiu rămas” (al doilea simbol corelat din același sens primea 0). Pe 2 zile a tăiat o tranzacție (18 → 17) doar la brațul de control. Înlocuit cu împărțirea bugetului; după înlocuire, 18 = 18.
  - Defect prins în reluare: matricea de distanțe era numai-citire sub pandas 3 („underlying array is read-only”). Reparat cu o copie.
- Cifra înainte/după: brațe-experiment 13 → 15. Experimente din protocol care rulează live: D1, D2, D4, D5 → D1, D2, D4, D5, D10.
- Test: `tests/test_lab_05.py` (8; pică pe codul vechi: `_cov_ewma` și brațele D10 lipsesc). `test_lab_01/03/04.py`: numărul de brațe 13 → 15. Toate cele 30 de suite trec cu cp1252.
- Instalată: c5cce34fd784 la 12:26, „merge bine” la 12:36 (ora României), fără avertismente în log. Brațele D10 se înregistrează la bara 10:00 UTC (procesată la 13:00 ora României).
  - Pe copia live (bara 09:00 UTC): universul are 40 de simboluri în 11 grupuri corelate (cel mai mare are 22), clasamentul durează 0,75 s.
  - Ținta B04: LONG XMR, RIVER / SHORT STRK, ZEC; σ_p la mărimea după stop 2,26%/zi, deci scala e 0,221.
- Rularea următoare: primele rebalansări live (12:00 UTC) și cifrele din raport. Apoi D3 (regim, beta țintă ±0,15), apoi registrul încercărilor și regula de promovare.

### Rularea 6 — 8.12, 13:00 (ora României) — D3 (regim B03, beta țintă) rulează live
- Verificat rularea 5: instalată (c5cce34fd784, „merge bine” la 12:36). Brațele D10 s-au înregistrat la bara 10:00 UTC (15 brațe-experiment în `laborator.json`), fără avertismente în log. `lab_tranzactii` are tot 0 rânduri: prima rebalansare D2 e la 12:00 UTC, deci efectul live nu se poate măsura încă.
- Schimbarea: D3 (B03) în `laborator.py`, trei brațe noi cu cont propriu, pe coșul D2 B04 rezidual (aceleași ore, univers, stopuri). Diferă doar ținta acoperirii BTC: beta +0,15 în bull, −0,15 în bear, 0 în mixt și stres, în loc de beta 0. Controlul beta zero e brațul D2 „B04 rezidual”.
  - Regimul (funcția `regim_b03`, numai din trecut): T_B = r_BTC(F) / (σ_B·√F), cu σ_B orar pe 168 h. Lărgimea = proporția din universul de 40 de altcoins cu prețul peste EMA(F).
  - Bull: T_B > 1 și lărgime > 0,60. Bear: T_B < −1 și lărgime < 0,40. Altfel mixt.
  - Stres: volatilitatea BTC pe 24 h peste percentila 90 din cele 60 de zile anterioare; se activează imediat. Componenta de spread (spreadul median al universului) intră singură când `inregistrari` are 30 de zile (acum are ~1,6 zile).
  - Regimul se schimbă numai după două bare consecutive cu același regim.
  - Ferestre: F = 72 h (principal), 48 h și 120 h (sensibilitatea cerută de B03).
  - Overlay-ul se ține numai cât coșul are poziții.
- Raportul pe regim apare pe fiecare braț relativ (ore și P&L pe regim, tranziții). La brațele D3 apar în plus contribuția overlay-ului pe regim, costul lui estimat și regimul de acum.
- Prima măsurătoare, pe oportunități. Overlay singur: β × randamentul BTC în bara următoare, cost 9 pb pe fiecare schimbare de beta. Perioada: 142 de zile (20.07–8.12).

| fereastra | tranziții | ore bull / bear / mixt / stres | net pb/zi | LCB 95% (HAC) | ferestre de 14 zile pozitive |
|---|---:|---:|---:|---:|---:|
| 72 h | 109 | 151 / 247 / 2.455 / 528 | −0,04 | −1,36 | 2/11 |
| 48 h | 135 | 126 / 268 / 2.459 / 528 | −1,14 | −2,93 | 3/11 |
| 120 h | 125 | 157 / 303 / 2.393 / 528 | −0,36 | −2,43 | 4/11 |

  - Ablații la 72 h: fără histerezis −0,99 pb/zi (172 de tranziții); fără stres +2,40 pb/zi (66).
  - Concluzia: la β 0,15, setul de dezvoltare nu arată o direcție exploatabilă.
- A doua măsurătoare, cu capital: 90 de zile (9.09–8.12), codul nou, spread real orar Kraken, funding orar, stopuri, acoperire BTC, setările de acum.

| braț | tranzacții | rezultat | MDD orar | Sharpe zi | LONG / SHORT USD | cost USD |
|---|---:|---:|---:|---:|---:|---:|
| D2 B04 rezidual (control beta 0) | 801 | −19,74% | 23,26% | −0,260 | −1.159 / −430 | 2.614 |
| D3 72 h | 800 | −17,03% | 21,56% | −0,217 | −1.032 / −295 | 2.685 |
| D3 48 h | 800 | −18,13% | 21,82% | −0,227 | −989 / −334 | 2.684 |
| D3 120 h | 800 | −17,08% | 20,81% | −0,215 | −832 / −577 | 2.622 |

  - Diferența zilnică față de control:
    - 72 h: +0,037% (t 1,91; LCB HAC +0,005%);
    - 48 h: +0,022% (t 1,02);
    - 120 h: +0,036% (t 0,97).
    - Cu trei ferestre încercate, nu trece Holm.
  - Overlay-ul propriu-zis la 72 h: +123 USD brut (bear +80, bull +24, mixt +17, stres +2) și un cost estimat de 39 USD, deci +84 USD din diferența de ~+271 USD.
    - Restul vine din traseu: alt capital înseamnă alte mărimi și alte zile de pauză după stopurile totale (2 la fiecare). Nu vine din mecanism.
  - Controlul, pe regim (72 h):
    - mixt: 1.463 h, −1.487 USD;
    - stres: 424 h, −247 USD;
    - bear: 184 h, −270 USD;
    - bull: 89 h, +31 USD.
    - 78 de tranziții în 90 de zile. Coșul B04 pierde în toate regimurile, în afară de bull.
- Verificat pe copia live, la bara 10:00 UTC: regim mixt pe toate ferestrele (72 h: T_B 0,71, lărgime 0,575). Pe 7.12 și 6.12 la 10:00: stres. Clasamentul cu D3 durează 0,25–0,45 s.
- Registru (D3, set de dezvoltare, exploratoriu): 72 / 48 / 120 h, fără histerezis, fără stres, cu cifrele de mai sus. Toate intră în N pentru DSR.
- Cifra înainte/după:
  - brațe-experiment 15 → 18;
  - experimente din protocol care rulează live: D1, D2, D4, D5, D10 → plus D3;
  - tranzacții: 801 la control, 800 la D3 (overlay-ul nu taie tranzacții).
- Test: `tests/test_lab_06.py` (6; pică pe codul vechi, unde `regim_b03` și brațele D3 lipsesc). `test_lab_01/03/04/05.py`: numărul de brațe 15 → 18. Toate cele 34 de suite trec cu cp1252.
- Rularea următoare: primele rebalansări live (12:00 UTC) și raportul pe regim. Apoi registrul tuturor încercărilor (DSR, PBO) și regula nouă de promovare (Holm/SPA, bootstrap staționar pe blocuri de 5 zile).
  - De preluat (propunerea [AI] din AUDIT, 8.12): `cost.spread_anormal` și la ieșirile la timp ale brațelor și ale pozițiilor de studiu (amânare cel mult 2 bare când spreadul e anormal).

### Rularea 7 — 8.12, 14:00 (ora României) — registrul încercărilor și regula nouă de promovare
- Verificat rularea 6: instalată (330faf202e5d la 13:33, „merge bine” la 13:43). Brațele D3 s-au înregistrat la bara 11:00 UTC (21 de strategii în `lab_strategii`).
- Prima rebalansare live (12:00 UTC, procesată la 14:00:10): cele 12 brațe relative au deschis câte 4 poziții (48 de intrări), cu un cost de 1,4–10,4 USD pe braț.
  - B04: LONG XMR, RIVER / SHORT ZEC, STRK. D4 funding: QNT în locul XMR. Rangul AI: LONG POL, FIL / SHORT RIVER, AAVE. D10 vol: scala 0,22.
  - D3: regimul e mixt, deci identic cu controlul.
  - Încă 0 tranzacții închise.
- Schimbarea: modulul nou `pariuai/validare.py` și promovarea din `laborator.py`. Bifează ambele puncte P2 din plan.
  - Registrul `lab_incercari` (în memorie.db, creat de aplicație): 52 de încercări de dinainte (LAB 38, AI 14), inclusiv cele slabe și cele respinse, cu metrica, n și verdictul fiecăreia. Fiecare braț live (și cele retrase) se adaugă singur, cu Sharpe-ul lui zilnic.
  - Bootstrap staționar Politis–Romano: bloc mediu 5 zile, 10.000 de replici, aceleași zile pentru toate seriile.
  - LCB 95% al câștigului zilnic net: bootstrap (sensibilitate la blocuri de 2 și 10 zile, cu semnalarea „fragil”) și HAC Bartlett, L = 5.
  - PSR/DSR cu N = tot registrul. s_trials = deviația Sharpe-urilor zilnice ale brațelor live pe aceleași zile (minimum 5), altfel 1/√T. Raportez și N efectiv și verificarea separată „Sharpe maxim”.
  - Hansen SPA (p consistent) și Holm pe diferența zilnică față de producție, pentru toată familia comparată (nu doar cea triată).
  - PBO prin CSCV: 8 blocuri, 70 de jumătăți.
  - Implementare proprie, fără pachetul `arch` (o dependență nouă ar trebui instalată pe calculator).
- Regula de promovare:
  - la 30 de zile doar triere (≥ 100 de tranzacții, t ≥ 2,5, fără scădere mai mare);
  - promovează numai dacă trece Holm sau SPA (cel mai bun după t), plus LCB 95% zilnic > 0 (bootstrap și HAC), plus DSR ≥ 0,95 cu toate încercările;
  - opțiunea `promovare_automata` rămâne pornită;
  - motivele de respingere se văd la „triere”.
- Raportul orar: `validare_raport()` intră în panoul laboratorului (`engine._lab_view`, o linie). Arată N, încercările pe culoar, PBO și, pe fiecare braț din clasament, LCB 95% bootstrap/HAC, Sharpe zilnic și DSR. Se calculează o dată pe bară; pe copia live durează 0,03 s.
- Cifra 1, simulare de 90 de zile. Setup:
  - 12 variante, verificare zilnică din ziua 30, randamente t(4), σ producție 0,8%/zi, abatere 0,4%/zi cu ρ 0,5, N = 73;
  - scenariile fără avantaj: 200 de simulări, 10.000 de replici; scenariile cu avantaj: 60 de simulări, 2.000 de replici.

| scenariu | promovări, regula veche | promovări, regula nouă |
|---|---:|---:|
| fără avantaj, producția 0 | 17,5% (ziua mediană 40) | 2,0% (ziua 55) |
| fără avantaj, producția −0,2%/zi | 17,5% | 0,0% |
| avantaj +0,3%/zi (Sharpe zilnic ~0,35) | 100% (ziua 30) | 46,7% (ziua 50) |
| avantaj +0,15%/zi | 93,3% (91,7% corecte) | 18,3% (ziua 46) |
| +0,3%/zi peste o producție de −0,2%/zi (varianta câștigă +0,1%/zi) | 100% | 0% |

  - Promovările false scad de ~9 ori; promovarea rămâne posibilă, dar mai târziu și numai cu avantaj mare.
  - Prețul plătit: cu N = 73, ca DSR să treacă la 90 de zile, Sharpe-ul zilnic trebuie să fie ≥ 0,44 cu s_trials = 1/√T (≈ 8,4 anual) sau ≥ 0,30 cu s_trials = 0,05. Doar LCB > 0 cere 0,17 (protocolul).
  - „Pierde mai puțin decât producția” nu se mai promovează (testul: t = 19,2, Holm p 0,0, dar LCB −0,41%/zi).
- Cifra 2, pe copia live:
  - încercări în registru: 0 → 73 (52 + 21 de brațe live);
  - toate brațele au 1–2 zile, deci LCB/DSR apar „sub 5 zile”;
  - PBO e „insuficient” până la 16 zile comune (≈ 24.12).
- Test: `tests/test_lab_07.py` (10 verificări; pică pe codul vechi: modulul `validare` lipsește, iar varianta care doar pierde mai puțin era promovată).
  - `test_v18`: strategia de test câștiga +0,3%/zi peste producție, cu Sharpe zilnic 0,75 pe 40 de zile, și dădea DSR 0,9496 cu 54 de încercări, deci nu mai era promovată. Am ridicat-o la +0,4%/zi (DSR 0,992).
  - Un braț fără nicio zi observată nu intră în N.
  - Toate cele 38 de suite trec cu cp1252; `test_lab_07` trece și cu pandas 2.3.
- Încărcată la 15:08 (ora României), după „merge bine” al actualizării [ȘTIRI] (15:05). Starea instalării: mai jos.
- Rularea următoare: primele tranzacții închise ale brațelor D2/D4/D5/D10/D3 (ieșiri la 18:00 UTC) și raportul orar pe ele. Apoi manifestul înghețat datat (P2.3) și `cost.spread_anormal` la ieșirile la timp ale brațelor (propunerea [AI]).
  - Din propunerea [AI] 14:12: ordinea AI dintre piețe e ~80% saltul bid/ask. Brațul D2 „rangul AI” trebuie judecat și cu execuția la mijloc ± jumătate de spread (control al simulatorului). E candidatul pentru rularea următoare, înaintea manifestului.

### Rularea 8 — 8.12, 15:00 (ora României) — umbra „execuție la mijloc” pe fiecare tranzacție a laboratorului
- Verificat rularea 7: a rulat în paralel cu aceasta și a încărcat la 13:08 UTC (7fe00b6bf12b). Nu am refăcut registrul și promovarea; schimbarea de mai jos e pusă peste versiunea ei. Brațele relative au 48 de poziții deschise de la 12:00 UTC și 0 tranzacții închise (primele ieșiri: 18:00 UTC).
- De ce: laboratorul (ca și simulatorul) umple la închiderea barei, adică la ultima tranzacție ± jumătate de spread. Închiderea cade pe bid sau pe ask. Un braț care alege piețele după închidere câștigă în simulare o parte din salt, pe care în realitate nu-l încasează (propunerea [AI] 14:12). Protocolul cere umplerea la mijloc ± jumătate de spread, iar P-URGENT (U1, U3) cere net „pe mijloc”.
- Studiul: 60 de zile (9.10 → 8.12), 239 de rebalansări D2 (956 de poziții pe braț), cotațiile bid/ask Kraken din oră în oră (`spread_istoric`), ținere 6 h. Saltul înseamnă P&L la închidere minus P&L la mijloc, în pb pe poziție:

| braț | brut închidere | brut mijloc | salt | t (zile) | net închidere | net mijloc |
|---|---:|---:|---:|---:|---:|---:|
| B05 (reversia pe 3 h) | −8,3 | −12,0 | +3,7 | 5,0 | −32,7 | −36,4 |
| B04 rezidual | +0,2 | +0,6 | −0,5 | −0,35 | −26,0 | −25,5 |
| B04 brut | +2,7 | +2,9 | −0,2 | −0,06 | −23,1 | −23,0 |
| aleator | −2,8 | −2,7 | −0,1 | −0,34 | −25,5 | −25,4 |

  - B05 primește din salt +3,7 pb pe poziție (LONG +4,1, SHORT +3,2), adică ~15% din cost. La brațele de momentum saltul e zero.
  - Rangul AI: pe 33 de bare live, top 2 + ultimele 2 din universul D2 după ansamblu dau un salt de −0,8 pb (n 132, t −0,2), deci prea puține date. Pe toate piețele, [AI] a măsurat +25,5 → −4,8 pb (top 3 + ultimele 3). Umbra îl măsoară de acum live, pe aceleași tranzacții.
- Schimbarea, doar în `laborator.py`:
  - fiecare intrare a unui braț (D1, coșurile relative, evenimentele D5) păstrează și umplerea pereche la mijlocul (bid+ask)/2 din cotațiile REST de la bară, ± același cost (alunecare + jumătate de spread);
  - ieșirea se calculează la fel; la stop umplerea rămâne nivelul stopului, deci e identică;
  - tabelul nou `lab_mijloc` (îl creează aplicația) are `pnl` și `pnl_mijloc` pe aceeași tranzacție;
  - în clasament, fiecare braț are `mijloc`: tranzacții, P&L real și pe mijloc, saltul în USD și în pb pe tranzacție, t, LONG și SHORT separat și câte tranzacții au rămas fără cotație;
  - un mijloc la peste 5% de închidere e tratat ca cotație greșită și tranzacția nu intră în umbră.
  - Banii, deciziile și tranzacțiile brațelor nu se schimbă. Verificat: cu și fără cotații, aceleași 29 de tranzacții și aceiași bani pe toate brațele.
- Cele 48 de poziții deschise înainte nu intră în umbră. Primele perechi: intrările de la 18:00 UTC, închise la 00:00 UTC.
- Cifra înainte/după: tranzacțiile laboratorului măsurate pe mijloc trec de la 0 la toate cele noi, pe fiecare braț, pereche (fără zgomot de traseu, spre deosebire de un braț separat). Saltul așteptat după studiu: B05 +3,7 pb pe poziție, celelalte ±0,5.
- Test: `tests/test_lab_08.py` (5 verificări; pică pe codul vechi cu KeyError 'mij0'). Toate cele 40 de suite trec cu cp1252; separat, și `test_ai_17` și `test_radar_02`, apărute între timp, peste versiunea de acum.
- Încărcată la 15:44 (ora României), după „merge bine” al actualizării de la 15:27 (ec6d2e100609). Instalată 15:53 (baf35e80eeca, împreună cu [ȘTIRI]), toate testele trecute, „merge bine” la 16:03. Bara 13:00 UTC procesată de laborator cu codul nou (`ultima_bara` avansează, fără eroare). Nicio intrare nouă la această bară, deci încă 0 perechi pe mijloc; primele vin la 18:00 UTC.
- Rularea următoare (P-URGENT U3, înaintea manifestului):
  - variantele live ale regulii de intrare: „Activitate minimă 5/zi”, „Prag 0,18 + ordine E_net” și „Top 2/bară” (după `e_net_pb`, spread < 1%, ieșire 6 h, acoperit), cu control;
  - clasamentul pe net la mijloc, din umbra de azi, la număr comparabil de tranzacții;
  - apoi umbra intră în validare: LCB și DSR pe seria zilnică la mijloc.


### Rularea 9 — 8.12, 16:00 (ora României) — U3: variantele live ale regulii de intrare, cu control aleator de aceeași frecvență
- Verificat rularea 8: instalată la 13:53 UTC (baf35e80eeca, împreună cu [ȘTIRI]), „merge bine” la 14:03 UTC. Pe copia de la 14:01 UTC, `lab_mijloc` are 0 rânduri, cum era de așteptat: cele 48 de poziții deschise sunt de dinainte, iar primele perechi se deschid la 18:00 UTC și se închid la 00:00 UTC.
- Starea găsită:
  - brațele relative au 1 tranzacție închisă (rangul AI, RIVER SHORT, stop, −51,85 USD);
  - Producția, cele 4 celule D1, „Prag 0,30” și „Ținere 36 h” au 0 tranzacții de la pornire. Pragul e 0,35, iar semnalul maxim la bara de 13:00 UTC a fost 0,179.
  - Laboratorul nu măsura deloc ce face producția acum (intrările U1 „învățare”).
- De ce: P-URGENT U3. Cosmin a cerut variante live ale regulii de intrare, pe același flux și cu control, și un clasament pe net la număr comparabil de tranzacții.
- Studiul a fost exploratoriu, pe 43 de bare live (6.12 19:00 → 8.12 13:00 UTC, 1,75 zile):
  - ansamblul salvat în `predictions`, consensul din `jurnal_ai`, cotațiile din `inregistrari`;
  - E_net calculat ca în `cost.scor_economic`, piețele inactive scoase;
  - ieșirea la 6 h, pe închidere; costul dus-întors: comision 2 × 5 pb, alunecare 2 × 3 pb, spread la intrare și la ieșire.

| regula | intrări/zi | brut pb | net pb | mediana net | LONG/SHORT | t |
|---|---:|---:|---:|---:|---:|---:|
| Producția (0,35 + consens) | 2,9 | +95 | +66 | −3 | 0/5 | 1,2 |
| Prag 0,18 + ordine E_net | 56,0 | +50 | +19 | −3 | 0/98 | 0,6 |
| Top 2/bară după E_net | 41,7 | +31 | +8 | −60 | 6/67 | 0,2 |
| Aleator 2/bară (control, aceleași piețe) | 42,3 | −20 | −46 | −38 | 36/38 | −1,5 |
| Activitate minimă 5/zi | 4,6 | +232 | +210 | +87 | 3/5 | 1,3 |
| U1 (8/zi, pas 3 h) | 6,9 | +110 | +86 | −28 | 6/6 | 0,6 |

  - Niciun rezultat nu e semnificativ (t ≤ 1,3, o singură mișcare de piață, aproape totul SHORT).
  - Totul e măsurat pe închidere. Ordinea AI dintre piețe vine în proporție de ~80% din saltul bid/ask ([AI] 14:12), deci tabelul de mai sus nu decide nimic. Decid brațele live, cu umbra la mijloc.
  - [AI] a retras „Prag 0,18” la 10:53: pe 8 ferestre nevăzute, 0,15–0,20 pierde 29–35 pb. Brațul rulează totuși, fiindcă l-a cerut Cosmin. Dacă pică, rămâne în registru cu cifra lui.
- Schimbarea, doar în `laborator.py` (tipul „intrare”): 5 brațe U3, fiecare cu cont propriu de 10.000 USD. Toate folosesc parametrii producției înghețați la înregistrare, acoperirea BTC, același model de execuție și umbra la mijloc.
  - „Activitate minimă 5/zi”:
    - regula producției; când nimic nu trece pragul, intră piața lichidă cu E_net maxim;
    - LONG și SHORT alternat; pas 4 h; ieșire la stop sau după 6 h, nu la inversare.
  - „ca producția de acum” (U1): aceeași regulă, dar 8 intrări pe zi, pas 3 h și 25% din risc. E copia lui `engine._intrare_invatare` în laborator.
  - „Prag 0,18 + ordine E_net”: consensul, costurile și ieșirea sunt ale producției.
  - „Top 2/bară după E_net”: fără prag; ieșire la stop sau după 6 h; 25% din risc, ca să încapă 12 poziții în bugetul zilei.
  - Controlul „aleator 2/bară”: aceleași piețe, aceeași mărime și aceeași ieșire; latura la întâmplare (seed 20261207 + bara).
  - Piețe lichide: spread sub 1%, volum 24 h de cel puțin 250k USD, piață activă, E_net cunoscut, fără BTC.
  - Raportul nou `u3` pe braț (și pe Producție), independent de mărime:
    - tranzacții, intrări pe zi, pb pe tranzacție (medie și mediană), LONG și SHORT separat, procentul ieșit pe stop;
    - percentila față de controlul aleator U3 la același număr de tranzacții (bootstrap pe pb).
    - Câmpul `mijloc` (rularea 8) dă aceeași comparație pe mijlocul cotației.
  - Experimentele nu se promovează automat. Nu se schimbă producția, limitele, pozițiile de studiu și celelalte brațe: `test_lab_08` dă aceleași 29 de tranzacții și aceiași bani.
- Verificat pe copia live, la bara de 13:00 UTC: 175 de piețe active, dintre care 66 lichide. Pasul laboratorului durează 0,85 s, clasamentul 0,08 s.
  - Producția și D1: 0 intrări. „Prag 0,18”: 0 intrări (semnalul maxim a fost 0,179).
  - „Activitate 5/zi” și U1: LONG NATGAS, aceeași piață pe care producția a deschis-o ca „învățare” la 13:34 UTC.
  - Top 2: SHORT ETH și XAU (E_net −14 și −16 pb; nicio piață nu are E_net pozitiv). Aleatorul: SHORT APT și STRK.
- Cifra înainte/după:
  - brațele pe fluxul producției care tranzacționează azi: 0 din 7 (0 tranzacții de la pornire) → 5;
  - intrările așteptate pe zi, după studiu: 0 → ~150. Top 2 și aleatorul au ~42 fiecare, „Prag 0,18” până la 56 (limitat de bugetul de risc), activitatea minimă și U1 au 5–8.
  - Registrul: brațele intră singure în `lab_incercari` după prima zi (live:exp_u3_*). Cele 6 reguli din studiu sunt aceleași ipoteze, deci nu le-am trecut de două ori.
- Test: `tests/test_lab_09.py` (7 verificări; pică pe codul vechi, unde brațele U3 lipsesc). În `test_lab_01/03/04/05/06`, numărul brațelor trece de la 18 la 23. Toate suitele trec cu cp1252, inclusiv `test_cont_02`, apărut între timp.
- Încărcată la 16:23 (ora României), după „merge bine” al actualizării [CONT] (7793494bf9ac, 16:21). Starea instalării: mai jos.
- Rularea următoare:
  - primul raport U3 după ~24 h (Top 2 și aleatorul la ~40 de tranzacții fiecare): pb pe tranzacție pe închidere și pe mijloc, percentila față de aleator, LONG/SHORT;
  - apoi U7 (poarta pentru bani reali, statistică, nu calendar).


### Rularea 10 — 8.12, 17:00 (ora României) — U7: poarta pentru bani reali, statistică, cu „cât mai lipsește”
- Verificat rularea 9: instalată la 16:30 (2572872ad2dc), „merge bine” la 16:40. Pe copia de la 17:00, la prima bară după instalare (14:00 UTC), brațele U3 au deschis 6 poziții: „Activitate 5/zi” 1, U1 1, Top 2 2, aleatorul 2, „Prag 0,18” 0 (semnalul maxim e sub 0,18). Brațe pe fluxul producției care tranzacționează: 0 din 7 → 4 din 5. Primul raport U3 cu cifre: după ~24 h.
- Starea găsită: poarta (`engine._gate_real`) avea 5 rânduri:
  - LCB 95% pe blocuri de 7 zile (1.000 de replici); DSR cu N = versiunea creierului (3), nu cu registrul (78 de încercări);
  - nicio dată finală: verificată zilnic, o limită fixă de 95% se deschide din noroc de mai multe ori;
  - nu spunea cât mai lipsește.
- Studiul (simulare, 3.000 de conturi pe 365 de zile, zile dependente AR(1) 0,1, cozi t5, deviația 0,7%/zi, poarta verificată în fiecare zi):

| avantajul adevărat (medie / deviație zilnică) | poarta de azi | poarta nouă (90 z + U7) | U7 fără 90 z (de la ziua 30) |
|---|---:|---:|---:|
| 0 (deschidere din noroc, într-un an) | 5,5% | 0,2% | 0,2% |
| 0,1: deschisă într-un an | 38,1% | 5,6% | 6,1% |
| 0,2: deschisă într-un an | 77,9% | 46,4% | 47,5% |
| 0,3 (Sharpe anual ~5,7): în 90 de zile / într-un an | 60,6% / 94,1% | 14,1% / 87,7% | 24,2% / 88,3% |

  - Fără DSR, numai limita fixă verificată zilnic din ziua 30: 32,6% deschideri din noroc într-un an; cu secvența de încredere: 4,5%.
  - Cu DSR pe 78 de încercări, secvența nu mai schimbă nimic în simulare: DSR e deja mai strict. O păstrez fiindcă DSR folosește o aproximare (s = 1/√T), iar secvența e o garanție formală pentru verificarea zilnică.
- Schimbarea: modulul nou `pariuai/validare_poarta.py`, apelat din `engine._gate_real` (fișier [AI], modificare mică; se notează în AUDIT la încărcare) și din raportul orar al laboratorului (`validare.raport`, pe braț).
  - P1: minimum 30 de zile observate (zile UTC încheiate).
  - P2: LCB 95% pe blocuri de 5 zile (bootstrap staționar, 10.000 de replici).
  - P3: aceeași limită, valabilă la verificarea zilnică: secvența de încredere asimptotică unilaterală (Waudby-Smith et al., Prop. C.1), cu varianța pe termen lung HAC (Ge și Liu, 2026), ρ optim la ziua 90.
  - P4: DSR ≥ 0,95 cu toate încercările din `lab_incercari` (acum 78).
  - P5: o perioadă de creștere și una de scădere a pieței (blocuri de 7 zile, BTC ±2%) trecute cu profit, iar suma pe fiecare tip > 0.
  - „Cât mai lipsește”: pe fiecare condiție, zilele estimate dacă media și deviația de acum se păstrează. Cu +0,8%/zi (deviația 1%) ziua 30; cu +0,4%/zi ziua 92; cu +0,2%/zi ziua 374; cu un avantaj ≤ 0, „nu se deschide la avantajul de acum”. Apare în rândurile porții din dialogul de setări („mai lipsesc ~N zile”), în `poarta_real.cat_mai_lipseste` și, pe fiecare braț, în `validare.brate[*].poarta`.
- Ce NU am schimbat: rândurile protocolului (90 de zile, 620 de tranzacții, MDD < 7%) rămân în poartă. Sarcina orară spune că testul de 90 de zile și 620 de tranzacții „rămâne poarta”, iar U7 cere „nu mai e fixă la 90 de zile”. Am ales varianta fără risc. Dacă Cosmin confirmă U7 întocmai, se scot cele două rânduri „(protocol)” din `_gate_real`; coloana „U7 fără 90 z” din tabel arată efectul. Nu schimbă modul, limitele, deciziile, tranzacțiile sau pozițiile de studiu.
- Pe copia live (contul principal, 2 zile încheiate): media -0,525%/zi, LCB bootstrap -1,523%/zi, secvența -4,98%/zi, N = 78. Lipsesc P1–P5: „la avantajul de acum nu se deschide”. Calculul durează 0,03 s; brațele laboratorului au încă sub 5 zile, deci fără estimare pe braț.
- Test: `tests/test_lab_10.py` (7 verificări; pică pe codul vechi, unde `validare_poarta` lipsește). Pe 600 de conturi fără avantaj, verificate zilnic din ziua 30 până la 365: limita fixă se deschide în 28,3% din cazuri, secvența în 4,3%. Toate cele 49 de suite trec cu cp1252.
- **NU e încărcată.** Garda: [RADAR] a încărcat 882a290b8f61 la 17:41, instalată 17:48, în probă până la 17:58:42. Am așteptat 15 minute (17:43 → 17:58), cât permite regula.
  - Pachetul testat e pe calculator, în afara codului urmărit de supraveghetor: `lab_gata\rularea10\` (`pariuai\engine.py`, `pariuai\validare.py`, `pariuai\validare_poarta.py` nou, `tests\test_lab_10.py` nou). Testat peste `engine.py` (mtime 1796738624815) și `validare.py` (1796735303478).
  - Rularea 11, primul pas: dacă `engine.py` sau `validare.py` s-au schimbat între timp, se reface schimbarea peste versiunea nouă. Apoi toate testele și încărcarea; abia după instalare se bifează U7 și se scrie în AUDIT.
- Rularea următoare: încărcarea U7 (mai sus); apoi primul raport U3 după 24 h (pb pe tranzacție, închidere și mijloc, percentila față de aleator, LONG/SHORT); apoi manifestul înghețat pentru candidatul la testul final (P2).

### Rularea 11 — 9.12, 18:00 (ora României) — U7 gata peste codul nou, NEÎNCĂRCAT: rulează două supraveghetoare

- **Starea la pornire:** aplicația n-a mers între 9.12 ~08:40 și 15:59 UTC (ultima bară a laboratorului 07:00 UTC, ultima intrare în log 08:39). La 15:59:38 UTC un supraveghetor a pornit (versiunea 310ba80e1eca), apoi încă unul la 16:01:41.
  - Al doilea pornește aplicația din 30 în 30 de secunde și ea iese imediat cu codul 3 (uvicorn: pornire eșuată, portul 8765 e deja ținut de prima copie). În log: „cannot schedule new futures after interpreter shutdown” la 16:02:14.
  - La 16:04:44: „a căzut de 5 ori într-o oră, aștept 15 minute”, după care o ia de la capăt.
  - Prima copie merge (antrenează creierul pe tot istoricul de la 16:00:07; scrie în memorie.db la 16:09).
  - Cel mai probabil: pornirea automată cu Windows (fereastra „Pariu AI”, minimizată) plus încă un dublu-click pe Porneste.bat.
  - **Confirmat pe o actualizare reală.** Sesiunea principală a încărcat R1 (`engine.py`, `neuronal.py`, `test_ai_21.py`, 16:10 UTC).
    - Supraveghetorul 1 a instalat-o la 16:24:47 (21e4d04b61c0).
    - Supraveghetorul 2 a rulat aceleași teste de la 16:19:59 și a „instalat-o” la 16:29:49. La 16:30:04 a respins-o („aplicația s-a oprit în primele 10 minute”: propria copie, codul 3) și a revenit la 310ba80e1eca. Asta a anulat R1 pe calculator, deși testele trecuseră.
    - La 16:31:22: încă 5 căderi, apoi pauză până la 16:46.
  - Cosmin anunțat pe telefon la 16:25 UTC: să închidă fereastra cu „cod 3”.
- **De ce n-am încărcat:**
  - Cu două supraveghetoare, codul nou e preluat de amândouă.
  - Al doilea „vede” aplicația sănătoasă (îi răspunde prima copie), apoi copilul lui moare cu codul 3. Urmează „aplicația s-a oprit în primele 10 minute pe codul nou”, revenirea la versiunea veche și ștergerea fișierelor noi, deși testele trec.
  - Regula pentru toate culoarele, până se închide una din ferestre: nu se încarcă nimic.
- **Rularea 10 (U7), refăcută peste codul de acum:**
  - Între timp, `engine.py` s-a schimbat: [AI] C3 (costul execuției în mărime), U1 la 24/zi, rețeaua neuronală. Am pus doar `_gate_real` peste versiunea nouă. `validare.py` e neschimbat (1796735303478), deci pachetul intră ca atare.
  - Nou: verificarea „Limitele de pierdere active (stop zilnic ≤ 3%, stop total ≤ 10%)”. Cosmin le-a scos pe demo (100% / 100%, PLAN „RELUARE”). Poarta doar citește setările: nu le schimbă și nu oprește nimic.
- **Cifra pe copia de acum (memorie.db, 15:59 UTC), poarta veche → nouă:**
  - verificări 5 → 9; LCB 95% „—” (cerea 20 de zile) → −0,858%/zi bootstrap pe blocuri de 5 zile și −3,027%/zi secvența valabilă la verificarea zilnică;
  - DSR cu N = 2 (versiunea creierului) → N = 79 (tot registrul), 0,3%; media −0,513%/zi pe 3 zile încheiate;
  - „cât mai lipsește”: „La avantajul de acum nu se deschide”, lipsesc P1–P5; limitele 100% / 100% → închisă, cu motivul scris.
  - Durata 0,08 s.
- **Teste:** toate cele 55 de suite trec cu cp1252 (pandas 3.0.5). `test_lab_10` trece și cu pandas 2.2.3 (8 verificări, una nouă pentru limite) și pică pe codul vechi (lipsește `validare_poarta`).
- **Pachetul:** `lab_gata\rularea11\` (`pariuai\engine.py`, `pariuai\validare.py`, `pariuai\validare_poarta.py`, `tests\test_lab_10.py`). Înlocuiește `lab_gata\rularea10\`.
  - Testat peste `engine.py` mtime 1796752443482 și `validare.py` 1796735303478.
  - Rularea 12: dacă în `supraveghetor.json` nu mai apar căderi „cod 3” și nici două „Pornit” la rând, re-stage, comparare, toate testele, încărcare. Apoi U7 se bifează în PLAN și intră în AUDIT.
- **Raportul laboratorului:** 17 bare live, 8.12 14:00 → 9.12 07:00 UTC, pe copie. Pb pe tranzacție, după costuri, pe mijlocul cotației; ±IC95 pe blocuri de 6 h.
  - U3, Top 2/bară după E_net: 27 închise, toate SHORT, −22,5 pb (±90,5).
  - U3, aleator 2/bară: 24 închise (9 L / 15 S), +4,0 pb (±53,6). Top 2 față de aleator: −26,5 pb (±105), deci nicio diferență dovedită.
  - U3, „ca producția” (U1): 5 închise, −66,1 pb. „Activitate 5/zi”: 3 închise, −51,2 pb. „Prag 0,18”: 0 tranzacții.
  - Contul principal, învățare: 14 închise, −73,7 pb (LONG −25,3, SHORT −110,0). Peste prag: 5 închise, −152,9 pb.
  - D2, capitalul la 9.12: B04 rezidual 10.122 (+1,2%), B04 brut 10.071, aleator 9.970, B05 9.913, rangul AI 9.764 (−2,4%).
  - D3 (cele trei ferestre): 10.076–10.122. D5 salt: 10.118. D10: după stop 10.116, după volatilitate 10.026 (același coș).
  - D1: 0 tranzacții în toate cele 4 celule, pentru că depinde de intrările peste prag ale producției, care n-au mai venit din 7.12. Așa cum e, D1 nu învață nimic. Propunere pentru o rulare viitoare: D1 pe intrările U1.
  - Registrul: 79 de încercări (AI 14, LAB 65). PBO încă nu se poate calcula: e o singură zi comună.
- **R5 (tranzacții „în minte”), sondaj:** rețeaua top 2 LONG + 2 SHORT pe bară, 6 h, la bid/ask, cu −16 pb (lichide, spread < 1%).
  - Pe 8 bare cu cotație și la ts și la ts + 6 h (32 de tranzacții): rețeaua −221 pb (LONG −315, SHORT −128); ansamblul −89,5 pb; aleatorul, 30 de trageri, −8,4 pb (p5–p95: −57 … +44).
  - Prea puține date pentru o concluzie. R5 se face pe toate barele, cu mijlocul din `lab_mijloc` și `spread_istoric`, după U7.
- **Propunere pentru `run.py` (în afara culoarului; n-am atins fișierul):** supraveghetorul să nu pornească dacă altul e deja viu (un fișier-lacăt cu PID sau portul 8765 care răspunde). În `healthy()`, să verifice și că propriul copil e încă viu, nu doar că portul răspunde. Altfel, o a doua fereastră respinge orice actualizare bună.

### Rularea 12 — 9.12, 19:00 (ora României) — U7 încărcat: poarta pentru bani reali, statistică

- **Verificat rularea 11:** U7 nu era încărcat, pentru că rulau două supraveghetoare. Acum calea e liberă:
  - `run.py` are `_deja_pornita` din 18:37 (nu mai pornește a doua oară);
  - din 16:31 UTC nu mai apare niciun eveniment „cod 3”;
  - trei actualizări la rând au fost instalate și „merg bine” (2dd3be5668c4, b6ad4fa45218, aeef1ed8ab56).
- **Pachetul refăcut peste codul de acum:** `engine.py` s-a schimbat din nou ([AI] R1, prețurile la minut: `_neuronal_minut`, mtime 1796834264679). Am înlocuit doar `_gate_real`; restul fișierului e identic. `validare.py` e neschimbat (1796735303478). Fișiere: `pariuai\engine.py`, `pariuai\validare.py`, `pariuai\validare_poarta.py` (nou), `tests\test_lab_10.py` (nou).
- **Cifra pe copia de acum (memorie.db, 17:00 UTC), poarta veche → nouă:**
  - verificări 5 → 9;
  - LCB 95%: „—” (cerea 20 de zile) → −0,858%/zi (bootstrap pe blocuri de 5 zile) și −3,027%/zi (secvența, valabilă la verificarea zilnică);
  - DSR cu N = 2 → N = 79 (tot registrul): 0,3%;
  - „cât mai lipsește”: „la avantajul de acum (−0,513%/zi, 3 zile) nu se deschide”. Limitele 100% / 100% țin poarta închisă, cu motivul scris;
  - durata: 0,96 s.
- **Teste:** 58 din 58 de suite trec cu cp1252 (pandas 3.0.5). `test_lab_10` are 8 verificări și pică pe codul vechi (lipsește `validare_poarta`).
  - Peste [CONT] `contabilitate_controale.py` și [AI] `neuronal.py`, încărcate între timp, trec din nou `test_lab_10`, `test_cont_01…05` și `test_ai_20/21`.
- **Raportul laboratorului** (copie de la 17:00 UTC; `lab_mijloc`; pb pe tranzacție, pe mijlocul cotației, după costuri):
  - U3 Top 2 după E_net: 36 închise, toate SHORT, −97,3 pb.
  - Aleator 2/bară: 34 închise (13 LONG / 21 SHORT), −71,3 pb.
  - Percentila Top 2 față de aleator, la același număr de tranzacții: 27,5 (bootstrap 5.000), deci nu bate hazardul.
  - Activitate 5/zi: 5 închise, −92,2 pb (percentila 41,9). U1: 5 închise, −66,1 pb (percentila 49,4).
  - Capitalul la 9.12:
    - D5 salt: 10.146;
    - B04 rezidual și coșurile lui (D3 72/48, D4 bază, D5 B07): 10.133;
    - D10 stop: 10.126; B04 brut: 10.086; Top 2 (cu acoperirea BTC): 10.085;
    - D2 aleator: 9.976; Activ 5: 9.898; U3 aleator: 9.882; B05: 9.846; rangul AI: 9.808.
  - **Ce am învățat: 9 din 27 de brațe n-au nicio tranzacție de la pornire.** Sunt: producția, Prag 0,30, Ținere 36 h, Fără acoperire, cele 4 celule D1 și Prag 0,18. Toate așteaptă intrările peste prag ale producției, care n-au mai venit din 7.12. Aceste brațe nu învață nimic.
- **Rularea 13:** verific instalarea U7, apoi mut brațele mute (D1 și variantele de parametri) pe intrările U1, ca să tranzacționeze cu aceeași frecvență ca producția.
- **Încărcat la 17:46:30 UTC**, imediat după „merge bine” eb94a2fde4d5. Fișierele au fost verificate octet cu octet pe calculator.
  - Abia după încărcare am văzut în AUDIT cererea [AI] de la 19:45: „să nu atingă `brain.py` / `engine.py`”, pentru pachetul `ai_gata\rularea21`.
  - Din `engine.py` am schimbat o singură funcție, `_gate_real`, peste aceeași bază (mtime 1796834264679) de la care pornește și pachetul [AI]. La încărcare, [AI] păstrează `_gate_real` din versiunea de acum.
- **Instalat** în b17379ad2473 la 17:55:14 UTC, împreună cu [CONT] `wsfeed.py`. „Merge bine” la 18:05:17. Logul arată bucla orară normală (rețeaua, prețurile la minut, știrile, o intrare de învățare la 17:57). U7 e bifat în PLAN și notat în AUDIT.

### Rularea 13 — 9.12, 20:00 (ora României) — M3: motorul de scenarii virtuale (LONG și SHORT pe fiecare piață și bară)

- **Verificat rularea 12:** U7 instalat (b17379ad2473 la 17:55:14 UTC), „merge bine” la 18:05:17 UTC. Poarta pe copia de la 18:00 UTC dă aceleași cifre: 9 verificări, LCB −0,858%/zi (bootstrap) și −3,027%/zi (secvență), DSR 0,3% cu N = 79, „la avantajul de acum (−0,513%/zi, 3 zile) nu se deschide”, 0,48 s. (U7 a fost bifat în PLAN de rularea 12.)
- **De ce M3 acum:** mandatul „Generația următoare” (19:13) are prioritate. M3 e primul punct [LAB] nebifat. Mutarea brațelor mute pe intrările U1 (anunțată la rularea 12) trece după M8.
- **Schimbarea:** modulul nou `pariuai/experiment_scenarii.py`, apelat o dată pe bară din `laborator.step` (`_scenarii_pas`). Raportul intră în `validare_raport()["scenarii"]`, adică în panou la `laborator.validare.scenarii`.
  - Pe fiecare piață cu cotație și pe fiecare bară, LONG și SHORT, la 1 h, 6 h și 24 h, executate sau nu.
  - Prețul: mijlocul Kraken din `spread_istoric`, la ts și la ts + h, cu aceeași convenție ca `brain._fwd_mijloc`.
  - Costul e cel din laborator: comision 5 pb pe fiecare umplere, alunecare 3 pb, jumătate din spreadul real la intrare și la ieșire. Se adaugă fundingul orar de după decizie (Σ celor h rate).
  - Fără viitor: un scenariu se scrie numai când cotația de la ts + h există. Cotațiile întârziate (aplicația oprită, descărcarea la 6 h) intră la pașii următori (se rescanează 72 h).
  - Două tabele permanente, append-only (INSERT OR IGNORE; nimic nu se șterge), create de aplicație:
    - `lab_scenarii` (ts, piață, h): spreadul la intrare și la ieșire, fundingul, brut pe mijloc, net LONG, net SHORT;
    - `lab_scenarii_decizie` (ts, piață): ansamblul, rangul, rețeaua orară, fiecare voce, latura executată de contul principal în ora barei și dacă a fost învățare. Predicțiile se șterg după 60 de zile; aici rămân.
  - `set_invatare(store, de_la, h)` dă setul de învățare: netul ambelor laturi după costuri plus tot ce știa AI-ul. E pentru ponderi și rețele ([AI]: U8, M5, M7).
  - La prima pornire, umplerea retroactivă începe de la prima bară cu predicții (6.12 19:00 UTC), dar cel mult 14 zile și cel mult 4 zile pe pas.
  - Raportul: scenarii pe zi; pe orizont, costul și „oportunitățile” (cota piețelor și barelor cu o latură pe plus după cost). Pe fiecare semnal: IC pe mijloc și top 2 LONG + ultimele 2 SHORT față de alegerea la întâmplare (LONG și SHORT separat, toate piețele și cele lichide). Plus deciziile executate față de latura opusă și de piețele neexecutate.
- **Cifra înainte/după (copia de la 18:00 UTC, cotații până la 16:00 UTC):**
  - scenarii evaluate și păstrate: 0 → 68.896 (34.448 de rânduri, 61 de bare cu semnale, 6.12 19:00 → 9.12 16:00 UTC);
  - pe zi: 16.950 în ultimele 24 h (orizontul de 24 h nu e încă încheiat pentru ele); complet, ~28.000/zi (195 de piețe × 24 × 3 × 2);
  - contextul deciziei: 13.293 de rânduri;
  - durata: umplerea retroactivă 0,64 s, pasul obișnuit 0,22 s, raportul 0,36 s.
  - Înainte existau doar ferestrele de 24/72 h din `brain.directie_voci`, recalculate la fiecare bară și nepăstrate, plus 154 de tranzacții ale laboratorului pe mijloc (`lab_mijloc`).
- **Ce arată, la 6 h, pe mijloc, după cost (61 de bare; exploratoriu, o singură mișcare de piață):**
  - Costul mediu e 40,4 pb pe dus-întors. Piața a urcat (brut +19,0 pb): net LONG −18,8, net SHORT −62,0.
  - Oportunitățile: 80,8% din perechile piață × bară au o latură pe plus după cost (1 h: 55,6%; 24 h: 87,6%). Loc există; problema e alegerea.
  - Ansamblul: IC pe mijloc −0,074 (t −4,3). Top 2 + ultimele 2 dau −46,5 pb, față de −40,5 la întâmplare (−6,0, t −0,3).
  - Revenirea: IC −0,086 (t −5,3), −51,5 pb față de aleator (t −2,0). Pe mijloc, la 6 h, semnul ei a fost greșit în aceste zile.
  - Rangul AI: −140,0 pb pe tranzacție, −99,9 față de aleator (t −3,0, 34 de bare). Rețeaua orară: IC −0,078, −87,4 față de aleator (15 bare, t −1,4).
  - Contul principal, 24 de execuții (19 de învățare): latura aleasă −72,7 pb, latura opusă +23,1 pb, piețele neexecutate pe aceeași latură −62,3 pb. LONG +3,3 (9), SHORT −118,3 (15).
- **Greșeala evitată (învățat):** vocea „istoric” are aceeași valoare pe zeci de piețe. Cu ordinea alfabetică la egalitate, „top 2” alegea mereu XMR/XRP (LONG) și ALGO/APT (SHORT) și arăta +82,4 pb față de aleator, cu t 7,3. Cu egalitățile rupte la întâmplare (sămânță fixă): +13,0 pb, t 1,5. Orice clasament pe semnal rupe de acum egalitățile la întâmplare.
- **Ce NU schimbă:** nicio decizie, tranzacție, limită, poziție de studiu sau braț. `test_lab_08` dă aceleași 29 de tranzacții și aceiași bani.
- **Test:** `tests/test_lab_11.py`, 7 verificări:
  - formula netului;
  - numărul exact de rânduri, cu o cotație greșită exclusă;
  - pasul e idempotent;
  - fundingul de 6 h;
  - fără viitor;
  - contextul deciziei și execuția;
  - raportul, cu egalitățile rupte la întâmplare;
  - laboratorul rulează M3.
  - Pică pe codul vechi: `ImportError: experiment_scenarii`.
- **Văzut de la [CONT] (20:40), de luat:** în `laborator._close`, pnl-ul pe tranzacție nu conține comisionul de intrare, deci fiecare tranzacție apare cu 5,0 pb mai bună. Numerarul brațelor e corect. Tot de la [CONT]: percentila față de aleator să se calculeze pe selecție, iar mărimea pe stop + cost. Motorul de scenarii include ambele comisioane.
- **Rularea 14:** verific instalarea și creșterea tabelului (≈ 1.170 de scenarii noi pe bară). Apoi M8: conturi virtuale conduse de rețeaua orară și de cea la minut (top 2 LONG + 2 SHORT), cu control aleator și comparator simplu, pe același model de execuție. După aceea, brațele mute (D1 și variantele de parametri) pe intrările U1.
- **Încărcat la 18:59 UTC**, imediat după „merge bine” 651d5cdbdfdd ([CONT], 18:58:37). Fișierele au fost verificate octet cu octet pe calculator.
  - Teste: toate cele 61 de suite trec cu cp1252 (pandas 3.0.5). Peste [CONT] `contabilitate_lab.py` / `web.py` (18:40 UTC) trec din nou `test_cont_07`, `test_lab_11` și `test_radar_05/06`.
  - Pachetul rămâne și în `lab_gata\rularea13\`. **Rularea 14:** nu-l mai încarca; doar verifică instalarea.
  - Pe 2 nuclee, suitele de antrenare (`test_ai_01…15`, `test_v16…19`, `test_audit`) merg de ~10 ori mai repede cu `OMP_NUM_THREADS=1` și 3 în paralel. Cu 16 în paralel, firele se calcă unele pe altele (încărcare 30).


### Rularea 14 — 10.12, 07:00 (ora României) — M8: conturi virtuale conduse de rețeaua orară și de cea la minut

- **Verificat rularea 13 (M3):** instalată în 6b2003b27f6d (19:08:50 UTC), „merge bine” la 19:18:53. Pe copia de la 05:00 UTC: scenarii păstrate 68.896 → 79.292 (rânduri 34.448 → 39.646; 1 h: 15.013, 6 h: 14.048, 24 h: 10.585), contextul deciziei 13.293 → 15.029 de rânduri. Tabelul crește doar după descărcarea cotațiilor Kraken (o dată la ~6 h: ultima la 01:11 UTC), deci ultima bară evaluată e 10.12 00:00; așa e construit, nu e o eroare.
- Între 9.12 19:18 și 10.12 04:54 UTC nu s-a încărcat nimic (nicio rulare a culoarelor). Aplicația a mers (log până la 05:00).
- **De ce M8 acum:** primul punct [LAB] nebifat din mandatul „Generația următoare”. Rețelele rulau doar în umbră (R2 le compară numai pe intrările de învățare); niciun cont nu tranzacționa după ele.
- **Studiu, pe `lab_scenarii` (pe mijloc, după cost; exploratoriu, puține bare):**
  - rețeaua orară, top 2 LONG + ultimele 2 SHORT, 6 h, prezicerea de la bara anterioară (ca live): −76,4 pb/tr. pe 21 de bare, față de −38,5 la întâmplare; la 00/06/12/18 UTC doar 3 bare: −123,2 față de −28,3;
  - rețeaua la minut, 1 h: −83,9 pb/tr. pe 9 bare, față de −26,1 la întâmplare (Δ −57,8, t −1,53); cu prezicerea luată conservator (≤ ts − 5 min): −60,6 față de −26,4 (t −0,77).
  - Nimic dovedit; de aceea brațe live cu control, nu decizii.
- **Schimbarea:** 4 brațe noi în `laborator.py` (grupul M8), fiecare cu cont propriu de 10.000 USD, pe fluxul și modelul de execuție D2 (coș 2 LONG + 2 SHORT din cele 40 de altcoins, greutate invers volatilității, risc pe tranzacție, acoperire BTC, umbra la mijloc):
  - `exp_m8_retea_ora`: rețeaua orară, rebalansare la 00/06/12/18 UTC (orizontul ei e 6 h). Controlul aleator și comparatorul simplu sunt brațele D2 existente (`exp_d2_aleator`, `exp_d2_b04_rez`): aceleași ore, univers, execuție;
  - `exp_m8_retea_minut`: rețeaua la minut, rebalansare în fiecare oră (orizontul ei e 60 min), pe piețele ei (universul D2 ∩ cele ~60 ale rețelei);
  - `exp_m8_aleator_1h` (control aleator) și `exp_m8_b04_1h` (comparator B04 rezidual 24 h, skip 1): aceleași piețe și ore ca rețeaua la minut.
  - Fără viitor: rețeaua orară, cea mai nouă prezicere cu ts' în [ts − 2 h, ts]; la minut, bara de 5 min încheiată cel târziu la închiderea barei (ts + 1 h), din ultimele 30 de minute. O prezicere de după decizie e ignorată (verificat în test).
  - Fără preziceri pentru tot coșul: rebalansarea se sare (nu se închide nimic, nu se alege la întâmplare; plasa de 12 h rămâne).
- **Raportul M8** (`laborator.validare.m8` și `m8` pe fiecare braț din clasament): pb pe tranzacție după TOATE costurile, cu comisionul de intrare inclus (−5 pb față de `lab_tranzactii.ret`, semnalat de [CONT]); pe închidere și pe mijloc; LONG și SHORT separat; față de control și comparator pe aceeași perioadă (de la prima rebalansare a brațului): diferența, t și percentila la același număr de tranzacții; rebalansări făcute și sărite, cost.
- **Cifra înainte/după (copia de la 05:00 UTC):**
  - conturi conduse de rețele: 0 → 2 (plus controlul și comparatorul la 1 h); brațe în laborator 23 → 27 de experimente;
  - preziceri disponibile pentru coș, pe ultimele 13 bare (9.12 16:00 → 10.12 04:00): rețeaua orară 40 din 40 de piețe, cea la minut 34–36 din 40. Pe 9.12 09–14 UTC (aplicația oprită) n-ar fi existat preziceri: acolo brațele ar fi sărit rebalansarea;
  - tranzacții așteptate: rețeaua orară până la ~16/zi, cea la minut și cele două comparații până la ~96/zi fiecare (doar schimbările de țintă). Clasamentul pe bară: 0,3–0,7 s (neschimbat).
- **Ce NU schimbă:** nicio decizie a contului principal, nicio limită, poziție de studiu sau braț existent. `test_lab_01` dă aceleași poziții D2.
- **Test:** `tests/test_lab_12.py`, 9 verificări (brațele, prezicerea din viitor ignorată la ambele rețele, piețele comune la 1 h, riscul și expunerea, rebalansarea orară cu 4 ieșiri, sărirea fără preziceri, raportul cu comisionul de intrare, percentila față de control). Pică pe codul vechi (brațele `exp_m8_*` nu există). `test_lab_01/03/04/05/06`: numărul de experimente 23 → 27.
  - Toate cele 68 de suite trec cu cp1252 (pandas 3.0.5; ~6 minute cu `OMP_WAIT_POLICY=PASSIVE`, 3 în paralel); `test_lab_12` și `test_lab_01` trec și cu pandas 2.2.3.
- **Încărcat la 05:15 UTC**, după „merge bine” 51d0caf18334 (05:12:54), fără nicio actualizare în probă. Fișiere: `pariuai/laborator.py`, `tests/test_lab_12.py` (nou), `tests/test_lab_01/03/04/05/06.py`. Verificate octet cu octet pe calculator.
- **Pentru [RADAR]:** grupul „M8” nu are încă rând de control în `radar_laborator.CONTROL`. Perechile corecte sunt în `laborator.M8_PERECHI`: rețeaua orară → `exp_d2_aleator`, rețeaua la minut și B04 la 1 h → `exp_m8_aleator_1h`.
- **Pentru [CONT]:** în `contabilitate_lab`, brațele relative se compară cu `exp_d2_aleator`. Brațele M8 la 1 h ar trebui comparate cu `exp_m8_aleator_1h` (aceleași piețe și ore).
- **Instalat** în 492d296ec112 la 05:23:38 UTC (toate testele au trecut și pe calculator), „merge bine” la 05:33:41. Logul arată bucla normală după repornire (rețeaua orară la 05:24, prețurile la minut, știrile). Brațele M8 se înregistrează la prima bară nouă (06:00 UTC), care e și oră de rebalansare pentru ambele rețele.
- **Rularea 15:** primele rebalansări M8 (făcute / sărite, tranzacții, raportul `m8`). Apoi brațele mute (D1 și variantele de parametri) pe intrările U1.

### Rularea 15 — 10.12, 08:00 (ora României) — brațele mute intră pe U1: producția, D1 și variantele tranzacționează ca producția

- **Verificat rularea 14 (M8):** instalată în 492d296ec112 (05:23:38 UTC), „merge bine” la 05:33:41. Prima rebalansare la bara 05:00 UTC (procesată la 06:00): toate cele 4 brațe M8 au rebalansat (0 sărite), fiecare cu 4 poziții (2 LONG + 2 SHORT) și acoperire BTC; costul intrării 6,1–7,9 USD pe braț (capital 9.997,2–9.997,8). Nicio tranzacție închisă încă, deci nicio cifră față de control; raportul `m8` o dă după primele ieșiri.
- **De ce acum:** pe copia de la 06:00 UTC, 10 din 32 de brațe n-aveau nicio tranzacție de la pornire, în total 18,7 zile-braț fără nimic: producția, Prag 0,30, Ținere 36 h, cele 4 celule D1, Prag 0,18, Fără acoperire BTC, Stop x1,5. Toate așteptau intrările peste prag (0,35 + consens), care n-au mai venit din 7.12. Producția, între timp, tranzacționează pe intrările de învățare (U1: 24/zi, una pe oră, 25% din risc, ieșire la stop sau după 6 h). Așa, brațul „producție” din laborator nu mai era producția, iar D1 (primul experiment din protocol) nu învăța nimic.
- **Studiu (exploratoriu, pe `lab_scenarii`, mijloc, după costuri):** D1 pe intrările U1 reale ale producției (24 cu cotație la 6 h, 12 la 24 h; 6–10.12):
  - 6 h: neacoperit −42,7 pb (±76,9), acoperit cu beta 336 h −25,2 pb (±59,5); LONG +36,4 (12), SHORT −121,8 (12);
  - 24 h: neacoperit −80,9 (±246,6), acoperit +81,9 (±255,5).
  - Prea puține date pentru orice concluzie; de aceea D1 live pe aceleași intrări.
- **Schimbarea (`laborator.py`):** brațele de pe fluxul producției (nici relative, nici cu o regulă de intrare U3 proprie) fac și intrarea de învățare a producției, cu setările lor:
  - când nicio candidată nu trece pragul, consensul și costurile: cel mult o intrare pe bară, cel mult 24 în 24 h (toate intrările), pe latura cu mai puține intrări de învățare (la egalitate, E_net maximă), piața lichidă (spread < 1%, volum ≥ 250k USD) cu E_net maximă pe acea latură, 25% din riscul laboratorului; ieșire la stop sau după 6 h, fără ieșire la inversare;
  - D1 „ieșire fixă 24 h”: și intrarea de învățare se ține 24 h, cu stopul inițial; „fără acoperire”: fără BTC. Deci D1 (acoperire × ieșire, 2×2) se măsoară acum pe aceleași intrări U1;
  - variantele de parametri fac exact ce ar face producția cu setarea lor: „Stop x1,5” pune stopul de 1,5 ori mai departe, „Ținere 36 h” iese tot după 6 h la U1 (ca în producție);
  - constantele U1 (24 / 1 h / 25%) sunt cele din `engine.py`; testul le compară, ca să nu se despartă;
  - raportul: brațele de pe fluxul producției au `u3` (pb pe tranzacție, LONG/SHORT, percentila față de aleator 2/bară) și `intrari_u1`.
  - Neschimbate: brațele relative (D2–D5, D10, M8) și cele U3 cu regula lor (Top 2, aleator 2, Activitate 5, U1 8/zi): aceiași bani, aceleași poziții (verificat în test, 22 de brațe). Fără poarta R2 a rețelei (e închisă în producție).
- **Cifra înainte/după:** brațe fără nicio tranzacție 10/32 → 0/32 (în test, din prima bară); intrări noi așteptate în laborator: până la ~240/zi (10 brațe × 24). Pe calculator se vede de la prima bară după instalare.
- **Ce NU schimbă:** nicio decizie a contului principal, nicio limită, nicio poziție de studiu; nu taie nicio tranzacție (doar adaugă).
- **Test:** `tests/test_lab_13.py`, 8 verificări (constantele = engine; 10 brațe mute → 24 de intrări U1 în 24 h, 12 LONG / 12 SHORT; ieșirea 6 h vs 24 h; acoperirea pe celulele D1; mărimea și „Stop x1,5”; raportul; peste prag fără U1; 22 de brațe neschimbate). Pică pe codul vechi (`U1_TINTA_ZI` nu există; brațele mute au 0 intrări). `test_lab_09`: prima verificare spune acum că producția, D1 și Prag 0,18 fac intrarea U1 (A11 LONG), nu că stau.
  - Toate cele 73 de suite trec cu cp1252 (pandas 3.0.5); `test_lab_13` și `test_lab_09` trec și cu pandas 2.2.3.
- **Încărcat la 06:24 UTC**, după „merge bine” 2e80c04daef9 (06:23:42), fără nicio actualizare în probă. Fișiere: `pariuai/laborator.py`, `tests/test_lab_13.py` (nou), `tests/test_lab_09.py`. Verificate octet cu octet pe calculator.
- **Pentru [RADAR]/[CONT]:** brațele D1, producția și variantele au de acum tranzacții (U1). În raport, `u3.intrari_u1` arată câte au fost de învățare. Comparația corectă pentru D1 e în interiorul grupului (celulele față de `exp_d1_control`, pe aceleași intrări), iar pentru variante, față de `productie`.
- **Instalat** în 100bf560c1e9 la 06:34:09 UTC (toate testele au trecut și pe calculator), „merge bine” la 06:44:12. Logul arată bucla normală după repornire (universul de 195 de piețe la 06:34, prețurile la minut, rețeaua, știrile). Primele intrări U1 ale celor 10 brațe vin la bara de 07:00 UTC.
- **Rularea 16:** verific instalarea și primele intrări U1 ale celor 10 brațe (`u1_n`, `lab_tranzactii`). Apoi M9 (setul final de test ținut deoparte, folosit o dată pe generație) sau execuția laboratorului la mijloc ± jumătate de spread, ca broker-ul [CONT] V4. Saltul mediu în laborator e +0,3 pb pe tranzacție (±32 pb abatere, 255 de tranzacții), deci câștigul ar fi mai ales mai puțin zgomot.

### Rularea 16 — 10.12, 09:00 (ora României) — prima măsurătoare a protocolului: oportunitățile pereche

- **Verificat rularea 15 (U1 în brațele mute):** instalată în 100bf560c1e9 (06:34:09 UTC), „merge bine” la 06:44:12. La bara 06:00 UTC (procesată la 07:00) toate cele 10 brațe mute au deschis prima intrare U1 (IOTX LONG, 25% din risc). Brațe fără nicio tranzacție sau poziție: 10/32 → 0/32, pe calculator.
- **Ce am încercat întâi și am lăsat:** execuția laboratorului la mijloc ± jumătate de spread (ca broker-ul [CONT] V4). Pe cele 266 de tranzacții cu umbră: saltul mediu +0,1 pb (±31,8), abaterea pe tranzacție 377 → 373 pb, corelația 0,993. Efectul e mic acum; singurul braț cu salt sistematic e rangul AI D2 (−10,8 pb, t −2,1, în defavoarea lui). Rămâne pe listă, nu e cea mai valoroasă schimbare.
- **De ce asta:** protocolul (D, „Citirea rezultatului”) cere două măsurători: întâi oportunitățile pereche, ca să izolezi mecanismul, apoi simularea cu capital. Laboratorul o avea doar pe a doua: fiecare braț față de un braț aleator SEPARAT (alte bare, alte piețe, alt număr). Diferența a două conturi independente poartă tot zgomotul pieței, așa că verdictul vine foarte târziu.
- **Studiu (copia de la 07:01 UTC):** 431 de intrări ale brațelor în 30 de zile, 291 cu geamăn M3 maturat (6 h până la 9.12 19:00 UTC). U3 Top 2 față de aleator:
  - metoda de acum (U3 Top 2 − U3 aleator, conturi separate): Δ −9,4 ± 42,9 pb (56 + 56 de tranzacții);
  - pe aceeași bară, piața și latura la întâmplare: +8,5 ± 24,1 pb; selecția pe aceeași latură: +6,8 ± 15,1 pb (46 de intrări, 23 de bare).
  - Intrări necesare pentru un verdict la 20 pb (putere 80%): 1.591 → 415 (față de aleator) / 162 (selecția). La ritmul brațului (33,6/zi): 47,4 → 10,2 / 4,8 zile.
  - La fel pe U3 U1: 116 → 40,6 zile; pe Activitate 5/zi: 454 → 89 de zile.
  - La coșurile D2 (4 poziții pe bară, puține bare), câștigul nu se vede încă. Până acum universul lor e aproximat; de acum se înregistrează.
- **Schimbarea:** modulul nou `pariuai/validare_oportunitati.py` și apelul lui din `laborator.step`, o dată pe bară (0,11 s pe copia live):
  - fiecare intrare a fiecărui braț (închisă sau încă deschisă) primește geamănul din `lab_scenarii`: aceeași piață, bară și latură, pe mijloc, după toate costurile, la orizontul brațului, fără stop. Orizontul e 1 h pentru M8 la 1 h, 24 h pentru D1 cu ieșire fixă 24 h, 6 h în rest;
  - comparația se face cu aleatorul de pe ACEEAȘI bară, din universul în care brațul avea voie să aleagă. Selecția = geamănul − media universului pe aceeași latură; „față de aleator” = geamănul − media pe ambele laturi;
  - eroarea standard e grupată pe bară. Percentila vine din 200–1.000 de alegeri aleatoare (piață și latură) din aceleași bare și universuri. LONG și SHORT sunt separate. Raportul arată și câte intrări, respectiv zile, mai trebuie pentru un verdict la 20 pb;
  - universurile fiecărei bare se scriu în tabelul nou `lab_univers` (append-only): „lichid” (fluxul producției și U3: spread < 1%, volum ≥ 250k USD, E_net cunoscut, fără BTC), „d2” (cele 40 de altcoins) și „1m” (piețele rețelei la minut). Barele de dinainte se marchează „univers aproximat” (spread < 1% din scenarii);
  - fără viitor: o intrare al cărei scenariu n-a sosit încă e „în așteptare” și nu intră în cifre;
  - unde se vede: `oportunitati` pe fiecare braț din clasament și `laborator.validare.oportunitati`.
- **Ce NU schimbă:** nicio decizie, tranzacție, mărime sau limită; nicio poziție de studiu. E doar citire (verificat în test: numerarul brațelor e același). A doua măsurătoare (conturile cu capital, promovarea) rămâne cum era.
- **Test:** `tests/test_lab_14.py`, 4 verificări:
  - orizontul și universul pe braț;
  - selecția exactă (+45 / −45 pb), „față de aleator” +60, percentila 100 / 0, SE grupată pe bară egală cu calculul de mână și intrarea din viitor „în așteptare”;
  - universul înregistrat schimbă baza, iar fără el universul e aproximat și marcat;
  - în laborator: universurile pe fiecare bară și raportul ajuns în clasament și în validare.
  - Pică pe codul vechi (modulul și tabelul nu există). Toate cele 78 de suite trec cu cp1252, pe codul unit cu [RADAR] de la 07:05 UTC (`radar_marime.py`, `radar_tranzactii.py`, `web.py`, `index.html`, `test_radar_10`). `test_lab_14` trece și cu pandas 2.2.3.
- **Pentru [RADAR]:** în cardul laboratorului, pe fiecare braț, se poate arăta `oportunitati`: `fata_aleator_pb ± fata_aleator_se`, `percentila_aleator`, `selectie_pb`, `zile_pt_verdict`, `in_asteptare`, `univers_aproximat`. Sunt mai precise decât diferența dintre două conturi.
- **Pentru [CONT]:** e o măsură complementară selecției din `contabilitate_lab` (acolo factorul e β × BTC; aici e media universului pe aceeași bară, deci fără β estimat).
- **Încărcat la 07:27 UTC**, după „merge bine” 5bd91e88aef3 (07:26:43), fără nicio actualizare în probă. Fișierele: `pariuai/validare_oportunitati.py` (nou), `pariuai/laborator.py`, `tests/test_lab_14.py` (nou). Pe calculator sunt identice octet cu octet.
- **Instalat** în 69e4f2d2bead la 07:38:56 UTC: toate testele au trecut și pe calculator. Tabelul `lab_univers` a fost creat la repornire. Logul arată bucla normală (195 de piețe, prețurile la minut, rețeaua, știrile), fără avertismente. La 07:50:51 a venit peste ea o altă actualizare, aa3f9a47f541, care conține și codul meu. Aceasta a trecut testele și e în probă până la 08:00:51. Prima rulare live a raportului e la bara de 08:00 UTC.
- **Rularea 17:** verific primele universuri înregistrate (`lab_univers`: lichid / d2 / 1m pe fiecare bară) și raportul `oportunitati` pe cele 10 brațe U1 (primele geamăne maturează după descărcarea cotațiilor Kraken). Apoi execuția laboratorului la mijloc sau M9 (manifestul înghețat și testul final, folosit o dată pe generație).


### Rularea 17 — 10.12, 10:00 (ora României) — K0: fotografia deciziei se scrie la bara ei

- **Verificat rularea 16 (oportunitățile pereche):** instalată în 69e4f2d2bead (07:38:56 UTC). Peste ea a venit aa3f9a47f541 (07:50:51), care conține și codul meu și a primit „merge bine” la 08:00:54. Pe copia de la 08:00 UTC, bara 07:00 are primele 3 universuri înregistrate (`lab_univers`: lichid, d2, 1m). Raportul pe copie: 454 de intrări în 7 zile. U3 Top 2 față de aleatorul de pe aceeași bară: +24,8 ± 21,8 pb (percentila 80,9; 10,4 zile până la verdict). Brațele U1 au câte 2 intrări în așteptare.
- **Învățat (rularea 16):** controlul aleator U3 (`exp_u3_aleator2`) iese și el +39,1 ± 24,6 pb „față de aleator” (percentila 91,6). Un braț aleator ar trebui să dea ~0, deci +39 pb e distorsiunea universului aproximat: înainte de 10.12 07:00, universul era „spread < 1%” din scenarii, fără filtrul de volum ≥ 250k, așa că intrau și piețe nelichide, care trag media în jos. Pe barele vechi, citirea corectă e brațul minus controlul aleator: Top 2 − aleator = −14,3 pb. De la bara 07:00, universul e cel înregistrat și distorsiunea dispare.
- **De ce K0 acum:** punctul URGENT [LAB] din PLAN (compania, 10.12). `lab_scenarii_decizie` primea bara ts abia când sosea cotația Kraken de la ts + 1 h, iar cotațiile se descarcă o dată la ~6 h. Compania (`company/orchestration.ciclu`) și rețeaua de levier (`levier._bare_de_scris`) pornesc de la acest tabel, deci decideau pe bare vechi.
- **Cifra înainte (40 de bare cu motor, din 8.12 10:00 până în 10.12 07:00, după jurnalul descărcărilor):** la pasul fiecărei bare, fotografia era în urmă în medie cu 4,1 bare (mediana 4, maximum 10); în 67,5% din ore, cu peste 2 bare. La 07:50 UTC (PLAN): ultima bară era 00:00.
- **Schimbarea (`pariuai/experiment_scenarii.py`, apelată din `laborator._scenarii_pas(ts)`):**
  - `fotografie(store, ts_bara)`: la pasul barei ts, un rând pentru fiecare piață acoperită de motorul de scenarii (cotație Kraken validă în ultimele 72 h) care are predicție sau înregistrare la bară. Conține vocile, ansamblul, rangul și rețeaua dacă există deja. Se scriu și barele cu predicții din ultimele 24 h rămase fără fotografie. INSERT OR IGNORE: o fotografie scrisă nu se mai schimbă;
  - ce nu se știa la bară rămâne NULL: mid0 (cotația Kraken a barei), rețeaua orară (scrisă în firul ei, mai târziu) și execuția. `completeaza()` le umple o singură dată, când devin cunoscute (UPDATE doar unde e NULL; nimic scris nu se suprascrie);
  - **greșeală găsită și reparată:** execuția barei ts se lua din tranzacțiile deschise în [ts, ts + 1 h). Acolo sunt deciziile barei ANTERIOARE: decizia barei ts se ia la închiderea lumânării, la ts + 1 h. Dovada: prețul de intrare al tranzacțiilor din primul minut al orei (RAY 00:00:17, IOTX 05:00:13) e închiderea barei anterioare. Acum execuția = [ts + 1 h, ts + 2 h), inclusiv deciziile forțate de știri din ora aceea, și se scrie după ce ora se încheie;
  - rândurile vechi nu se rescriu. `set_invatare` (deci raportul M3 și setul de învățare [AI]) recalculează execuția din `trades` la citire, pe bara corectă;
  - raportul M3 are acum `fotografie`: ultima bară, ultima bară a motorului, câte bare în urmă și ce câmpuri mai așteaptă;
  - **compania** (`company/orchestration._decizii`, modificare mică în afara culoarului, notată în AUDIT): când cotația Kraken a barei n-a sosit încă, spreadul vine din `inregistrari` (spreadul înregistrat la decizie, pe aceeași bară). Fără asta, compania ar fi procesat bara imediat cu 0 piețe eligibile și n-ar mai fi revenit la ea (o bară se procesează o singură dată). Pe 15.205 perechi, cele două spreaduri au corelația 0,85 și raportul median 1,00; pragul de 1% dă aceeași eligibilitate în 96% din cazuri.
- **Cifra după, pe copia de la 08:00 UTC (TESTAT PE REPLAY REAL):**
  - fotografia în urmă: 1 bară → 0 (bara 07:00 scrisă la pasul ei, 193 de rânduri, pasul 0,31 s);
  - reluarea barelor 04–06 ca la bară dă aceleași valori cu cele scrise de codul vechi ore mai târziu: 577/577 rânduri identice pe mid0, ansamblu, rang, rețea și voci, plus 2 rânduri OPENAIX (acoperită de Kraken, fără scenariu la bara aceea); completarea durează 0,05 s;
  - compania, pe bara 07:00 fără cotația Kraken: 170 de piețe eligibile și 38 de idei, identic cu situația în care cotația există. Cu codul vechi al companiei: 0 eligibile, 0 idei;
  - **raportul M3, „contul principal” (exploratoriu, 37 de tranzacții):**
    - cu execuția pusă greșit: latura aleasă −39,5 pb, latura opusă −11,8 pb (părea că opusul era mai bun);
    - pe bara deciziei: latura aleasă +7,2 pb, latura opusă −67,0 pb, piețele neexecutate pe aceeași latură −32,5 pb; LONG +48,8 (16), SHORT −24,6 (21);
    - concluzia din rularea 13 („latura opusă dădea +23,1”) venea din decalajul de o bară, nu din decizie.
- **Ce NU schimbă:** nicio decizie, tranzacție, mărime, limită sau poziție de studiu. Nu se șterge și nu se rescrie nimic: se completează doar câmpurile NULL ale rândurilor noi.
- **Test:** `tests/test_lab_15.py`, 5 verificări:
  - la pasul barei, ultima bară a fotografiei = ultima bară decisă de motor; testul pică dacă e în urmă cu peste 2 bare;
  - în fotografie intră doar ce se știa la bară: piețele acoperite de Kraken, nimic de după bară;
  - completarea se face o singură dată, iar vocile nu se rescriu;
  - execuția e pe bara deciziei (inclusiv o decizie forțată de știri), iar setul de învățare citește corect și rândurile vechi;
  - compania procesează bara imediat, cu piețe eligibile.
  - Pică pe codul vechi: „fotografia deciziei e cu 8 bare în urmă față de motor”. `test_lab_11`: execuția tranzacției de test e acum pe bara T0 + 4 h (bara deciziei), nu pe T0 + 5 h.
  - Toate cele 82 de suite trec cu cp1252 (pandas 3.0.5), pe codul unit cu [CONT] de la 08:01 UTC (`contabilitate_schema.py`, `test_cont_09`).
- **Pentru [AI]:**
  - rețeaua de levier primește acum bara la ~1 h după decizie, nu la 1–10 h. La pasul ei, `retea` poate fi încă NULL pe bara cea mai nouă (o completează pasul următor al laboratorului); `levier.trasaturi` o face 0.
  - `levier._date` citește `exec_latura` direct din tabel; pe rândurile de dinainte de 10.12 08:00 UTC, execuția e pe bara următoare. `set_invatare` o dă corect.
- **Pentru [CONT]:** în `contabilitate_schema.py`, `lab_scenarii_decizie`:
  - regimul devine „adaugă (OR IGNORE) + completează o singură dată (mid0, retea, exec_*)”;
  - `exec_latura` = latura executată pe bara deciziei, adică tranzacțiile din [ts + 1 h, ts + 2 h); NULL = ora încă deschisă.
- **Pentru [RADAR]:** `laborator.validare.scenarii.fotografie.in_urma_bare` poate fi un beculeț: verde la 0–1, roșu peste 2.
- **Încărcat la 08:23:28 UTC**, după „merge bine” 2ba50574dcbc ([CONT], 08:21:52), fără nicio actualizare în probă. Fișiere: `pariuai/experiment_scenarii.py`, `pariuai/laborator.py`, `pariuai/company/orchestration.py`, `tests/test_lab_15.py` (nou), `tests/test_lab_11.py`. Pe calculator sunt identice octet cu octet. `test_lab_15`, `test_lab_11` și `test_comp_01` trec și cu pandas 2.2.3.
- **Instalat** în a0092f29c8ef la 08:34:23 UTC (toate testele au trecut și pe calculator), „merge bine” la 08:44:26. Logul arată bucla normală după repornire: 195 de piețe la 08:34, intrarea de învățare RAY, prețurile la minut, rețeaua. Înainte, între 08:22 și 08:24, Kraken a răspuns 503 la tickere (de la bursă, trecător). Prima fotografie scrisă la bară vine la pasul barei 08:00 UTC (la 09:00), împreună cu bara 07:00, care fusese procesată înainte de instalare.
- **Rularea 18:** verific instalarea și cifra pe calculator: `fotografie.in_urma_bare` = 0 la fiecare bară, compania procesează bara în ≤ 1 h cu piețe eligibile, iar câmpurile NULL se completează. Apoi K3: registrul încercărilor al companiei și versiunile etichetei și ale modelului (§1.5), sau M12 (b), brațul „Rețea de levier”.


### Rularea 18 — 10.12, 11:00 (ora României) — M12 (b): brațul „Rețea de levier” pe aceleași intrări ca producția (GATA, NEÎNCĂRCAT)

- **Verificat rularea 17 (K0):** instalată în a0092f29c8ef (08:34:23 UTC), „merge bine” la 08:44:26. Peste ea au venit dd2f7f3d5c99 („merge bine” 09:06:27) și ede3289d4448 (09:28:40), ambele cu codul meu.
  - Pe copia de la 09:05 UTC: bara 08:00 e scrisă la pasul ei (193 de rânduri; mid0, rețeaua și execuția rămân NULL până se află), iar bara 07:00 e completată (mid0 193/193).
  - Fotografia e în urmă cu 0 bare pe calculator (înainte: 4,1 bare în medie, 8 bare la 07:50).
  - Compania: ultimul ciclu (08:12) e încă pe bara 06:00, pentru că rulează o dată pe oră, socotit de la pornire. Ciclul următor prinde 07:00 și 08:00; verific la rularea 19.
- **De ce M12 (b):** e cererea lui Cosmin (10.12 08:28) și propunerea [AI] de la 09:30 din „Propuneri”. Pasul (a) e o umbră pe scenarii și nu arată ce face mărimea într-un cont cu stopuri, plafoane și levier.
- **Studiu (copia de la 09:00 UTC, `levier_umbra`):** 5.546 de multiplicatori pe 17 bare (9.12 14:00 → 10.12 06:00); m > 0 la 36%, mediana 0.
  - Pe 3.806 multiplicatori verificați, net/risc: −0,246 R cu m = 1, −0,002 R cu rețeaua. Creșterea log pe tranzacție: −25,1 pb fix, −0,9 pb rețea, −23,0 pb aleator (percentila 100).
  - LONG: rețeaua intră doar în 11% din cazuri și nu câștigă nimic (−0,335 → −0,334 R). Tot avantajul vine din SHORT (intră în 59,5%, −0,157 → +0,054 R), deci e un pariu pe direcția unei piețe care a scăzut.
  - 17 bare înseamnă ~3 ferestre independente de 6 h, deci rezultatul e exploratoriu. Pe cele 9 scenarii executate de contul principal, rețeaua dă −0,095 R, față de +0,084 R la fix.
  - Pe brațele U3 cu m există doar 22 de tranzacții: prea puține pentru o concluzie.
- **Schimbarea (gata, testată, NEÎNCĂRCATĂ):** modul nou `pariuai/experiment_levier.py` și tipul de braț „oglindă” în `laborator.py`:
  - trei brațe noi, fiecare cu cont de 10.000 USD: `exp_m12_levier` (mărimea × m), `exp_m12_fix` (× 1) și `exp_m12_aleator` (× un m tras din multiplicatorii aceleiași bare);
  - copiază intrările și ieșirile brațului „productie” de la aceeași bară: piața, latura, prețul de intrare, stopul, prețul și motivul de ieșire (ieșirile se iau din `_close`). Rulează după toate celelalte brațe;
  - mărimea = fracțiunea din capital a sursei × m. Plafoane: riscul pe tranzacție din setări (1%), bugetul zilei și al stopului total, levierul global. Contul are propriile stopuri (zilnic și total), funding, acoperire BTC și umbră la mijloc;
  - m se calculează la bara deciziei, din fotografia K0 a barei și modelul salvat `levier.pkl` (antrenat doar pe rezultate cunoscute înainte), cu aceleași trăsături ca umbra (`levier._date` + `trasaturi`). Durează 0,2–0,4 s, o dată pe bară și doar când sursa deschide o poziție;
  - la m = 0, intrarea se sare și se numără („m0”). Fără m (model lipsă, piață fără scenariu, spread ≥ 1%), toate cele trei brațe intră cu × 1, marcat „fără m”;
  - fiecare intrare, inclusiv cele sărite, se scrie în tabelul nou `lab_levier` (append-only);
  - raportul (`laborator.validare.m12` și `m12` pe braț în clasament) arată: intrări, deschise și închise, sărite, fără m, m mediu, P&L, LONG și SHORT, scăderea maximă orară;
  - perechea pe aceleași intrări: diferența în USD (medie ± SE grupată pe bară), net/risc Σm·R/Σm față de fix (R = pnl / risc, din brațul fix), LONG și SHORT, percentila între 500 de permutări ale lui m.
- **Cifra înainte/după:**
  - brațe care măsoară într-un cont mărimea dată de rețeaua de levier: 0 → 3 (rețea, fix și aleator, pe aceleași intrări);
  - pe copia reală, la barele 06:00–08:00: m calculat în 0,19–0,38 s, 344 de scenarii pe bară;
  - față de umbra scrisă mai târziu pentru bara 06:00, cu un model mai nou: corelația 0,945; aceeași decizie „intră / nu intră” în 94,5% din cazuri;
  - intrările producției de la 06:00–08:00 ar fi primit: IOTX LONG fără m (× 1), ETH SHORT m = 3, XRP SHORT m = 0 (sărită).
- **Ce NU schimbă:** nicio decizie, tranzacție, mărime sau limită a contului principal; brațele existente rămân neschimbate (toate testele lor trec). Nu taie nicio tranzacție: adaugă trei conturi. Brațele „experiment” nu intră în trierea pentru promovare; registrul încercărilor le preia singur.
- **Test:** `tests/test_lab_16.py`, 7 verificări:
  - brațele există;
  - aceleași intrări și ieșiri ca producția, cu randamentul pe tranzacție identic;
  - mărimea: × 0,5 și × 2 față de brațul fix, m = 0 sărită, fără m → × 1, aleatorul trage doar m ale aceleiași bare;
  - brațul fix are aceeași fracțiune din capital ca producția; acoperirea BTC;
  - raportul, verificat cu un calcul de mână;
  - plafonul de 1% la m = 3;
  - multiplicatorii sunt identici cu cei ai pipeline-ului `levier`, iar prețurile și fotografiile de după bară nu-i schimbă.
  - Pică pe codul vechi (modulul lipsește). În `test_lab_01/03/04/05/06`, numărul de experimente trece de la 27 la 30.
  - Toate cele 88 de suite trec cu cp1252 (pandas 3.0.5), pe codul unit cu [RADAR] ede3289d4448 și cu c80cccfd5758 (compania: `academy*.py`, `baseline.py`, `engine.py`, `web.py`, `index.html`, `test_comp_02`). `test_lab_16` trece și cu pandas 2.2.3.
- **În afara culoarului (la încărcare):** `contabilitate_schema.TABELE` primește `lab_levier`, altfel controlul C11 l-ar arăta ca tabel nedocumentat. C11 rulat pe copie: 0 excepții. `SCHEMA_DATE.md` nu e regenerat, pentru că e deja în urmă cu `comp_candidati*`; îl regenerează [CONT].
- **Neîncărcat:** garda a fost ocupată toată fereastra de 15 minute: „Cod nou detectat” c80cccfd5758 la 09:29:56 UTC, instalat la 09:41:23, în probă până la 09:51:23.
  - Fișierele gata sunt în `lab_gata\rularea18\`: `pariuai\laborator.py`, `pariuai\experiment_levier.py` (nou), `pariuai\contabilitate_schema.py`, `tests\test_lab_16.py` (nou), `tests\test_lab_01/03/04/05/06.py`.
  - Au fost făcute peste aceste versiuni: `laborator.py` mtime 1796891008521, `contabilitate_schema.py` 1796892304864, `test_lab_0x` 1796879680…681253.
- **Rularea 19:** întâi încarc M12 (b). Dacă originalele au alt mtime, refac schimbarea peste versiunea nouă și rulez din nou toate testele. Apoi verific instalarea, primele intrări în `lab_levier` și ciclul companiei pe barele 07:00 și 08:00.
- **Pentru [RADAR]:** după instalare, cardul laboratorului poate arăta `validare.m12.pereche`: `toate.retea_r` față de `toate.fix_r`, `dif_pe_intrare_usd ± dif_se_usd`, `percentila_permutari`, LONG și SHORT, plus `brate.exp_m12_levier.sarite_retea`.
- **Pentru [AI]:** brațul folosește `levier.pkl` așa cum e salvat (rețeaua și sigma2). Dacă se schimbă `INTRARI`, `multiplicator` sau formatul fișierului, `experiment_levier.multiplicatori` dă {} și brațele trec pe × 1 („fără m”), fără eroare.
- **Pentru [CONT]:** tabelul nou `lab_levier` (append-only; descris în `TABELE`) și trei brațe noi în `lab_tranzactii` și `lab_capital`, cu aceleași formule ca restul laboratorului (umplerea, comisionul și fundingul sunt identice cu ale producției din laborator, doar unitățile diferă).


### Rularea 19 — 10.12, 12:00 (ora României) — M12 (b) încărcat; K3 (A4): compania v1 nu mai închide bara la primele rezultate

- **Rularea 18 (M12 b) încărcată acum:** originalele aveau același mtime, deci n-a fost nimic de refăcut. Codul era neschimbat de la c80cccfd5758, pe care fuseseră rulate testele. Am încărcat la 10:01 UTC, după „merge bine” c80cccfd5758 (09:51:27), fără nicio actualizare în probă. În cloud, pe starea încărcată, trec toate cele 89 de suite (cp1252, pandas 3.0.5). Supraveghetorul: „Cod nou detectat 8f883f87b230” la 10:01:02, instalat la 10:17:57 cu toate testele trecute pe calculator, în probă până la 10:27:57. Primele intrări în `lab_levier` vin la bara de 10:00 UTC (procesată la 11:00).
- **De ce K3 acum:** e punctul A4 [LAB] din secțiunea ACADEMIA a PLAN-ului, care are prioritate. `orchestration._evalueaza` închidea bara (`evaluat_la`) la primele etichete găsite la ts + 7 h. Etichetele vin însă la descărcarea Kraken (~6 h), iar ciclul rulează orar. O etichetă care lipsea atunci se pierdea definitiv: poziția rămânea fără rezultat, iar generația și aleatorul se calculau pe universul micșorat.
- **Studiu (copia de la 10:01 UTC):** 86 de bare, 79 evaluate, 325 de poziții aprobate, toate cu rezultat. Azi nu lipsește nimic, pentru că primul ciclu pe stație a reluat istoricul când etichetele sosiseră deja. De acum, ciclul merge în timp real.
- **Reluare oră cu oră pe copia reală:** la fiecare bară cu poziții (46), eticheta primei poziții aprobate sosește cu 6 h întârziere:
  - codul vechi: **46 din 46 de bare închise greșit**. Din netul companiei lipsesc în medie 20,3 pb pe bară, în modul (Σ +272,4 pb); netul mediu pe bară trece de la −23,06 la −26,51 pb. Generația și aleatorul se schimbă și ele în 46 de bare;
  - codul nou: **75 din 75 de bare complete identice cu reluarea fără întârziere** (net, generație, aleator, p). Patru bare rămân „partial”, pentru că eticheta lor vine după ora copiei. Nicio poziție omisă;
  - fără întârziere, codul nou dă exact cifrele vechi pe toate cele 79 de bare (net, generație, aleator, p), deci nu e nicio regresie.
- **Schimbarea (`pariuai/company/orchestration.py`, compania v1):**
  - `comp_manifest`: se scrie la T și cuprinde universul companiei (piața, biroul, spreadul și ansamblul cunoscute la T, „eligibil”). Pozițiile și ponderile sunt deja în `comp_portofoliu`;
  - `comp_maturizare`: stările pending / partial / complete / expired_missing, după regula `academy.scoreaza` (48 h). `evaluat_la` se scrie numai la starea finală; „partial” înseamnă cifre provizorii. „Complete” = toate pozițiile aprobate și cele 4 alegeri ale generației au etichetă;
  - generația și aleatorul se calculează pe universul din manifest, nu pe etichetele sosite. Ordinea și seed-ul sunt cele de dinainte, deci tragerile sunt aceleași;
  - eticheta întârziată intră o singură dată (`realizat_pb` se scrie doar unde e NULL), iar o bară finală nu se mai rescrie;
  - migrarea: barele închise de regula veche devin „complete” dacă toate pozițiile au rezultat (79/79 pe copie) și se redeschid în caz contrar (0 pe copie). Barele vechi nu au manifest la T; universul lor e reconstituit din fotografia deciziei;
  - `orchestration.raport()["maturizare"]`: stările, etichetele întârziate care au intrat, pozițiile fără etichetă la final, câte bare au manifest la T și câte reconstituit.
- **Pe copia reală, cu codul nou:** primul ciclu durează 0,52 s (cu migrarea), următorul 0,03 s. Barele 02:00 și 03:00 sunt „pending”: cotațiile Kraken pentru ele încă nu s-au descărcat. Bara 09:00 are manifest la T: 191 de piețe, 170 eligibile.
- **Ce NU schimbă:** nicio decizie, tranzacție, mărime, limită sau poziție de studiu. Compania rămâne în umbră, iar v2 (candidatul [AI]) e neschimbat.
- **Test:** `tests/test_lab_17.py`, 4 verificări:
  - ADA întârziată (+2,05 pb în portofoliu): „partial” la T + 7 h, apoi „complete” cu +2,05 pb la sosire; intră o singură dată, chiar dacă scenariul s-ar schimba după aceea;
  - „expired_missing” după 48 h, iar bara fără nicio etichetă se închide fără rezultat;
  - în `ciclu`, manifestul la T pe fiecare bară (eligibile = `n_eligibile`), toate barele „complete”, idempotent;
  - migrarea barelor vechi.
  - Pică pe codul vechi: „bara s-a închis la primele rezultate (evaluat_la = …), fără eticheta ADA”. Toate cele 90 de suite trec cu cp1252 (pandas 3.0.5).
- **În afara culoarului:** în `contabilitate_schema.TABELE` am adăugat cele 2 tabele noi, pentru controlul C11. Pe copia reluată, C11 nu dă nicio excepție pe `comp_*`. Rămân 9 tabele `acad_*` nedocumentate, venite de la sesiunea principală; le preia [CONT].
- **Pentru [AI]:** `_evalueaza_v2` (candidatul v2) are aceeași slăbiciune: închide bara la primele etichete. Poate folosi aceeași regulă: `_manifest(con, ts)` și starea din `comp_maturizare`, sau un tabel al lui.
- **Pentru [RADAR]:** `orchestration.raport()["maturizare"]` poate deveni un beculeț: verde fără bare `partial` mai vechi de 13 h și fără `pozitii_fara_eticheta_la_final`, roșu altfel.
- **Încărcat la 10:28:20 UTC**, după „merge bine” 8f883f87b230 (M12 b, 10:28:01), fără nicio actualizare în probă. Fișiere: `pariuai/company/orchestration.py`, `pariuai/contabilitate_schema.py`, `tests/test_lab_17.py` (nou). Pe calculator sunt identice octet cu octet.
- **Instalat** în 3f5d218640fa la 10:41:35 UTC: toate testele au trecut și pe calculator, „merge bine” la 10:51:39. Pe copia de la 10:47 UTC:
  - `comp_maturizare` dă 79 de bare „complete” (vechi) și 2 „pending” (02:00, 03:00), exact ca reluarea din cloud;
  - logul arată bucla normală, fără erori (195 de piețe, prețurile la minut, rețelele);
  - `comp_manifest` și `lab_levier` sunt încă goale. Prima bară după instalare e 10:00 UTC, procesată la 11:00.
- **Rularea 20:**
  - verific instalarea K3 și pe calculator: `comp_manifest` la fiecare bară nouă, stările din `comp_maturizare` și barele 02:00–09:00 trecute din „pending” în „complete” după descărcarea Kraken;
  - verific primele intrări M12 în `lab_levier` și `validare.m12`;
  - apoi A3 (examen-2: martori separați, interval sigilat, costuri 1,5× / 2×, intervale pe blocuri de zile).



### Rularea 20 — 10.12, 13:00 (ora României) — A3: examenul 2 al academiei (martori separați, sigiliu, costuri adverse, blocuri de zile)

- **Verificat rularea 19 (K3) și rularea 18 (M12 b), pe copia de la 11:00 UTC:**
  - K3: `comp_maturizare` = 79 de bare „complete” (vechi) + 2 „pending” (02:00, 03:00, reconstituite), exact ca reluarea din cloud. `comp_manifest` e încă gol: compania rulează o dată pe oră de la pornire, ultimul ciclu (10:18) a procesat bara 09:00, iar după instalare (10:41) ciclul de la 10:42 a făcut doar migrarea. Primul manifest la T vine cu bara 10:00, la ciclul de ~11:42 UTC.
  - M12 (b): primele intrări în `lab_levier`, la bara 10:00 UTC (NVDAX SHORT, copiată de la producție): rețeaua m = 1,47 (450 USD noțional, risc 18,4 USD), fix m = 1 (306 USD, 12,5 USD), aleator m = 0 (sărită, „m0”). Brațele lucrează ca în test.
  - Peste ele: 5fc31708e900 (sesiunea principală, coordonatorul de birou A1) instalat la 11:04:30; „Cod nou detectat” b86773164765 la 11:05:01.
- **De ce A3 acum:** primul punct [LAB] nebifat din ACADEMIA (prioritate peste tot). Examenul 1 compară candidatul numai cu regula fixă a rolului, pe zile i.i.d., cu Bonferroni, fără sigiliu și fără costuri adverse. Un candidat „peste martor” poate pierde bani, poate alege mai prost decât o alegere la întâmplare sau poate trăi doar din costurile mici ale eșantionului.
- **Schimbarea:** modul nou `pariuai/validare_examen.py` (versiunea `examen-2`, reguli înghețate în `REGULI_2`, amprenta 802e58bc0619 verificată de test), apelat din `laborator._examen_pas`, o dată pe bară și numai când `acad_scor` s-a schimbat (1,6 s pe copia reală). Doar citește registrul academiei și `lab_scenarii`; scrie doar `lab_examen2` (starea pe încercare) și `lab_examen2_sigiliu` (append-only). Nu schimbă `REGULI`, `acad_trials`, influența sau vreo decizie.
  - (a) martori separați, cu traiectorii întregi (o alegere aleatoare pe FIECARE bară, apoi media pe fereastră; 500 de replici) și seed-uri fixate, aceleași pentru toți analiștii unui birou pe bară (numere aleatoare comune):
    - selecție: aceleași sensuri și ponderi, instrumente fără înlocuire din universul biroului înghețat la T (instrumentele pentru care R04 a estimat costul la T). Unde universul = ideile (biroul cu un instrument), martorul nu se aplică și e marcat;
    - direcție: aceleași instrumente, sens aleator;
    - intrare: cash și, la R09/R10, „participă mereu” (primele 2 după probabilitate, fără pragul de 0,55).
  - (b) fereastra sigilată: primele 14 zile cu bare complete = dezvoltarea, următoarele 7 = sigiliul. Nicio cifră din sigiliu nu se calculează până când dezvoltarea trece TOATE condițiile și fereastra s-a maturizat. Atunci e consultată o singură dată (INSERT OR IGNORE). A doua rulare citește rezultatul scris.
  - (c) costuri adverse: spreadul și alunecarea × 1,5 și × 2 (comisionul rămâne), recalculate din cotațiile etichetei. La 1× sunt identice cu M3 (|Δ| < 1e-11). Costul mediu dus-întors pe copie: 40,6 → 55,9 → 71,2 pb. Condiția obligatorie e la 1,5×; 2× se raportează.
  - (d) intervalul pereche: candidat − martor pe aceleași bare, medie pe zi, bootstrap staționar pe blocuri de zile (lungimea medie 5, aceleași blocuri pentru amândoi). p-ul e corectat Holm pe TOATE încercările analistului; cele retrase intră cu p = 1.
  - Verdictul dezvoltării (intersecție-uniune, fiecare la 5%): rolul (Holm); la rolurile cu idei: selecție, direcție, cash și 1,5× (față de martor și de cash); la R09/R10 și „participă mereu”. La rolurile de cost și regim contează numai rolul. După trecere: sigiliul confirmă (diferența față de rol > 0; la rolurile cu idei, net > 0 și peste selecția aleatoare) → „promovabil_examen2”, altfel „respins_la_sigiliu”.
  - Pe fiecare încercare: LONG și SHORT separat (idei, net), participarea și percentila față de martorii aleatori.
- **Cifra pe copia reală (11:00 UTC, 4 zile de dezvoltare, TESTAT PE REPLAY REAL):**
  - verificări de corectitudine: valoarea economică recalculată = `acad_scor` pe 12.269 de bare-candidat (max |Δ| = 0), iar netul la 1× = M3;
  - 157 de încercări examinate. Examenul 1 le-ar arăta „peste martorul rolului” pe 88 dintre ele; 18 sunt peste martor și cu intervalul pereche Holm;
  - din cele 105 cu idei (instrument + sens), **0 trec toate condițiile**: cash 0/105 (nicio limită inferioară a netului peste 0), 1,5× 0/105, selecție 9/51 (cele 54 rămase sunt în birouri fără alegere), direcție 10/105;
  - netul mediu al candidaților: −32,7 pb la 1×, −41,4 la 1,5×, −50,2 la 2× (martorul rolului: −23,8). Percentila mediană față de selecția aleatoare: 75,6; față de direcția aleatoare: 39,8 (sensul ales e mai prost decât unul tras la întâmplare);
  - pe rol (percentila mediană a selecției): R02 89,6, R06 85,6, R03 78,4, R01 75,0, R09 23,6, R07 10,4;
  - LONG: 3.243 de idei, −17,3 pb; SHORT: 3.687 de idei, −31,8 pb;
  - intrarea la R09/R10: candidații intră în 2,4% din bare (−0,9 pb, aproape cash), iar „participă mereu” dă −29,9 pb. Pragul de 0,55 economisește ~29 pb pe bară (8 din 17 semnificativ);
  - nicio fereastră sigilată consultată: toate încercările au ≤ 4 din cele 14 zile. Primele verdicte de dezvoltare vin de la ~20.12 pentru generația 1.
- **Cifra înainte → după:** martori ai examenului 1 → 4 (rolul, selecția, direcția, intrarea). Costuri testate: 1× → 1×, 1,5×, 2×. Intervale: zile i.i.d. + Bonferroni → blocuri de zile pereche + Holm. Fereastră sigilată: nu exista → una pe încercare, consultată o dată.
- **Ce NU schimbă:** nicio decizie, tranzacție, mărime, limită, poziție de studiu sau încercare; nimic în `acad_*`; nu acordă influență. `test_comp_02/03` trec neschimbate.
- **Test:** `tests/test_lab_18.py`, 4 verificări (pică pe codul vechi: modulul nu există):
  - regulile înghețate (amprenta) și costurile adverse (1× = M3, creștere liniară);
  - martorii pe un birou sintetic de 6 instrumente: candidatul care ia cel mai bun LONG și cel mai slab SHORT are percentila 100 față de selecție și direcție și bate cash-ul. Holm cu 4 încercări (3 retrase) dă p × 4. Biroul cu un instrument nu are martor de selecție. Examenul e reproductibil;
  - sigiliul: dezvoltarea dă cifre identice când etichetele ferestrei sigilate se schimbă; consultarea e unică (după schimbarea etichetelor, verdictul scris rămâne), iar candidatul care pierde în sigiliu e respins;
  - laboratorul îl rulează la bară și îl pune în `laborator.validare.examen2`.
  - Toate cele 94 de suite trec cu cp1252 (pandas 3.0.5), iar `test_lab_18` trece și cu pandas 2.2.3.
- **În afara culoarului:** în `contabilitate_schema.TABELE` am adăugat cele 2 tabele noi, pentru C11.
- **Pentru sesiunea principală / [AI] (academia):** influența (când va exista) ar trebui să ceară `lab_examen2.verdict = 'promovabil_examen2'`, nu doar `promovat_cercetare` din examenul 1. `examen-1` rămâne neschimbat.
- **Pentru [RADAR]:** `laborator.validare.examen2` are cifrele de mai sus (`peste_martorul_rolului`, `din_ele_peste_selectia_aleatoare_p95`, `din_ele_cu_net_pozitiv`, `trec_toate_conditiile_pana_acum`, LONG și SHORT, `top5_selectie`). Pe fiecare încercare: `lab_examen2.rezultat` (JSON). Se poate afișa un rând „examen-2” lângă examenul 1 în panoul academiei.
- **Încărcat la 11:29:20 UTC**, după „merge bine” b86773164765 (11:28:53), fără nicio actualizare în probă. Fișiere: `pariuai/validare_examen.py` (nou), `pariuai/laborator.py`, `pariuai/contabilitate_schema.py`, `tests/test_lab_18.py` (nou). Pe calculator sunt identice octet cu octet; `laborator.py` și `contabilitate_schema.py` aveau același mtime ca la începutul rulării.
- **Instalat** în a5e654042c9f la 11:42:54 UTC (toate testele au trecut și pe calculator), „merge bine” la 11:52:58. Pe copia de la 11:44 UTC:
  - tabelele `lab_examen2` și `lab_examen2_sigiliu` au fost create la repornire, iar logul arată bucla normală (195 de piețe, prețurile la minut, rețeaua), fără avertismente ale laboratorului;
  - pe aceeași copie, examenul durează 1,75 s: 157 de încercări, 0 cu idei care trec toate condițiile, 17 cu net pozitiv. Primul pas live vine la bara de 11:00 UTC, procesată la 12:00;
  - K3, verificat pe stație: `comp_manifest` are bara 10:00, scrisă la T de ciclul de la 11:05 (191 de piețe, 170 eligibile). Bara 04:00 a intrat „pending” și așteaptă cotațiile Kraken.
- **Rularea 21:**
  - verific instalarea și pe calculator: `lab_examen2` umplut, `laborator.validare.examen2` în raport, durata pasului;
  - verific `comp_manifest` la ciclul companiei de ~11:42 (bara 10:00) și barele 02:00–09:00 trecute în „complete”;
  - apoi K3 (registrul încercărilor al companiei, campion/candidat pe birou) sau execuția laboratorului la mijloc.


### Rularea 21 — 10.12, 14:00 (ora României) — cotațiile Kraken orare: numai ore încheiate, o descărcare în fiecare oră

- **Verificat rularea 20 (A3, examen-2), pe copia de la 12:00 UTC:** `lab_examen2` are 157 de încercări calculate la bara de 11:00 UTC (75 cu 1/14 zile, 6 cu 3/14, 76 cu 4/14), `lab_examen2_sigiliu` e gol, cum trebuie. Instalarea e confirmată și de supraveghetor („merge bine” a5e654042c9f, 11:52:58). Peste ea, d245e1eb33d3 ([ȘTIRI], B15) a fost instalat la 12:07:05.
- **K3 (rularea 19), pe stație:** `comp_manifest` are bara 10:00 (191 de piețe, 170 eligibile). În `comp_maturizare`, barele 02:00, 03:00 și 04:00 sunt încă „pending” la 12:00 UTC: 10 ore după bară, eticheta lor la 6 h nu există. Cauza nu e în companie. Am urmărit-o până la cotațiile Kraken orare.
- **Ce am găsit (copia reală, 12:00 UTC):**
  - `spread_istoric` (cotațiile din care se scriu etichetele M3, apoi cele ale companiei, ale rețelei de levier și examenul 2) avea ultima oră 07:00. Descărcarea se încerca o dată la 6 h; după o repornire, uneori abia după 9–10 h (descărcări la 16:15 → 01:11 → 07:19).
  - **Ora în curs se salva.** Pentru ora T, Kraken dă cotația de la sfârșitul ei: mijlocul e la 14,2 pb (mediana) de închiderea lumânării T și la 53,8 pb de deschiderea ei. La ora în care rula descărcarea (7 ore, 1.068 de rânduri cu lumânare), mijlocul salvat e la 21,7 pb de deschidere și la 38,4 pb de închidere: e cotația din minutul cererii. Cu INSERT OR IGNORE, rămâne așa pentru totdeauna.
  - Scenariile M3 care folosesc o astfel de oră la intrare sau la ieșire: 15,5% la 1 h, **13,9% la 6 h (2.121 din 15.203)**, 16,4% la 24 h.
  - Întârzierea: de la 9.12 încoace, eticheta la 6 h a unei bare sosea în medie la **9,9 h** după bară (mediana 9,8 h, maximum 15,3 h). În 4 din 26 de bare, eticheta a venit din ora incompletă. Cea mai nouă cotație era în medie cu **3,1 h** în urmă (maximum 9,3 h).
- **Schimbarea:**
  - modul nou `pariuai/validare_cotatii.py`:
    - `doar_complete` păstrează numai orele încheiate (ts + 1 h ≤ acum); ora în curs intră la descărcarea următoare, cu cotația de la sfârșitul ei;
    - `planifica` face o încercare în fiecare oră, la cel puțin 2 minute după oră, și descarcă numai dacă ultima descărcare a fost într-o oră anterioară. O repornire în aceeași oră nu mai cere nimic. Plasa de 6 h rămâne;
    - `raport` arată prospețimea cotațiilor și a etichetelor M3, orele salvate incomplet (din jurnalul descărcărilor vechi) și câte scenarii M3 le folosesc. Doar citește; durează 0,08 s pe copie;
  - **în afara culoarului, `pariuai/engine.py` (3 locuri mici):** importul, filtrul `doar_complete` înainte de `salveaza_spread_istoric` și programarea prin `planifica` în locul regulii „la 6 h”. Mesajul din jurnal devine „Istoricul de spread Kraken (P0.3, numai ore încheiate): …”, ca descărcările noi să nu fie numărate ca incomplete;
  - `laborator.py`: raportul intră la fiecare bară în `laborator.validare.cotatii`.
- **Cifra înainte → după:**
  - descărcări pe zi: ~3 (la 6 h, mai rar după reporniri) → 24;
  - cea mai nouă oră încheiată, în urmă cu: medie 3,1 h, maximum 9,3 h → cel mult 1,02 h (simulare pe 48 h, cu 2 reporniri pe oră: 48 de descărcări din 48 de ore);
  - eticheta la 6 h a barei, disponibilă la: medie 9,9 h după bară → ~7,1 h (bara + 6 h + ora încheiată + 2–4 min);
  - ore noi salvate incomplet: 7 în 2,5 zile (o oră pe descărcare) → 0.
  - Costul: ~195 de cereri publice pe oră în loc de la 6 h (≈ 1,5 min într-un fir separat). Profilul spreadului se recalculează orar: 1,9 s pe copie.
- **Ce NU schimbă:** nicio decizie, tranzacție, mărime, limită sau poziție de studiu. Nu șterge și nu rescrie nimic: cele 7 ore incomplete de până acum rămân în `spread_istoric` și sunt numărate în raport.
- **Test:** `tests/test_lab_19.py`, 3 verificări:
  - un Kraken fals dă și ora în curs: nu se salvează, iar la ora următoare intră cu cotația de la sfârșitul ei;
  - planificarea: 48 de descărcări în 48 de ore cu reporniri, cea mai nouă oră e în urmă cu cel mult 1,02 h (regula veche: 7,27 h, 8 descărcări);
  - raportul: ora salvată incomplet e găsită din jurnal, iar scenariile la 6 h care o folosesc sunt numărate.
  - Pică pe codul vechi: „ora în curs s-a salvat cu cotația din minutul cererii”. Toate cele 100 de suite trec cu cp1252 (pandas 3.0.5), pe codul d245e1eb33d3 plus acest pachet.
- **Încărcat la 12:18 UTC**, după „merge bine” d245e1eb33d3 (12:17:08), fără nicio actualizare în probă. Fișiere: `pariuai/validare_cotatii.py` (nou), `pariuai/engine.py` (în afara culoarului), `pariuai/laborator.py`, `tests/test_lab_19.py` (nou). `engine.py` și `laborator.py` aveau același mtime ca la începutul rulării.
- **Instalat** în 9d0e66dff345 la 12:32:06 UTC (toate testele au trecut și pe calculator), „merge bine” la 12:42:10. Pe copia de la 12:42 UTC:
  - prima descărcare orară, la 12:35:19: „Istoricul de spread Kraken (P0.3, numai ore încheiate): 780 cotații noi, 195 piețe la zi, 0 fără istoric”, adică orele 08:00–11:00 pe toate piețele. Ora 12:00, în curs, nu s-a salvat;
  - `spread_istoric` e la 11:00: cotațiile sunt în urmă cu 0,72 h, față de 4–5 h înainte;
  - etichetele M3 la 6 h se recalculează la pasul laboratorului de la bara următoare (~13:0x UTC). Barele 02:00–05:00 din `comp_maturizare` au acum cotațiile pentru ieșire (08:00–11:00) și se verifică la rularea 22;
  - logul arată bucla normală. Avertismentul „Academia (umbră): database is locked” apare din 11:29 UTC, la fiecare ~5 minute, deci și înainte de instalare (8 de la 00:00 până la 12:32). Nu vine din acest pachet; îl preia sesiunea principală.
- Răspunde și la nota [RADAR] de la 13:53: „cotațiile bid / ask și etichetele h 1 și h 6 sunt la 07:00 UTC, 4,7 h în urmă”.
- **Pentru [AI] / [CONT]:** `spread_istoric` e acum la cel mult ~1 h în urmă. Orele 8.12 09:00 / 16:00, 9.12 00:00 / 06:00 / 16:00, 10.12 01:00 / 07:00 au mijlocul din minutul descărcării: lista e în `validare_cotatii.ore_incomplete(store)`. Atenție la evaluările „pe mijloc” care le folosesc.
- **Rularea 22:**
  - verific pe stație descărcările orare (mesajul nou în jurnal, `laborator.validare.cotatii.cotatii_in_urma_ore` ≤ 1,1);
  - verific barele 02:00–04:00 trecute în „complete” în `comp_maturizare`;
  - apoi M3: coloana `cu_ora_incompleta` în `set_invatare()` (fără filtrare), ca rețelele să poată ocoli cele 2.121 de etichete strâmbe. Sau reluarea acelor ore de la Kraken într-un tabel de corecturi.


### Rularea 22 — 10.12, 15:00 (ora României) — K3: registrul încercărilor companiei, campion / candidat pe fiecare birou, cu martori; raport zilnic semnat

- **Verificat rularea 21 (cotațiile orare), pe copia de la 13:00 UTC:** instalată în 9d0e66dff345, „merge bine” la 12:42:10. Prima descărcare orară a rulat la 12:35:19: „780 cotații noi, 195 piețe la zi” (orele 08:00–11:00). Ora 12:00, în curs, nu s-a salvat. M3 la 13:00: h 1 până la bara 10:00, h 6 până la 05:00 (la 09:37 erau 06:00 și 01:00). În `comp_maturizare`, barele 02:00–05:00 erau încă „pending” la 13:00, pentru că ultimul ciclu al companiei (~12:07) a rulat înainte de descărcare. Le verific la pasul 6, pe copia nouă.
  - Peste ea au venit două versiuni: d9506c55316f ([CONT] + [ȘTIRI]), instalată la 12:56:24, apoi 543440719ae9 ([AI], academia), instalată la 13:11:03, „merge bine” la 13:21:07.
- **De ce K3 acum:** e primul punct [LAB] nebifat din COMPANIA; cele [LAB] din ACADEMIA sunt gata. Până acum compania se compara numai în total: în `comp_cicluri`, compania față de generația existentă și de un aleator cu 30 de trageri, fără seed comun. Pe birou exista doar media ideilor, fără niciun martor. Încercările companiei (v1, v2-h1/h6/h24) nu erau în niciun registru și nimic nu era semnat.
- **Schimbarea:** modul nou `pariuai/validare_companie.py` (versiunea `k3-1`, reguli înghețate, amprenta edc3f8f59360). Îl apelează `laborator._k3_pas` o dată pe bară, numai când s-au schimbat ideile sau etichetele. Citește `comp_oportunitati`, `comp_candidati`, `comp_manifest`, `lab_scenarii` și `lab_scenarii_decizie`. Scrie numai în 3 tabele noi, toate append-only:
  - `comp_trials` (ResearchTrial): o încercare = model × birou × orizont × amprenta codului modelului (sursa funcțiilor lui) × amprenta configurației. Are ipoteza, hiperparametrii, intervalele (antrenare walk-forward, validare în umbră, test nesigilat), seed-ul și părintele (versiunea anterioară);
  - `comp_trial_evaluari`: fotografia zilnică a cifrelor și a verdictului fiecărei încercări. Nu se rescrie;
  - `comp_audit`: semnătura zilei, cu amprentele regulilor, ale codului, ale datelor și a raportului. `verifica_semnatura` arată orice rescriere.
  - Pe fiecare birou și bară, netul ideilor modelului se compară cu:
    - (a) martorul aleator: aceleași sensuri și număr, LONG și SHORT separat, fără înlocuire, din universul biroului la T; 500 de replici, numere aleatoare comune pe birou × bară × orizont; percentila pe traiectoria întreagă;
    - (b) martorul simplu: generația existentă pe birou (primele K LONG și ultimele K SHORT după ansamblu);
    - (c) cash;
    - (d) la candidații de 6 h, campionul v1 pe aceleași bare.
  - Diferențele se calculează pe zile, cu bootstrap staționar pe blocuri de 5 zile și Holm pe toate cele 40 de încercări, separat pe fiecare comparație.
  - Verdictul:
    - sub 14 zile: „insuficient”;
    - campionul: `campion_cu_avantaj` sau `campion_fara_avantaj`;
    - candidatul: `promovabil_pe_birou` numai dacă trece toate cele 4 comparații; altfel „respins”, cu motivul.
  - La un birou fără alegere (universul ≤ ideile pe un sens; azi E01), martorii aleator și simplu sunt marcați „nu se aplică”.
  - Se raportează și LONG / SHORT separat, costul mediu, ideile „cu avantaj” și primele 5 zile.
- **Cifra pe copia reală (13:00 UTC, 4 zile, exploratoriu, TESTAT PE REPLAY REAL):**
  - încercări ale companiei în registru: 0 → 40 (10 birouri × v1, v2-h1, v2-h6, v2-h24); birouri cu martor aleator și simplu: 0 → 9 (E01 fără alegere); comparații pe birou: 1 (media ideilor) → 4; rapoarte semnate: 0 → 1 pe zi; durata: 1,3–1,7 s;
  - **campionul v1:** 2.660 de idei, LONG −38,0 pb, SHORT −21,4 pb. Peste aleator pe 4 din 9 birouri (percentila mediană 43,8), peste simplu pe 7/9, net pozitiv pe 0/10. Cele mai slabe: C03, cu −55,4 pb pe idee (percentila 5,8), și E02, cu −31,8 (percentila 0,0);
  - **candidatul v2-h6:** peste campion, pe aceleași bare, în 7 din 10 birouri (C03 +42,0, C01 +24,9, C02 +22,8, C04 +21,3 pb/zi); peste aleator 8/9 (percentila mediană 92,2). Netul e tot negativ: LONG −20,9, SHORT −21,3 pb;
  - **v2-h1:** peste aleator și peste simplu în 9 din 9 birouri (percentila mediană 100). Netul e −15,7 până la −25,5 pb pe idee, la un cost mediu de ~20 pb. Selecția din birou are semnal la 1 h, dar nu acoperă costul;
  - verdicte: 40 din 40 „insuficient (4/14 zile)”. Primele verdicte vin de la ~20.12. Cu 4 zile, p-ul bootstrap e prea optimist (p Holm minim 0,02); de aceea pragul e de 14 zile.
- **Ce NU schimbă:** nicio decizie, idee, portofoliu, mărime, limită, tranzacție sau poziție de studiu a companiei ori a contului. Nu atinge `comp_*` existente, `acad_*` sau influența.
- **Test:** `tests/test_lab_20.py`, 4 verificări (pică pe codul vechi: modulul nu există):
  - regulile înghețate (amprenta) și identitatea încercării;
  - pe un birou sintetic cu 8 instrumente, campionul cu îndemânare are percentila 100 și trece aleatorul, simplul și cash-ul (Holm). Candidatul care alege pe dos e „respins”. Martorul aleator e identic pentru amândoi (numere aleatoare comune). Biroul cu 2 instrumente e „nu se aplică”. La 10 zile, verdictul e „insuficient” și nicio bară nematurizată nu intră;
  - registrul: a doua rulare în aceeași zi nu rescrie fotografia, nici după ce etichetele se schimbă. Ziua următoare scrie o fotografie nouă. O rescriere a raportului semnat e prinsă. O configurație nouă e încercare nouă, cu părintele ei;
  - laboratorul îl rulează la bară și îl pune în `laborator.validare.k3`.
  - Toate cele 106 suite trec cu cp1252 (pandas 3.0.5), pe 543440719ae9 plus acest pachet; `test_lab_20` trece și cu pandas 2.2.3.
- **În afara culoarului:** în `contabilitate_schema.TABELE` am adăugat cele 3 tabele noi, pentru controlul C11.
- **Încărcat la 13:22 UTC**, după „merge bine” 543440719ae9 (13:21:07), fără nicio actualizare în probă. Fișiere: `pariuai/validare_companie.py` (nou), `pariuai/laborator.py`, `pariuai/contabilitate_schema.py`, `tests/test_lab_20.py` (nou). Pe calculator sunt identice octet cu octet; `laborator.py` și `contabilitate_schema.py` aveau același mtime ca la începutul rulării.
- **Instalat** în 88eec1902b23, împreună cu [CONT] K2 și [RADAR] r17: „Cod nou detectat” la 13:22:08, instalat la 13:36:46 (toate testele au trecut și pe calculator), „merge bine” la 13:46:51. În cloud, pe același cod unit, trec toate cele 107 suite cu cp1252. Pe copia de la 13:38 UTC:
  - `comp_trials`, `comp_trial_evaluari` și `comp_audit` au fost create la repornire. Sunt goale până la pasul laboratorului pentru bara 13:00 (~14:0x UTC);
  - logul arată bucla normală (195 de piețe, știrile, prețurile la minut, rețeaua), fără avertismente ale laboratorului. „Academia: database is locked” nu mai apare din 13:02;
  - rularea 21, verificată pe stație: a doua descărcare orară a rulat la 13:04:29 („195 cotații noi”, ora 12:00). `spread_istoric` e la 12:00, deci cotațiile sunt în urmă cu ~0,6 h. Barele 02:00–05:00 din `comp_maturizare` au trecut din „pending” în „complete” (3 + 1 + 2 + 0 poziții, toate cu etichetă).
- **Pentru [RADAR]:** `laborator.validare.k3` (rezumatul + `pe_birou`) poate intra în panoul companiei. Pe fiecare birou: campionul și candidații, Δ față de aleator / simplu / campion, percentila și verdictul. Plus o insignă a semnăturii zilei (`validare_companie.verifica_semnatura`).
- **Pentru [AI]:**
  - campionul v1 nu bate aleatorul în birou (4/9), iar v2 alege mai bine în birou (h1: 9/9, h6: 8/9). Pierderea vine din cost;
  - §1.5 din K3 (`label_version`, `feature_version`, `model_id`, `available_at`, `maturity_at` în `neuronal.py`) rămâne la [AI], pentru că e fișierul lui.
- **Rularea 23:**
  - verific pe stație `comp_trials` (40), `comp_audit` (rândul zilei), `laborator.validare.k3` și durata pasului;
  - verific descărcarea orară de la ≥ 13:02 (ora 12:00 în `spread_istoric`) și barele 02:00–05:00 trecute în „complete”;
  - apoi K3, partea 2: fereastra sigilată a companiei pe birou, consultată o singură dată. Sau corecturile M3 pentru cele 7 ore salvate incomplet.


### Rularea 23 — 10.12, 16:00 (ora României) — K3 partea 2: fereastra sigilată a fiecărei încercări a companiei (k3-2) (GATA, NEÎNCĂRCAT)

- **Verificat rularea 22 (K3 partea 1), pe copia de la 14:00 UTC:** instalată în 88eec1902b23, „merge bine” la 13:46:51. Peste ea, e65dea0a78a3 ([ȘTIRI]) a fost instalat la 14:02:34. Pe stație:
  - `comp_trials` are 40 de încercări, iar `comp_trial_evaluari` are 40 de fotografii pentru 10.12;
  - `comp_audit` are rândul zilei: semnat la 14:00 UTC, cu regulile edc3f8f59360;
  - campionul v1 e peste aleator în 3 din 10 birouri (era 4 din 9), cu percentila mediană 31,6 (era 43,8). Net pozitiv: 0 din 10. v2-h6 e peste campion în 8 din 10 birouri (era 7);
  - rularea 21: `spread_istoric` e la 12:00 UTC. În `comp_maturizare` sunt 83 de bare „complete” și 1 „pending”.
- **De ce acum:** K3 e primul punct [LAB] nebifat din COMPANIA. Partea [LAB] care lipsea era fereastra sigilată. Cu k3-1, verdictul se recalcula zilnic pe TOATE zilele, fără date ținute deoparte. Un candidat putea fi declarat „promovabil” chiar în ziua în care trecea pragul, iar zilele de test intrau în cifre înainte de orice confirmare. Acum era momentul potrivit: cea mai veche încercare are 3 din cele 14 zile, deci nicio fereastră n-a fost încă văzută.
- **Schimbarea (`pariuai/validare_companie.py`, versiunea `k3-2`, amprenta 3e551fde5927):**
  - aceiași martori și aceeași statistică ca la k3-1. `REGULI_K3_1` rămâne înghețat (edc3f8f59360), iar fotografiile vechi rămân pe el. Identitatea încercării nu se schimbă, deci registrul nu se dublează;
  - dezvoltarea = numai zilele **încheiate** ale încercării, cel puțin 14. O zi e încheiată când după ea există o zi cu etichete sau au trecut h + 30 h. Cifrele, p-urile Holm și verdictul se calculează numai pe aceste zile;
  - la prima trecere a TUTUROR comparațiilor, dezvoltarea se îngheață o singură dată (`comp_trial_dezvoltare`, append-only). Următoarele 7 zile cu etichete devin fereastra sigilată, iar din ea nu se calculează nicio cifră până nu se maturizează;
  - fereastra sigilată e consultată o singură dată (`comp_trial_sigiliu`, INSERT OR IGNORE). Rulările următoare citesc rezultatul scris. Ea confirmă semnul pe date nefolosite: net > 0, peste aleator, peste simplu și, la candidații de 6 h, peste campion;
  - verdictele noi:
    - „trece_dezvoltarea_asteapta_sigiliul”;
    - „promovabil_pe_birou” / „respins_la_sigiliu” (candidat);
    - „campion_cu_avantaj” / „campion_fara_avantaj_la_sigiliu” (campion);
  - o dezvoltare care nu trece crește zi de zi, deci are mai multă putere statistică. Trecerile din noroc ale privirilor zilnice repetate le oprește sigiliul;
  - `laborator.validare.k3.ferestre`: câte dezvoltări sunt înghețate, câte așteaptă sigiliul, câte sigilii sunt consultate și confirmate, câte zile sigilate sunt încă necitite. Pe fiecare birou: `zile_dezvoltare` și starea sigiliului.
- **Cifra înainte → după** (simulare: 300 de încercări pe scenariu, 40 de încercări în Holm, privire zilnică până în ziua 60, σ 10 pb/zi cu cozi t4, 4 comparații corelate):

| scenariul | promovate k3-1 | promovate k3-2 |
|---|---:|---:|
| fără avantaj | 0,0% | 0,0% |
| avantaj doar în primele 14 zile (apoi 0) | 91,0% | **10,7%** |
| avantaj până în ziua 17 | 96,3% | 70,0% |
| avantaj inversat după ziua 14 (−4 pb/zi) | 89,0% | **0,0%** |
| avantaj real constant (8 pb/zi) | 100% (ziua mediană 16) | 93,3% (ziua mediană 23) |

  - Prețul: 7 zile de așteptare și 6,7% din avantajele reale pierdute la sigiliu. Câștigul: un avantaj care dispare imediat după trecere e oprit în 89,3% din cazuri, iar unul inversat în 100%.
  - Zilele de test care intră în verdict înaintea confirmării: toate → 0. Consultările ferestrei de test pe încercare: zilnice, fără limită → 1.
  - Pe copia reală (14:00 UTC, TESTAT PE REPLAY REAL):
    - 40 de încercări cu 0–3 zile încheiate (k3-1 număra și ziua în curs: 4);
    - pe aceleași zile, cifrele sunt identice cu k3-1 în 40 din 40 de cazuri, iar verdictele sunt 40/40 „insuficient”;
    - 0 dezvoltări înghețate, 0 sigilii;
    - pasul durează 1,44–1,57 s (k3-1: 1,27 s);
    - fotografia de azi rămâne semnată pe k3-1 (edc3f8f59360); de la 11.12, fotografiile sunt pe k3-2.
- **Ce NU schimbă:** nicio decizie, idee, portofoliu, mărime, limită, tranzacție sau poziție de studiu. Tabelele `comp_*` existente, `acad_*` și influența rămân neatinse. Primele dezvoltări complete vin de la ~21.12, iar primele sigilii de la ~28.12.
- **Test:** `tests/test_lab_21.py`, 3 verificări (pică pe codul vechi: k3-1, fără ferestre):
  - regulile k3-2 sunt înghețate, iar k3-1 e păstrat;
  - la ziua 14: dezvoltarea are 14 zile încheiate (ziua în curs nu intră). Campionul și candidatul bun trec și se îngheață; candidatul cu alegere la întâmplare nu îngheață nimic. k3-1 declara candidatul „promovabil” la ziua 16. După înghețare, cifrele sunt identice la ziua 16 și rămân identice când se schimbă etichetele din fereastra sigilată (k3-1 le schimba). Sub 14 zile, verdictul e „insuficient”;
  - sigiliul nu se citește până nu se maturizează. Apoi, prin laborator, e consultat o singură dată: campionul al cărui avantaj dispare după ziua 14 iese „campion_fara_avantaj_la_sigiliu”, candidatul cu avantaj real iese „promovabil_pe_birou” (toate cele 4 condiții), iar cel care n-a trecut dezvoltarea nu deschide sigiliul. A doua rulare, cu etichetele sigiliului inversate, citește verdictul scris, fără rânduri noi. Fotografia zilei poartă amprenta k3-2.
  - `tests/test_lab_20.py` (al meu) evaluează acum explicit cu „k3-1”, ca să rămână testul regulilor vechi.
- **În afara culoarului:** în `contabilitate_schema.TABELE` am adăugat cele 2 tabele noi, pentru controlul C11.
- **Testele în cloud:** toate cele 113 suite trec cu cp1252 (pandas 3.0.5), pe codul de pe calculator de la 14:44 UTC (106d048e8b03, cu [CONT] r16, [RADAR] și [ȘTIRI] r24) plus acest pachet. Pe codul vechi, `test_lab_21` pică.
  - Lecția pentru rulările următoare: în containerul cu 2 nuclee, LightGBM pornește implicit mai multe fire decât nuclee și testele [AI] durează de ~11 ori mai mult (11,2 s față de 1,0 s pe același model). Cu `LOKY_MAX_CPU_COUNT=1 OMP_NUM_THREADS=1` și `xargs -P 2`, toată suita rulează în ~7 minute în loc de peste 40.
- **NEÎNCĂRCAT, din cauza gărzii:** 106d048e8b03 a fost detectat la 14:39:19 UTC. Am așteptat de la 14:44 până la 14:59: 106d048e8b03 a fost instalat la 14:54:27 (în probă până la 15:04:27), iar la 14:54:57 a fost detectat 2e0a3d606c3e. Garda a rămas ocupată până la limită. Pachetul e pe calculator, în `lab_gata\rularea23\` (CITESTE.txt + 4 fișiere). Originalele aveau la 14:51 același mtime ca la începutul rulării:
  - `pariuai\validare_companie.py` (1796908898016);
  - `pariuai\contabilitate_schema.py` (1796908898387);
  - `tests\test_lab_20.py` (1796908898327).
- **Rularea 24:**
  - încarc `lab_gata\rularea23\` după gardă, cu re-stage și verificarea mtime-urilor. Dacă `contabilitate_schema.py` s-a schimbat, adaug din nou cele 2 intrări peste versiunea nouă și rulez toată suita;
  - verific pe stație că `comp_trial_dezvoltare` și `comp_trial_sigiliu` sunt create, că `laborator.validare.k3.ferestre` apare în raport și că fotografia de 11.12 e pe k3-2;
  - apoi M9: registrul comun al tuturor încercărilor (lab, academie, companie, rețele) pentru N-ul din DSR (azi `lab_incercari` = 87, `acad_trials` = 557, `comp_trials` = 40).


### Rularea 24 — 10.12, 17:00 (ora României) — K3 partea 2 (k3-2) peste codul nou + intrarea de învățare: brațele A „latura flexibilă” și B „prelungire top-5”, cu control pornit odată (GATA, NEÎNCĂRCAT)

- **Verificat rularea 23 (k3-2, neîncărcată din cauza gărzii):** pachetul era întreg în `lab_gata\rularea23\`. La 15:00 UTC, originalele aveau același mtime ca la rularea 23. Supraveghetorul: 2e0a3d606c3e a fost instalat la 15:10:03 și a primit „merge bine” la 15:20:07. Copia mea de cod (staged la 15:00) are exact amprenta 2e0a3d606c3e.
- **Rebazat peste codul nou:** la 15:20:31, alt culoar ([CONT], A8 pasul 3) a încărcat `engine.py`, `contabilitate_fir.py`, `contabilitate_performanta.py`, `contabilitate_schema.py` și `tests\test_cont_16.py` (amprenta 8fb35083d90a, detectată la 15:20:53). Am pus din nou cele 2 intrări k3-2 (`comp_trial_dezvoltare`, `comp_trial_sigiliu`) și descrierea verdictelor peste noul `contabilitate_schema.py`: 1 rând schimbat și 19 adăugate. Apoi am rulat din nou toată suita.
- **De ce schimbarea nouă e asta:** propunerea [AI] din 10.12 16:57 („Intrarea de învățare: primul loc după E_net contează”; CERCETARE.md, rularea 33) e prima propunere fără braț. Intrarea de învățare U1 e acum tot ce tranzacționează contul principal: 24 de intrări în ultimele 24 h, toate de învățare. Cifrele [AI], pe 77 de bare, pe mijloc, la 6 h, după costuri și funding:
  - primul loc E_net pe latură bate media piețelor cu +87,2 pb (t 3,32, 154 de alegeri). Locurile 2–10 aduc ~+10 pb;
  - pe intrările reale, primul loc pe latura cerută era deja ocupat în 25 din 42 de cazuri, iar U1 lua atunci locul 2;
  - A: 4 din 35 de intrări ar fi fost schimbate, −57,7 → +219,6 pb (t 1,92);
  - B: +41,6 pb pentru ținere pe 130 de poziții simulate (t 1,69), dar −49,5 pb pe cele reale (n 9).
  - Semnele se contrazic și sunt prea puține cazuri pentru producție, deci decide brațul live.
- **Schimbarea:** modulul nou `pariuai/experiment_invatare.py` și 3 brațe noi în `laborator.py` (grupul U3), pornite la aceeași bară:
  - **`exp_u3_inv_ctl`, controlul:** U1 exact ca producția (24 de intrări în 24 h, una pe oră, latura cu mai puține intrări de învățare, E_net maxim, 25% din risc, ieșire la stop sau la 6 h);
  - **`exp_u3_inv_flex`, A:** când primul loc E_net pe latura cerută e ocupat și primul loc pe cealaltă latură e liber, intră pe cealaltă latură, dacă |LONG − SHORT| al intrărilor de învățare din 24 h rămâne ≤ 2. Când nu poate schimba, notează motivul (ambele ocupate / echilibrul);
  - **`exp_u3_inv_prel`, B:** la expirarea celor 6 h, intrarea de învățare rămâne încă 6 h dacă piața e încă în top-5 E_net pe latura ei (piețele lichide, cu cele ocupate), cel mult 24 h (`tinere_max_bare`);
  - toate trei au aceiași parametri înghețați ai producției, același flux, aceeași execuție, acoperirea BTC și umbra la mijloc. Diferă un singur lucru.
  - Raportul `laborator.validare.invatare` (și `invatare` pe fiecare braț din clasament), pe fiecare braț:
    - tranzacțiile, pe zi, pb pe închidere și pe mijloc, LONG și SHORT, stopurile, durata;
    - față de control: Δ pb (pe închidere și pe mijloc), t Welch, percentila la același număr de tranzacții; sub 30 de tranzacții, „insuficient”;
    - la A: schimbările de latură și rezultatul lor; la B: pozițiile prelungite față de cele neprelungite.
  - `_u3_lichide` primește `ocupate=True` numai pentru clasamentul A/B. Celelalte brațe nu se schimbă.
- **Cifra înainte → după:**
  - brațe live care testează intrarea de învățare a producției (100% din intrările contului în 24 h), cu control pornit la aceeași bară: 0 → 2 (+1 control);
  - propunerile [AI] din „Propuneri” fără braț live: 1 → 0;
  - numărul de intrări nu scade: U1 nu depinde de pozițiile deschise. Pe copia reală sunt 58–71 de piețe lichide pe bară (media 67,7, `retea_invatare`), iar B ține în plus cel mult 5 + 5 piețe (top-5 pe latură), deci 24 de intrări în 24 h în toate cele 3 brațe. Pe testul sintetic, A și controlul au 27 / 27 de intrări în 27 de bare.
  - k3-2 (rularea 23), cifrele de atunci: zilele de test intrate în verdict înaintea confirmării, toate → 0; avantajul care dispare după ziua 14 e promovat în 91,0% → 10,7% din cazuri.
- **Ce NU schimbă:** producția, limitele, deciziile, pozițiile de studiu și celelalte 30 de brațe (aceleași intrări, ieșiri și bani). Nu se scrie nimic nou în `date\` în afara rândurilor obișnuite ale brațelor (`lab_strategii`, `lab_capital`, `lab_tranzactii`, `lab_mijloc`) și a stării lor din `laborator.json`.
- **Test nou: `tests/test_lab_22.py`, 4 verificări** (pică pe codul vechi: `experiment_invatare` nu există):
  - înregistrarea: 3 brațe U3, aceiași parametri înghețați, pe U1;
  - A: cu primul loc SHORT ocupat și primul loc LONG liber, intră LONG pe el; controlul ia locul 2 SHORT. La 3 LONG / 0 SHORT nu schimbă și notează „echilibrul”. Plus regula pură, pe 5 cazuri;
  - B: piața mereu prima rămâne 6 → 12 → 18 → 24 h și iese la ținerea maximă; cea care iese din top-5 iese la 12 h; controlul iese mereu la 6 h;
  - raportul: în `validare_raport()["invatare"]` și în clasament.
  - Actualizate: numărul experimentelor 30 → 33 în `test_lab_01/03/04/05/06`. `test_lab_09` exclude `exp_u3_inv_*` din lista celor 5 brațe U3 vechi.
  - `test_lab_22` trece și cu pandas 2.2.3.
- **Testele în cloud:** toate cele 115 suite trec cu cp1252 (pandas 3.0.5) pe codul de pe calculator de la 15:20 UTC (8fb35083d90a) plus acest pachet. Prima rulare, pe 2e0a3d606c3e, a prins `test_lab_09`, care număra brațele U3; l-am reparat.
- **NEÎNCĂRCAT, din cauza gărzii (a doua rulare la rând):**
  - la 15:20:33 garda era liberă: „merge bine” 2e0a3d606c3e la 15:20:07;
  - la re-stage-ul de dinaintea încărcării, `contabilitate_schema.py` avea mtime nou (15:20:31, [CONT]). L-am rebazat și am rulat din nou toată suita;
  - între timp a venit 8fb35083d90a: detectat la 15:20:53, instalat la 15:36:18, în probă până la 15:46:18;
  - am așteptat de la 15:29 până la 15:44, în pași de cel mult 5 minute. La final, garda era tot în probă.
  - Pachetul e pe calculator în `lab_gata\rularea24\` (CITESTE.txt + 13 fișiere). Înlocuiește `lab_gata\rularea23\`, care e inclus în el.
  - mtime-urile originalelor, la 15:20:
    - `pariuai\laborator.py` 1796908898759;
    - `pariuai\validare_companie.py` 1796908898016;
    - `pariuai\contabilitate_schema.py` 1796916031320;
    - `tests\test_lab_01/03/04/05/06/09/20.py`, neschimbate de la rularea 23.
- **Lecția:** cu 5 culoare și ~25 de minute pe actualizare (15 de teste pe calculator și 10 de probă), garda e liberă doar câteva secunde după fiecare „merge bine”. Pachetul trebuie să fie gata și testat ÎNAINTE de acel moment. La rularea 25 fac întâi re-stage-ul și testele, apoi aștept „merge bine” și încarc în primele secunde.
- **Rularea 25:**
  - încarc `lab_gata\rularea24\` (re-stage, mtime-urile, din nou toată suita dacă s-a schimbat ceva, apoi încărcarea imediat după „merge bine”);
  - după instalare verific pe stație:
    - cele 3 brațe `exp_u3_inv_*` în `lab_strategii`, cu prima intrare U1 la aceeași bară;
    - `laborator.validare.invatare`;
    - `comp_trial_dezvoltare` și `comp_trial_sigiliu`;
    - fotografia de 11.12 a K3 pe k3-2;
  - apoi M9: registrul comun al încercărilor (azi `lab_incercari` 87, `acad_trials` 559, `comp_trials` 40, plus încercările rețelelor: 62 orară, 128 la minut, 8 levier). Cu N-ul de acum (87), DSR-ul porții e prea îngăduitor.


### Rularea 25 — 10.12, 18:00 (ora României) — pachetul rularea 24 încărcat; M9: registrul comun al tuturor încercărilor, N-ul din DSR 87 → 924 (ÎNCĂRCAT)

- **Rularea 24 (k3-2 + brațele intrării de învățare), neîncărcată de două ori din cauza gărzii:** am făcut întâi re-stage-ul și toată suita, apoi am încărcat în primele secunde după „merge bine”, cum scria lecția.
  - la 16:00 UTC, originalele aveau aceleași mtime ca la rularea 24; peste ele venise 00ac8daa543e (`istoric.py`, `web.py`, `static\index.html`, `static\istoric.js`, `company\academy.py`, `tests\test_nav_01.py`, `tests\test_ai_32.py`), fără fișiere comune cu pachetul;
  - pe 00ac8daa543e + pachet: toate cele 117 suite trec cu cp1252 (7 min 26 s, `LOKY_MAX_CPU_COUNT=1 OMP_NUM_THREADS=1`, 2 în paralel);
  - „merge bine” 00ac8daa543e la 16:12:44 UTC; încărcat la 16:13:10 (13 fișiere, toate cu `expectedMtimeMs`, 0 respinse); „Cod nou detectat (521fac42ad40)” la 16:13:45.
  - în aceeași fereastră (16:13:12–16:13:26) au încărcat și [CONT], [RADAR] și compania; totul a fost detectat împreună ca 521fac42ad40: instalat la 16:29:27 (toate testele au trecut și pe calculator), „merge bine” la 16:39:32;
  - pe copia de la 16:31 UTC: `comp_trial_dezvoltare` și `comp_trial_sigiliu` sunt create; logul nu are avertismente ale laboratorului. Cele 3 brațe `exp_u3_inv_*` se înregistrează la primul pas al laboratorului după repornire (bara 16:00 UTC, la ~17:0x), deci le verific la rularea 26.
- **De ce M9 acum:** era următorul punct din plan, iar poarta U7 și verdictul laboratorului foloseau pentru DSR doar `lab_incercari` (87). Protocolul (C, „Deflated Sharpe”): „Folosește toate variantele … Nu alege N pentru a trece 95%”. În aplicație s-au încercat mult mai multe, în tabele pe care DSR-ul nu le vedea.
- **Schimbarea:** modulul nou `pariuai/validare_registru.py` (versiunea `m9-1`):
  - `n_comun(store)`, numai citire: reuniunea identităților din 8 surse și din registrul permanent. Sursele: `lab_incercari`, `acad_trials`, `comp_trials`, `acad_experimente`, contoarele `incercari` din `neuronal_istoric`, `neuronal_istoric_1m`, `levier_istoric` și `models.trials` (experții creierului). Un contor care scade (rețea refăcută de la zero) începe o epocă nouă (`e2#k`), deci încercările de după nu se pierd;
  - `sincron(store)`, o dată pe bară din `laborator._m9_pas`: `reg_incercari` (append-only, INSERT OR IGNORE; o încercare ștearsă din sursa ei rămâne numărată) și `reg_audit` (fotografia zilei: N pe surse, amprenta identităților, lanțul zilelor). `verifica` prinde orice rând șters din registru după fotografie;
  - `validare.n_dsr` = max(N laborator, N comun) intră în `validare.verdict` și `validare.raport` (care arată și `n_lab` și `registru_comun`); `validare_poarta.n_incercari_citire` (poarta U7, numai citire) folosește același N. Regula devine numai mai strictă.
  - `laborator.validare.m9`: încercările noi la bară, N pe surse, auditul.
- **Cifra înainte → după (copia reală de la 16:01 UTC):**
  - N în DSR: 87 → **924** (lab 87, academie 563, companie 40 + 3 experimente, rețeaua orară 64, la minut 134, levier 9, creier 24);
  - pragul SR* al DSR (la s_trials = 1/√T): +30,3% (T = 90 de zile: 0,262 → 0,341 Sharpe zilnic; T = 30: 0,453 → 0,590);
  - cea mai bună din 924 de strategii fără avantaj (cozi t4, 400 de simulări) trece DSR ≥ 0,95: 3,5% → **0,2%** la 90 de zile, 5,2% → 0,0% la 30 de zile. Prețul: o strategie cu avantaj real (Sharpe zilnic 0,3) trece în 11,7% → 3,0% din cazuri la 90 de zile;
  - contul principal (4 zile): DSR 0,0018 → 0,0003 (P4 neîndeplinit în ambele); brațele laboratorului au sub 5 zile, deci DSR-ul lor nu se raportează încă;
  - `sincron` pe copia reală: 924 de rânduri în 0,01 s; a doua rulare 0 noi; `n_comun` 0,003 s.
- **Ce NU schimbă:** nicio decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu; sursele de încercări rămân neatinse (numai citire). Scrie doar cele 2 tabele noi.
- **Test nou: `tests/test_lab_23.py`, 4 verificări** (pică pe codul vechi: `validare_registru` nu există):
  - N comun pe o bază cu toate cele 8 surse (inclusiv o rețea refăcută de la zero = epoca 2); `n_comun` nu scrie nimic;
  - permanența: sursa își șterge 3 încercări retrase, N nu scade; idempotent; ziua nouă are fotografia ei, în lanț; o ștergere din registru e prinsă;
  - poarta U7 citește N comun fără să creeze tabele; verdictul pe aceleași zile: SR* mai mare, DSR mai mic; cea mai bună din 924 fără avantaj trece mai rar cu N = 924 decât cu N = 87;
  - laboratorul îl rulează la bară, `"m9"` e în raport, tabelele sunt în `contabilitate_schema`.
  - Toate cele 118 suite trec cu cp1252 (pandas 3.0.5) pe 00ac8daa543e + pachetul rularea 24 + M9; `test_lab_23`, `test_lab_07`, `test_lab_10` trec și cu pandas 2.2.3.
- **În afara culoarului:** `contabilitate_schema.TABELE`: cele 2 tabele noi (controlul C11).
- **Încărcat la 16:39:49 UTC**, la 17 s după „merge bine” 521fac42ad40: 6 fișiere, toate cu `expectedMtimeMs` din re-stage-ul de la 16:39:25, 0 respinse. Copia e în `lab_gata\rularea25\` (CITESTE.txt + 6 fișiere).
  - în aceeași fereastră au încărcat și [AI] (16:39:47: `company\academy.py`, `company\experiment_c01.py`, `test_ai_33`, `test_comp_03`) și [ȘTIRI] (16:39:59: `news.py`, `stiri_alias/bing/gdelt.py`, `test_stiri_21/22`). Totul a fost detectat împreună ca 31c9ad8ca153 la 16:40:18;
  - ca să nu depind de noroc, am refăcut în cloud exact codul de pe calculator (31c9ad8ca153): toate cele **125** de suite trec cu cp1252 (6 min 37 s).
  - **Instalat** în 31c9ad8ca153 la 16:57:45 UTC (toate testele au trecut și pe calculator, ~17 min), în probă până la 17:07:45. „Merge bine” îl verific la rularea 26.
- **Partea a doua din M9** (setul final de test ținut deoparte, consultat o singură dată pe generație) există deja pentru companie (k3-2) și academie (examenul 2). Lipsește pentru brațele laboratorului: la 30 de zile, triere; apoi 14 zile sigilate înainte de verdictul de promovare.
- **Rularea 26:**
  - verific instalarea 31c9ad8ca153 și, pe stație, `reg_incercari` (~924+), `reg_audit` (rândul zilei), `laborator.validare.m9`, `n_incercari` în raportul validării și în poarta U7 (P4 „… 924 încercări în registru”);
  - verific cele 3 brațe `exp_u3_inv_*` în `lab_strategii`, cu prima intrare U1 la aceeași bară, și `laborator.validare.invatare`;
  - apoi propunerea [AI] 10.12 17:50 (rularea 34): pozițiile de studiu numai pe piețe cu spread < 1% la intrare (44 din 238 de poziții au adus 99,1% din pierderea studiului), ca braț de studiu cu raport pe ambele mulțimi; sau partea a doua din M9 (testul final sigilat al brațelor laboratorului).


### Rularea 26 — 10.12, 19:00 (ora României) — P4 partea 1: atribuția „cine adaugă efectiv valoare” la capital identic (mandatul 04 §5)

- **Verificat rularea 25:** 31c9ad8ca153 (M9 + pachetul rularea 24) instalat la 16:57:45 UTC, în probă până la 17:07:45 („merge bine”: vezi încărcarea de mai jos). Pe copia de la 16:58 UTC, `reg_incercari`, `reg_audit` și cele 3 brațe `exp_u3_inv_*` nu există încă: primul pas al laboratorului după repornire e la bara 16:00 UTC (~17:0x). Le verific la rularea 27. `lab_strategii` are 35 de brațe, `lab_incercari` 87.
- **De ce P4 acum:** e primul punct [LAB] nebifat din PLAN (mandatul 04, prioritate). Până acum, comparația g1 / regulă exista numai pe poziție (E1, 200 de semințe), fără P&L zilnic la capital identic, fără martorul instalat ca diferență pereche pe zile, fără execuția separată de selecție și fără 1.000 de traiectorii.
- **Schimbarea:** modulul nou `pariuai/validare_atributie.py` (`p4-1`, regulile înghețate cu amprenta 0a5a174143cd), din `laborator._p4_pas` o dată pe bară (recalculează numai la decizii sau etichete noi):
  - aceleași oportunități: numai barele × birourile decise de ambele modele, aceleași etichete (`lab_scenarii` h 6, mijloc, cost laborator + funding), același univers la T (`acad_coord_x`), aceeași mărime (w CRO), capital inițial identic 10.000 USD, ziua = ieșirea; o poziție fără etichetă nu intră la nicio politică;
  - politicile: martorul instalat (`coord-ctl-1`, regula simplă), g1, regula cost/funding (povara minimă la T, același sens și mărime), CASH, 1.000 de traiectorii „activ aleator la aceeași direcție” și 1.000 „direcție aleatoare pe același activ” (semințe fixate pe bară, birou, model și tip);
  - întâi selecția, apoi execuția: netul = mișcare + funding + cost, plus costul la 1,5× și 2× (numai componenta de cost);
  - metrica principală: diferența de P&L net ZILNIC în USD, cu intervalul 95% din bootstrap staționar pe blocuri de 5 zile; sub 14 zile „insuficient”. Separat: profitul absolut, randamentul, scăderea maximă pe P&L-ul realizat, expunerea, rotația, LONG / SHORT;
  - E07/E01/E03 în sesiunea americană (L–V 14:30–21:00 UTC) și în afara ei, pe direcție / cost / funding; contribuția fiecărui birou (contabil și cu / fără birou, la ponderi fixe);
  - setul `prospectiv` exclude reluarea din 10.12 (mandatul 03); `lab_atributie` = fotografia fiecărei stări noi a datelor (append-only).
- **Cifra înainte → după (copia reală de la 16:58 UTC, 2.236 de decizii, 254 de poziții etichetate, 4 zile, toate din reluare):**
  - politici comparate la capital identic, pe zile: 0 → 6 (martor, g1, cost/funding × 2, cash, 2 × 1.000 de traiectorii); traiectorii aleatoare 200 → 1.000;
  - martorul −874,06 USD (−8,74%, scădere max. 9,18%); g1 +162,93 USD (+1,63%, 2,67%); regula cost/funding pe pozițiile g1 +270,22 USD (+2,70%); cash 0;
  - g1 − martor: **+259,25 USD/zi [33,38; 485,11]**, „insuficient” (4 din 14 zile); la cost 1,5×: +197,60 [−57,52; 452,72]; la 2×: +135,95 [−148,43; 420,33];
  - **g1 − regula cost/funding: −26,82 USD/zi [−106,26; 52,62]**: regula simplă nu e bătută;
  - g1 față de 1.000 de traiectorii: percentila 98,9 (activ), 98,2 (direcție); martorul: 74,5 și 4,6;
  - execuția: g1 are mișcare +227,50, funding **+733,07**, cost **−797,64** USD (63,8 pb pe poziție, față de 29,5 la martor). Câștigul lui g1 vine din funding, iar costul lui e de 2,2 ori al martorului;
  - E07/E01/E03 (martorul): în sesiune 17 poziții, −293,54 USD (direcția −257,54); în afara ei 21 de poziții, −444,71 (direcția −399,32); costul doar −37,00 / −44,62. Pierderea e direcție, nu spread;
  - prospectiv: 0 decizii maturizate (toate cele 2.236 sunt din reluare) → „fără date”;
  - calculul durează 0,38 s; consistent cu E1 (martor −874,1, g1 +162,9, cost/funding +270,2).
- **Ce NU schimbă:** nicio decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu; numai citire din `acad_*` și `lab_scenarii`; scrie doar `lab_atributie`.
- **Test nou: `tests/test_lab_24.py`, 4 verificări** (pică pe codul vechi: `validare_atributie` nu există):
  - identitățile: P&L = Σ 10.000 × w × net; birourile însumează totalul; cash 0; șocul atinge doar costul; aceeași expunere și rotație la g1 și martor;
  - o selecție bună bate martorul și cele 1.000 de traiectorii (LCB > 0, percentila ≥ 99); martorul tras la întâmplare rămâne în bandă; semințe fixe; sub 14 zile „insuficient”;
  - fără viitor (etichetele de după acum nu schimbă nimic); reluarea exclusă din prospectiv; sesiunea L–V 14:30–21:00 UTC;
  - laboratorul îl rulează la bară; fotografia e append-only; `"atributie"` în raport; `lab_atributie` în schema C11.
- **În afara culoarului:** `contabilitate_schema.TABELE`: tabelul nou `lab_atributie` (controlul C11: 85 de tabele documentate, 0 nedocumentate pe copia reală).
- **Testele în cloud:** toate cele 126 de suite trec cu cp1252 (pandas 3.0.5), pe codul de pe calculator de la 16:59 UTC (31c9ad8ca153) plus acest pachet (5 min 10 s, `LOKY_MAX_CPU_COUNT=1 OMP_NUM_THREADS=1`, 2 în paralel). `test_cont_14` a picat o dată sub încărcarea paralelă (proba „tick” a cronometrului, o chestiune de timp) și trece singur, atât pe codul nou, cât și pe cel vechi. `test_lab_24` trece și cu pandas 2.2.3.
- **NEÎNCĂRCAT, din cauza gărzii:**
  - „merge bine” 31c9ad8ca153 la 17:07:49 UTC. Atunci pachetul nu era încă testat (suita a terminat la 17:12);
  - la 17:09:20 a fost detectat 8d6d15a9c592 (alt culoar), instalat la 17:25:28, în probă până la 17:35:28;
  - am așteptat de la 17:13 până la 17:28, în pași de cel mult 5 minute. Garda a rămas ocupată.
  - Între 17:24:20 și 17:25:28 ultimul eveniment era „Cod nou detectat” de peste 15 minute, dar supraveghetorul încă rula testele pe 8d6d15a9c592. N-am încărcat: o schimbare în timpul testelor putea respinge actualizarea altui culoar.
  - Pachetul e pe calculator în `lab_gata\rularea26\` (CITESTE.txt + 4 fișiere). mtime-urile originalelor la 17:28 UTC: `pariuai\laborator.py` 1796920787836, `pariuai\contabilitate_schema.py` 1796920788198 (neschimbate de la începutul rulării).
- **Lecția:** detectarea → instalarea a durat 16 min 8 s, iar proba încă 10 min. Pachetul de azi a fost gata la 5 minute după „merge bine”, iar alt culoar a încărcat după 1 min 31 s. La rularea 27 fac întâi re-stage-ul și suita, apoi încarc în primele secunde după următorul „merge bine”.
- **Rularea 27:**
  - încarc `lab_gata\rularea26\`: re-stage, mtime-urile, din nou toată suita dacă s-a schimbat ceva, apoi încărcarea imediat după „merge bine”;
  - verific pe stație: `reg_incercari` / `reg_audit` (M9), cele 3 brațe `exp_u3_inv_*` în `lab_strategii` și `laborator.validare.invatare` (rularea 24), apoi `lab_atributie` și `laborator.validare.atributie` după instalare;
  - apoi P4 partea 2: martorul „politica întreagă” (aleator potrivit ca frecvență de intrare, inclusiv abținerea), scăderea marcată orar la mijloc, realocarea CRO în contrafactualul fără birou.


### Rularea 27 — 10.12, 20:00 (ora României) — pachetul rularea 26 încărcat (P4 partea 1); P4 partea 2: martorul „politica întreagă” și scăderea marcată orar la mijloc

- **Verificat rularea 25 (M9 + brațele învățării), pe copia de la 18:03 UTC:**
  - `reg_incercari` 953 de rânduri (924 la încărcare; acum lab 90, academie 564, companie 40 + 4 experimente, rețeaua orară 68, la minut 146, levier 11, creier 30); `reg_audit` are rândul zilei 10.12 (`m9-1`, N 940 la fotografie). Registrul merge pe stație și crește singur.
  - cele 3 brațe `exp_u3_inv_*` (control, A „latura flexibilă”, B „prelungire”) sunt în `lab_strategii` (38 de brațe) și în `lab_incercari` (87 → 90). Fiecare are 2 intrări U1, identice între ele (cost 2,00 USD): încă n-a apărut niciun caz în care A sau B să schimbe ceva. Le compar când apar.
- **Încărcat pachetul rularea 26 (P4 partea 1):**
  - pe codul de pe calculator (8687b11cb519) + pachet: toate cele 129 de suite trec cu cp1252 (7 min 20 s), gata la 18:10 UTC;
  - „merge bine” 8687b11cb519 la 18:11:53; încărcat la 18:12:2x: `laborator.py`, `validare_atributie.py`, `test_lab_24.py`. `contabilitate_schema.py` a fost respins (mtime): [CONT] îl rescrisese la 18:12:11 (plus `company/finance.py`, `orchestration.py`, `risk_control.py`, `tests/test_cont_18.py`);
  - re-stage, am pus intrarea `lab_atributie` peste versiunea lor (TABELE 90, cu `reper_zi` și `lab_atributie`), încărcat la 18:12:54 cu `expectedMtimeMs`. Totul a fost detectat împreună ca **d0ceca6f2c91** la 18:13:10;
  - am refăcut în cloud exact codul d0ceca6f2c91: toate cele **130** de suite trec cu cp1252 (7 min 01 s).
  - **Instalat** în d0ceca6f2c91 la 18:35:00 UTC (testele pe calculator au durat 21 min 50 s, față de ~16 min înainte); „merge bine” la 18:45:06.
  - **Lecția:** o încărcare cu un fișier respins scrie totuși restul. Timp de 43 s, pe calculator a stat `laborator.py` nou cu schema fără `lab_atributie` (C11 ar fi picat). Data viitoare încarc întâi, singur, fișierul din afara culoarului; dacă e respins, rebazez înainte să scriu altceva.
- **De ce P4 partea 2 acum:** e restul punctului P4 din PLAN (mandatul 04 §5). Reperele aleatoare din p4-1 trăgeau instrumentul sau sensul numai pe barele unde politica intrase, deci nu vedeau valoarea momentului și a abținerii (~89% din bare sunt abținere). Iar scăderea maximă se măsura numai pe P&L-ul realizat pe zi.
- **Schimbarea:** `pariuai/validare_atributie.py` → `p4-2` (regulile noi au altă amprentă):
  - **martorul „politica întreagă”** (`_aleator_politica`), 1.000 de traiectorii pe fiecare politică: pe FIECARE bară × birou decis de ambele modele (1.144 de locuri, inclusiv cele cu abținere), intrarea se trage cu p = pozițiile politicii pe birou / barele biroului. Instrumentul se trage din universul la T, sensul după ponderea LONG a politicii pe birou, mărimea e media politicii pe birou. Sămânța e fixată pe bară, birou și model;
  - diferențele noi pe zi, cu interval din bootstrap pe blocuri de 5 zile: `g1_minus_aleator_politica` și `martor_minus_aleator_politica`. Sunt adăugate la sfârșitul listei, deci semințele perechilor vechi rămân aceleași;
  - verdictul „g1_adauga_valoare” cere acum, în plus, LCB 95% > 0 și față de politica aleatoare. Regula devine numai mai strictă;
  - **scăderea marcată orar la mijloc** (`scadere_orara`): fiecare poziție e marcată în fiecare din cele 6 ore pe mijlocul Kraken (`lab_scenarii` h = 1, cumulat). Costul întreg se ia la intrare (valoarea de lichidare), fundingul pro rata, iar la ora 6 intră netul exact. O oră lipsă înseamnă interpolare liniară, numărată în `fara_traseu`. Se citesc numai etichetele cu ts + 1 h ≤ acum.
- **Cifra înainte → după (copia reală de la 18:03 UTC: 2.288 de decizii, 259 de poziții, 4 zile, toate din reluare):**
  - repere care trag și momentul (abținerea): 0 → 2 (1.000 de traiectorii pe fiecare politică); intrări potrivite: g1 126 față de 125,7 în medie, martorul 133 față de 133,0;
  - **martorul −935,08 USD față de politica aleatoare cu aceeași activitate −416,04 (p5 −807,63, p95 −80,44): percentila 2,0.** Regula instalată e mai proastă decât 98% din politicile la întâmplare. Pe reperul vechi (instrumentul tras pe aceleași bare) era la percentila 74,2. Pierderea vine din MOMENTUL intrărilor, nu din instrument. Martor − politica aleatoare: −129,76 USD/zi [−304,89; 45,37];
  - **g1 +156,82 USD: percentila 97,1** (media aleatoare −349,67, p95 +43,81). g1 − politica aleatoare: +126,62 USD/zi [**−9,45**; 262,69]. Pe reperul vechi (+130,37 [45,37; 225,91]) LCB era pozitiv; pe cel nou nu mai e. Avantajul g1 nu e încă dovedit („insuficient”, 4 din 14 zile);
  - **scăderea maximă: realizat pe zi → marcat orar la mijloc: martorul 9,35% → 11,11%; g1 2,67% → 7,53%.** Riscul g1 era subestimat de 2,8 ori (3 din 126 de poziții fără traseu orar complet);
  - calculul durează 0,63 → 0,82 s (se refăce doar când apar date noi); cifrele p4-1 rămân identice (aceleași 4 zile, aceleași semințe).
- **Ce NU schimbă:** nicio decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu. Numai citire; scrie tot în `lab_atributie`.
- **Test nou: `tests/test_lab_25.py`, 4 verificări** (pică pe codul vechi: versiunea `p4-1`, fără `politica_g1` / `scadere_orara`):
  - instrumentele se mișcă împreună, iar g1 intră numai pe barele bune. Reperul vechi vede 0 avantaj (media = g1); politica întreagă: percentila 100, LCB +14,71 USD/zi > 0; martorul aleator rămâne la percentila 21,5;
  - un g1 care copiază martorul rămâne în bandă (21,9) și nu primește verdictul;
  - scăderea orară: LONG −100, −100, 0, +100, +150 pb cu cost 20 → 2,2% (pe realizat 0%); fără traseu 0,2%; SHORT 2,456%;
  - fără viitor: etichetele de 1 h de după „acum” nu intră.
  - `tests/test_lab_24.py`: versiunea se citește din modul (`A.VERSIUNE`), nu „p4-1” fix.
  - Toate cele 131 de suite trec cu cp1252 (pandas 3.0.5) pe d0ceca6f2c91 + p4-2; `test_lab_24` și `test_lab_25` trec și cu pandas 2.2.3.
- **Rămâne din P4:** realocarea CRO în contrafactualul „fără birou” (acum aditiv, la ponderi fixe) și setul prospectiv, care va avea date după primele decizii maturizate din afara reluării.
- **Încărcat p4-2 la 18:45:2x UTC**, la ~15 s după „merge bine” d0ceca6f2c91: 3 fișiere, cu `expectedMtimeMs` din re-stage-ul de la 18:45:05, 0 respinse. Copia e în `lab_gata\rularea27\` (CITESTE.txt + 3 fișiere).
- **Pasul 6 (18:55 UTC):** p4-2 a fost detectat împreună cu [RADAR] (18:45:37: `radar_ceo_instrument.py`, `web.py`, `static/index.html`, `test_radar_20`) și [ȘTIRI] (18:45:42: `stiri_surse.py`, `test_stiri_02`, `test_stiri_24`), ca **d66ecb74533e**, la 18:45:36. Testele încă rulau pe calculator (la d0ceca6f2c91 au durat ~22 min, deci instalarea vine pe la ~19:07). Am refăcut în cloud starea finală de pe calculator: toate cele **133** de suite trec cu cp1252 (7 min 44 s). Fișierele [RADAR] / [ȘTIRI] au apărut după „Cod nou detectat”, deci supraveghetorul le va prinde probabil ca o a doua actualizare. Pe copia de la 18:55, `lab_atributie` nu există încă: primul pas al laboratorului după repornire n-a rulat (`laborator.json` e tot de la 17:53).
- **Rularea 28:**
  - verific instalarea p4-2 și, pe stație, `lab_atributie` (rânduri `p4-1` de la primul pas după 18:35, apoi `p4-2`), `laborator.validare.atributie` (`politica_g1`, `scadere_max_pct_orar_mijloc`) și primele decizii din afara reluării în setul prospectiv;
  - apoi partea a doua din M9 (testul final sigilat al brațelor laboratorului: 30 de zile triere, apoi 14 zile sigilate) sau N3 (`coord-ctl-2`: refuză intrarea când costul de ieșire estimat din date anterioare consumă avantajul). Martorul nou arată că pierderea martorului vine din momentul intrărilor, deci N3 e următorul punct cu valoare.


### Rularea 28 — 10.12, 21:00 (ora României) — N3: E07/E01/E03, sesiunea și costul execuției măsurate separat, coord-ctl-1 față de coord-ctl-2 (preînregistrat) + reparația p4-2 (GATA, NEÎNCĂRCAT; încărcarea mea în timpul testelor a respins 42687cf0e2fd)

- **Rularea 27 (p4-2) a fost RESPINSĂ, din vina altui test:** d66ecb74533e (p4-2 + [RADAR] + [ȘTIRI]) a picat la 19:03:57 UTC pe `test_radar_17.py` (`radar_control.pagina(lipsa)` apelat de două ori, cu `as_of` în milisecunde diferite). Supraveghetorul a revenit la d0ceca6f2c91, iar revenirea a șters `test_lab_25.py` și a pus la loc `validare_atributie.py` p4-1 și `test_lab_24.py` vechi.
  - [RADAR] și-a reparat testul (ceas fix, `acum_ms=ACUM`) și a reîncărcat la 19:05:17 → 42687cf0e2fd (în teste pe calculator de la 19:05:44);
  - pe stație rulează p4-1: `lab_atributie` are rândul `p4-1` de la 19:00 UTC (2.288 de decizii, 259 de poziții, 4 zile). Asta verifică instalarea p4-1;
  - **Reparația:** p4-2 (`validare_atributie.py`, `test_lab_24.py`, `test_lab_25.py`, neschimbate față de rularea 27) intră din nou, împreună cu N3.
- **De ce N3 acum:** e următorul punct [LAB] din PLAN, iar mandatul 04 §1 cere: „Extinde experimentul N3 astfel încât efectul sesiunii și costul execuției să fie măsurate distinct.” P4 arătase pierderea E07/E01/E03 doar pe orizont (în sesiune / în afara ei), fără intrare și ieșire separate, fără estimarea costului de ieșire din date anterioare și fără varianta care refuză.
- **Schimbarea:** modulul nou `pariuai/validare_n3.py` (`n3-1`, regulile înghețate cu amprenta 9e6472bf7534), din `laborator._n3_pas` o dată pe bară (recalculează numai la decizii sau etichete noi, 0,24 s; din cache 0,003 s):
  - pozițiile martorului `coord-ctl-1` (h 6, pondere CRO > 0) pe E07, E01, E03; bid / ask la intrare și la ieșirea după 6 h din `lab_scenarii` (sp0, sp1, mijlocul, fundingul);
  - netul descompus EXACT (restul 0,000000 pb pe datele reale) în mișcare la mijloc, intrare (½ spread + alunecare), ieșire (½ spread + alunecare), comision și funding;
  - clasa de sesiune a intrării și a ieșirii (`sesiune` L–V 14:30–21:00 UTC, `afara`, `weekend`), celulele intrare → ieșire;
  - `coord-ctl-2`: aceleași decizii, dar refuză când costul estimat (10 + 6 + sp0/2 + ŝp1/2, cu ŝp1 = mediana spreadului simbolului în clasa de sesiune a IEȘIRII, din cotațiile cu ts în (T − 14 zile, T], minimum 5) depășește bugetul de cost al biroului la T (R04). Cotație lipsă → eticheta `cotatie_lipsa`, iar decizia martorului rămâne;
  - martorul refuzului: 1.000 de refuzuri aleatoare de același număr (sămânță fixă), cu percentila; pierderile evitate și câștigurile ratate (număr și USD); de unde vine ce s-a evitat (direcție sau execuție) și marja refuzului;
  - diferența zilnică ctl-2 − ctl-1 în USD (capital 10.000 USD, ponderea CRO), bootstrap staționar pe blocuri de 5 zile; sub 14 zile „insuficient”;
  - eroarea estimării costului de ieșire (estimat față de obținut, pe clasa ieșirii);
  - **preînregistrarea:** rândul `N3-E07-E01-E03-sesiune-cost-n3-1` din `acad_experimente` (ipoteza, comparația cu amprenta, criteriul), scris O SINGURĂ DATĂ. `creat_la` = prima bară după instalare. Verdictul se dă numai pe setul `preinregistrat` (decizii prospective cu T ≥ `creat_la`): ≥ 14 zile, LCB 95% > 0 ȘI percentila ≤ 5, altfel „neconcludent”. Seturile `prospectiv`, `toate` (cu reluarea) și `toate_birourile` sunt exploratorii;
  - N3 intră în registrul comun M9 ca încercare: N 964 → 965 (copia reală).
- **Cifra (copia reală de la 19:00 UTC; 41 de poziții ctl-1 pe E07/E01/E03, 4 zile, 40 din reluare):**
  - **pierderea −810,65 USD = mișcare −722,60 (89,2%) + execuție −87,54 (10,8%: intrare −23,72, ieșire −26,18, comision −37,64) + funding −0,50.** Pe poziție: −203,7 pb, din care execuția −22,9 pb;
  - **efectul sesiunii e în direcție, nu în cost:** intrările în sesiune au mișcarea −0,5 pb pe poziție (n 10, net −21,8); cele din afara ei −239,1 pb (n 31, net −262,4). Cea mai proastă celulă e „afară → ieșire în sesiune”: −334,2 pb mișcare (n 10). Execuția e −22,6 … −23,4 pb în toate celulele;
  - **spreadul la ieșire aproape nu depinde de sesiune:** ½ spread obținut 3,68 pb (ieșire în sesiune) față de 3,44 (în afara ei). Estimarea din date anterioare: 4,02 / 2,38 pb, eroarea absolută mediană 1,1 pb;
  - **ctl-2:** refuză 13 din 41 de poziții, evită 12 pierderi (558,68 USD) și ratează 1 câștig (2,86 USD). ctl-2 −254,82 față de ctl-1 −810,65 USD; percentila 0,4 față de refuzul aleator; +138,96 USD/zi [30,67; 247,25], „insuficient” (4 din 14 zile). **Dar din cei 555,82 USD evitați, 532,26 (95,8%) sunt direcție și doar 23,92 execuție, iar marja mediană a refuzului e 0,65 pb.** Refuzul nimerește intrările proaste prin legătura cu sesiunea, nu prin cost;
  - toate birourile (exploratoriu, 135 de poziții): execuția e 30,0% din pierdere; ctl-2 refuză 44, evită 683,68 USD, ratează 112,03, percentila 6,5;
  - prospectiv: 1 poziție (−28,38 USD), 0 refuzate; preînregistrat: 0 (începe după instalare).
- **Ce am învățat:** ipoteza „pierderea E07/E01/E03 vine din costul ieșirii într-o sesiune slabă” e respinsă pe datele de acum (10,8% din pierdere; spread la ieșire aproape identic). Pierderea e direcția intrărilor din afara sesiunii americane. Următoarea ipoteză de preînregistrat: `coord-ctl-3`, care pe acțiunile tokenizate intră numai cu intrarea în sesiune, comparat cu ctl-1 și cu ctl-2 pe aceleași decizii.
- **Ce NU schimbă:** nicio decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu. ctl-2 e numai o contabilitate contrafactuală. Numai citire din `acad_decizii`, `acad_coord_x`, `lab_scenarii` și `spread_istoric`; scrie doar rândul N3 din `acad_experimente` (tabel existent, documentat în C11), deci fără tabel nou și fără `contabilitate_schema.py`.
- **Test nou: `tests/test_lab_26.py`, 4 verificări** (pică pe codul vechi: `validare_n3` nu există):
  - descompunerea = eticheta `experiment_scenarii.net_pb` în 300 de cazuri (LONG și SHORT, rest < 1e-9); clasele de sesiune (14:29 / 14:30 / 21:00, vineri 20:59, weekend);
  - pe un birou cu spread 40 pb în sesiune și 5 pb în rest (mijloc fix), ctl-2 refuză exact cele 45 de intrări „afară → ieșire în sesiune”: evită 173,12 USD, toți din execuție, la percentila 0,0; pe setul preînregistrat (≥ 14 zile) verdictul e `ctl2_adauga_valoare`. Cu spread egal peste tot nu refuză nimic („neconcludent”). Reluarea e exclusă din prospectiv, iar deciziile dinaintea preînregistrării din verdict;
  - fără viitor: decizii cu T + 7 h ≤ acum; o schimbare a cotațiilor de după T nu mută estimarea pentru T; un simbol fără cotații → `cotatie_lipsa` pe toate pozițiile lui, 0 refuzuri;
  - preînregistrarea se scrie o dată (amprenta, `creat_la` neschimbat la rulările următoare); laboratorul rulează N3 la bară și „n3” e în raport.
  - `test_lab_24`, `test_lab_25`, `test_lab_26` trec și cu pandas 2.2.3.
- **Testele în cloud:** toate cele 134 de suite trec cu cp1252 (pandas 3.0.5) pe 42687cf0e2fd + pachet (7 min 30 s). Baza d66ecb74533e refăcută în cloud la 19:00 (înainte de respingere): 133 din 133.
- **ÎNCĂRCAREA A PICAT DIN VINA MEA și a respins și actualizarea [RADAR]:**
  - am încărcat la 19:19:32 UTC (ora fișierelor pe calculator), la 13 min 48 s după „Cod nou detectat (42687cf0e2fd)” (19:05:44). Deci garda NU era liberă nici după literă. Am socotit ora din cap, fără `date -u`, și am crezut că trecuse de 19:20:44. În plus, testele pe calculator durează acum ~22 min, iar lecția mea din rularea 26 spunea să nu încarc cât rulează;
  - am scris întâi `validare_n3.py`, apoi `validare_atributie.py`, `laborator.py`, `test_lab_24.py` (toate cu `expectedMtimeMs`, 0 respinse), `test_lab_25.py` și `test_lab_26.py`;
  - pe calculator rula tocmai `test_lab_24` (cel vechi). El importase `laborator.py` vechi, iar `inspect.getsource(Laborator.step)` a citit fișierul NOU cu numerele de linie vechi (+2 linii mai sus), deci a extras alt text. La 19:20:49: „Actualizare respinsă … test_lab_24.py … AssertionError”, revenire la d0ceca6f2c91. Revenirea a șters pachetul meu și fișierele [RADAR] (`radar_ceo_birou.py`, `radar_ceo_instrument.py`, `test_radar_20/21`, plus `web.py`, `index.html`, `test_radar_17` vechi);
  - am reprodus cauza în cloud: import → fișierul se schimbă → `getsource` dă False; citit din fișierul de acum (ast), True;
  - la 19:21:33, [ȘTIRI] a reîncărcat (`stiri_surse.py`, `test_stiri_02/24`) → 01b8b27ff671, în teste de la 19:21:51 (instalarea ~19:44, „merge bine” ~19:54). Garda mea ar fi trebuit să aștepte peste 15 minute, deci NU am mai încărcat.
- **Ce am făcut ca să nu se repete:**
  - toate testele mele care verificau sursa laboratorului cu `inspect.getsource` o citesc acum din fișierul de ACUM, cu ast: `test_lab_24.py` și `test_lab_26.py` (`_metoda`), `test_lab_11.py`, `test_lab_18.py`, `test_lab_19.py`, `test_lab_20.py`, `test_lab_23.py` (`_sursa`). Verificarea e aceeași, dar nu mai depinde de momentul încărcării. Alte culoare au încă teste vulnerabile la fel: `test_ai_30.py`, `test_ai_33.py` (`inspect.getsource(academy.pas)`) și `test_stiri_20.py` (notat în AUDIT);
  - regula mea de acum: `date -u` chiar înainte de decizie, comparat cu ora evenimentului; încarc NUMAI după „merge bine” sau „Actualizare respinsă”, niciodată după un „Cod nou detectat” fără „instalată” / „respinsă” după el, oricât ar fi de vechi ([RADAR] propune aceeași regulă în AUDIT);
  - fișierele [RADAR] din 42687cf0e2fd, exact cum erau pe calculator la 19:10 UTC, sunt copiate în `lab_gata\rularea28\radar\` (CITESTE.txt), ca [RADAR] să le reîncarce fără să le refacă.
- **Pachetul e gata pentru rularea 29 în `lab_gata\rularea28\`** (CITESTE.txt + 11 fișiere: cele 6 de mai sus și cele 5 teste întărite): baza 01b8b27ff671 (d0ceca6f2c91 + [ȘTIRI] 19:21:33) + pachet, toate cele 133 de suite trec cu cp1252. mtime-urile originalelor la 19:23 UTC: `pariuai\laborator.py` 1796926346525, `pariuai\validare_atributie.py` 1796926346925 (p4-1), `tests\test_lab_24.py` 1796926346940, `test_lab_11` 1796891008551, `test_lab_18` 1796902150379, `test_lab_19` 1796905072150, `test_lab_20` 1796919197181, `test_lab_23` 1796920788659. `validare_n3.py`, `test_lab_25.py` și `test_lab_26.py` nu există pe calculator.
- **Rularea 29:**
  - întâi încărcarea `lab_gata\rularea28\`: re-stage, mtime-urile, suita pe baza de atunci, apoi încărcarea în primele secunde după un „merge bine” sau „respinsă”;
  - după instalare verific pe stație: `acad_experimente` are rândul `N3-E07-E01-E03-sesiune-cost-n3-1` (cu `creat_la`), `laborator.validare.n3`, `lab_atributie` cu `p4-2`, N în registrul comun +1;
  - apoi preînregistrez `coord-ctl-3` (intrare numai în sesiune pe acțiunile tokenizate), comparat pe aceleași decizii.



### Rularea 29 — 10.12, 22:00 (ora României) — pachetul rularea 28 (N3 + p4-2) încărcat după „merge bine”, RESPINS de un test [COMPANIE] care pică pe Windows la curățenie; reparația pentru toate testele vulnerabile e gata (`lab_gata\rularea29\`); ctl-3 studiat

- **Verificat rularea 28 (pe copia de la 20:02 UTC):** pachetul nu fusese încărcat (garda). Pe stație rula p4-1: `lab_atributie` are 2 rânduri `p4-1` (bara 19:00 UTC: 2.288 de decizii; bara 20:00: 2.314 decizii, 262 de poziții). `reg_incercari` 953 → 973. `acad_experimente` are 4 rânduri (E1, E2, E3, C01), fără N3. mtime-urile originalelor pe care le schimb erau aceleași ca la 19:23 UTC (`laborator.py` 1796926346525, `validare_atributie.py` 1796926346925, `test_lab_24` 1796926346940, `test_lab_11/18/19/20/23` neschimbate).
- **Testele în cloud, înainte de încărcare:** pe codul de pe calculator (42687cf0e2fd = d0ceca6f2c91 + [RADAR]) + pachet, toate cele **134** de suite trec cu cp1252 (pandas 3.0.5, 6 min 50 s). `test_lab_26` pică pe codul vechi (`ImportError: validare_n3`).
- **Garda, cu `date -u` înainte de fiecare decizie:** 42687cf0e2fd detectat la 19:52:31, instalat la 20:11:03, „merge bine” la 20:21:07. Am re-stage-uit cele 8 fișiere la 20:19 (mtime-uri neschimbate) și am așteptat „merge bine”, fără să încarc în timpul testelor sau al probei.
- **Încărcat la 20:21:35–20:21:37 UTC** (28–30 s după „merge bine”), 11 fișiere, toate cu `expectedMtimeMs`, **0 respinse**. Ordinea: modulele noi întâi (`validare_n3.py`, `validare_atributie.py`), apoi testele, `laborator.py` ultimul. Prima încercare, la 20:21:2x, a fost refuzată de unealtă înainte să scrie ceva: `stagedPath` trebuie să fie în `outputs`, nu în `uploads`. Am copiat în `outputs\r29` (identic octet cu octet cu `lab_gata\rularea28\`) și am reluat.
- **Detectat ca 9e05e6ba2982 la 20:22:08**, împreună cu:
  - sesiunea principală: `company/urmeaza.py`, `company/statie.py`, `company/coordinator.py`, `web.py`, `static/index.html`, `test_comp_06/07` (20:21:25). Revenirea de la 19:49:57 le ștersese: pe calculator rămăseseră numai fișierele .pyc;
  - [AI]: `brain.py`, `tranzactii_minte.py`, `test_ai_27/30/31/32/34` (20:21:38–39).
  - am refăcut în cloud exact starea 9e05e6ba2982: toate cele **137** de suite trec cu cp1252 (6 min, terminat la 20:28:50 UTC).
- **Studiul (copia de la 20:02 UTC, codul pachetului rulat local, numai citire):**
  - P4 (`p4-2`): 2.340 de decizii, 264 de poziții, 4 zile. g1 − martor: **+309,47 USD/zi [83,61; 535,33]**. g1 − politica aleatoare: **+147,61 [11,47; 264,14]**, față de +126,62 [−9,45; 262,69] la rularea 27; LCB a trecut peste 0, dar sunt tot 4 zile din reluare („insuficient”). Martor − politica aleatoare: −147,44 [−324,16; 29,27]. g1 − cost/funding: −26,82 [−106,26; 52,62]: regula simplă tot nu e bătută. Scăderea maximă marcată orar: martorul 11,11%, g1 7,53%. **Setul prospectiv are prima zi** (după reluare): g1 +0,89%, martorul −0,57%.
  - N3 (`n3-1`): aceleași 41 de poziții ctl-1 pe E07/E01/E03. Prospectiv: 1 poziție, −28,38 USD, intrată în afara sesiunii (mișcare −260,1 pb), nerefuzată de ctl-2. Preînregistrat: 0 (rândul se scrie la prima bară după instalare).
  - **ctl-3 exploratoriu (refuză intrările din afara sesiunii americane L–V 14:30–21:00 UTC):** refuză 31 din 41 de poziții (−76% din tranzacții). ctl-3 −7,83 USD față de ctl-1 −810,65; evită 931,44 USD, ratează 128,63; percentila 1,8 față de 1.000 de refuzuri aleatoare de același număr (adică față de ctl-1 tăiat la întâmplare la același număr de tranzacții).
  - **Ce am învățat:** ipoteza ctl-3 e formată pe aceleași 4 zile din reluare, deci cifra de mai sus NU e o dovadă. În plus, taie 3/4 din tranzacții, iar o variantă cu mai puține tranzacții nu e o îmbunătățire decât dacă bate tăierea aleatoare la același număr. De aceea o preînregistrez separat, înainte de date noi, nu o adaug la ctl-2.
- **Ce NU schimbă:** nicio decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu. Pachetul doar citește din `acad_*`, `lab_scenarii` și `spread_istoric`, scrie în `lab_atributie` (append-only) și în rândul N3 din `acad_experimente`.
- **Pasul 6: 9e05e6ba2982 a fost RESPINS la 20:31:23 UTC, nu pe cod, ci pe ștergerea directorului temporar din `test_comp_02.py`:** `PermissionError: [WinError 32] … m.db`, în `tempfile.py … onexc … _os.unlink(path)`. Toate verificările din test trecuseră; Windows nu a lăsat ștergerea unui fișier încă deschis. Supraveghetorul a revenit la 42687cf0e2fd: au dispărut `validare_n3.py`, `test_lab_25/26`, iar `laborator.py`, `validare_atributie.py` (p4-1) și `test_lab_*` sunt din nou cele vechi. Au căzut odată cu el și „Cine urmează?” / „Stația” (sesiunea principală) și U8 [AI]. În cloud aceeași stare trecea 137/137, pentru că pe Linux fișierul deschis se poate șterge.
  - E a doua respingere din aceeași cauză în 45 de minute (19:49:57 pe `test_ai_31`). Pe codul de acum, 13 teste au `TemporaryDirectory()` fără `ignore_cleanup_errors=True`: `test_lab_18/19/20/21/23` (ale mele), `test_comp_02/03/05`, `test_nav_01`, `test_ai_27/30/31/32` (reparate de [AI] în `ai_gata\rularea38\`, căzute și ele la revenire).
  - La 20:32:40 era deja în teste 231e00c5b1ad ([CONT], încărcat la 20:32:15). „Merge bine” vine pe la ~21:02, peste limita mea de 15 minute, așa că reparația NU o încarc în această rulare.
  - **Reparația, gata pentru rularea 30, în `lab_gata\rularea29\`** (CITESTE.txt + 17 fișiere):
    - pachetul rulării 28, neschimbat;
    - `TemporaryDirectory(ignore_cleanup_errors=True)` în `test_lab_18/19/20/21/23`, iar în afara culoarului în `test_comp_02/03/05` și `test_nav_01`. Acolo e o singură modificare pe linie; fișierele nu sunt în pachetul niciunui culoar;
    - testul nou `tests/test_lab_27.py` (20 de verificări). Cu blocarea Windows simulată (`os.unlink` → PermissionError pe .db), `TemporaryDirectory()` pică, iar cu argumentul trece. Verifică cu ast că cele 9 fișiere nu mai au apeluri vulnerabile. Pe codul vechi pică (`test_lab_18`: liniile 108, 151, 186). Pentru celelalte culoare doar afișează (nu pică) ce a rămas vulnerabil, ca să nu blocheze pachetele aflate pe drum (`test_ai_27/30/31/32`).
  - Suita în cloud pe 231e00c5b1ad + pachet: toate cele **136** de suite trec cu cp1252 (6 min 10 s).
  - Garda (verificată până la 20:52): 231e00c5b1ad a fost instalat la 20:51:54, iar proba ține până la 21:01:54. Am așteptat 15 minute de la 20:42, deci NU am încărcat.
- **Ce am învățat:** suita în cloud (Linux) nu vede blocarea fișierelor de pe Windows, deci „trece în cloud” nu garantează „trece pe calculator”. Un test care pică la curățenie, după toate verificările, respinge o actualizare întreagă cu 3 culoare în ea. Garda „unul câte unul” nu ajută aici; ajută numai testele care nu pot pica la curățenie.
- **Rularea 30:**
  - încarc ÎNTÂI `lab_gata\rularea29\`: re-stage, compar mtime-urile din CITESTE.txt, rulez din nou suita dacă s-a schimbat ceva și încarc imediat după „merge bine” 231e00c5b1ad (~21:02 UTC) sau după „respinsă”. Dacă [AI] / sesiunea principală au atins între timp `test_comp_*` / `test_nav_01`, îmi refac linia peste versiunea lor;
  - după instalare verific pe stație: rândul `N3-E07-E01-E03-sesiune-cost-n3-1` (cu `creat_la`), `laborator.validare.n3`, `lab_atributie` cu `p4-2`, N în registrul comun +1;
  - preînregistrez ctl-3 ca rând NOU în `acad_experimente` (alt `creat_la`, aceleași decizii ctl-1). Criteriul: ≥ 14 zile pe setul de după preînregistrare, LCB 95% > 0, percentila ≤ 5 față de tăierea aleatoare la același număr, plus Holm pe cele 2 ipoteze N3 (ctl-2, ctl-3). Mandatul 05 (U5 [AI]: acțiunile tokenizate numai după calendarul de sesiune) cere exact această măsurătoare;
  - U1 [LAB] (examenul „Cine urmează?”) după ce `uf_prognoze` / `uf_rezultate` apar pe stație (urmeaza.py intră cu 9e05e6ba2982).


### Rularea 30 — 10.12, 23:00 (ora României) — reparația rulării 29 ÎNCĂRCATĂ și INSTALATĂ: N3 + p4-2 + testele care nu mai pică pe Windows (e23338626c8c, „merge bine” 21:31:54 UTC); N3c (ctl-3 și ctl-4) gata pentru preînregistrare (`lab_gata\rularea30\`)

- **Verificat rularea 29:** pachetul `lab_gata\rularea29\` (N3 `n3-1`, p4-2, `TemporaryDirectory(ignore_cleanup_errors=True)` în `test_lab_18/19/20/21/23`, `test_comp_02/03/05`, `test_nav_01`, testul nou `test_lab_27`) nu fusese încărcat (garda). La 21:00 UTC mtime-urile celor 13 originale erau exact cele din CITESTE.txt, iar 231e00c5b1ad era versiunea de pe calculator (suita 136/136 în cloud, rularea 29). 231e00c5b1ad a dat „merge bine” la 21:01:58.
- **Schimbarea: încărcat la 21:02:33–21:02:35 UTC**, la 35 s după „merge bine”. 17 fișiere, toate cu `expectedMtimeMs`, **0 respinse**. Ordinea: `validare_n3.py`, `validare_atributie.py`, testele, apoi `laborator.py` ultimul.
- **În același minut au încărcat încă trei culoare:** [ȘTIRI] la 21:02:19 (`stiri_alias.py`, `stiri_surse.py`, `test_stiri_25/26`), [RADAR] la 21:02:31 (`radar_dominanta.py`, `test_radar_22`) și sesiunea principală la 21:02:45–21:03:03 (`company/urmeaza.py`, `statie.py`, `coordinator.py`, `engine.py`, `web.py`, `index.html`, `test_comp_06/07`). Toate au intrat într-un singur cod, **e23338626c8c**, detectat la 21:03:30. Am refăcut local amprenta supraveghetorului (sha1 pe căile Windows): 231e00c5b1ad + cele patru pachete = e23338626c8c, 240 de fișiere. Codul instalat e exact cel testat, plus pachetele celorlalți.
- **Instalat la 21:21:49, cu toate testele Windows trecute; „merge bine” la 21:31:54.** `test_comp_02/03/05` și `test_nav_01` au trecut pe Windows, deși două respingeri veniseră din această cauză (19:49:57, 20:31:23). Log 21:21:47–21:30:25: 11 mesaje info, 0 avertismente, 0 erori.
  - **Cifra:** apeluri `TemporaryDirectory()` care pot respinge o actualizare la curățenie pe Windows: **24 în 13 fișiere → 5 în 4 fișiere**. Cele 4 rămase sunt `test_ai_27/30/31/32`, reparate de [AI] r40, aflat acum în teste în a72a5642f357. Respingeri din cauza curățeniei: 2 în ultimele 2 ore → 0 la această instalare.
  - Pe stație: `lab_atributie` are ultimul rând `p4-1` la bara 21:00 (2.340 de decizii, 264 de poziții), iar `acad_experimente` are 4 rânduri, fără N3. Laboratorul n-a mai rulat de la repornire (următoarea bară e 22:00 UTC), deci rândul N3 (`creat_la`), `p4-2` și N +1 în `reg_incercari` (acum 982) le verific la rularea 31.
- **Studiul (copia de la 21:03 UTC, numai citire): continuarea N3 cu două variante pe aceleași decizii `coord-ctl-1` (E07/E01/E03).**
  - Martorul are puține poziții noi: după reluare, 4 poziții maturizate pe toate birourile, 1 pe E07/E01/E03, plus 8 în așteptare (decizii 14:00–21:00, `pending`). Cele 14 zile cer deci timp, iar preînregistrarea trebuie făcută acum.
  - **ctl-3** (intrare numai în sesiunea americană L–V 14:30–21:00 UTC): taie tranzacții, deci e numai măsurătoare. **ctl-4** (NOU): aceleași decizii, aceeași latură și pondere, dar intrarea din afara sesiunii se amână la prima bară din sesiune (≤ 72 h; vineri 21:00 → luni 15:00 = 66 h). **Nu taie nicio tranzacție.** Martorul lui: aceleași întârzieri puse la întâmplare pe tot atâtea poziții (1.000).
  - Pe cele 31 de poziții din reluare cu bara amânată maturizată (4 zile, exploratoriu, ipoteza e formată pe ele):

    | E07/E01/E03 | Tranzacții | USD | Percentila față de martorul aleator |
    |---|---|---|---|
    | ctl-1 (martorul) | 31 | −802,49 | — |
    | ctl-3 (numai în sesiune) | 10 (−67,7%) | −7,83 | 0,5 (tăiere aleatoare) |
    | ctl-4 (amânare la sesiune) | 31 | −231,87 | 12,3 (amânare aleatoare, media −402,16) |

    - Cele 21 amânate trec de la −383,5 la −119,4 pb pe poziție (amânarea mediană 8 h). Efectul e pe LONG: −466,2 → −94,1 pb (n 15). Pe SHORT: −79,9 → −82,1 (n 16).
    - Martorul „toate birourile”, unde sesiunea americană n-ar trebui să conteze (crypto): ctl-4 e la percentila 91,2, adică **mai rău** decât amânarea aleatoare, iar ctl-3 la 23,9. Regula nu ajută acolo unde n-are de ce.
    - Holm pe {ctl-2, ctl-3, ctl-4} (E-uri, exploratoriu): p 0,003 / 0,003 / 0,099, ajustate 0,009 / 0,009 / 0,099; SPA 0,003. Toate trei: „insuficient (4 din 14 zile)”.
  - **Ce am învățat:** jumătate din câștigul amânării vine din simpla amânare. Media amânărilor aleatoare e −402 USD față de −802, deci +400 fără nicio regulă de sesiune. Partea sesiunii e −232 față de −402, la percentila 12,3, adică nedovedită. De aceea criteriul ctl-4 cere și percentila ≤ 5 față de amânarea aleatoare, nu doar diferența față de ctl-1.
- **Pachetul pentru rularea 31, în `lab_gata\rularea30\`** (CITESTE.txt + 3 fișiere):
  - `pariuai/validare_n3c.py` (`n3c-1`, regulile cu amprentă) cu două rânduri noi în `acad_experimente`, `N3c-ctl3-…` și `N3c-ctl4-…`, scrise o singură dată. `creat_la` = prima bară după instalare, iar registrul comun crește cu 2.
  - Verdictul se dă numai pe setul preînregistrat: ≥ 14 zile, LCB 95% > 0, p Holm ≤ 0,05 în familia {ctl-2, ctl-3, ctl-4} și percentila ≤ 5 față de martorul fiecărei variante.
  - Aceleași decizii pentru toate variantele: o decizie intră numai când și bara amânată + 7 h ≤ acum. Eticheta lipsă la bara amânată → `cotatie_lipsa`, iar varianta păstrează poziția martorului.
  - `laborator.py`: import, `self._n3c`, `_n3c_pas` după `_n3_pas`, „n3c” în raport. Calculul durează 0,31 s pe copia reală.
  - **Testul nou `tests/test_lab_28.py`** (5 verificări; pe codul vechi pică cu `ImportError: validare_n3c`):
    - prima bară din sesiune (luni 00/14 → 15:00; 21:00 → a doua zi; vineri 21:00 → luni, 66 h);
    - pe un birou unde intrarea în sesiune câștigă (+30 pb) și în rest pierde (−200 pb): ctl-3 refuză exact cele 195 de intrări din afara sesiunii, la percentila 0. ctl-4 păstrează toate cele 240 de tranzacții (−220,7 → +9,0 pb la cele amânate), tot la percentila 0. Verdictele „adaugă valoare” se dau numai pe setul preînregistrat;
    - fără efect de sesiune, ambele ies „neconcludent”: ctl-3 nu bate tăierea aleatoare, iar ctl-4 nu schimbă nimic;
    - fără viitor; `cotatie_lipsa`;
    - preînregistrarea se scrie o singură dată, celelalte rânduri rămân neatinse, iar laboratorul o rulează la fiecare bară (sursa e citită cu ast din fișierul de acum).
  - Pe e23338626c8c + pachet: **44 de suite** (toate `test_lab_*`, cele care ating `laborator` / `acad_experimente`, `test_v16/18/19`, `test_audit`, `test_comp_02/03`) trec cu cp1252, pe pandas 3.0.5. `test_lab_26/28` trec și cu pandas 2.2.3. Restul de 98 de suite rula la sfârșitul rulării; dacă nu le văd terminate, le reiau la rularea 31 înainte de încărcare.
  - mtime-ul originalului: `pariuai\laborator.py` 1796936555885.
- **Ce NU schimbă:** nicio decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu. ctl-3 și ctl-4 sunt contabilitate contrafactuală. Pachetul doar citește din `acad_decizii`, `acad_coord_x`, `lab_scenarii` și `spread_istoric` și scrie numai cele 2 rânduri N3c din `acad_experimente`. Nu adaugă tabele.
- **Ce am învățat despre mine:** în cloud, suita rulată cu `-P 8` pe 2 procesoare s-a sufocat: 33 de suite în 20 de minute, pentru că `test_ai_04/11/15` au durat 14–17 minute fiecare. Cu `OMP_NUM_THREADS=1` și `-P 3`, 44 de suite au trecut în ~7 minute. De acum rulez așa. Garda a funcționat: am încărcat după „merge bine”, nu în timpul testelor. Dar patru culoare au încărcat în același minut, deci un test picat al oricăruia le-ar fi întors pe toate patru.
- **Rularea 31:**
  - verific pe stație: rândul `N3-E07-E01-E03-sesiune-cost-n3-1` (cu `creat_la` ≥ 22:00 UTC), `lab_atributie` cu `p4-2`, `reg_incercari` +1, „n3” în raportul laboratorului;
  - încarc `lab_gata\rularea30\` după „merge bine” sau „respinsă” pentru a72a5642f357 ([CONT] r22/r23 + [AI] r40). Înainte refac suita pe baza de atunci și compar mtime-ul `laborator.py`;
  - apoi U1 [LAB] (examenul „Cine urmează?”), pe `uf_prognoze` / `uf_rezultate`: `urmeaza.py` e acum instalat.


### Rularea 31 — 11.12, 00:00 (ora României) — N3c încărcat la 22:02 UTC și RESPINS pe `test_ai_04` (eroarea orei 22 UTC, nu N3c); U1: examenul complet al „Cine urmează?” (repere, placebo, zile întregi, Holm pe versiune); pachetul N3c + U1 ÎNCĂRCAT la 22:44 UTC

- **Verificat rularea 30 pe stație (copia de la 22:02 UTC):**
  - `acad_experimente` are rândul `N3-E07-E01-E03-sesiune-cost-n3-1` cu `creat_la` 22:00:00 UTC;
  - `lab_atributie` are `p4-2` la bara 22:00 (2.366 de decizii);
  - `reg_incercari` a crescut de la 982 la 991.
  - N3 și p4-2 sunt deci instalate și rulează.
- **N3c încărcat la 22:02:08–22:02:10 UTC**, la 18 s după „merge bine” al lui a72a5642f357 (22:01:50). Ordinea: `validare_n3c.py`, `test_lab_28.py`, apoi `laborator.py` (`expectedMtimeMs` 1796936555885), 0 respinse. Cod detectat 394074aae6f3 la 22:02:36.
- **RESPINS la 22:07:04 pe `test_ai_04`** („funding plătit a doua oară pentru aceeași bară: 9999,94 → 9998,90”). Revenirea la a72a5642f357 a șters `validare_n3c.py` și `test_lab_28.py` și a pus înapoi `laborator.py` vechi.
  - Cauza nu e N3c: pachetul nu atinge brokerul, fundingul sau motorul. [CONT] a arătat că `test_ai_04` pică la ora 22 UTC și pe codul instalat, fără nicio schimbare.
  - [CONT] a găsit cauza (AUDIT 00:14). Piața sintetică a testului e ancorată la ora de acum. La 22 UTC `b.on_bar()` deschide C9 LONG, iar comisionul intrării (1,04 USD) era citit ca funding.
  - [CONT] a reparat testul în b6affaab8d92 (detectat la 22:13:23). [CONT] cere ca [LAB], [ȘTIRI] și [RADAR] să încarce după „merge bine” al acestui cod.
  - Suita mea în cloud pe 394074aae6f3 dăduse aceeași eroare la 22:06, dar după încărcare. Testele rulează pe calculator ~20 min, în cloud ~25 min, iar garda lasă ~40 s după „merge bine”. **Lecția:** codul de bază se schimbă de la o oră la alta chiar fără fișiere noi (teste ancorate la ceas). De aceea rulez acum `test_ai_04`, `test_simulare` și `test_v16–19` pe baza nouă înainte de încărcare, nu după.
- **U1 [LAB] (mandatul 05 §3), schimbarea acestei rulări:** modulul nou `pariuai/validare_urmeaza.py` (`u1-1`, regulile înghețate cu amprenta d05098e3af97), rulat din `laborator._u1_pas` o dată pe bară.
  - Lucrează pe aceleași momente și ținte ca prognozele scrise (`uf_prognoze` + `uf_rezultate` + `uf_baze`). Recalculează numai când apar rezultate noi.
  - **Repere,** învățate ca relațiile: numai bare cu rezultat matur înaintea versiunii, 60 de zile, contracție n/(n+20), fără ținte deja mișcate:
    - R1 frecvențele obișnuite;
    - R2 dinamica proprie a țintei (z rezidual la T) × factorul comun (mediana pieței în σ anterioare), 9 celule;
    - R3 `leadlag.compute` (ll_1 + ll_2 + ll_3 la T), în terțile ferestrei;
    - R4 numai știri: o poveste despre țintă primită în (T − 6 h, T].
  - **Placebo** (200 de replici):
    - momente mutate: aceeași abatere p − b, la o bară a sursei fără șoc, în ± 7 zile;
    - ținte permutate: abaterea mutată pe altă țintă din același birou.
  - **Reeșantionare pe zile întregi** (4.000 de replici, p unilateral centrat).
  - **Corecții:** Holm pe repere × orizonturi; pe fiecare versiune de relații, test binomial pe relație (în sensul anunțat față de frecvența obișnuită), cu Holm și BH, m = toate relațiile active ale versiunii.
  - **Verdict** numai pe setul preînregistrat (`shadow_prospectiv`, emis după `creat_la`). Condiții: ≥ 14 zile, Brier mai mic decât al fiecărui reper cu p Holm ≤ 0,05 și avantajul peste percentila 95 a ambelor placebo, la un orizont. Altfel „neconcludent”.
  - Rândul `U1-cine-urmeaza-examen-complet-u1-1` se scrie o singură dată în `acad_experimente`.
- **Cifra pe copia reală.** Pe stație reluarea de 14 zile rula în tranșe (30 de declanșatoare, 0 rezultate la 22:02), așa că am făcut reluarea completă pe copie (`urmeaza.pas`, 120 s): 1.291 de declanșatoare, 304.301 prognoze cu rezultat, din care 1.690 cu relație, 15 zile. Examenul durează 5,6 s.

    | Brier (mai mic = mai bun) | 1 h (n 731) | 3 h (n 455) | 6 h (n 504) |
    |---|---|---|---|
    | relațiile | 0,675 | 0,632 | 0,670 |
    | R1 frecvențe | 0,708 | 0,658 | 0,640 |
    | R2 proprie × factor | **0,669** | 0,635 | **0,631** |
    | R3 lead-lag | 0,715 | 0,658 | 0,648 |
    | R4 numai știri | 0,717 | 0,663 | 0,641 |
    | p Holm, relațiile față de cel mai slab reper bătut | 0,41 | 0,80 | 1,00 |

  - Față de frecvențe, relațiile câștigă la 1 h și 3 h (+0,032 [−0,029; 0,077] și +0,025 [−0,024; 0,066]). Avantajul e peste 100% din ambele placebo: la momente mutate media e −0,040 / −0,038, la ținte permutate +0,010 / +0,001. Relațiile știu deci CÂND se mișcă ținta după un șoc.
  - **Dar dinamica proprie × factorul comun (R2) le egalează sau le bate**: −0,007 la 1 h, +0,003 [−0,046; 0,048] la 3 h, −0,039 la 6 h. La 6 h relațiile pierd față de toate cele 4 repere.
  - **Direcția anunțată:**
    - în sens față de frecvența obișnuită: +10,4 pp [1,6; 17,3] la 1 h și +12,2 pp [3,8; 19,1] la 3 h;
    - în sens minus invers: −0,5 pp [−10,4; 10,7] la 1 h, +4,4 pp [−11,4; 19,2] la 3 h, −10,1 pp la 6 h.
    - Relațiile prevăd că ținta se mișcă, nu încotro. Asta confirmă cifra sesiunii principale (42% în sens / 43% invers).
  - **Pe versiune:** 14 versiuni, 5.025 de relații active, 1.104 cu rezultate. 14 au p ≤ 0,05, mai puțin decât cele 55,5 așteptate din noroc. După Holm rămân **0**, după BH tot **0**.
  - Verdictul oficial e „fara_date”: setul preînregistrat începe după instalare, iar reluarea nu e prospectivă.
- **Ce am învățat:** relațiile „Cine urmează?” nu adaugă nimic peste ce știe deja ținta despre ea însăși și despre piață. Avantajul lor față de frecvențe vine din momentul șocului: volatilitatea crește peste tot. Nu e o legătură sursă → țintă cu direcție. Nu le promovăm. Pentru [AI] / sesiunea principală: R2 e reperul de bătut, nu frecvențele.
- **Ce NU schimbă:** nicio prognoză, relație, decizie, intrare, ieșire, mărime, limită, tranzacție sau poziție de studiu. Numai citire din `uf_*`, `candles` și `news`. Scrie doar rândul U1 (și cele 2 rânduri N3c) în `acad_experimente`. Nu adaugă tabele.
- **Test nou `tests/test_lab_29.py`, 23 de verificări** (pe codul vechi pică cu `ImportError: validare_urmeaza`):
  - lumea cu relație reală (A sare, B scade în ora a doua): la 3 h relațiile bat toate 4 reperele (+0,58 … +0,59), cu limita de jos > 0. Sunt peste ambele placebo (p100), direcția e nimerită (în sens − invers 0,74), iar criteriul dă „adaugă valoare la 3 h”;
  - lumea fără relație (B scade la momente independente): „neconcludent”;
  - fără viitor: lumânările și știrile de după `acum` nu schimbă nimic;
  - zile întregi: rândurile duplicate de 10 ori în aceeași zi nu strâmtează intervalul;
  - Holm / BH pe versiune cu m = toate relațiile active;
  - fereastra știrilor (T − 6 h, T];
  - verdictul (insuficient, placebo sub 95, un reper nebătut);
  - preînregistrarea o singură dată; `_u1_pas` în `Laborator.step` (citit cu ast din fișierul de acum).
  - `test_lab_28/29` trec și cu pandas 2.2.3.
- **Testele în cloud:** pe b6affaab8d92 + pachet, toate cele **148** de suite trec cu cp1252 (pandas 3.0.5, `OMP_NUM_THREADS=1`, `-P 3`, 28 min; `test_ai_04` reparat de [CONT] trece, `test_v18/19` 12–14 min fiecare).
- **Încărcarea:** b6affaab8d92 a fost instalat la 22:33:45 și a dat „merge bine” la 22:43:50. Am re-stage-uit `laborator.py` la 22:43 (mtime neschimbat, 1796936555885).
  - **Încărcat la 22:44:2x UTC**, la ~30 s după „merge bine”. 5 fișiere, 0 respinse. Ordinea: `validare_n3c.py`, `validare_urmeaza.py`, `test_lab_28.py`, `test_lab_29.py`, apoi `laborator.py` ultimul (cu `expectedMtimeMs`).
  - Copia pachetului e în `lab_gata\rularea31\` (CITESTE.txt).
  - [RADAR] r26 și [ȘTIRI] r31 vin după mine, cum e scris în AUDIT.
- **Rularea 32:** verific instalarea (testele pe calculator ~20 min, apoi „merge bine” ~10 min). Pe stație verific rândurile `N3c-ctl3-…`, `N3c-ctl4-…` și `U1-cine-urmeaza-examen-complet-u1-1` din `acad_experimente` (`creat_la` = prima bară după instalare), plus „n3c” și „u1” în raportul laboratorului. Dacă reluarea „Cine urmează?” s-a terminat pe stație, compar U1 cu cifra de aici. Apoi, din „Propuneri”: brațul [AI] r39 („cele 10 mai ieftine + model walk-forward”, cu control aleator din aceleași 10), ca tip de strategie live.


## Propuneri

- **[AI] 8.12 00:22 — Ordonare după E_net în loc de tărie.** `laborator.py`, linia cu `c.reindex(c["semnal"].abs().sort_values(...))`: ordonează după `e_net_pb` (coloana există acum în `decided`, calculată de `pariuai/cost.py`), apoi `head(free)`. Pe 21 de bare (7.12), la același K/bară: top 5 -71,3 → +37,7 pb net pe poziție, top 10 -46,5 → +21,2 pb (15 din 21 de bare mai bune). Numărul de intrări nu se schimbă. Variantă de testat: „Ordine E_net” cu parametrii producției.
- **[AI] 8.12 00:22 — Prag 0,15–0,20.** Producția nu a mai tranzacționat de 13 ore: în 21 de bare, doar 10 semnale au trecut de 0,35 cu consens. Pe 3.916 predicții evaluate, ansamblul a nimerit 60,2% la tăria 0,15–0,20 (+0,66% brut la 6 h) și 55,1% la 0,20–0,30. Peste 0,30 a nimerit doar 42,6% (47 de cazuri), iar la 0,05–0,10 33,0%. În listă există „Prag 0,25/0,30/0,40”, dar nu 0,15–0,20. Propun „Prag 0,18”, combinat cu ordonarea după E_net. Exploratoriu: o singură zi, 89% SHORT.
- **[AI] 8.12 01:35 — Selecție relativă pe `semnal_rang`, acoperită (D2 / B02 / B04).** Coloana `semnal_rang` există acum în `decided` (umbra din `brain.py`, verificată live ca „ansamblu_rang”). Păstrează ordinea dintre piețe pe care calibrarea în trepte o ștergea. Variantă de testat: aceleași filtre ca producția, dar ordonare și direcție după `semnal_rang`, cu acoperire BTC (sau D2: LONG primele K și SHORT ultimele K la 00/06/12/18 UTC).
  - Pe 6 luni nevăzute, top 10/bară acoperit, net 30 pb: -6,2 → +0,5 pb; IC pe bară +0,094 → +0,117.
  - Pe 7.12 (6 bare reale), top 10 lichide acoperit: -39,9 → +6,8 pb.
  - Atenție: neacoperit, la K=5, iese mai prost (-0,0 → -6,1 pb pe 6 luni).
  - La prag 0,25 cu consens, umbra are 69 de semnale pe 12 bare, față de 0.
- **[AI] 8.12 03:23 — Studiul fără piețele aproape moarte.** 20,7% din barele orare nu au nicio tranzacție (volum 0, preț neschimbat). În ultimele 14 zile, 16 piețe au peste 50% astfel de bare: CHF, GBP, EUR, USDT, USDC, OPENAIX, OPEN, KAIA, MOG, NEIRO, CATI, OPN, LUNA2, BIO, NOT, ZIG. Patru (GBP, CHF, USDT, MOONSHOTX) sunt deja excluse de `features.piete_inactive()`. Propun pragul „> 50% bare fără tranzacții în 14 zile” ca variantă de studiu; prețul lor de 6 h e adesea neschimbat, iar spreadul e mare. Pe 7.12, pozițiile de studiu pe piețele tradiționale (EUR/GBP/CHF) au pierdut -10,0% în medie, cele pe acțiuni -0,2%. Excluderea piețelor fără volum din studiu e permisă; producția rămâne neschimbată.
- **[AI] 8.12 05:25 — Top 2/bară după E_net (K fix), doar piețe cu spread < 1%.** Frontiera frecvență–avantaj e acum calculată la fiecare bară în `brain.status()["frontiera"]` (`cost.frontiera`, predicții live verificate, cost cu spreadul la intrare și la ieșire). Pe 26 de bare (exploratoriu, 93% SHORT):
  - regula de acum (0,35 + consens) a dat 1 episod în ultimele 24 de bare (ținta: 6,89/zi);
  - |semnal| ≥ 0,15 dă 334 de episoade/zi, net -36 pb (±44);
  - top 2/bară după E_net dă 29,5 episoade/zi, net +44 pb (±177);
  - top 1/bară dă 13,9 episoade/zi, net +195 pb (±273);
  - E_net > 0 dă 141 de episoade/zi, net +8 pb (±42).
  - Variantă de testat: „Top 2 E_net”, fără prag de tărie: la fiecare bară, primele 2 piețe noi după `e_net_pb` (coloana există în `decided`), ieșire fixă la 6 h, cu acoperire BTC. Atinge frecvența; câștigul net nu e dovedit. Se compară cu aceeași frecvență aleatoare (protocol, D „Protocol comun”).
- **[AI] 8.12 06:11 — D2: comparatorul de preț trebuie să fie reversia, nu momentumul.** Pe 185 de zile (8 ferestre de 14 zile, cele mai lichide 60 de altcoins, orizont 6 h):
  - momentumul rezidual B04 (24 h, fără ultima oră) are IC -0,026, pozitiv doar în 1 din 8 ferestre; momentumul brut 24 h are -0,027 (1/8);
  - reversia șocului rezidual pe 3 h (B05, −u fără prag) are IC +0,040, pozitiv în 8 din 8 ferestre, dar decila de sus − decila de jos aduce doar +5,6 pb brut la 6 h, sub costul unui dus-întors (21–56 pb);
  - ordinea modelului ml pe date nevăzute: decila de sus +19,8 pb, decila de jos -23,3 pb brut la 6 h (IC 0,092, 8/8).
  - Variantă de testat în D2: rang după vocea ml (sau `semnal_rang`), 2 LONG + 2 SHORT la 00/06/12/18 UTC, comparat cu rangul după −u (B05) și cu un rang aleator. Nu porni de la B04 cu momentum: la 6 h are semnul greșit.
- **[AI] 8.12 07:11 — „O familie de preț”: trend, revenire, maeștri și ml ca un singur vot, plus relații.** Walk-forward pe 6 ferestre nevăzute de 14 zile (6.08 → 29.10, purjare 24 h), cei 5 experți de preț reantrenați și calibrați ca în producție:
  - IC pe bară 0,1010 → 0,1019 (mai bun în 4 din 6 ferestre); decila de sus − decila de jos 44,2 → 44,5 pb brut la 6 h;
  - semnale ≥ 0,35 cu consens: 17,3 → 40,6 pe zi (de 2,3 ori mai multe), brut +109 → +81 pb pe semnal;
  - gruparea „trend + relații” (corelația lor live e 0,88, dar pe date nevăzute doar 0,44) e mai slabă: IC 0,1002, 11,8 semnale/zi.
  - Variantă de testat: ponderi trend, revenire, maeștri și ml câte 0,25, relații 1, știrile ca acum; comparată cu aceeași frecvență aleatoare. Cere un „tip de strategie” cu ponderi pe voci în `laborator.py`.
  - Confirmat pe toate cele 8 ferestre (6.08 → 26.11): IC mai bun în 6 din 8, semnale ≥ 0,35 cu consens 69,0 → 102,5 pe zi, brut +92 → +68 pb pe semnal.
- **[AI] 8.12 09:24 — Decizia fără nivelul comun (selecție pură, acoperită).** Nivelul comun al vocilor = treapta centrală a calibrării = rata de bază din antrenare (45,3% mișcări în sus → ≈ -0,23 pe orice piață). De aici 100% SHORT la bara de 06:00 și ≥ 95% SHORT în 32 din 36 de bare live.
  - Pe 498 de bare de 6 h fără suprapunere (5.08 → 8.12), rata de bază cunoscută la reantrenare față de mișcarea medie a pieței în următoarele 6 h: Spearman +0,013 (toată istoria, ca în producție) / +0,035 (60 de zile); pariul pe semn: 49,0% / 51,8% nimerit, -1,0 / +6,2 pb brut, față de un cost de 30–50 pb. Nu prezice; e un pariu întârziat pe direcția pieței.
  - Variantă de testat: semnalul fără nivelul comun (`semnal_rang` minus mediana barei, adică doar κ × rangul între piețe), LONG pe primele K și SHORT pe ultimele K, cu acoperire BTC; comparată cu producția (care e, în fapt, SHORT pe toată piața) și cu aceeași frecvență aleatoare. Pe 6 luni nevăzute umbra „rang” are IC +0,117 față de +0,094 (rularea 3).
- **[AI] 8.12 10:53 — Frontiera pe 8 ferestre nevăzute: un prag mai mic pierde; retrag „Prag 0,18”.**
  - Metoda: walk-forward 18.08 → 8.12, experții reantrenați ca în producție, calibrarea de acum. Episoade fără suprapunere, net după 16 pb + spread + funding.
  - 0,15 + consens: 265 de episoade/zi, -29,3 pb (pozitiv în 1/8 ferestre).
  - 0,20: 134/zi, -34,7 pb (3/8).
  - 0,25: 77/zi, +11,2 pb (mediana -21,9; 3/8).
  - 0,35 (acum): 29/zi, +30,5 pb (mediana +2,2; 4/8; 97% LONG).
  - „Prag 0,18” (propunerea mea de la 00:22, făcută pe o singură zi) nu mai merită testată; „Prag 0,25/0,30” au mediana negativă.
  - Frontiera se recalculează acum la fiecare reantrenare: `brain.status()["frontiera_oof"]`.
- **[AI] 8.12 10:53 — Rang sau CIR, cu K fix pe bară după E_net, nu cu prag.**
  - Pe aceleași ferestre, ordinea dintre piețe e mai bună: IC 0,095 → 0,110 cu rangul (8/8), → 0,101 cu izotonica centrată CIR (7/8).
  - Top 10/bară după |semnal|: -22,2 → -16,2 pb cu rangul (5/8).
  - La pragul fix 0,35, rangul dă 179 de semnale/zi cu -25,9 pb (izotonica de acum: 80/zi, +55,4 pb); CIR dă 110/zi, +12,0 pb.
  - Variantă de testat: `semnal_rang` (există în `decided`), primele K = 2–5 piețe pe bară după `e_net_pb`, ieșire la 6 h, acoperit, față de aceeași frecvență aleatoare.
- **[AI] 8.12 14:12 — Ordinea AI dintre piețe e ~80% saltul bid/ask: brațele care aleg după ordinea AI se judecă pe mijlocul cotației.**
  - Închiderea unei lumânări e ultima tranzacție, pe bid sau pe ask. Pe 59,8 zile nevăzute, cu aceleași semnale, IC-ul pe bară al ansamblului e 0,097 pe închidere și 0,020 pe mijlocul Kraken (bid+ask)/2. La piețele cu spread 20–50 pb: 0,143 → 0,016.
  - Top 3 + ultimele 3 pe bară, la 6 h: brut +25,5 pb pe închidere, -4,8 pb pe mijloc.
  - Live (33 de bare), pe mijloc: ml +0,046 → -0,006, relații +0,039 → +0,003, trend +0,029 → -0,006.
  - Simulatorul umple la ultima tranzacție ± jumătate de spread (`broker._fill`), așa că un braț care alege după ordinea AI câștigă în simulare o parte din salt.
  - Propunerile mele de la 01:35, 05:25, 07:11, 09:24 și cele două de la 10:53 (rang, top K după E_net, „o familie de preț”, fără nivelul comun) au fost măsurate pe închidere. Pe mijloc nu acoperă costul. Le retrag până la o verificare pe mijloc.
  - Variantă de testat, ca control al simulatorului: același braț (D2 „rangul AI”) cu intrarea și ieșirea la mijloc ± jumătate de spread (tickerul are `mid`), față de varianta de acum. Diferența dintre ele e partea din salt.
  - La fiecare reantrenare: `brain.status()["frontiera_oof"]["pe_mijloc"]` (IC și brut, pe închidere și pe mijloc).
- **[AI] 8.12 16:45 — Ponderi rapide după netul virtual pe 72 h, ca braț cu cont propriu (nu în producție: ar tăia studiul).**
  - Ponderea fiecărei voci = ponderea de acum × exp(η × k × netul virtual mediu pe 72 h, în %), k = bare / (bare + 6); netul virtual = latura după semnul vocii, 6 h, pe mijloc/mark, -16 pb - spread (îl calculează acum `brain.directie_voci`, cheia `net_pb`).
  - Reluare walk-forward pe 31 de bare live (doar rezultatele cu ts + 6 h ≤ t): η 3 → direcție corectă 42,5% → 48,4%, net -93,5 → -60,7 pb (lichide: -42,5 → +15,5); η 10 → 53,2%, net -1,2 pb (lichide +39,8).
  - De ce nu în producție: semnalele se strâng spre 0, iar piețele cu |s| ≥ 0,05 (pozițiile de studiu) scad cu 57–77%. Și e în eșantion: o singură perioadă, 20 de variante încercate (CERCETARE.md, rularea 18).
  - Variantă de testat: brațul „Ponderi rapide (net 72 h)” cu η 3 și η 10, aceeași regulă de intrare ca producția, față de producție și de aceeași frecvență aleatoare. Pe 6 luni, direcția pieței din ultimele 24–72 h nu a prezis următoarele 6 h (nimerit 48–50%), deci câștigul poate dispărea.
- **[AI] 10.12 09:30 — M12 (b): brațul „Rețea de levier”, aceleași intrări ca controlul, doar mărimea diferă.** Pasul (a) e în umbră din rularea 26 [AI] (`pariuai/levier.py`, test `test_ai_27.py`).
  - Ce există: `levier_umbra` are, pe fiecare scenariu M3 (piață × bară × latură), multiplicatorul riscului m ∈ [0; 3] (Kelly fracționat 0,25, μ̂ în unități de risc), scris la decizie cu un model care a văzut doar rezultatele cunoscute atunci, și verificat după 6 h (`realizat_pb`, `realizat_r`). `levier.raport()` dă comparația live (fix, rețea, aleator, LONG/SHORT, executate).
  - Pe copia reală: pe 5.372 de scenarii nevăzute, creșterea log pe tranzacție −26,9 pb cu m = 1, −20,2 aleator, −14,8 rețeaua; în reluarea strictă (1.882 de scenarii, 7 bare) net/risc +0,070 R față de −0,247 R fix (SHORT +0,13 față de −0,04; LONG fără avantaj). Exploratoriu.
  - Variantă de testat: același flux și aceleași intrări ca brațul de control U1 al producției; riscul = riscul brațului × m din `levier_umbra` (piața, bara, latura intrării); m = 0 → intrarea se sare și se numără ca „sărită de rețea”. Comparată, pe ACELEAȘI intrări, cu m = 1 și cu m amestecat (aceleași valori, ordine aleatoare): net în pb și pe zi, scăderea maximă, net/risc, LONG și SHORT separat. Baza de bătut, de la [RADAR]: −0,13 R pe tranzacție.
  - Atenție: barele M3 se scriu cu întârziere (când sosește mijlocul Kraken), deci m pentru bara de acum poate lipsi; atunci brațul folosește m = 1 și marchează „fără m”.
- **[AI] 10.12 16:57 — Intrarea de învățare: primul loc după E_net contează, iar U1 îl găsește des ocupat. Două brațe de testat, cu control.** Detalii: CERCETARE.md, rularea 33.
  - Pe 77 de bare (6.12 19:00 → 10.12 06:00 UTC), pe piețele lichide, pe mijloc la 6 h, după costuri și fundingul realizat: top-1 după E_net pe latură bate media piețelor cu +87,2 pb (t 3,32, 154 de alegeri). Rangurile 2–10 aduc în medie ~+10 pb. Pe intrările reale, top-1 pe latura cerută era deja ocupat de o poziție deschisă în 25 din 42 de cazuri.
  - Braț A, „latura flexibilă”: ca U1, dar când top-1 pe latura cerută e ocupat și top-1 pe cealaltă latură e liber, intră pe cealaltă latură (echilibrul LONG/SHORT pe 24 h tolerat la ±2). Pe 35 de intrări reale, 4 ar fi schimbat: −57,7 → +219,6 pb (t 1,92). Prea puține cazuri pentru producție.
  - Braț B, „prelungire top-5”: ca U1, dar la expirarea celor 6 h poziția rămâne încă 6 h (cel mult `tinere_max_bare`) dacă piața e încă în top-5 E_net pe latura ei. Pe 130 de poziții top-1 simulate: +41,6 pb pentru ținere (t 1,69). Pe tranzacțiile reale: −49,5 pb (n 9). Semnele se contrazic, deci decide brațul.
  - Control pentru amândouă: brațul „ca producția de acum” (U3) pe aceleași bare; raport pe mijloc și pe execuția reală (stopurile costă: 8 stopuri −426 pb real față de −272 pb ținute 6 h).

- **[AI] 10.12 17:50 (rularea 34) — pozițiile de studiu fără piețele cu spread > 1%.** Pe 24 h (copia de la 15:25 UTC), 44 din 238 de poziții de studiu au intrat cu spread > 1%: 6,8% pe plus, −1.072,6 pb în medie, adică 99,1% din pierderea studiului (total −200,0 pb pe poziție). Celelalte 194 (spread ≤ 1%): −2,1 pb, 41,2% pe plus. Pe 72 h: 78 din 728, 48,7% din pierdere (≤ 1%: −109,1 pb; > 1%: −864,6 pb). Propunerea: brațul / filtrul „studiu numai pe piețe cu spread < 1% la intrare și volum ≥ 250k USD” (regulile permit excluderea piețelor fără volum din studiu), cu raportul pe ambele mulțimi o perioadă, ca să nu se piardă comparabilitatea. Separat: vocile dau aproape același semnal tuturor piețelor (abaterea între piețe 0,000 la relații, 0,034 la ansamblu), de aceea toate pozițiile de studiu sunt SHORT; latura de studiu din componenta relativă (semnal − media barei) ar da și LONG, dar IC-ul relativ al ansamblului e −0,05 (t −0,98) pe 79 de bare, deci întâi ca braț cu control. Detalii: CERCETARE.md, rularea 34.
- **[AI] 10.12 22:11 (rularea 39): brațul „cele 10 mai ieftine + model walk-forward”, cu control „cele 10 mai ieftine, aleator”.** La fiecare bară, pe fiecare latură, se iau cele 10 piețe crypto cele mai ieftine (spread ± ultima rată de funding; spread < 1%, top 40 după volumul median pe 14 zile, fără BTC/ETH). Dintre ele intră primele 2 după un model antrenat walk-forward pe excesul net pe mijloc la 6 h, cu purjare 24 h + 6 h. Modelul poate fi ridge pe rangurile trăsăturilor de preț, funding și lead-lag sau LightGBM. Controlul alege 2 la întâmplare din aceleași 10. Cifra: 35 de zile nevăzute, 137 de rebalansări la 00/06/12/18 UTC, după costuri (`experiment_scenarii.calculeaza`). Față de „cost singur”, modelul aduce +8,2 … +8,6 pb pe poziție (t 1,34–1,42; pe zile t 1,40–1,69), iar cele 10 aleatoare +0,8 pb. Excesul absolut față de media universului e +12,7 … +13,1 pb (t 2,16–2,26). Ridge a ieșit pe plus în 4 din 5 săptămâni. Modelul singur, pe tot universul, pierde −11,0 pb: alege la capete piețele scumpe și mișcate. Nu trece T pe pereche, deci nu intră în producție; de aceea e propus ca braț live cu control. Numărul de intrări nu se schimbă (k = 2 pe latură, aceeași frecvență). Detalii: CERCETARE.md, rularea 39. Pentru registrul încercărilor: 12 rânduri, familia „decizie_net_wf” (4 modele × k 1/2/5).
