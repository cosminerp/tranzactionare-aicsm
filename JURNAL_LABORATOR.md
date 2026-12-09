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
