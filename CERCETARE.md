# Jurnal de cercetare — Tranzacționare AI (PariuAI)

Fiecare intrare: sursa, ideea, rezultatul pe datele noastre (cu costuri reale, fără informații din viitor), decizia.

## 2026-12-07 — Multe beculețe aprinse = probabilitate mai mare? (teorema juriului)

**Întrebarea lui Cosmin:** „Sus sau jos e 50/50. Dacă vedem tot ce influențează și sunt mai multe beculețe aprinse, ca la Radar BVB, determinăm încotro o ia?”

**Sursa / ideea**
- Teorema juriului (Condorcet): dacă mai mulți „votanți” independenți nimeresc fiecare peste 50%, majoritatea lor nimerește tot mai des (ex. 7 votanți de 55% → ~61%). Dacă voturile sunt corelate, avantajul scade mult sau dispare. [Jury theorem](https://en.wikipedia.org/wiki/Jury_theorem) · [Kaniovski, Condorcet cu voturi corelate](https://Serguei.Kaniovski.wifo.ac.at/fileadmin/pdf/condorcet_robust.pdf) · [Spiekermann, Jury theorems (LSE)](https://researchonline.lse.ac.uk/id/eprint/101162/1/Spiekermann_Jury_theorems.pdf)
- Regulile tehnice clasice pe crypto: unele au avut putere de predicție, dar instabilă și sensibilă la costuri. [Hudson & Urquhart, Technical trading and cryptocurrencies (Annals of OR)](https://link.springer.com/article/10.1007/s10479-019-03357-1)

**Verificare 1 — jurnalul AI-ului (o zi, 2.433 de semnale verificate după 6 ore, cu spread < 1%)**
- Toate semnalele: 50,1% nimerite, câștig net mediu −0,29% (cost mediu inclus).
- După tăria semnalului AI: 0,10–0,20 → 56,4%; 0,20–0,30 → 61,2% (+0,25% net); peste 0,30 → 45,5% (doar 44 de cazuri).
- După beculețele AI aliniate: 1 → 52,4%; 2 → 43,2%; 3 → 41,6%; 6+ → 54,6% (119 cazuri). Nu crește constant. O singură zi în care toată piața a mers la fel, deci nu e o dovadă.
- Ca să fie pe plus: mișcarea medie în 6 ore 1,76% și costul mediu 0,34% → trebuie nimerit în ~60% din cazuri (la piețele lichide ~54–55%).

**Verificare 2 — 6 luni de istoric, 143 de piețe cu spread ≤ 0,5%, 98.492 de observații (una la 6 ore, fără suprapunere), cost = 0,1% + spreadul real**
Beculețe calculate doar din trecut: trend 24 h, trend 7 zile, revenire (mișcare pe 6 h > 1,5 abateri), suport/rezistență pe 7 zile, volum care confirmă, Turtles 20 de bare, finanțare (funding).

| Beculețe nete în aceeași direcție | Prima jumătate: nimerit / net | A doua jumătate: nimerit / net |
|---|---|---|
| 1 | 46,6% / −0,31% | 48,6% / −0,28% |
| 2 | 44,9% / −0,39% | 48,3% / −0,30% |
| 3 | 43,6% / −0,43% | 45,6% / −0,40% |
| 4 sau mai multe | 41,9% / −0,56% | 40,0% / −0,70% |

- Fiecare beculeț luat singur: doar **revenirea** trece de 50% în ambele jumătăți (56,2% și 56,3%; net −0,17% și **+0,07%**). Trend 24 h: 44,8–46,8%, Turtles 20: 40–43%, suport/rezistență: 45–46%.
- Beculețele sunt corelate între ele (trend 24 h cu Turtles 0,34; revenire cu volum −0,39), deci nu sunt „votanți independenți”.

**Concluzie:** pe orizontul aplicației (6 ore), numărarea beculețelor în mod egal (vot majoritar, ca la un radar făcut de mână) **scade** probabilitatea: cu cât sunt mai multe aprinse în aceeași direcție, cu atât prețul tinde să se întoarcă. Mișcările scurte pe crypto revin mai des decât continuă. Beculețele sunt informație bună, dar trebuie cântărite de AI (inclusiv cu semn invers), nu numărate.

**Decizie**
- Nu intră ca strategie de vot majoritar (în laborator ar pierde).
- Beculețele intră în panou ca explicație. Se salvează pe fiecare bară (tabelul `beculete`) și sunt verificate automat după 6 ore. Panoul arată live „cât de des a nimerit, după câte beculețe erau aprinse”.
- De urmărit în rulările următoare: suport/rezistență, volum, interes deschis și opiniile din știri ca trăsături noi ale AI-ului (expertul complet), cu validare purjată. Și o variantă de laborator „doar revenire pe piețe lichide”, dacă se confirmă și pe următoarele săptămâni.

## 2026-12-07 — Eroare găsită: piețele de studiu nu se salvau

- S&P 500 a fost „adăugat” azi, dar `candles_studiu` avea 0 rânduri. Cauza: cu pandas 3, ora din Yahoo vine în microsecunde. Codul împărțea la 1.000.000 crezând că sunt nanosecunde, așa că rezultatul era în secunde, nu în milisecunde. 150 de bare se strângeau în 2 ore false, apoi erau șterse ca „mai vechi de 400 de zile”.
- Reparat: conversie explicită în milisecunde (`as_unit("ms")`). Testul pică pe codul vechi (150 de bare → 2 ore distincte) și trece pe cel nou.

## 2026-12-07 23:11 — [AI] rularea 1: costul pe instrument (P0.3) și piețele moarte din studiu

**Studiu (copie memorie.db, 26 de ore de cotații `inregistrari`, 214 piețe; 122 de poziții de studiu; 5.162 de predicții ale ansamblului)**
- Spreadul la ieșire (peste 6 ore), estimat din: spreadul de acum → eroare medie 62,4 pb (mediană 5,3 pb); mediana cotațiilor trecute ale pieței → 38,4 pb (mediană 4,1 pb). Pe piețele lichide (<1%): 23,7 → 21,7 pb. Mediana trecută e mai bună, dar subestimează media cu ~14–28 pb (salturi rare de spread, ex. ora 21 UTC: mediană 0,85% față de ~0,22% în restul orelor — închiderea bursei SUA la xStocks).
- Profilul oră × weekend nu se poate încă estima: doar 26 de ore de cotații (o celulă are cel mult 1 observație; cu contracția n/(n+20) cade pe mediana pieței). Devine util după ~1–2 săptămâni de `inregistrari`.
- Costul real dus-întors = comision 0,10% + alunecare 0,06% + spread (½ intrare + ½ ieșire). Decizia folosește 0,10% + spreadul de acum (fără alunecarea de 6 pb). **Încercare respinsă:** cost realist (cu alunecare + spread de ieșire estimat) → candidații care trec filtrul de cost scad de la 180 la 126 (-30%), deci ar tăia din tranzacții; fără alunecare, 180 → 179. Nu intră. De reluat ca decizie pe E_net cu prag recalibrat, nu ca filtru mai strict.
- **Piețe fără volum / cotație veche:** GBP, CHF (volum 0, spread 8,2% și 10,5%), USDT (volum 0 în lumânări), MOONSHOTX (volum 24 h 0). 22 din 122 de poziții de studiu erau pe GBP/CHF: 0% nimerite, -9,97% în medie, spread mediu 9,3% — pierdere numai din cost. Producția nu le putea tranzacționa (filtrul de cost cere mișcare ≥ 16%).

**Schimbarea (o singură):** `features.piete_inactive()` (volum 24 h zero, volum zero în toate ultimele 24 de bare sau prețul neschimbat o zi; fără verdict pe piețe listate de < 12 ore; doar bare închise) + `engine.py`: laboratorul și pozițiile de studiu primesc deciziile fără aceste piețe. Producția, radarul și jurnalul AI rămân neschimbate. În panou: `catalog.inactive_excluse_studiu`.
- Cifra, pe același set de 122 de poziții de studiu: medie -4,05% → -2,75%, nimerite 4,1% → 5,0%, spread mediu 1,99% → 0,37%. Pe datele de acum detectorul găsește 4 piețe din 178.
- Test: `tests/test_ai_01.py` (3 verificări; pică pe codul vechi: lipsește detectorul, iar motorul trimite piața cu volum 0 în studiu). Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**De urmărit la rularea următoare:** instalată sau respinsă; câte poziții de studiu noi pe GBP/CHF/USDT (ținta: 0) și media pozițiilor de studiu din ultimele 24 h față de -2,75%. Următorul punct: E_net LONG/SHORT în pb (spread din profil, funding pe orizont) folosit pentru clasare, fără să scadă numărul de candidați.

## 2026-12-08 00:11 — [AI] rularea 2: scorul economic E_net (LONG/SHORT, pb) și ordinea intrărilor

**Rularea 1, verificată:** instalată (96db483a4cf2, „merge bine” la 23:45). La bara de 21:00 UTC, prima după instalare: 0 poziții de studiu noi pe GBP/CHF/USDT. Înainte se redeschideau câte 2 pe oră (16:00–20:00, fiecare închisă pe stop cu -8,7% / -11,3%). Poziții noi la 21:00: CATI, XPL, SUSHI, MOODENG, MON, DOT, ICP. Media pe 24 h nu se poate încă compara: nicio poziție deschisă după instalare nu s-a închis. USDT și EUR, deschise înainte de schimbare, sunt încă deschise (ies singure pe timp).

**Studiul orar (copie memorie.db, 22:12 UTC)**
- Producție: 5 tranzacții în total, ultima închisă azi la 09:00 UTC. 0 în ultima oră și 0 în ultimele 13 ore. Capital 9.894,28 (-1,06%).
- Pâlnia pe 21 de bare (jurnal_ai): doar 10 semnale au trecut de pragul 0,35 cu consens ≥ 2 și 6 au acoperit costurile. Tăria |semnal|: mediana 0,13, p99 0,31, maximum 0,40. **Pragul 0,35 e motivul pentru care nu se tranzacționează.**
- Ultima reantrenare: v2, 7.12 la 10:47 UTC. Toți experții au DSR ≈ 0 (niciunul nu trece testul „nu e noroc”).
- Vocile (3.916 predicții evaluate la 6 h, 6.12 19:00 → 7.12 15:00): știri 56,8% nimerite, câștig mediu +0,47%; revenire 50,0%; ml 49,7%; ansamblu 47,2%; maeștri 42,5%; istoric 44,0%. Ansamblul a dat SHORT în 89% din cazuri: SHORT 48,3%, LONG 37,4%.
- Ansamblul după tărie: 0,15–0,20 → 60,2% (+0,66%); 0,20–0,30 → 55,1% (+0,39%); 0,05–0,10 → 33,0% (-0,74%); > 0,30 → 42,6% (doar 47 de cazuri).
- Pozițiile de studiu: 176 deschise, aproape toate SHORT.

**Ideea (protocolul, „Scorul economic” + „Convenții de cost”):** ev_long = μ − c + funding_long și ev_short = −μ − c + funding_short, în pb. Formula costului: c = 5 + 5 pb comision + 3 + 3 pb alunecare + (spread acum + spread estimat la ieșire)/2. Spreadul de la ieșire = mediana spreadurilor trecute ale pieței (rularea 1 a arătat că e mai bună decât spreadul de acum). Funding = rata orară de acum × 6 ore (LONG plătește când rata e pozitivă). μ = mișcarea așteptată a AI-ului, cu semn.

**Verificare (jurnal_ai × predicții, 21 de bare, 2.885 de semnale pe piețe cu spread < 1%; net = mișcarea reală pe 6 h − costul real cu spreadul real de la ieșire + fundingul)**

| Primele K pe bară, ordonate după | K=3 | K=5 | K=10 | K=20 |
|---|---|---|---|---|
| tăria semnalului (cum e acum) | -81,6 pb | -71,3 pb | -46,5 pb | -60,4 pb |
| E_net | **+64,3 pb** | **+37,7 pb** | **+21,2 pb** | -6,3 pb |

- Același număr de poziții. Rezultatul ține în ambele jumătăți: prima jumătate, la K=10, -120,0 → -51,7 pb; a doua jumătate +28,0 → +87,4 pb. E_net câștigă în 15 din 21 de bare, cu +69,7 pb în medie (t = 2,75; etichetele de 6 h se suprapun, deci încrederea reală e mai mică). E exploratoriu: o singură zi, cu piața în scădere.
- Variantele (spreadul de acum în loc de mediană, fără funding, μ − cost simplu) dau toate +1…+56 pb la K=5–10. Toate bat tăria semnalului. Am ales formula din protocol înainte de test, nu după cel mai bun rezultat.
- **Încercare respinsă:** E_net > 0 ca filtru, în locul regulii „mișcare ≥ 2 × cost”. Ar trece 331 de semnale în loc de 180, dar cele 152 în plus au -38,9 pb net, iar media scade de la +20,5 la -12,0 pb. Filtrul rămâne cum e. E_net se folosește la ordonare, nu la tăiere.
- μ (mișcarea așteptată) e prea mică față de realitate: 2–56 pb, față de mișcări reale de ~180 pb în medie. Calibrarea mărimii e următoarea problemă.

**Schimbarea (o singură):** `pariuai/cost.py` (`scor_economic`, `spread_iesire`) + `engine.py`. Fiecare decizie are acum `cost_pb`, `e_long_pb`, `e_short_pb` și `e_net_pb` (și în panou, la oportunități). Candidații care au trecut toate filtrele se finanțează în ordinea E_net, nu după tărie. Niciun candidat nu e eliminat: aceleași filtre, același număr. Pâlnia arată `ordine` și `e_net_mediu_pb`. Laboratorul și pozițiile de studiu rămân neschimbate; propunerea a mers la laborator.
- Test: `tests/test_ai_02.py` (4 verificări). Pică pe codul vechi: lipsește `cost`, iar deciziile nu au `cost_pb`. Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**De urmărit la rularea următoare:** dacă a fost instalată; E_net pe deciziile reale (câte au E_net > 0 la fiecare bară); top 10 după E_net față de după tărie, pe barele noi evaluate (16:00 → 22:00). Următorul punct: frontiera frecvență–expectanță pe tărie, pentru că pragul de 0,35 blochează tot. Benzile 0,15–0,30 au nimerit 55–60%, deci prag 0,15–0,20 propus laboratorului ca variantă. Apoi calibrarea lui μ.

## 2026-12-08 01:11 — [AI] rularea 3: AI-ul spunea același lucru despre toate piețele (calibrarea în trepte); umbra „rang”

**Rularea 2, verificată:** instalată (a5d02bc4e804 la 22:24 UTC, „merge bine” la 22:34). Efectul în producție e încă zero: la bara de 22:00 UTC niciun semnal n-a trecut de 0,35 (maximum 0,245), deci ordinea E_net n-a avut ce ordona. O singură bară nouă evaluată (16:00), prea puțin pentru o cifră nouă. Rularea 1: 0 poziții de studiu noi pe GBP/CHF/USDT/MOONSHOTX de la instalare (EUR și USDT, deschise înainte, încă deschise).

**Studiul orar (copie memorie.db, 23:13 UTC)**
- Capital 9.894,28 (-1,06%). Ultima oră: 0 tranzacții. Ultimele 24 h: 5 tranzacții închise, toate SHORT, -99,94 USD (ultima la 09:00 UTC). 7 zile: istoricul de capital nu acoperă încă o săptămână.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; DSR ≈ 0 la toți experții. Poziții de studiu: 176 deschise (166 SHORT, 10 LONG), 137 închise în total.
- La bara de 22:00 UTC toate cele 175 de semnale erau SHORT.

**Descoperirea: calibrarea în trepte șterge diferențele dintre piețe**
- Fiecare expert dă o probabilitate brută diferită pe fiecare piață (~1.190 de valori distincte pe 6 bare). Calibrarea izotonică e însă o funcție în trepte și le reduce la 4–21 de valori. La bara de 22:00, aceeași valoare era pe 89% dintre piețe la trend, 85% la relații, 90% la maeștri și 71% la ml.
- Treapta comună e la 0,455–0,466, adică rata de bază din 6 luni (45,3% dintre mișcările pe 6 h au fost în sus). De aici vine SHORT-ul pe aproape toate piețele (89% în rularea 2).
- Pe 22 de bare de producție verificate, IC-ul ansamblului pe bară (corelația de rang între semnal și mișcarea reală între piețele aceleiași bare) a fost **-0,048**, pozitiv doar în 45% din bare. Ansamblul nu alegea piețele mai bine decât hazardul.

**Verificare walk-forward (6 luni, 760.914 rânduri, aceleași 4 ferestre și purjare de 6 h ca la antrenare; calibrarea învățată doar din ferestrele anterioare; 2.204 bare de test)**

| Expert | IC brut pe bară | IC după trepte |
|---|---|---|
| trend | +0,093 | +0,041…+0,054 |
| revenire | +0,086…+0,098 | +0,084…+0,085 |
| relații | +0,105…+0,109 | +0,077…+0,078 |
| maeștri | +0,069…+0,072 | +0,023…+0,047 |
| ml | +0,084…+0,096 | +0,044…+0,088 |

- Ansamblul (ponderi egale): în trepte +0,094 → umbra „rang” **+0,117** (pozitiv în 80% din bare). Formula umbrei: nivelul comun al barei + κ × rangul brut între piețe.
- Pe piețele lichide (după volumul în dolari) efectul e mai mic, dar se păstrează: jumătatea lichidă +0,041 → +0,056; cele mai lichide 25% +0,028 → +0,040. Ține în ambele jumătăți de timp.
- Top K după |semnal|, cost 30 pb, 6 h, fără suprapunere:
  - acoperit (randament față de media pieței): K=10 -6,2 → +0,5 pb; K=20 -9,7 → -2,1; K=40 -12,3 → -7,8; K=5 -1,8 → -1,5;
  - neacoperit: K=10 -4,9 → -1,7; K=20 -8,9 → -3,1; **K=5 mai prost: -0,0 → -6,1**.
- Reluarea producției (modelul v2, ponderile reale; reluarea reproduce semnalul salvat cu corelație 0,994), pe 6 bare verificate (11–16 UTC):
  - IC +0,034 → **+0,075**;
  - top 10 lichide acoperit -39,9 → **+6,8 pb**; neacoperit -66,3 → -53,5 pb;
  - top 5 neacoperit mai prost: -55,0 → -98,5 pb.
- κ (cât crește șansa față de restul pieței de la rangul de mijloc la cel de sus), măsurat pe date nevăzute: trend 0,107, revenire 0,114, relații 0,115, maeștri 0,077, ml 0,108.

**Încercare respinsă:** umbra folosită direct în decizie. Pe aceleași 12 bare, semnalele |s| ≥ 0,05 (pragul pozițiilor de studiu) scad de la 1.768 la 1.320 (-25%), iar cele cu consens ≥ 2 de la 1.771 la 1.491. Ar tăia din pozițiile de studiu. Cauza: nivelul comun e SHORT (rata de bază), iar piețele bine clasate trec prin zero. Nu intră în decizie.

**Schimbarea (o singură): umbra „rang”, în `brain.py`, plus un câmp în panou (`engine.py`)**
- Pentru trend, revenire, relații, maeștri și ml se calculează și varianta `<voce>_rang` = mediana probabilității calibrate a barei + κ × rangul centrat al probabilității brute între piețe.
- κ se măsoară la fiecare reantrenare din predicțiile pe date nevăzute (`kappa_din_oof`). Până la prima reantrenare se folosesc valorile de mai sus.
- Reacția rapidă la știri compară cele câteva piețe recalculate cu toate piețele barei.
- `semnal_rang` intră în fiecare decizie și în oportunitățile din panou. Se salvează ca „ansamblu_rang” în `predictions` și se verifică după 6 h, fără să intre în ponderile vocilor.
- `brain.status()["umbra_rang"]` arată κ și compară, la fiecare bară, IC-ul și procentul nimerit al deciziei de acum cu ale umbrei, pe ultimele 7 zile.
- **Semnalul, consensul, pragurile, tranzacțiile și pozițiile de studiu rămân identice.** Verificat pe 4.021 de rânduri reluate: semnal și consens identice.
- Test: `tests/test_ai_03.py` (5 verificări). Pică pe codul vechi: lipsește umbra. Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**De urmărit la rularea următoare:** dacă a fost instalată; după 6 h, `umbra_rang` pe barele live, IC rang față de acum (ținta: rang > acum în cel puțin 2/3 din zile); κ după reantrenarea de la ~10:47 UTC. Propunerea „selecție relativă pe semnal_rang, acoperită” a mers la laborator. Următorul punct: calibrarea mărimii μ din E_net (2–56 pb, față de mișcări reale de ~180 pb).

**Instalare (pasul 6):** 18eae3983d32 a trecut toate testele pe Windows. Instalată la 23:36 UTC, „merge bine” la 23:46. După repornire aplicația rulează: capitalul se actualizează, fără erori în log. Umbra e deja live pe bara de 22:00 UTC: aceeași medie ca decizia (-0,151 față de -0,148), dar împrăștiere de 3,4 ori mai mare (abaterea standard 0,095 față de 0,028). Are 11 LONG în loc de 1 și 27 de semnale ≥ 0,25 în loc de 0.
**Găsit pentru rularea următoare (P0.5, calitatea datelor):** la repornire, bara curentă se salvează a doua oară în `predictions` (bara de 22:00: 356 de rânduri „ansamblu” pentru 178 de piețe). Calibrarea mărimii (`calib`) și numărătorile din panou le socotesc de două ori. Reparația: o bară deja salvată nu se mai scrie (verificare după ts și voce).

## 2026-12-08 02:11 — [AI] rularea 4: fiecare repornire salva bara a doua oară (P0.5, calitatea datelor)

**Rularea 3, verificată:** instalată (18eae3983d32 la 23:36 UTC, „merge bine” la 23:46). La bara de 23:00 UTC: 178 de rânduri „ansamblu_rang”, fără erori. Umbra nu se poate încă măsura: primele ei predicții (bara de 22:00) se verifică la 04:00 UTC. Decizia de acum, pe 23 de bare verificate: IC -0,011, nimerit 53,8% (|semnal| > 0,1).

**Studiul orar (copie memorie.db, 00:12 UTC)**
- Capital 9.894,28 (-1,06%). Tranzacții: 0 în ultima oră, 0 în ultimele 24 h. Istoricul de capital începe pe 6.12 la 20:43, deci nu acoperă încă 7 zile.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC. Următoarea e pe la 10:47 UTC.
- Vocile: 32.574 de predicții unice evaluate (6.12 19:00 → 7.12 17:00).
  - știri 58,5% nimerite (+0,55% pe predicție); revenire 47,8%; ml 47,4%; relații 46,7%; ansamblu 46,6%; trend 46,5%; istoric 45,3%; maeștri 42,0%.
  - Pe ultimele 6 bare evaluate (12–17 UTC): știri 51,5%, istoric 50,8%, restul 37–45%; ansamblul 40,0%.
- Poziții de studiu: 176 deschise (166 SHORT, 10 LONG) și 143 închise, toate pe stop (-4,2% în medie). Cifra nu e încă reală: până acum au ieșit doar cele pe pierdere, iar cele ținute 24 h încep să expire pe la 10:00 UTC.
  - După spread: peste 1% → -8,8% (31 de poziții); sub 0,1% → -2,1%.
  - După tărie: 0–0,10 → -3,1%; 0,10–0,15 → -5,7%.
  - Pe GBP/CHF/USDT/MOONSHOTX: 0 poziții noi de la rularea 1.

**Descoperirea: la fiecare repornire, bara curentă se salva încă o dată**
- În `predictions` erau 8.722 de rânduri în plus din 50.196 (17,4%). Bara de 20:00 apărea de 5 ori (4 reporniri în aceeași oră, la actualizări respinse sau instalate); barele de 09:00, 21:00 și 22:00, de câte 2 ori.
- Cauza: `_funded_bar` pornea gol, așa că prima bară de după repornire era tratată ca nouă.
- Copiile nu erau identice. La 09:00, a doua copie venea de la alt model (după reantrenarea v2): știrile aveau semn opus pe toate cele 178 de piețe, ansamblul pe 92.
  - Prima copie a știrilor a nimerit 75,3%; cu ambele copii, 48,6%.
  - Brier-ul știrilor pe acea bară: 0,2193 fără dubluri, 0,2356 cu dubluri. Învățarea ponderilor nu vedea cât de bună fusese vocea.
- Calibrarea mărimii (`calib`): raportul pe ansamblu e 0,348 cu dubluri și 0,362 fără.
- Același defect plătea fundingul încă o dată pentru pozițiile deschise la repornire. Pe 7.12 nu a costat nimic (nicio poziție deschisă la reporniri), dar la 5 reporniri într-o oră s-ar fi plătit de 5 ori.
- `jurnal_ai`, `beculete` și pozițiile de studiu nu au dubluri: primele două au cheie unică, iar laboratorul își ține evidența ultimei bare.

**Schimbarea (o singură): o bară deja procesată nu se mai procesează după repornire**
- `engine.py`: la prima bară după pornire, `_funded_bar` primește ultima bară deja salvată (`brain.ultima_bara_salvata()`). O repornire în aceeași oră nu mai salvează bara încă o dată și nu mai plătește fundingul a doua oară. Laboratorul e apelat în continuare la prima bară de după repornire (sare singur peste o bară deja procesată), deci nu se pierde nicio bară de studiu.
- `brain.py`:
  - `log_predictions` nu mai scrie o combinație (bară, piață, voce) care există deja.
  - Învățarea vocilor, `calib` și `compara_umbra` folosesc doar prima copie.
  - Cele 8.722 de dubluri vechi rămân în memorie (nu se șterge nimic), dar nu mai intră în învățare. Bara de 20:00, salvată de 5 ori, se evaluează la 02:00 UTC.
- Deciziile, pragurile, tranzacțiile și pozițiile de studiu rămân identice.
- Test: `tests/test_ai_04.py` (3 verificări). Pică pe codul vechi.
  - Aceeași bară salvată de două ori: 250 → 500 de rânduri pe codul vechi, 250 → 250 acum.
  - Învățarea cu dubluri vechi dă același rezultat ca fără dubluri (Brier, ponderi, calib, umbra); pe codul vechi diferă.
  - Repornire reală a motorului (proces nou, aceeași memorie): 84 → 84 de predicții, 0 dubluri, fundingul nu se plătește a doua oară, laboratorul primește bara; la bara următoare se adaugă 84 de predicții.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** în `panou.py` (Radar), liniile 341 și 511 numără `predictions` cu tot cu dublurile vechi, până expiră (60 de zile). Contabilitate: fundingul se plătea de două ori la repornire; acum nu mai e cazul.

**De urmărit la rularea următoare:** dacă a fost instalată; 0 dubluri noi după repornire (doar barele vechi 09/20/21/22 mai au dubluri); umbra „rang” după 04:00 UTC. Următorul punct: calibrarea mărimii μ (2–56 pb, față de mișcări reale de ~180 pb) sau testul de reluare pe 100 de momente (P0.5).

## 2026-12-08 03:11 — [AI] rularea 5: piețele fără tranzacții erau notate „a scăzut” (P0.5, cotații vechi)

**Rularea 4, verificată:** instalată (b5bea13aa775 la 00:26 UTC, „merge bine” la 00:36). Repornirea de la 00:26 nu a mai dublat bara: bara de 23:00 are 178 de rânduri „ansamblu” (la repornirea dinainte de reparație, bara de 22:00 a ajuns la 356). Bara de 00:00: 178. 0 dubluri noi.

**Studiul orar (copie memorie.db, 01:12 UTC)**
- Capital 9.894,28 (-1,06%). Tranzacții: 0 în ultima oră, 0 în ultimele 24 h (ultima închisă pe 7.12 la 09:00 UTC); 5 în total, toate SHORT. Acoperire: 0 rânduri. Istoricul de capital începe pe 6.12 la 20:43, deci nu acoperă încă 7 zile.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC (nevalidat, DSR ≈ 0). Ponderile vocilor: 0,124–0,127, practic egale.
- Vocile, pe 33.998 de predicții unice evaluate (6.12 19:00 → 7.12 18:00): știri 57,7% (+0,51%), revenire 48,1%, ml 47,8%, relații 47,1%, ansamblu 47,0%, trend 46,9%, istoric 45,1%, maeștri 42,4%. Pe ultimele 6 bare (13–18 UTC): știri 55,4%, istoric 54,5%, restul 41–43%. IC-ul ansamblului pe bară: -0,013 (24 de bare, pozitiv în 50%).
- Umbra „rang” nu e încă evaluată: prima ei bară (22:00) se verifică la 04:00 UTC.
- Poziții de studiu: 144 închise, toate pe stop. SHORT -4,6%, LONG -2,9%; tradiționale -10,0%, acțiuni -0,2%.

**Calitatea datelor (P0.5), verificată acum**
- Goluri în lumânări: 0. Sunt 4.428 de bare orare la rând, fără nicio oră lipsă, la toate piețele.
- Unitatea funding: rata din istoric și cea înregistrată live coincid (raport median 1,000 pe 5.820 de perechi; ambele relative, pe oră).
- Cotații vechi: 20,7% din toate barele orare nu au nicio tranzacție (volum 0, preț neschimbat). În ultimele 14 zile, 61 de piețe au peste 20% astfel de bare, iar 16 peste 50% (CHF 99%, GBP 98%, EUR 91%, USDT 91%, USDC 88%, OPENAIX 76%).

**Descoperirea:** o piață fără nicio tranzacție în 6 ore are mișcarea exact 0. Învățarea vocilor o număra „a scăzut” (doar mișcarea > 0 era „sus”).
- Sunt 1.146 din 33.998 de predicții evaluate (3,4%): GBP, CHF și USDT la fiecare bară (191 fiecare), EUR 87, USDC 80, BIO 48, YFI 40.
- Pe ele, vocile SHORT primeau scor Brier bun gratis: 0,210, față de 0,272 la LONG. ml e SHORT în 100% din cazuri, revenire în 99%.
- Toate vocile păreau cu ~1,6 puncte mai slabe. Fără egaluri: ansamblu 47,0% → 48,6%, știri 57,7% → 59,7%, ml 47,8% → 49,5%.
- Detectorul „piața s-a schimbat” (Page-Hinkley, care înjumătățește semnalul) număra egalurile ca greșeli: 46,2% greșeli cu ele, 44,0% fără.
- La antrenare efectul e mic: egalurile sunt 4,6% din etichete, dar au pondere 0,1 (rata de bază ponderată 47,70% → 47,96% fără ele). Antrenarea nu am schimbat-o.

**Schimbarea (o singură): `brain.py`, o piață fără tranzacții nu primește verdict**
- `learn_from_outcomes`: predicțiile cu mișcarea exact 0 nu mai intră în scorul Brier al vocilor, în ponderi, în detectorul Page-Hinkley, în calibrarea mărimii și în rata de reușită. Rămân în memorie (evaluated = 1); nu se șterge nimic.
- `compara_umbra`: procentul nimerit al deciziei și al umbrei se calculează fără egaluri.
- `brain.status()["fara_verdict"]`: câte predicții din ultimele 7 zile nu au verdict (acum 1.181 din 35.244, adică 3,35%).
- Deciziile, pragurile, tranzacțiile și pozițiile de studiu rămân identice.
- Cifra, pe aceeași memorie (35.244 de predicții evaluate, învățarea reluată de la zero, cod vechi → nou):
  - rata de reușită a ansamblului (ultimele 300): 50,3% → 51,0%;
  - greșeli văzute de detector, media pe bară: 53,7% → 49,8%;
  - decizia de acum în comparația cu umbra, nimerit: 53,8% → 56,0%;
  - ponderile se schimbă cu cel mult 0,0001. Viteza de învățare (ETA = 60) e prea mică pentru diferențe Brier de ~0,0003, de aceea ponderile stau la 0,124–0,127 deși știrile nimeresc 59,7%.
- Test: `tests/test_ai_05.py` (2 verificări). Pică pe codul vechi: Brier ml 0,25002 fără piețele moarte, 0,24998 cu ele. Pe codul nou, Brier, ponderile, calibrarea, rata de reușită, detectorul și umbra sunt identice cu și fără 3 piețe moarte. Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Radar — verificarea beculețelor după 6 h (`beculete`) numără la fel egalurile ca greșeli. Laborator — cele 16 piețe cu peste 50% bare fără tranzacții (lista de mai sus) sunt candidate la excludere din studiu, pe lângă cele 4 deja excluse.

**De urmărit la rularea următoare:** instalată sau respinsă; `fara_verdict` în status (~3,4%); umbra „rang” după 04:00 UTC (IC rang față de acum). Următorul punct: ponderile vocilor nu învață (ETA 60, ponderi 0,124–0,127) sau testul de reluare pe 100 de momente (P0.5).

## 2026-12-08 04:11 — [AI] rularea 6: testul de reluare (P0.5) — decizia vedea fundingul de acum o oră

**Rularea 5, verificată:** instalată (1743065f8c89 la 01:25 UTC, „merge bine” la 01:35). Fără verdict în ultimele 7 zile: 1.237 din 36.668 de predicții evaluate (3,37%), cum era așteptat.

**Studiul orar (copie memorie.db, 02:12 UTC)**
- Capital 9.894,28 (-1,06%). Ultima oră: 0 tranzacții, capital neschimbat. Ultimele 24 h: 9.999,88 → 9.894,28, 0 tranzacții (ultima închisă pe 7.12 la 09:00 UTC). Istoricul de capital începe pe 6.12 la 20:43. Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC (nevalidat). Următoarea e pe la 10:47 UTC.
- Vocile: 4.299 de predicții unice evaluate pe voce, fără egaluri, pe 25 de bare (6.12 19:00 → 7.12 19:00 UTC).
  - știri 59,0% nimerite (+0,50%); revenire 50,2%; ml 49,8%; relații 49,2%; ansamblu 49,0%; trend 49,0%; istoric 46,4%; maeștri 44,2%.
  - Pe ultimele 6 bare (14–19 UTC): știri 54,1%, istoric 53,0%, celelalte 46–49%; ansamblul 47,1%.
  - IC-ul ansamblului pe bară: -0,013 (pozitiv în 48% din bare).
- Ansamblul pe tărie: 0,15–0,20 → 61,7% (588); 0,20–0,30 → 58,3% (539); 0,05–0,10 → 38,2% (1.167). După direcție: LONG 44,4% (315), SHORT 49,4% (3.984).
- Poziții de studiu: 176 deschise (166 SHORT, 10 LONG; câte una pe piață, adică plafonul) și 146 închise. De la 22:00 nu s-a mai închis niciuna.
- Umbra „rang”: încă neevaluată. Ultima bară evaluată e cea de 19:00; prima bară a umbrei (22:00) se evaluează după ~05:00 UTC.

**Încercare respinsă: ponderile vocilor care învață mai repede**
- De ce stau ponderile la 0,124–0,127: scorul Brier netezit pornește de la 0,25 și are timp de înjumătățire de 720 de bare. După 25 de bare, doar 2,4% din scor vine din date: S știri 0,24974, față de un Brier real de 0,2399.
- Am testat corecția de pornire (medie ponderată plus 24 de bare la 0,25) în walk-forward pe barele live. Decizia de la ora t vede doar barele evaluate până la t-7 h.
  - Ponderea știrilor: 0,126 → 0,149.
  - Ansamblul, nimerit (|s| > 0,1): 57,5% → 56,9%. Brut: 36,2 → 33,5 pb. IC: +0,0026 → +0,0022.
  - Semnale ≥ 0,35 cu consens: 11 → 7.
  - Cu 12, 48 sau 96 de bare de pornire, la fel sau mai slab.
- Respinsă: scade frecvența și nu câștigă nimic.
- Ce am învățat: avantajul știrilor vine dintr-o singură zi cu piața în scădere (93% din predicțiile ansamblului au fost SHORT). Până nu sunt mai multe zile, o pondere mai mare pe știri doar mută semnalul.

**Testul de reluare (P0.5), pe 100 de momente**
- Metoda:
  - pe copia memoriei, cu modelul v2 (activ de la 7.12 10:47), pe 16 bare (7.12 10:00 → 8.12 01:00 UTC) × 178 de piețe, adică 2.848 de momente;
  - trăsăturile se reconstruiesc din lumânările tăiate la bara t și din știrile disponibile până la decizie;
  - se compară cu cele 6 voci salvate în `predictions`.
- Rezultatul: din 100 de momente alese aleator (sămânță fixă 20261208), **79 sunt identice** pe toate cele 6 voci.
  - Pe toate momentele: 2.381 din 2.848 (83,6%).
  - Trend, știri și prețul: 100%. Relații 99,4%. Revenire 93,6%, maeștri 93,3%, ml 93,9%; diferența maximă e de 0,24–0,25 pe semnal.
- Cauza:
  - Modelul învață pe „rata de funding cunoscută la închiderea barei”, cea cu eticheta bară + 1 h. Rata aceasta se scria în memorie (`_record`) DUPĂ decizie.
  - Decizia vedea deci rata de acum o oră, iar antrenarea și reluarea vedeau rata nouă.
  - `fund` și `fund_z` intră în revenire, maeștri și ml.
- Dovada: cu fundingul tăiat la ce exista în clipa deciziei, reluarea dă **100 din 100**.
  - Pe toate momentele: 2.812 din 2.848; de la 21:00 UTC, 890 din 890.
  - Restul de 36 (relații și ml, 7.12 11:00–20:00) vin din codul schimbat în acea zi; de la 21:00 nu mai e niciunul.
- Celelalte puncte P0.5, verificate acum:
  - toate marcajele de timp sunt în ms, cu o excepție: `equity.ts` e în secunde, la fel în tot tabelul;
  - lumânările și fundingul sunt doar la ore fixe;
  - nicio piață dispărută: toate cele 178 au ultima bară.

**Schimbarea (o singură): `engine.py`, rata de funding a barei se scrie înainte de decizie**
- `_record_funding` scrie aceeași valoare, cu aceeași etichetă (bară + 1 h), doar mai devreme; INSERT OR IGNORE, deci o repornire sau o decizie repetată în aceeași oră nu rescrie rata.
- `_record` scrie în continuare spreadurile (`inregistrari`) după decizie, ca mediana spreadurilor trecute din E_net să nu includă bara de acum.
- Efectul pe cele 16 bare (vocile recalculate cu rata de la închiderea barei, cum se va decide de acum):
  - 445 din 2.848 de rânduri își schimbă cel puțin o voce;
  - pe cele 10 bare evaluate: IC ansamblu +0,0259 → +0,0276, nimerit 50,5% → 49,8%, IC ml +0,0776 → +0,0778.
  - Ca performanță, efectul e neutru. E o corectură de consecvență: decizia vede ce a văzut modelul la antrenare.
- Frecvența:
  - semnale ≥ 0,35 cu consens: 4 = 4; semnale ≥ 0,25: 8 = 8;
  - la pragul de studiu 0,05: 2.349 → 2.345 (din 2.848 de rânduri intră 4 și ies 8, zgomot în ambele sensuri);
  - |semnal| mediu: 0,0923 → 0,0924.
- Test: `tests/test_ai_06.py` (3 verificări). Pică pe codul vechi („rata barei nu era în memorie la decizie: 0 din 12 piețe”; decizia vedea 0,01%/oră în loc de 0,07%).
  - Decizia și antrenarea văd aceeași rată; toate cele 48 de trăsături sunt identice.
  - Reluarea barei: 60 din 60 de predicții identice cu cele salvate.
  - Rata barei următoare se scrie o singură dată și nu se schimbă la o decizie repetată în aceeași oră.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, ai_06 3, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Contabilitate — `equity.ts` e în secunde, toate celelalte tabele în ms (atenție la îmbinări).

**De urmărit la rularea următoare:** instalată sau respinsă; reluarea pe barele de după instalare (de la 03:00 UTC) trebuie să dea 100% pe revenire, maeștri și ml; umbra „rang” după ~05:00 UTC. Următorul punct: P0.3, profilul de spread pe oră × weekend (contracție n/(n+20)), sau curba frecvență–expectanță.

## 2026-12-08 05:11 — [AI] rularea 7: frontiera frecvență–avantaj — câte tranzacții și cât net ar da fiecare prag

**Rularea 6, verificată:** instalată (29b99ec6e289 la 02:52 UTC, „merge bine” la 03:02). Reluarea pe bara de după instalare (8.12 02:00 UTC): **1.068 din 1.068** de voci identice (6 voci × 178 de piețe). Barele de control dinainte (00:00 și 01:00, cod vechi): revenire 91–93%, maeștri 97–98%, ml 94–98%. Decizia vede acum exact fundingul pe care îl vede antrenarea.

**Studiul orar (copie memorie.db, 03:11 UTC)**
- Capital 9.894,28 (-1,06%). Ultima oră și ultimele 24 h: 0 tranzacții. 7 zile (de la 6.12 20:43): 9.994,24 → 9.894,28. Total: 5 tranzacții, toate deschise pe 6.12 seara. Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC (nevalidat); următoarea pe la 10:47 UTC.
- Vocile, 26 de bare (6.12 19:00 → 7.12 20:00 UTC), 4.471 de predicții unice fără egaluri: știri 58,4%, revenire 50,4%, ml 50,1%, relații 49,4%, ansamblu 49,3%, trend 49,2%, istoric 46,4%, maeștri 44,6%. Ultimele 6 bare: trend 52,5%, ansamblu/ml/revenire 51,8%, știri 49,4%. IC pe bară: ml +0,070, ansamblu -0,017, știri -0,064.
- Pozițiile de studiu: 153 închise, toate pe stop. SHORT: 121, în medie -4,38%. LONG: 32, în medie -2,85%.
- De ce nu se tranzacționează: |semnal| mediu al ansamblului 0,11, maximul 0,40. Pragul 0,35 a fost atins pe 9 piețe în prima seară (6.12 19:00–21:00), apoi doar pe USDC (oprit de filtrul de cost: mișcare așteptată 0,1 pb). Calibrarea mărimii e 0,36, deci și filtrul „mișcarea ≥ 2 × cost” taie aproape tot ce e sub 0,35.

**Costul pe instrument (P0.3, testul B12), pe 4.788 de perechi (23 de bare)**
- Ce prezice mai bine spreadul de la ieșire (+6 h), eroarea medie absolută:
  - spreadul de acum 69,6 pb;
  - mediana trecută a pieței (metoda de acum din `cost.py`) 45,1 pb;
  - mediana pe 12 h 44,8 pb; media geometrică 46,2 pb.
- Mediana bate spreadul de acum în toate cele 4 ferestre (eroarea mediană 4,1 față de 5,0 pb). Metoda de acum rămâne.
- Profilul oră × weekend încă nu se poate testa: spreadurile se înregistrează doar de 32 de ore (din 6.12 19:00). O celulă oră × weekend are cel mult 2 observații, deci contracția n/(n+20) ar lăsa ≤ 9% din profil. Retestare după ≥ 7 zile de înregistrări. P0.3 rămâne nebifat.

**Schimbarea (o singură): frontiera frecvență–avantaj, calculată la fiecare bară (`cost.py` + `brain.py`)**
- `cost.frontiera()` lucrează pe predicțiile LIVE ale ansamblului din ultimele 7 zile, deja verificate (modelul e antrenat înaintea lor, deci sunt în afara antrenării). Pentru fiecare regulă dă: episoade/zi, episoade în ultimele 24 de bare, brut, cost, net pb pe episod cu IC 95% grupat pe bare, procent nimerit, LONG și SHORT separat.
  - Costul: 2×5 pb comision + 2×3 pb alunecare + (spread la intrare + spread la ieșire)/2, ambele din `inregistrari`.
  - Fundingul: încasat sau plătit pe orizont.
  - Un episod = o piață ținută 6 ore; semnalele repetate pe aceeași piață în acest timp nu se mai numără.
- Regulile: |semnal| ≥ 0,05 / 0,10 / 0,15 / 0,20 / 0,25 / 0,35; decizia de acum (prag + consensul salvat la decizie); top 1/2/3 pe bară după E_net (doar informații de la decizie); E_net > 0.
- `cea_mai_buna` = regula cu cel mai mare net pe zi, dintre cele cu ≥ 6,89 episoade/zi și net > 0. Sub 14 zile de date rezultatul are eticheta `exploratoriu`.
- Unde se vede: `brain.status()["frontiera"]`, adică în `snapshot()["creier"]`. Nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu. Durează 0,09 s pe bară.
- Cifra de azi (26 de bare, exploratoriu):

| Regula | Episoade/zi | În ultimele 24 de bare | Net pb/episod (IC 95%) | Nimerit |
|---|---|---|---|---|
| tărie ≥ 0,15 | 334 | 192 | -36,0 (±44,4) | 58,0% |
| tărie ≥ 0,25 | 108 | 57 | -92,5 (±109,9) | 49,6% |
| decizia de acum (0,35 + consens) | 8,3 | **1** | +58,0 (±38,5) | 9/9, toate SHORT, pe 6.12 |
| top 1/bară după E_net | 13,9 | 14 | +195,4 (±273,4) | 46,7% |
| top 2/bară după E_net | 29,5 | 29 | +44,0 (±177,4) | 40,6% |
| E_net > 0 | 141 | 29 | +8,3 (±42,4) | 60,8% |

- Ce spune: regula de acum dă **1 episod în ultimele 24 de bare** față de ținta de 6,89/zi. Pragurile 0,15–0,25 dau destule episoade, dar net negativ (costul mediu 50–66 pb, din piețele cu spread mare). Ordonarea după E_net ține costul la 27–30 pb. Niciun interval nu exclude încă zero: o singură zi, 93% SHORT.
- Test: `tests/test_ai_07.py` (5 verificări). Pică pe codul vechi (`cost` nu are `frontiera`). Verifică:
  - costul cu spreadul de la ieșire și fundingul încasat pe SHORT: net 160 pb = 200 − 46 + 6;
  - copia a doua a barei, piața fără tranzacții și predicția neverificată nu intră;
  - 7 semnale la rând pe aceeași piață = 2 episoade;
  - decizia de acum folosește consensul salvat la decizie;
  - top 1 după E_net alege după ce se știa la decizie, nu după rezultat;
  - `brain.status()` o arată.
- Testul a prins un bug al primei versiuni: coloanele erau calculate înainte de sortare, iar măștile nu se aliniau.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, ai_06 3, ai_07 5, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Laborator: propunerea „top 2/bară după E_net, piețe cu spread < 1%” e în JURNAL_LABORATOR.md. Radar: `snapshot()["creier"]["frontiera"]["reguli"]` se poate afișa ca tabel compact (regula, episoade/zi, net pb).

**De urmărit la rularea următoare:** instalată sau respinsă; `frontiera` în status (bare ≈ 27–30); episoadele în ultimele 24 de bare la regula de acum. Următorul punct: trăsături de poziționare (B06/B07, funding z + Δ, OI din `inregistrari` când are destule zile) sau curba pe K fix la 00/06/12/18 UTC (D2).

## 2026-12-08 06:11 — [AI] rularea 8: momentumul rezidual (B04) și șocul idiosincratic (B05), testate pe 8 ferestre — respinse ca trăsături

**Rularea 7, verificată:** instalată (8a105947ff35 la 03:28 UTC, „merge bine” la 03:38). Frontiera rulează pe fiecare bară.

**Studiul orar (copie memorie.db, 04:12 UTC)**
- Capital 9.894,28 (-1,06%). Ultima oră și ultimele 24 h: 0 tranzacții (24 h: 10.011,69 → 9.894,28, din pozițiile închise pe 7.12 până la 09:00 UTC). Total: 5 tranzacții. Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:47 UTC.
- Vocile, 27 de bare (6.12 19:00 → 7.12 21:00 UTC), 4.640 de predicții unice fără egaluri: știri 57,7%, revenire 50,8%, ml 50,5%, relații 49,8%, ansamblu 49,7%, trend 49,6%, istoric 46,1%, maeștri 44,9%.
  - Ultimele 6 bare: trend 52,2%, ansamblu 52,0%, ml/relații/revenire 51,9%, știri 48,2%.
  - IC pe bară: ml +0,063, trend +0,060, relații +0,049; ansamblu -0,021, știri -0,064.
- Ansamblul pe tărie: 0,15–0,20 → 61,8% (591); 0,20–0,30 → 58,3% (539); 0,05–0,10 → 40,9% (1.289). LONG 44,4% (315), SHORT 50,1% (4.325).
- Pozițiile de studiu închise: 156, toate pe stop. SHORT 124 (în medie -4,40%), LONG 32 (-2,85%). Ultima închisă la 03:00 UTC.

**Încercare respinsă: B04 și B05 ca trăsături noi**
- Ce am testat, pe 185 de zile de lumânări (6.06 → 8.12): reziduul față de liderul pieței (BTC pentru crypto), cu beta pe 336 de bare cunoscută la începutul barei.
  - B04: suma reziduurilor pe 24 h, fără ultima oră, împărțită la σ_e·√24.
  - B05: suma reziduurilor pe ultimele 3 h, împărțită la σ_e·√3.
- Testul T: 8 ferestre de 14 zile după primele 60 de zile; cele mai lichide 60 de altcoins; orizont 6 h.
- Scorurile singure (IC pe bară, între piețe):

| Scor | IC | Ferestre pozitive | Decila de sus − decila de jos, brut/6 h |
|---|---|---|---|
| B04 rezidual 24 h, fără ultima oră | -0,026 | 1/8 | -4,3 pb |
| momentum brut 24 h (comparatorul protocolului) | -0,027 | 1/8 | -6,4 pb |
| B04 12 h / 48 h | -0,016 / -0,020 | 1/8, 2/8 | +4,8 / -9,9 pb |
| B05: −șocul rezidual pe 3 h | **+0,040** | **8/8** | +5,6 pb |
| B05 cu prag ‖u‖ ≥ 1,5 | +0,019 | 8/8 | +2,4 pb |

  - La 6 h, momentumul rezidual are semnul greșit: piețele revin, nu continuă.
  - Reversia după șocul rezidual e stabilă (8/8), dar decila extremă aduce doar ~5,6 pb brut. Costul unui dus-întors e 21–56 pb.
- Ca trăsături în modelul complet (ml, LightGBM, aceiași parametri), walk-forward cu purjare 24 h, pe aceleași 8 ferestre:

| Varianta | AUC | IC pe bară | Ferestre mai bune decât acum | Decila de sus / de jos, brut/6 h |
|---|---|---|---|---|
| acum | 0,5157 | 0,0919 | — | +19,8 / -23,3 pb |
| + B04 + B05 | 0,5172 | 0,0904 | 2/8 | +22,2 / -25,0 pb |
| + doar B05 | 0,5187 | 0,0922 | 3/8 | +19,5 / -22,9 pb |

- Respinsă: criteriul T cere ≥ 2/3 din ferestre mai bune. Modelul are deja informația (r1, r3, lead_r1, rel24).
- Ce am învățat:
  - modelul ml ordonează bine piețele pe date nevăzute (IC 0,09, 8/8 ferestre);
  - live, ansamblul are IC -0,02, din cauza vocilor cu IC negativ (știri, maeștri, istoric);
  - problema e combinarea vocilor, nu lipsa trăsăturilor de preț.

**Schimbarea (o singură): o trăsătură nouă nu mai șterge învățarea vocilor (`brain.py`)**
- Problema, găsită pregătind testul de mai sus: la orice schimbare a trăsăturilor sau a experților, `creier.pkl` se ignora întreg. Odată cu modelele se pierdeau:
  - ponderile vocilor și scorurile Brier pe regim (28);
  - calibrarea mărimii (0,36 → 1,0, adică mișcarea așteptată de ~2,8 ori mai mare până la reînvățare);
  - ultima predicție învățată (45.746 → 0), deci toate rezultatele se învățau din nou, de la ponderi egale.
- Acum:
  - modelele, calibrările lor, κ și limitele trăsăturilor nu se folosesc; aplicația se reantrenează la pornire, ca înainte;
  - ce s-a învățat din rezultatele live (`STARE_VOCI`: ponderi pe regim, scoruri Brier, calibrarea mărimii, ultima predicție, versiunea) rămâne;
  - `stare_pastrata` arată când s-a întâmplat.
- Pe copia `creier.pkl` de acum, cu o trăsătură în plus la ml:
  - cod vechi: 0 modele, 0 scoruri Brier, ultima predicție 0, calibrare 1,0;
  - cod nou: 0 modele (se reantrenează), 28 de scoruri Brier, ultima predicție 45.746, calibrare 0,36, ponderi identice.
- Cu aceleași trăsături, nu se schimbă nimic: deciziile, pragurile, tranzacțiile și pozițiile de studiu sunt identice. Pregătește trăsăturile noi (B06 poziționare, B11 lideri) fără să piardă învățarea.
- Test: `tests/test_ai_08.py` (4 verificări). Pică pe codul vechi („scorurile Brier ale vocilor s-au pierdut: {}”). Verifică:
  - trăsătură nouă: modelele nu se folosesc, starea vocilor rămâne, ponderile sunt renormalizate pe vocile de acum;
  - aceleași trăsături: se încarcă tot, ca înainte;
  - format vechi fără modele: pornește de la zero;
  - predicțiile deja învățate nu se mai învață o dată.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, ai_06 3, ai_07 5, ai_08 4, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Laborator — propunerea „D2 cu reversie, nu cu momentum” e în JURNAL_LABORATOR.md.

**De urmărit la rularea următoare:** instalată sau respinsă; umbra „rang” (bara de 22:00 se evaluează după 05:00 UTC). Următorul punct: combinarea vocilor. Se testează walk-forward ponderile pe IC-ul live față de ponderile egale de acum, sau gruparea vocilor redundante.

## 2026-12-08 07:11 — [AI] rularea 9: combinarea vocilor — gruparea vocilor „redundante” respinsă pe 84 de zile nevăzute; „15 ani” nu mai votează orar

**Rularea 8, verificată:** instalată (3ed4afaae31b la 04:39 UTC, „merge bine” la 04:42). Aceleași trăsături, deci starea s-a încărcat întreagă: v2, calibrarea mărimii 0,357, ponderi 0,124–0,127.

**Studiul orar (copie memorie.db, 05:13 UTC)**
- Capital 9.894,28 (-1,06%). Ultima oră și ultimele 24 h: 0 tranzacții (24 h: 9.976,37 → 9.894,28, din pozițiile închise pe 7.12). 7 zile: 9.994,24 → 9.894,28. Total: 5 tranzacții. Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:47 UTC.
- Vocile, 28 de bare (6.12 19:00 → 7.12 22:00 UTC), 4.805 predicții unice fără egaluri: știri 57,4%, revenire 50,8%, ml 50,5%, relații 49,9%, ansamblu 49,8%, trend 49,6%, istoric 46,1%, maeștri 45,1%.
  - Ultimele 6 bare: ml, relații și revenire 54,6%, ansamblu 54,4%, trend 54,2%, maeștri 51,3%, știri și istoric 45,4%.
  - IC pe bară: ml +0,064, trend +0,059, relații +0,047; ansamblu -0,021, revenire -0,033, maeștri -0,035, istoric -0,035, știri -0,064.
- Ansamblul pe tărie: 0,15–0,20 → 61,7% (592); 0,20–0,30 → 58,3% (539); 0,05–0,10 → 41,1% (1.312). LONG 44,2% (317), SHORT 50,2% (4.488).
- Poziții de studiu: 175 deschise (165 SHORT, 10 LONG) și 158 închise, toate pe stop (SHORT 126, în medie -4,42%; LONG 32, -2,85%). Ultima închisă la 04:00 UTC.
- Umbra „rang”, prima bară evaluată (22:00): IC -0,024, nimerit 49,7% (165 de predicții). O singură bară; se urmărește.

**Încercare respinsă: gruparea vocilor redundante (protocol: Spearman > 0,80 = o singură familie)**
- Live (34 de bare), corelația Spearman pe toate rândurile: trend–relații 0,88, ml–trend 0,79. Dar pe o bară 72% din piețe au aceeași valoare la trend și la relații (treptele calibrării), deci corelația măsoară nivelul comun al barei, nu informația.
- Testul: walk-forward pe date nevăzute, 6 ferestre de 14 zile (6.08 → 29.10), după 60 de zile de antrenare, purjare 24 h. Cei 5 experți de preț reantrenați cu parametrii producției și calibrați izotonic ca în producție (3 pliuri interne), 58–59 mii de rânduri pe fereastră.
- Spearman între semnalele calibrate, media pe ferestre: maximum 0,44 (trend–relații), 0,43 (maeștri–ml); o singură fereastră ajunge la 0,68 (maeștri–ml). Nicio pereche peste 0,80.
- Combinațiile (media pe ferestre):

| Varianta | IC pe bară | Nimerit | ≥ 0,35 + consens / zi | Brut la ≥ 0,35, pb/6 h | Ferestre cu IC mai bun |
|---|---|---|---|---|---|
| acum: 5 voci de preț egale | 0,1010 | 50,6% | 17,3 | +109 | — |
| trend + relații o familie | 0,1002 | 50,1% | 11,8 | +103 | 1/6 |
| fără relații | 0,0940 | 50,0% | 20,7 | +88 | 0/6 |
| fără trend | 0,1007 | 50,0% | 9,9 | +101 | 2/6 |
| doar ml (calibrat) | 0,0772 | 49,5% | 0 | — | 1/6 |
| preț o familie (trend, revenire, maeștri, ml) + relații | 0,1019 | 50,4% | 40,6 | +81 | 4/6 |

- Respinsă: nicio pereche nu atinge pragul, iar gruparea trend+relații taie frecvența (17,3 → 11,8 pe zi) fără câștig.
- Ce am învățat:
  - media egală a vocilor de preț e deja cea mai bună combinație testată (IC +0,10 pe date nevăzute);
  - problema ansamblului live (IC -0,021) nu vine din vocile de preț, ci din vocile care nu prezic la 6 h și au aceeași pondere;
  - „preț o familie + relații” dă de 2,3 ori mai multe semnale la IC egal: propunere pentru Laborator.

**Schimbarea (o singură): studiul pe 15 ani nu mai votează în decizia orară (`brain.py`)**
- De ce (protocol C.4: „studiul zilnic de 15 ani poate informa stresul sau contextul; AUC 0,505 nu justifică un vot orar”):
  - prezice direcția pe 5 zile, nu pe 6 ore; pe 12 ani nevăzuți: AUC 0,505, Sharpe -0,045, „nu e noroc” 1%;
  - pe o bară dă aceeași valoare pe 80% din piețe (altcoins = 0,5 × semnalul BTC), deci nu alege piețe;
  - live: IC -0,035, nimerit 46,1%; Spearman -0,70 cu trend și -0,72 cu relații, adică anula vocile de preț cu IC pozitiv;
  - avea aceeași pondere ca orice expert (0,124), pentru că ponderile live se mișcă foarte încet.
- Acum: `FARA_VOT_ORAR = ("istoric",)`. Ponderea 0 în medie și în consens (`current_weights`), restul renormalizate.
  - Vocea se calculează, se salvează în `predictions` și se verifică după 6 ore (umbră); scorul ei Brier se învață în continuare.
  - Ponderea învățată rămâne în `creier.pkl`. Stresul pieței din același studiu reduce riscul ca înainte.
  - Se vede în `status()["fara_vot_orar"]`; în panou, „15 ani” apare cu 0%.
- Cifra, pe vocile salvate (34 de bare live, recalculate cu regula de decizie):
  - semnale ≥ 0,35 cu consens (înainte de filtrul de cost): 11 → 21; pe ultimele 24 de bare 4 → 13, episoade de 6 h 1 → 6 (ținta: 6,89/zi);
  - poziții de studiu posibile (|s| ≥ 0,05): 4.945 → 5.049;
  - IC ansamblu pe cele 28 de bare evaluate: -0,007 → +0,012 (mai bun pe 15 din 28 de bare); nimerit 56,7% → 55,8%;
  - cele 10 semnale noi la 0,35: 6 evaluate, 5 nimerite, +161 pb brut în medie; cele 11 comune: 11 din 11, +70 pb;
  - |semnal| mediu 0,113 → 0,123.
- Frecvența crește. Câștigul pe direcție nu e dovedit pe 28 de bare (nimerit -0,9 puncte, în zgomot). Retestare după 14 zile live: dacă umbra „15 ani” are IC > 0 în cel puțin 2/3 din zile, vocea se reactivează (scoasă din `FARA_VOT_ORAR`).
- Test: `tests/test_ai_09.py` (3 verificări). Pică pe codul vechi („semnal -0,022 în loc de -0,300”). Verifică:
  - „15 ani” nu intră în medie și nici în consens; știrile și vocile de preț votează ca înainte;
  - ponderile de decizie: „15 ani” 0, restul renormalizate; ponderea învățată rămâne și apare în status;
  - vocea se salvează, se verifică după 6 ore și își învață scorul Brier.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, ai_06 3, ai_07 5, ai_08 4, ai_09 3, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Radar — `snapshot()["creier"]["fara_vot_orar"]`: beculețul „15 ani” poate fi gri, „fără vot orar” (în `panou.py` încă apare ca vot verde/roșu). Laborator — propunerea „o familie de preț” e în JURNAL_LABORATOR.md.

**De urmărit la rularea următoare:** instalată sau respinsă; semnalele ≥ 0,35 cu consens pe barele de după instalare (înainte ~0,2 pe bară) și câte trec de filtrul de cost; reantrenarea de la ~10:47 UTC (prima cu κ măsurat). Următorul punct: poziționare B06/B07 (funding z + Δ, OI din `inregistrari`) sau vocea știri (AUC 0,475 la validare, dar cea mai mare tărie, 0,30) — împreună cu culoarul Știri.

**Verificare la final (06:00 UTC):** actualizarea c14216bcd87b instalată la 05:48 UTC, „merge bine” la 05:58; aplicația scrie capitalul (05:59). Gruparea, confirmată pe toate cele 8 ferestre (6.08 → 26.11): Spearman maxim în medie 0,49 (trend–relații; o singură fereastră 0,76, trend–ml); trend + relații ca o familie: IC 0,1003 → 0,0991 (2/8), semnale ≥ 0,35 cu consens 69,0 → 58,6 pe zi. „Preț o familie + relații”: IC 0,1014 (mai bun în 6/8), semnale 69,0 → 102,5 pe zi, brut +92 → +68 pb.

## 2026-12-08 08:11 — [AI] rularea 10: decizia completă se poate relua exact (ponderile barei se salvează); B06/B03/B11 testate ca trăsături, respinse

**Rularea 9, verificată:** instalată (c14216bcd87b la 05:48 UTC, „merge bine” la 05:58). Prima bară după instalare (05:00): |semnal| mediu 0,156, față de 0,103–0,120 pe barele dinainte; maximul 0,297 (EUR); 0 semnale ≥ 0,35 (pe cele 24 de bare dinainte: 4). E o singură bară, se urmărește.

**Studiul orar (copie memorie.db, 06:12 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Ultima oră și ultimele 24 h: 0 tranzacții (acum 24 h: 9.958,07). 7 zile: 5 tranzacții, toate pe 6.12 seara. Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:47 UTC.
- Vocile, 29 de bare evaluate (6.12 19:00 → 7.12 23:00), IC pe bară: ml +0,064, trend +0,053, relații +0,050; ansamblu -0,017, revenire -0,030, maeștri -0,030, istoric -0,031, știri -0,064.
  - Ultimele 6 bare: relații +0,038, istoric +0,014, ml 0,000, maeștri -0,022, trend -0,054, ansamblu -0,055, revenire -0,088.
- Ansamblul pe tărie: 0,15–0,20 → 61,7% nimerit (592), +66 pb brut; 0,20–0,30 → 58,3% (539), +41 pb; 0,05–0,10 → 40,9% (1.323), -49 pb. LONG 44,3% (318), SHORT 49,3% (4.653).
- Poziții de studiu: 169 închise, toate pe stop (SHORT 137, în medie -4,28%; LONG 32, -2,85%). Ultima la 05:00 UTC.
- Umbra „rang”: 2 bare evaluate, 331 de predicții, IC +0,026, nimerit 42,3%. Prea puțin.

**Încercare respinsă: trăsături noi de poziționare, regim și lideri (B06, B03, B11)**
- Pe 194 de zile (6.06 → 8.12), 8 ferestre, doar din trecut. Rata de funding e cea cunoscută la închiderea barei, ca în producție.
- B06, funding, IC pe bară între piețe (aceeași direcție în câte ferestre):
  - fund -0,009 (7/8), fund_z -0,015 (8/8), Δ funding pe 24 h -0,0095 (8/8), rangul fundingului între piețe -0,009, EWMA 12 h +0,003 (instabil);
  - semnul e cel din protocol (funding mare → scade), dar |IC| ≤ 0,015, față de ml +0,09; fund și fund_z sunt deja în experți.
- B03, regim observabil (aceeași valoare pe toate piețele; corelație cu mișcarea medie a pieței în următoarele 6 h):
  - T_B (trendul BTC pe 72 h / σ) -0,035 (negativ în 6/8: la 6 h piața se întoarce, nu continuă);
  - proporția monedelor peste EMA72 -0,004 (3 ferestre +, 5 -);
  - stres (percentila volatilității BTC pe 60 de zile) +0,046 (6/8).
- B11, ETH rezidual față de BTC (beta pe 336 h): pe 1 h -0,008, pe 6 h -0,052 (negativ în 6/8).
- Respinse: niciuna nu are tăria sau stabilitatea pentru un vot. Ce am învățat: lipsa trăsăturilor nu e problema; problema e componenta comună (toate piețele primesc același semn).

**Observație pentru Știri: vocea știri votează la fel pe toate piețele**
- Pe 35 din 35 de bare, vocea știri vorbește pe toate cele 178 de piețe. Pe 18 bare dă exact aceeași valoare peste tot (din 7.12 10:00: +0,0159 pe toate).
- Pe 6.12 19:00–21:00 a dat -1,00 pe toate piețele: o singură știre macro a votat SHORT cu toată tăria și 14,6% din pondere. Pe 7.12 04:00–08:00, ≈ -0,99 pe toate.
- Protocolul C.4 spune: „știrile participă numai cu entitate și eveniment”. Nu am schimbat: cele 10 semnale ≥ 0,35 de pe 6.12 19–21 depind de acest vot, iar tăierea lui ar reduce tranzacțiile. Propunere pentru culoarul Știri: o știre macro să intre ca regim sau risc, nu ca vot pe fiecare piață.

**Schimbarea (o singură): decizia completă se poate relua exact (`brain.py`)**
- De ce (protocol, „De verificat astăzi”: „rejocarea acelorași date trunchiate la ora t trebuie să producă exact decizia salvată la t”; P0.5 avea asta deschis):
  - vocile fiecărei bare se salvau deja (reluarea lor: 100 din 100);
  - ponderile cu care s-a făcut media nu se salvau, iar ele se mișcă după fiecare rezultat;
  - pe 35 de bare live (6.230 de rânduri), ansamblul refăcut cu ponderile de acum: 0 din 100 de momente identice, 58 din 100 la mai puțin de 0,001, abatere maximă 0,065.
- Acum:
  - la fiecare decizie completă (≥ 20 de piețe), ponderile folosite, regimul, „în dificultate” (semnal la jumătate) și versiunea se salvează în tabelul nou `ponderi_decizie`, o dată pe bară, odată cu prima copie a predicțiilor (INSERT OR IGNORE, 60 de zile);
  - `reia_ansamblu(ts)` reface ansamblul din vocile și ponderile salvate, cu aceeași funcție ca decizia (`_combina`);
  - o dată pe bară se reiau ultimele 24 de bare; rezultatul e în `status()["reluare_decizie"]` (bare, piețe, identice, abaterea maximă).
- Nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu: media ponderată e aceeași funcție, doar mutată.
- Cifra:
  - înainte: 0/100 de momente identice;
  - acum, pe copia bazei de date cu modelele din producție (bara 05:00 rejucată ca bară nouă): 178 din 178 de piețe identice, abatere 0,0, în 0,01 s pe bară;
  - confirmarea pe barele live de după instalare: la rularea următoare.
- Test: `tests/test_ai_10.py` (3 verificări). Pică pe codul vechi („decizia completă nu se poate relua: ponderile barei nu se salvează”). Verifică:
  - reluarea exactă și după ce ponderile s-au schimbat;
  - „în dificultate” (jumătate de semnal) și prima copie a barei (repornirea nu suprascrie, o știre pe 3 piețe nu înlocuiește ponderile);
  - decizia identică cu formula de dinainte; verificarea orară: 80 din 80 identice, vizibilă în status.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, ai_06 3, ai_07 5, ai_08 4, ai_09 3, ai_10 3, audit 29, simulare, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Știri — vocea știri votează pe toate piețele la o știre macro (mai sus). Radar și Laborator — `snapshot()["creier"]["reluare_decizie"]` arată dacă deciziile salvate se refac exact. Ponderile fiecărei bare sunt în `ponderi_decizie` (JSON), pentru studii exacte pe ansamblu.

**De urmărit la rularea următoare:** instalată sau respinsă; `reluare_decizie` pe barele live (ținta: toate identice); semnalele ≥ 0,35 cu consens după rularea 9 (12+ bare); reantrenarea de la ~10:47 UTC. Următorul punct: componenta comună. Se testează walk-forward dacă nivelul comun al vocilor prezice mișcarea pieței la 6 h (B03 arată că trendul BTC se întoarce). Dacă nu prezice, propunere pentru Laborator: decizie fără nivelul comun (umbra „rang”).

## 2026-12-08 09:11 — [AI] rularea 11: nivelul comun al vocilor e rata de bază din antrenare și nu prezice piața; prima bară după repornire se decidea fără studiul pe 15 ani

**Rularea 10, verificată:** instalată (462639febbd5 la 06:28 UTC, „merge bine” la 06:38). Prima bară live cu ponderile salvate (06:00 UTC): reluarea dă **178 din 178** de piețe identice, abatere 0,0 (înainte: 0 din 100 de momente).

**Studiul orar (copie memorie.db, 07:12 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Ultima oră și ultimele 24 h: 0 tranzacții. Total: 5 tranzacții (toate pe 6.12 seara). Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:47 UTC.
- Vocile, 30 de bare evaluate (6.12 19:00 → 8.12 00:00), IC pe bară: ml +0,055, relații +0,049, trend +0,041; ansamblu -0,023, maeștri -0,027, istoric -0,031, revenire -0,033, știri -0,058. Ultimele 6 bare: relații +0,027, istoric +0,011, ml -0,014, maeștri -0,021, ansamblu -0,065, trend și revenire -0,088.
- Ansamblul pe tărie: 0,15–0,20 → 61,7% nimerit (592), +66 pb brut; 0,20–0,30 → 58,1% (540), +41 pb; 0,05–0,10 → 40,7% (1.335), -49 pb. LONG 44,3% (318), SHORT 48,2% (4.824).
- Poziții de studiu: 183, toate închise pe stop (SHORT 151, în medie -4,16%; LONG 32, -2,85%). Ultima la 06:00 UTC.
- Semnale ≥ 0,35 cu consens după rularea 9: 0 pe barele 05:00 și 06:00 (maximul 0,297, EUR, aceeași valoare pe ambele bare; înainte 0,245).
- La bara de 06:00 toate cele 178 de piețe sunt SHORT. Pe aproape toate piețele vocile au aceeași valoare: ml -0,225, maeștri -0,228, trend -0,182, relații -0,168 (p = 0,455–0,466). Vocea știri: +0,0159 pe toate piețele.

**Studiul: nivelul comun al vocilor prezice mișcarea pieței? (punctul propus la rularea 10)**
- Ce e nivelul comun: treapta centrală a calibrării = rata de bază din antrenare. Pe istoricul de la reantrenarea v2, 45,3% dintre mișcările pe 6 h au fost în sus → semnal ≈ -0,23 pe orice piață fără ceva special. Live: în 32 din 36 de bare, ≥ 95% din piețe sunt SHORT; pe ultimele 24 de bare, nivelul (mediana ansamblului) e -0,106, iar diferența dintre piețe (abaterea standard) doar 0,034.
- Testul, doar din trecut: pentru fiecare bară de 6 h fără suprapunere (5.08 → 8.12, 498 de bare), rata de bază cunoscută la ultima reantrenare (zilnic, purjare 6 h) față de mișcarea medie a tuturor piețelor în următoarele 6 h.

| Rata de bază | Spearman cu piața la 6 h | Pariul pe semn: nimerit | Brut pb/bară | Cost dus-întors |
|---|---|---|---|---|
| toată istoria (ca în producție) | +0,013 | 49,0% | -1,0 | 30–50 pb |
| ultimele 60 de zile | +0,035 | 51,8% | +6,2 | 30–50 pb |

- Pe luni: rata de bază a stat la 0,49–0,50 în august–septembrie, când piața a urcat (+12 și +18 pb pe 6 h), și a coborât la 0,48 abia în noiembrie–decembrie, după ce piața scăzuse deja (-24 și -55 pb). Rămâne în urmă.
- Concluzia: nivelul comun nu prezice piața la 6 h (|ρ| ≤ 0,035, brut ≤ 6 pb, de 5–8 ori sub cost). SHORT-ul pe toate piețele e un pariu întârziat pe direcția pieței, nu o alegere de piețe. Informația utilă e în ordinea dintre piețe (ml +0,055, relații +0,049; umbra „rang” +0,117 pe 6 luni nevăzute, rularea 3).
- Nu schimb nivelul în producție: scoaterea lui strânge semnalele în jurul lui 0 și ar tăia pozițiile de studiu (rularea 3: |s| ≥ 0,05 de la 1.768 la 1.320). Propunere pentru Laborator (JURNAL_LABORATOR.md): decizia fără nivelul comun, acoperită.

**Încercare respinsă: vocea știri să nu mai voteze când dă aceeași valoare pe toate piețele**
- Pe 36 de bare live (recalculate cu ponderile de acum): semnale ≥ 0,35 cu consens 21 → 26, dar pozițiile de studiu posibile (|s| ≥ 0,05) 5.402 → 5.228 (-3,2%). Pierderea vine din 6.12 19–21, când știrea macro a dat -1,00 peste tot. Taie din studiu, deci nu intră. Rămâne pentru culoarul Știri (macro ca regim sau risc).

**Schimbarea (o singură): prima bară după o repornire se decide cu studiul pe 15 ani (`engine.py`, partea de decizie)**
- Defectul: aplicația a repornit la 06:57 UTC (actualizarea altui culoar). Bara de 06:00 s-a închis la 07:00, dar semnalele studiului pe 15 ani apăreau abia după descărcarea Yahoo/Fed (~07:03). Bara s-a decis fără ele:
  - 0 din 178 de predicții „istoric” salvate (umbra verificată după 6 h, de care depinde retestarea din 14 zile a rularii 9);
  - stresul pieței (VIX și creditul față de 15 ani) n-a intrat în mărimea pozițiilor; acum e la percentila 84 (prag 90).
- Cu 5 culoare care instalează cod în fiecare oră, repornirile din ultimele minute dinaintea închiderii barei vor fi frecvente (06:57 a venit de la Contabilitate).
- Acum: înainte de decizie, dacă modelul pe 15 ani e încărcat (din memorie_lunga.pkl) și semnalele lipsesc, se refac din baza de date (`daily`, `macro`): ~1 s pe copia de acum, 178 de piețe. O singură dată după repornire; fără model antrenat nu se cheamă nimic.
- Nu schimbă nicio decizie, prag sau tranzacție: „15 ani” are pondere 0 (rularea 9); semnalul și consensul sunt identice cu sau fără el.
- Cifra: barele fără umbra „15 ani” în ultimele 36: 2 (6.12 19:00, prima pornire; 8.12 06:00, repornire) → 0 așteptate. Pe copie: 178 de semnale în 0,97 s. În test: 0 din 12 predicții „istoric” pe codul vechi → 12 din 12, scala riscului 0,6 la stres.
- Test: `tests/test_ai_11.py` (3 verificări). Pică pe codul vechi („0 predicții „istoric” din 12”). Verifică:
  - prima bară după repornire: umbra salvată pe toate piețele, stresul contat (0,6), semnalele refăcute o dată, înainte de decizie;
  - „15 ani” tot fără vot: semnal și consens identice cu sau fără el;
  - bara următoare nu mai recalculează; fără model, nimic.
- Toate suitele trec cu ieșirea cp1252: ai 9, ai_01 3, ai_02 4, ai_03 5, ai_04 3, ai_05 2, ai_06 3, ai_07 5, ai_08 4, ai_09 3, ai_10 3, ai_11 3, audit 29, cont_01 7, lab_01 13, radar_01 5, simulare, stiri_01 5, v16 11, v17 11, v18 17, v19 11.

**Pentru alte culoare:** Știri — vocea știri dă +0,0159 pe toate piețele din 7.12 10:00 (27 de bare la rând); ca vot pe fiecare piață diluează vocile de preț cu 1/6. Laborator — propunerea „fără nivelul comun”. Contabilitate — repornirile din ultimele 5 minute dinaintea orei pică pe închiderea barei; dacă se poate, încărcarea la alt minut.

**De urmărit la rularea următoare:** instalată sau respinsă; umbra „istoric” pe toate barele de după instalare (și după următoarea repornire); reantrenarea de la ~10:47 UTC (prima cu κ măsurat): nivelul comun și treptele după ea. Următorul punct: calibrarea fără treaptă comună (izotonica pe abaterea față de mediana barei, plus nivelul comun ca termen separat), testată walk-forward pe IC și pe numărul de poziții de studiu.

## 2026-12-08 10:11 — [AI] rularea 12: calibrarea care păstrează ordinea dintre piețe, testată pe 8 ferestre nevăzute (ordinea iese mai bună, netul nu); frontiera pe date nevăzute intră în fiecare reantrenare

**Rularea 11, verificată:** instalată (7c76aa50c8c0 la 07:28 UTC, „merge bine” la 07:38). Repornirea de la 07:59:45 UTC (actualizarea Știri) a venit cu 15 s înainte de închiderea barei de 07:00. Umbra „15 ani” la bara de 07:00: **178 din 178** (la repornirea de la 06:57, înainte de schimbare: 0 din 178).

**Studiul orar (copie memorie.db, 08:12 UTC)**
- Capital 9.894,28 (-1,06%). Ultima oră și ultimele 24 h: 0 tranzacții (acum 24 h: 9.929,55). 7 zile: 9.994,24 → 9.894,28, 5 tranzacții (toate pe 6.12). Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:48 UTC.
- Vocile, 31 de bare evaluate (6.12 19:00 → 8.12 01:00), IC pe bară: ml +0,057, relații +0,046, trend +0,041; ansamblu -0,024, maeștri -0,028, istoric -0,032, revenire -0,034, știri -0,064.
  - Ultimele 6 bare: maeștri +0,010, relații +0,009, istoric -0,007, ml -0,021, ansamblu -0,069, revenire -0,087, trend -0,109.
  - Piața a urcat: vocile SHORT au nimerit ~37%, știrile (+0,016 pe toate piețele) 62%.
- Ansamblul pe tărie: 0,15–0,20 → 59,4% nimerit (614), +63 pb brut; 0,20–0,30 → 54,3% (578), +38 pb; 0,05–0,10 → 39,1% (1.389), -48 pb. LONG 43,5% (324), +4 pb; SHORT 45,2% (5.194), -15 pb.
- Poziții de studiu: 190 închise, toate pe stop (SHORT 158, în medie -4,04%; LONG 32, -2,85%). Deschise acum 176 (166 SHORT, 10 LONG).
- Umbra „rang”: 4 bare evaluate, IC -0,043. Prea puțin.
- Semnale ≥ 0,35 cu consens pe barele 05:00–07:00: 0 (maximul 0,297). Pe o bară, abaterea standard a ansamblului între piețe e 0,023–0,026, la un nivel de -0,15/-0,16. AI-ul spune aproape același lucru despre toate piețele.

**Încercarea 1, respinsă pentru producție: calibrarea vocilor fără trepte**
- Metoda: walk-forward, 8 ferestre de 14 zile (18.08 → 8.12), antrenare pe tot trecutul, purjare 24 h + orizontul.
- Experții de preț sunt reantrenați cu parametrii producției și calibrați pe pliurile interne, ca în producție. La antrenare: o bară din două, pentru viteză (aceleași modele pentru toate variantele).
- Ansamblu: 5 voci, ponderi egale. Cost: 16 pb + spreadul median al pieței.

| Calibrarea | IC pe bară | Ferestre cu IC mai bun | \|s\| ≥ 0,05 pe bară | ≥ 0,35 + consens / zi | Net la ≥ 0,35 | Top 10/bară, net |
|---|---|---|---|---|---|---|
| izotonică în trepte (acum) | 0,0950 | — | 128,7 | 80,1 | +55,4 pb | -22,2 pb |
| sigmoidă (protocol C.5) | 0,1013 | 5/8 | 120,2 | 0,6 | +8,4 pb | -20,4 pb |
| izotonică centrată (CIR, Oron–Flournoy 2017) | 0,1007 | 7/8 | 129,4 | 109,8 | +12,0 pb | -22,7 pb |
| rang (umbra de acum) | 0,1103 | 8/8 | 137,6 | 179,1 | -25,9 pb | -16,2 pb |

- Treptele șterg ordinea:
  - piețele de pe aceeași treaptă: 56–84% pe bară cu izotonica, 1–3% cu CIR;
  - IC pe voce, izotonică → CIR: trend 0,058 → 0,079, relații 0,079 → 0,100, ml 0,075 → 0,094, revenire 0,080 → 0,089, maeștri 0,033 → 0,055;
  - Brier neschimbat: 0,2495–0,2517; rata de bază dă 0,2498.
- Sigmoida: panta pe date amestecate (timp + piețe) iese ≤ 0 pentru trend și relații în 6 din 8 ferestre. Vocea devine constantă și frecvența dispare.
  - Ce înseamnă: în timp, o probabilitate de trend mai mare nu aduce mai multe creșteri (la 6 h piața se întoarce, B03);
  - între piețele aceleiași bare, aceeași voce ordonează bine.
- CIR: cele ~30 de semnale în plus pe zi la ≥ 0,35 pierd ~23,5 pb fiecare după cost (pe cele 8 ferestre: -4.643 → -10.234 pb pe zi). Treptele lucrau, de fapt, ca un filtru grosier.
- Rangul are ordinea cea mai bună (8/8) și top 10 cu +6 pb (5/8). Dar:
  - la pragul fix netul e mai slab în 7 din 8 ferestre;
  - |s| ≥ 0,05: +7% în medie, dar -9,5% în ultimele 4 săptămâni (poziții de studiu mai puține).
- Concluzia: ordinea dintre piețe se poate recupera, dar la pragul 0,35 aduce mai multe tranzacții cu net mai slab. Nu intră în producție. Propunere pentru Laborator: rang/CIR cu selecție top K după E_net, nu cu prag.

**Încercarea 2, studiu: frontiera pe date nevăzute**
- Aceleași 8 ferestre, calibrarea de acum.
- Episoade fără suprapunere: o piață pe o bară de 6 h.
- Net = mișcarea − 16 pb − spreadul median al pieței − fundingul pe 6 h.

| Regula | Episoade/zi | Net (medie) | Mediana ferestrelor | Ferestre pozitive |
|---|---|---|---|---|
| 0,10 + consens 2 | 419 | -31,7 pb | -31,2 pb | 1/8 |
| 0,15 + consens 2 | 265 | -29,3 pb | -19,7 pb | 1/8 |
| 0,20 + consens 2 | 134 | -34,7 pb | -22,0 pb | 3/8 |
| 0,25 + consens 2 | 77 | +11,2 pb | -21,9 pb | 3/8 |
| 0,30 + consens 2 | 52 | +6,1 pb | -20,7 pb | 3/8 |
| 0,35 + consens 2 (acum) | 29 | +30,5 pb | +2,2 pb | 4/8 |

- Ce am învățat:
  - un prag mai mic nu e un câștig gratuit: sub 0,35 netul e negativ în cel puțin 5 din 8 ferestre;
  - avantajul de ordonare (IC ~0,10) e prea mic pentru 30–40 pb cost dus-întors la 6 h;
  - la 0,35, 97% din episoade au fost LONG (creșterile generale din sep.–oct.).
- Propunerea mea „Prag 0,18” (rularea 2, pe o singură zi) e contrazisă: o retrag.

**Încercarea 3, respinsă: profilul spreadului pe oră (P0.3)**
- La cotația etichetată 21 (luată la ~22:00 UTC, pauza zilnică CME), spreadurile crypto sunt de 4,3 ori mai mari, în ambele zile (6.12 și 7.12): mediana 0,85% față de ~0,2%.
- Profilul pe clasă × oră, cu contracția n/(n+20), la ieșirile de la acea oră:
  - abaterea medie -111 → -61 pb, dar eroarea absolută 111,7 → 111,1 pb;
  - pe piețele lichide 14,8 → 20,7 pb (estimarea dintr-o singură zi sare prea sus).
- Nu intră. De reluat după ~1 săptămână de `inregistrari`.

**Schimbarea (o singură): frontiera frecvență–avantaj pe predicțiile nevăzute, la fiecare reantrenare (`brain.py`)**
- De ce (PLAN, culoarul AI: „curba frecvență–expectanță pe predicții OOF”): frontiera live (`cost.frontiera`) are doar zilele de după ultima antrenare, adică 1,5 zile acum. Studiul de mai sus a cerut 8 ferestre reantrenate în cloud.
- Acum, la fiecare reantrenare, `studiu_oof()` face pe predicțiile nevăzute ale experților de preț:
  - calibrare onestă: pliul j e calibrat doar pe pliurile dinaintea lui;
  - ansamblul celor 5 voci de preț;
  - episoade fără suprapunere, net după comision, alunecare, spreadul pieței și funding (coloana `fund`);
  - 12 reguli (pragurile 0,10–0,35, fără și cu consens 2): episoade/zi, net, brut, cost, nimerit, LONG%, ferestre de 14 zile pozitive;
  - „cea_mai_buna” = cea mai bună regulă cu ≥ 6,89 episoade/zi, net > 0 și pozitivă în ≥ 2/3 din ferestre;
  - IC pe bară și „pas_comun” (cât din piețe stau pe aceeași treaptă) pentru fiecare voce, calibrată și brută.
- Se vede în `status()["frontiera_oof"]`; se păstrează în `creier.pkl`.
- Nu schimbă nicio decizie, prag, calibrare, tranzacție sau poziție de studiu. Adaugă câteva secunde la antrenare.
- Cifra:
  - înainte: frontiera pe 1,5 zile live (31 de bare);
  - acum: pe ~3 luni de date nevăzute la fiecare reantrenare (pliurile 3–4 din 4);
  - pe datele aplicației, același calcul pe 8 ferestre e tabelul de mai sus;
  - prima rulare în aplicație: la reantrenarea de la ~10:48 UTC.
- Test: `tests/test_ai_12.py` (3 verificări). Pică pe codul vechi („lipsește frontiera pe predicțiile nevăzute”). Verifică:
  - 12 reguli, cost 26 pb la spread 10 pb, net = brut − cost − funding, episoade fără suprapunere;
  - etichetele pliului evaluat nu-i calibrează semnalele (rezultat identic când se inversează); o voce pe aceeași treaptă apare cu pas_comun 1,0;
  - la antrenare: în status, cu izotonica neschimbată în decizie, și după repornire.
- Toate suitele trec cu ieșirea cp1252 (27, inclusiv lab_03 și stiri_03 instalate între timp).

**Pentru alte culoare:**
- Laborator: două propuneri în JURNAL_LABORATOR.md. (1) Pragul mai mic pierde pe 8 ferestre; retrag „Prag 0,18”. (2) Rang/CIR testate cu K fix pe bară după E_net, nu cu prag.
- Radar: `snapshot()["creier"]["frontiera_oof"]` (după reantrenare), pentru tabelul de probabilitate după E_net.
- Contabilitate: ieșirile de la ~22:00 UTC plătesc un spread de ~4 ori mai mare (2 din 2 zile).
- Notat: `exchange.py` (culoarul AI) a fost modificat de Laborator la 08:18 UTC; nu l-am atins.

**De urmărit la rularea următoare:** instalată sau respinsă; `frontiera_oof` după reantrenarea de la ~10:48 UTC (episoade/zi și net la 0,35, față de 29/zi și +30 pb pe cele 8 ferestre); κ măsurat pentru prima dată la aceeași reantrenare; umbra „rang” pe barele evaluate. Următorul punct: selecția top K după E_net pe semnalele rang/CIR, testată walk-forward (K = 2–5 pe bară, net după cost), ca dovadă pentru Laborator.

## 2026-12-08 11:11 — [AI] rularea 13: istoricul de spread oră cu oră pe ~66 de zile, de la Kraken (P0.3 deblocat); profilul oră × weekend se verifică în umbră pe cotațiile live

**Rularea 12, verificată:** instalată (75c5aa37eba5 la 09:02:56 UTC; testele au durat 9 minute, proba până la 09:12:56). `frontiera_oof` apare abia la reantrenarea de la ~10:48 UTC; efectul nu se poate măsura încă.

**Studiul orar (copie memorie.db, 09:12 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Ultima oră, 24 h și 7 zile: 0 tranzacții noi (total 5, toate pe 6.12). Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:48 UTC.
- Vocile, 32 de bare evaluate (6.12 19:00 → 8.12 02:00), IC pe bară: ml +0,047, relații +0,041, trend +0,029; ansamblu -0,027, maeștri -0,029, istoric -0,030, revenire -0,039, știri -0,052. Umbra „rang”: -0,059 (5 bare).
  - Ultimele 6 bare: istoric +0,018, maeștri -0,001, relații -0,015, ml -0,023, ansamblu -0,067, revenire -0,090, trend -0,142.
- Semnale ≥ 0,35 cu consens pe barele 02:00–08:00: 0. Maximul a scăzut de la 0,297 la 0,196 (bara de 08:00); nivelul -0,15, abaterea între piețe 0,022.
- Poziții de studiu: 196 închise, toate pe stop (SHORT 164, în medie -3,97%; LONG 32, -2,85%); 6 noi în ultima oră, toate SHORT. Deschise: 176 (166 SHORT, 10 LONG).
- Cotații live pentru profilul de spread (`inregistrari`): 38 de ore × 214 piețe. O celulă oră × weekend are cel mult 2 observații, de aceea rularea 12 a respins profilul.

**Găsit: Kraken publică istoricul cotației bid/ask din oră în oră**
- Kraken Futures Charts, analytics „spreads” (public, fără chei): `https://futures.kraken.com/api/charts/v1/analytics/{id}/spreads?since=<s>&interval=3600`.
  - Verificat pe PF_XBTUSD: 1.590 de ore (3.10 → 8.12.2026, `more = false`), bid/ask ca text, spread ~1 USD (~0,1–0,2 pb).
  - Tot acolo există `open-interest` (OHLC pe oră, ~2.000 BTC pe PF_XBTUSD) și `liquidity` (adâncimea pe benzi): datele pentru B07/B08 la o rulare viitoare.
- Pentru profilul P0.3, o celulă oră × zi lucrătoare are ~40 de observații pe 56 de zile, iar una de weekend ~16 (față de ≤ 2 acum).

**Schimbarea (o singură): istoricul de spread Kraken + profilul oră × weekend, verificat în umbră (`cost.py`, `exchange.py`, `engine.py`)**
- `exchange.spread_history()` descarcă cotațiile, cu paginare la „more”. `cost.parse_spreads()` sare peste null, bid ≥ ask și spread > 50%.
- Tabel nou `spread_istoric` (INSERT OR IGNORE, nimic nu se șterge).
- Prima descărcare: 60 de zile × ~195 de piețe, ~1 minut. Apoi incremental, o dată la 6 ore, pe un fir separat; o piață fără istoric se reîncearcă la 6 ore.
- `cost.profil_spread()`: piață × oră UTC × weekend, fereastra de 56 de zile. Celula = mediana pieței + n/(n+20) × (mediana celulei − mediana pieței). Folosește doar ts ≤ momentul estimării.
- `cost.evalueaza_profil()`: pe cotațiile live din `inregistrari`, estimarea făcută la t − 6 h:
  - din mediana pe 14 zile (cum decide acum);
  - din profilul Kraken.
  - Rezultat: eroarea absolută medie în pb pe aceleași perechi, plus potrivirea orelor (decalaj -1/0/+1 h; eticheta din `inregistrari` = ora cotației − 1 h).
- Se vede în `snapshot()["profil_spread"]`.
- Nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu. E_net folosește tot mediana. Profilul intră în decizie numai dacă bate mediana pe live.
- Cifra:
  - istoricul pentru profil: 38 de ore → ~66 de zile pe piață (1.590 de ore pe PF_XBTUSD);
  - observații pe celulă: ≤ 2 → ~40 (zi lucrătoare) / ~16 (weekend);
  - pe datele sintetice din test, cu tipar orar: eroarea 5,32 pb (mediana) → 3,22 pb (profilul);
  - pe datele aplicației, la scara reală (339.190 de cotații, 214 piețe): profilul 0,15 s, verificarea 1,2 s.
- Test: `tests/test_ai_13.py` (4 verificări). Pică pe codul vechi (`cost.parse_spreads` lipsește). Toate cele 29 de suite trec cu cp1252. Verifică:
  - parsarea răspunsului Kraken;
  - profilul (ora 22 și weekendul ies mai scumpe, contracția, fără viitor, fereastra de 56 de zile);
  - verificarea pe live (fără viitor, potrivirea orelor);
  - motorul (60 de zile la prima descărcare, incremental fără dubluri, eroarea nu oprește nimic, E_net neschimbat, în panou).

**De urmărit la rularea următoare:** instalată sau respinsă; în log „Istoricul de spread Kraken (P0.3): … cotații noi, … piețe la zi, … fără istoric”; `profil_spread`:
- `potrivire_pb` (care decalaj se potrivește);
- `mae_profil_pb` față de `mae_mediana_pb` pe ~40 de bare live.
- Dacă profilul bate mediana (mai ales la ieșirile de la ~22:00 UTC), intră în E_net (`spread_iesire`, ora ieșirii), cu aceeași cifră înainte/după.
- `frontiera_oof` și κ după reantrenarea de la ~10:48 UTC.
- Apoi `open-interest` din același API pentru B07/B08.

**Verificat după instalare (11:50 local, 728d1c9c5de5; „Actualizare instalată”, toate testele trecute):**
- Descărcarea a mers: 277.442 de cotații pe 195 de piețe din 195 (0 fără istoric), 9.10 → 8.12; 1.440 de ore pe piață (mediana).
- Prima comparație pe live (copie la 11:56 local, 32 de bare, 6.240 de perechi): **profilul nu bate mediana**.

| Estimarea la t − 6 h | Eroare medie | Eroare tipică (mediană) | Abatere |
|---|---|---|---|
| mediana `inregistrari` (acum) | 16,77 pb | 3,86 pb | -7,55 pb |
| profilul Kraken oră × weekend | 38,74 pb | 4,57 pb | -1,22 pb |
| fără GBP/CHF/EUR/USDT: mediana | 17,07 pb | 3,96 pb | -7,68 pb |
| fără GBP/CHF/EUR/USDT: profilul | 18,65 pb | 4,48 pb | -14,31 pb |
| mediana × multiplicatorul orar Kraken | 17,17 pb | 3,97 pb | -7,76 pb |

- Ce am învățat:
  - 97% din eroarea în plus vine din 10 piețe, mai ales GBP (spread Kraken 40% în octombrie, 8% acum) și CHF. Nivelul spreadului se mută în timp, iar 56 de zile e o fereastră prea veche pentru nivel.
  - Orele Kraken se potrivesc cu eticheta din `inregistrari` la decalajul 0 (diferența mediană 3,1 pb, față de 4,3 la ±1 h).
  - Saltul de la ~22:00 UTC (eticheta 21) nu apare în istoricul Kraken. Eroarea la acea oră: 239 pb cu mediana, 245 cu profilul, 191 de perechi. Saltul ține de momentul în care aplicația citește cotația (pauza CME), nu de profilul orar al pieței.
- Decizia rămâne pe mediană; profilul rămâne în umbră (`profil_spread`) și se reevaluează automat la 6 ore.
- De încercat la rularea următoare: nivelul din ultimele 2–7 zile (Kraken sau `inregistrari`) × multiplicatorul orar, cu piețele moarte excluse. Pentru Contabilitate și Laborator: la ~22:00 UTC spreadul citit e cu ~2,4% peste estimare; o ieșire atunci plătește în plus jumătate, ~1,2%.

## 2026-12-08 12:11 — [AI] rularea 14: ieșirea la timp nu se mai face la cotația de la ~22:00 UTC (spread de 3,9 ori mai mare); costul estimat e deja la limita datelor (B01, B12)

**Rularea 13, verificată:** instalată (728d1c9c5de5, „merge bine”). Descărcarea Kraken a mers (277.442 de cotații, 195/195 de piețe). Profilul oră × weekend a rămas în umbră: nu bate mediana (rularea 13).

**Studiul orar (copie memorie.db, 10:12 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Ultima oră, 24 h și 7 zile: 0 tranzacții noi (total 5, toate pe 6.12). Acoperire: 0 rânduri.
- Ultima reantrenare: v2, 7.12 la 10:47 UTC; următoarea pe la 10:48 UTC.
- Vocile, 33 de bare evaluate (6.12 19:00 → 8.12 03:00), IC pe bară: ml +0,042, relații +0,041, trend +0,021; maeștri -0,030, istoric -0,031, ansamblu -0,032, revenire -0,043, știri -0,052. Umbra „rang”: -0,086 (6 bare).
  - Ultimele 6 bare: istoric +0,012, maeștri -0,004, relații -0,005, ml -0,020, ansamblu -0,079, revenire -0,094, trend -0,146.
- Semnale ≥ 0,35 cu consens pe barele 02:00–09:00: 0. Maximul 0,196–0,299; nivelul -0,12/-0,16, abaterea între piețe 0,021–0,026.
- Poziții de studiu: 232 închise (222 pe stop, 10 la timp); SHORT 193, în medie -3,71%; LONG 39, -1,82%. 36 noi închise de la rularea trecută.

**Încercarea 1, respinsă: estimarea spreadului la ieșire (P0.3), pe 33 de bare live și 5.874 de perechi (doar cele 178 de piețe decise)**

| Estimarea la t − 6 h | Eroare medie | Eroare mediană | Abatere | Bare mai bune decât mediana |
|---|---|---|---|---|
| mediana `inregistrari` pe 14 zile (acum) | 15,38 pb | 3,64 pb | -6,81 pb | — |
| Kraken, ultimele 24 h disponibile (întârziere până la 6 h) | 15,52 pb | 3,40 pb | -7,61 pb | 33% |
| min(mediana, Kraken 24 h) | 15,19 pb | 3,17 pb | -8,96 pb | 61% |
| media celor două | 15,24 pb | 3,48 pb | -7,21 pb | 48% |
| mediana × multiplicatorul orar live (contracție n/(n+1)) | 15,25 pb | 3,66 pb | -4,89 pb | 6% |

- Ordinea costului între piețe (Spearman pe bară cu spreadul realizat): 0,906 cu mediana, 0,898–0,910 cu celelalte. E_net ordonează la fel.
- Fără eticheta 21, mediana are 8,21 pb; cea mai bună variantă 7,97 pb (-3%). La eticheta 21 toate greșesc cu ~-245 pb.
- Pe toate piețele (cu futures datate și ETF-uri) eroarea medie e 35,4 pb: 73% din ea vine din 111 perechi (1,6%), mai ales SOL/ETH/BTC cu scadență și EWZ/EWY. Acestea nu se decid.
- Concluzia: estimarea costului e la limita a ~2 zile de cotații live. Câștigurile sunt de 1–3% și nu schimbă ordinea. Nu intră.
- Ce rămâne: eroarea mare e la citirea de la ~22:00 UTC, unde spreadul sare de ~4 ori și nicio medie nu-l vede. Asta se poate evita, nu doar estima.

**Studiul 2: ce costă o ieșire la cotația de la ~22:00 UTC**
- Mediana spreadului pe cele 178 de piețe, pe oră: 17–24 pb la orice oră, dar 93,3 pb (6.12) și 80,2 pb (7.12) la eticheta 21. Raportul față de mediana pieței: 3,9 la eticheta 21, 0,98 la celelalte ore.
- BTC (0,6 pb) și ETH (0,7 pb) nu sar. SOL 1,7 → 16,9 pb, DOGE 4,1 → 24,4 pb.
- Brokerul simulat (`broker._fill`) plătește jumătate din spreadul de acum la fiecare ieșire. O ieșire la timp după 24 h cade la ora intrării, deci 1 din 24 cade acolo.
- Regula testată: dacă spreadul de acum e ≥ M × mediana pieței (14 zile, doar trecutul) și ≥ F pb peste ea, ieșirea la timp așteaptă bara următoare (cel mult B bare).

| M | F | B | Perechi declanșate | La eticheta 21 | Economie mediană | Economie medie | Pozitivă |
|---|---|---|---|---|---|---|---|
| 2 | 10 pb | 2 | 4,17% | 137 | 30,1 pb | 101,8 pb | 98% |
| **3** | **10 pb** | **2** | **2,62%** | **114** | **42,6 pb** | **148,8 pb** | **99%** |
| 4 | 10 pb | 2 | 1,74% | 88 | 56,2 pb | 204,8 pb | 99% |

- Cu M = 3: 1,07 bare de așteptare în medie. Mișcarea prețului în ora de așteptare: mediana |Δ| 30 pb, fără direcție (semnalul expirase deja).
- La eticheta 21: economie mediană 45,2 pb (114 perechi); la alte ore: 36,0 pb (38 de perechi, piețe subțiri cu salt de spread). 121 de piețe distincte.
- Pe orice ieșire la timp, în medie: **3,9 pb economisiți**.
- Limita: saltul de la 22:00 UTC e văzut în 2 din 2 zile; evaluarea amânării (care cere 6 cotații anterioare) are la eticheta 21 doar ziua de 7.12.

**Schimbarea (o singură): ieșirea la timp se amână cât spreadul de acum e anormal (`cost.py`, `engine.py`, partea de decizie)**
- `cost.spread_anormal(acum, normal)`: spreadul de acum ≥ 3 × mediana pieței pe 14 zile ȘI ≥ 10 pb peste ea. Fără mediană cunoscută (după repornire, piață nouă): nu.
- `engine._amana_iesirea()`: în `trade()`, doar pe ramura „timp expirat”. La spread anormal, poziția rămâne deschisă până la bara următoare, cel mult 2 bare după timpul maxim (24 h); apoi se închide oricum.
- Stopurile, stopul de profit, „schimbare direcție”, stopul zilnic și oprirea totală nu trec pe aici. Intrările nu se schimbă.
- O singură numărare pe piață și bară (calea rapidă de știri cheamă și ea `trade()`). Mesaj în panou; `snapshot()["amanari_iesire"]`: câte, economia estimată în pb, ultimele 20.
- Nu taie nicio tranzacție și nicio poziție de studiu. Nu schimbă pragul, decizia, limitele sau mărimea pozițiilor.
- Cifra (live, aceleași date, înainte → după): o ieșire la timp la eticheta 21 plătea jumătate din 80–93 pb mediană; cu amânarea, economie mediană 42,6 pb pe ieșire amânată (99% pozitivă), 3,9 pb în medie pe orice ieșire la timp. Primul caz real se vede în `amanari_iesire`.
- Test: `tests/test_ai_14.py` (2 verificări). Toate cele 33 de suite trec cu cp1252 (inclusiv lab_05 și stiri_05, instalate între timp). Pică pe codul vechi („lipsește regula de amânare…”). Verifică:
  - regula: 85 față de 20 pb da; de 2 ori nu; BTC 0,8 față de 0,2 pb nu; fără mediană nu;
  - motorul: amânată la 85 pb, o numărare pe bară, închisă după 2 bare sau când spreadul revine; spread normal sau fără istoric → închisă imediat; sub 24 h nimic.

**Pentru alte culoare:**
- Laborator: pozițiile de studiu și brațele D1–D5 închid și ele la cotația de acum. Aceeași regulă (`cost.spread_anormal`) se poate folosi la ieșirile lor la timp: ~3,9 pb pe ieșire în medie.
- Contabilitate: în situația P&L, costul ieșirilor de la ~22:00 UTC merită o linie separată.
- Radar: `snapshot()["amanari_iesire"]`.

**De urmărit la rularea următoare:** instalată sau respinsă; primul caz în `amanari_iesire` (la ~22:00 UTC, dacă o poziție ajunge la 24 h atunci); `frontiera_oof` și κ după reantrenarea de la ~10:48 UTC. Apoi: B07/B08 cu `oi` din `inregistrari` (live, orar) când are ≥ 7 zile; selecția top K după E_net pe rang/CIR, ca dovadă pentru Laborator.

**Verificat după instalare (13:09 local, 8ecd30abe5c2; „Actualizare instalată”, toate testele trecute; aplicația a repornit la 11:07:35 UTC și merge):**
- Reantrenarea v3 (10:52:59 UTC) a dat prima `frontiera_oof` din aplicație: 92,1 zile nevăzute, 7 ferestre de 14 zile, 62.706 episoade, IC pe bară al ansamblului 0,098.

| Regula (OOF, în aplicație) | Episoade/zi | Net | Nimerit | LONG | Ferestre pozitive |
|---|---|---|---|---|---|
| 0,10 + consens 2 | 296 | -33,3 pb | 52,4% | 93% | 0/7 |
| 0,20 + consens 2 | 87 | -23,3 pb | 56,6% | 84% | 3/7 |
| 0,30 + consens 2 | 44 | -7,0 pb | 60,7% | 98% | 3/7 |
| 0,35 + consens 2 (acum) | 35 | -5,1 pb | 61,4% | 99% | 3/7 |

- Nicio regulă nu trece ținta (≥ 6,89 episoade/zi, net > 0, ≥ 2/3 ferestre pozitive): `cea_mai_buna` = niciuna. Pe cele 8 ferestre din cloud, la 0,35: +30,5 pb (rularea 12). Diferența vine din ferestrele mai noi (oct.–dec.), când LONG-ul general a încetat să meargă.
- κ măsurat pentru prima dată: trend 0,110, revenire 0,117, relații 0,115, maeștri 0,081, ml 0,107.
- Treptele șterg încă ordinea: pe aceeași treaptă stau 54–85% din piețe; IC calibrat față de brut: trend 0,052 / 0,094, relații 0,075 / 0,107, ml 0,057 / 0,088.
- Ce înseamnă: avantajul e în ordinea dintre piețe, nu în prag. Direcția pentru rularea următoare: selecția după E_net pe semnalul brut/rang (top K pe bară, acoperit), testată pe aceleași ferestre, ca dovadă pentru Laborator.

## 2026-12-08 13:11 — [AI] rularea 15: ~80% din „avantajul” AI-ului e saltul bid/ask al ultimei tranzacții; pe mijlocul cotației ordinea dintre piețe aproape dispare. Studiul la reantrenare se face de acum și pe mijloc

**Rularea 14, verificată:** instalată (8ecd30abe5c2 la 11:07:38 UTC, „merge bine” la 11:17:40). Primul caz de amânare a ieșirii la timp poate apărea abia la citirea de la ~22:00 UTC; efectul se măsoară la rularea de după.
- Reantrenarea v3 și prima `frontiera_oof` din aplicație: notate de rularea 14, după instalare (la 0,35: net -5,1 pb, 3/7 ferestre; nicio regulă nu trece). Concluzia ei, „avantajul e în ordinea dintre piețe”, e corectată mai jos.

**Studiul orar (copie memorie.db, 11:13 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Ultima oră, 24 h și 7 zile: 0 tranzacții noi (total 5, toate pe 6.12). Acoperire: 0 rânduri.
- Vocile, 34 de bare evaluate (6.12 19:00 → 8.12 04:00), IC pe bară: ml +0,044, relații +0,037, trend +0,026; ansamblu -0,034, maeștri -0,034, istoric -0,037, revenire -0,040, știri -0,064. Umbra „rang” -0,091.
- Pe bară, nivelul ansamblului e -0,11…-0,16, iar abaterea între piețe 0,015–0,027. Toate cele 176–178 de piețe sunt SHORT (maximul -0,05). Semnale ≥ 0,35: 0.
- Poziții de studiu: 242 închise (230 pe stop, 12 la timp); SHORT 202, în medie -3,74%; LONG 40, -1,78%.

**Încercarea 1, respinsă: ținerea mai lungă (12 h, 24 h) a aceluiași semnal**
- Metoda: cei 5 experți de preț reantrenați pe copie ca în producție (4 blocuri, purjare 6 h), calibrare onestă; 92 de zile nevăzute; episoade fără suprapunere; cost 16 pb + spreadul pieței + funding.

| Ținere | IC pe bară | 0,35 + consens: ep./zi, net | Top 3 + ultimele 3 (neutru): brut, net |
|---|---|---|---|
| 6 h | 0,100 | 35,9/zi, -8,1 pb (3/7) | +29,1, -19,3 pb (1/7) |
| 12 h | 0,080 | 17,3/zi, +87,2 pb (6/7) | +30,3, -19,3 pb (2/7) |
| 24 h | 0,066 | 9,7/zi, +173,7 pb (4/7) | +20,9, -27,4 pb (2/7) |

- Pragul „câștigă” la 12–24 h doar pentru că 100% din episoade sunt LONG în sep.–oct. (piața a urcat): e beta, nu alegere. Selecția neutră rămâne sub cost la orice ținere: semnalul slăbește cu timpul.
- Pe piețele lichide ordinea e mult mai slabă: IC 0,045 (spread ≤ 6 pb, 26 de piețe) și 0,057 (≤ 20 pb, 85 de piețe), față de 0,118 pe toate. Top 3 + ultimele 3 pe cele 26 de piețe lichide: brut +1,6 pb, net -18,8 pb (0/7).

**Studiul 2: ordinea dintre piețe e, de fapt, saltul bid/ask**
- Închiderea unei lumânări = prețul ultimei tranzacții, care cade fie pe bid, fie pe ask. Pe o piață cu spread de 30 pb asta înseamnă ±15 pb la fiecare bară, iar bara următoare „revine”. Un expert care ghicește latura ultimei tranzacții pare că prezice prețul, dar banii se fac la ask/bid, nu la ultima tranzacție.
- Verificarea: mijlocul cotației Kraken (bid+ask)/2, din `spread_istoric` (rularea 13). Alinierea: cotația cu marcajul ts ≈ închiderea lumânării ts (corelația randamentelor orare 0,85; la ±1 h, 0,02–0,06).
- Aceleași semnale nevăzute, aceleași 245.369 de rânduri (59,8 zile, 9.10 → 8.12), orizont 6 h:

| Spreadul pieței | Piețe | IC ordine, închidere | IC ordine, mijloc |
|---|---|---|---|
| ≤ 6 pb | 26 | 0,055 | 0,043 |
| 6–10 pb | 30 | 0,053 | 0,028 |
| 10–20 pb | 29 | 0,069 | 0,024 |
| 20–50 pb | 75 | 0,143 | 0,016 |
| toate | 177 | 0,120 | 0,030 |

- Ansamblul: IC 0,097 pe închidere → 0,020 pe mijloc (80% din „avantaj” era saltul). Pe voci, închidere → mijloc: trend 0,056 → 0,018, revenire 0,084 → 0,013, relații 0,087 → 0,025, maeștri 0,053 → 0,018, ml 0,068 → 0,008.
- În bani, la 6 h: top 3 + ultimele 3 pe bară dau brut +25,5 pb pe închidere și -4,8 pb pe mijloc (net -54,1 pb). La 0,35 + consens: +25,3 → +9,6 pb brut (net -31,7 pb).
- Confirmat pe live (33 de bare, 6.12 19:00 → 8.12 03:00), închidere → mijloc: ml +0,046 → -0,006, relații +0,039 → +0,003, trend +0,029 → -0,006, ansamblu -0,032 → -0,098. Cele trei voci „bune” din studiul orar sunt zero pe mijloc.
- Ce înseamnă:
  - IC-urile din rulările 3, 7, 9 și 12 (0,09–0,12) și propunerile mele pentru Laborator bazate pe ele (rang, top K după E_net, „o familie de preț”) au fost măsurate pe ultima tranzacție. Pe mijloc nu acoperă costul.
  - Simulatorul (`broker._fill`) execută la ultima tranzacție ± jumătate de spread. Un LONG dat când ultima tranzacție a fost pe bid se umple în simulare la ~mijloc, nu la ask. Simularea dă astfel AI-ului înapoi o parte din salt, mai ales pe piețele cu spread mare.

**Schimbarea (o singură): studiul pe predicțiile nevăzute se face și pe mijlocul cotației, la fiecare reantrenare (`brain.py`)**
- `studiu_oof()` primește mijlocul cotației Kraken din `spread_istoric` și adaugă `frontiera_oof["pe_mijloc"]`, pe aceleași semnale și rânduri:
  - IC pe bară pe închidere și pe mijloc, pentru ansamblu și pentru fiecare voce, plus `partea_din_salt_pct`;
  - pentru pragurile 0,10–0,35 cu consens și pentru top 3 + ultimele 3 pe bară: brut pe închidere, brut pe mijloc, net pe mijloc (după comision, alunecare, spread și funding).
- Restul studiului rămâne identic, verificat pe copie. Fără `spread_istoric`, antrenarea merge ca înainte. Durata: +7 s pe copia reală.
- Nu schimbă nicio decizie, prag, calibrare, tranzacție sau poziție de studiu.
- Cifra (pe copia reală, același calcul pe care îl face aplicația):
  - înainte: studiul arăta doar IC 0,098 pe ultima tranzacție;
  - acum: și IC 0,020 pe mijloc (80% salt); top 3 + ultimele 3: brut +25,5 → -4,8 pb; 0,35 + consens: +25,3 → +9,6 pb.
- Prima rulare în aplicație: la reantrenarea de mâine, pe la 10:50 UTC.
- Test: `tests/test_ai_15.py` (4 verificări). Pică pe codul vechi („lipsește verificarea pe mijlocul cotației”). Toate cele 36 de suite trec cu cp1252 (inclusiv lab_06 și stiri_06, instalate între timp). Verifică:
  - salt simulat: IC +0,120 pe închidere, 0,000 pe mijloc; top 3 brut +14,9 → +0,7 pb;
  - un avantaj real pe mijloc rămâne pe mijloc (0,914 → 0,940);
  - alinierea (ts și ts + orizont; fără cotație → lipsă, nu zero);
  - la antrenare: cu istoric, în status; fără istoric, nimic nu se oprește.

**Pentru alte culoare:**
- Laborator: o propunere nouă în JURNAL_LABORATOR.md. Brațele care aleg piețe după ordinea AI (D2 „rangul AI”, rang/CIR, top K după E_net) se judecă pe mijloc; altfel câștigă din salt. Retrag condiționat propunerile mele bazate pe IC pe închidere.
- Contabilitate: `broker._fill` folosește `last` ± jumătate de spread. După protocol („la long plătești ask la intrare”), corect e mijlocul ± jumătate de spread; tickerul are deja câmpul `mid`.

**Notă de lucru:** pe cloud (2 nuclee) suitele rulează una după alta, cu firele implicite: toate 36 în 6,5 minute. În paralel cu OMP_NUM_THREADS=1, peste 25 de minute (LightGBM).

**De urmărit la rularea următoare:** instalată sau respinsă; primul caz în `amanari_iesire` (după ~22:00 UTC). Apoi studiul cu eticheta pe mijloc: experții antrenați pe ultimele ~60 de zile cu `fwd` din mijlocul Kraken, în loc de ultima tranzacție. Câtă ordine rămâne pe mijloc și dacă acoperă costul pe piețele lichide; decizia o ia Laboratorul.

## 2026-12-08 14:11 — [AI] rularea 16: nici antrenați pe mijlocul cotației, experții nu ordonează piețele (IC 0,000–0,007 pe 30 de zile); vocile se verifică de acum live și pe mijloc, la fiecare bară

**Rularea 15, verificată:** codul a ajuns pe calculator la 12:11:20 UTC; supraveghetorul l-a instalat la 12:20:05 UTC (1aceae395131, toate testele trecute), proba până la 12:30:05. Prima rulare a studiului pe mijloc în aplicație: la reantrenarea de mâine (~10:50 UTC).

**Studiul orar (copie memorie.db, 12:13 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Ultima oră, 24 h și 7 zile: 0 tranzacții noi (total 5, toate pe 6.12). Acoperire: 0 rânduri.
- Ultima reantrenare: v3, 8.12 la ~10:50 UTC; următoarea pe 9.12 la ~10:50 UTC.
- Vocile, 35 de bare evaluate (6.12 19:00 → 8.12 05:00), IC pe închidere: ml +0,039, relații +0,037, trend +0,014; maeștri -0,032, ansamblu -0,035, istoric -0,035, revenire -0,045, știri -0,052. Umbra „rang” -0,089 (8 bare).
  - Ultimele 6 bare (00:00–05:00), toate negative: trend -0,161, ansamblu -0,121, revenire -0,111, ml -0,052, maeștri -0,051, istoric -0,046, relații -0,041.
- Poziții de studiu închise: 249 (235 pe stop, 14 la timp). SHORT 208: stop -3,79% în medie, la timp -0,16%. LONG 41: stop -2,85%, la timp +2,74%. 7 închise în ultima oră.

**Încercarea 1, respinsă: experții antrenați pe mijlocul cotației, nu pe ultima tranzacție**
- Metoda: ultimele 30 de zile (8.11 → 8.12, 719 bare, 123.058 de rânduri) sunt nevăzute. Antrenarea pe tot ce e înainte, cu purjare 6 h, parametrii din producție. Trei variante de etichetă:
  - A = închiderea (ca acum);
  - B = mijlocul Kraken unde există (de la 9.10), închiderea în rest;
  - C = doar mijlocul (124.543 de rânduri).
- Verificarea: IC pe bară față de mișcarea mijlocului pe 6 h; top 3 + ultimele 3 pe bară, la 6 h, fără suprapunere, net = mijloc − 16 pb − spreadul pieței.

| Expert | IC pe mijloc A / B / C (abaterea ~0,006) | IC pe închidere A | Net pe mijloc A / B / C |
|---|---|---|---|
| ml | 0,000 / 0,004 / 0,007 | 0,085 | -56,1 / -44,4 / -52,8 pb |
| revenire | 0,003 / 0,005 / -0,004 | 0,083 | -70,7 / -56,8 / -66,5 pb |
| relații | 0,001 / 0,003 / -0,017 | 0,090 | -44,7 / -56,2 / -63,2 pb |

- Pe ultimele 30 de zile, ordinea pe mijloc e zero, cu orice etichetă. Rularea 15 găsise 0,020 pe 60 de zile, deci luna din urmă e și mai slabă. Eticheta nu se schimbă.
- Pe piețele lichide, singura urmă: relații (eticheta A) are IC pe mijloc 0,028 (abatere 0,015) pe 27 de piețe cu spread ≤ 6 pb și 0,027 (0,011) pe 56 de piețe ≤ 10 pb. Top 3 + ultimele 3 rămâne sub cost (net -21,4 pb). De urmărit, nu de folosit.

**Încercarea 2, respinsă: E_net măsurat de la mijlocul de acum, nu de la închidere**
- Ideea: modelul prezice închiderea de peste 6 h pornind de la închiderea barei. Intrarea reală se face însă la ask/bid, în jurul mijlocului. Corecția: mișcarea așteptată − ln(mijloc/închidere).
- Saltul e mare: |ln(mijloc/închidere)| e 30,4 pb în medie (mediana 14,8 pb). Experții l-au învățat doar parțial: corelația pe bară dintre mișcarea așteptată și salt e 0,17–0,19.
- Scăderea întregului salt corectează prea mult. Pe top 5 pe bară după E (a doua jumătate a celor 30 de zile), eroarea E − realizat:
  - ml: 29,4 → 179,6 pb, iar netul realizat pe mijloc scade de la -33,3 la -37,2 pb;
  - revenire: 77,4 → 205,5 pb;
  - relații: 8,6 → 172,8 pb.
- Nu intră. E_net rămâne pe mișcarea așteptată.

**Găsit: latura ultimei tranzacții prezice mijlocul (puțin, dar stabil)**
- x = (închiderea − mijlocul) / spread, adică poziția ultimei tranzacții în spread (+0,5 = la ask, au cumpărat).
- IC față de mijlocul pe 6 h, în prima / a doua jumătate a celor 60 de zile:
  - toate piețele: 0,017 / 0,022 (abatere 0,004);
  - spread ≤ 20 pb: 0,019 / 0,026;
  - spread ≤ 6 pb: 0,029 / 0,021.
- Pe închidere are semn opus (saltul revine). Experții au învățat exact invers: ultima tranzacție pe bid → „crește”.
- În bani, top 3 + ultimele 3 pe bară: brut -11,7…+9,2 pb, net -10,6…-35,4 pb. Sub cost singură. Poate fi o trăsătură, dar are istoric de doar 60 de zile.

**Schimbarea (o singură): vocile se verifică live și pe mijlocul cotației, o dată pe bară (`brain.py`)**
- `ic_live_pe_mijloc()`: pe predicțiile verificate din ultimele 7 zile calculează IC pe bară pentru fiecare voce, pe închidere și pe mijlocul Kraken (`spread_istoric`), pe aceleași rânduri. Adaugă candidatul `latura_tranzactiei`.
- Doar cotații ≤ acum. Fără tabel sau fără cotații: {}.
- Se cheamă din `learn_from_outcomes()`, lângă comparația cu umbra. Apare în `brain.status()["pe_mijloc_live"]`.
- Nu schimbă nicio decizie, pondere, prag, tranzacție sau poziție de studiu.
- Cifra, pe copia reală, 33 de bare (până la 8.12 03:00, cât acoperă `spread_istoric`), închidere → mijloc:
  - ml +0,046 → -0,006, relații +0,039 → +0,003, trend +0,029 → -0,006;
  - ansamblu -0,032 → -0,098, revenire -0,040 → -0,098, maeștri -0,032 → -0,063, știri -0,064 → -0,054;
  - candidatul: -0,153 → +0,006.
  - Înainte: studiul orar vedea live doar închiderea. Acum vede și mijlocul, la fiecare bară. Durata: 0,23 s.
- Test: `tests/test_ai_16.py` (3 verificări). Pică pe codul vechi („lipsește verificarea live pe mijlocul cotației”). Toate cele 37 de suite trec cu cp1252 (4,5 minute). Verifică:
  - saltul simulat: IC +0,429 pe închidere, +0,009 pe mijloc; un avantaj real rămâne (+1,000);
  - fără viitor: cu „acum” mutat cu 20 de bare înapoi, se numără doar barele cu mijlocul de la ts + 6 h ≤ acum;
  - fără cotații: {}; în status după o bară verificată.

**Ce am învățat:** pe ultimele 30 de zile, nicio voce de preț nu ordonează piețele pe mijloc, oricum ar fi antrenată. „Avantajul” din studiul orar era saltul. Ponderile vocilor se învață încă din Brier pe închidere (`learn_from_outcomes`), deci premiază saltul pe piețele cu spread mare. Primul pas a fost cifra live pe mijloc (de acum, la fiecare bară).

**De urmărit la rularea următoare:**
- instalată sau respinsă; `pe_mijloc_live` în status după prima bară;
- dacă cele ~35 de bare live confirmă zero pe mijloc, scorul Brier al vocilor se calculează pe mijloc acolo unde există cotația (decizie, deci cu cifra înainte/după pe aceleași bare);
- B07/B08 cu `oi` din `inregistrari`, judecate direct pe mijloc.

**Verificat după instalare (14:48 local, 955121ae713f):** „Actualizare instalată” la 12:38:02 UTC, cu toate testele trecute, și „merge bine” la 12:48:04 UTC. Aplicația a repornit la 12:37:59 UTC (195 de piețe), fără avertismente în log. Primul `pe_mijloc_live` apare după bara de 13:00 UTC.

## 2026-12-08 15:11 — [AI] rularea 17: U1 — contul principal tranzacționează din nou zilnic: o intrare de „învățare” la 3 ore când nimic nu trece pragul, alternând LONG și SHORT (8/zi în reluare)

**Rularea 16, verificată:** instalată (955121ae713f la 12:38:02 UTC, „merge bine” la 12:48:04). `pe_mijloc_live` apare în status de la bara de 13:00 UTC. Între timp au trecut și ȘTIRI (1dfd6bc274e4) și LAB (7fe00b6bf12b, în probă la 13:15).

**Studiul orar (copie memorie.db, 13:13 UTC)**
- Capital 9.894,28 (-1,06%), neschimbat. Contul principal: 0 intrări în ultima oră, 0 în 24 h, 5 în 7 zile (toate pe 6.12). Ultima intrare: 6.12. Acoperire: 0 rânduri.
- Ultima reantrenare: v3, 8.12 ~10:50 UTC (toate vocile SR(cost×2) < 0, DSR ≤ 0,01).
- Semnalul ansamblului, 42 de bare (6.12 19:00 → 8.12 12:00): maximul |semnal| pe bară are mediana 0,297 (pragul 0,35); doar 4,3% din semnale sunt LONG.
- Direcția corectă pe 24 h (24 de bare evaluate, până la 8.12 06:00, pe prețul mark, piețe cu volum): ansamblu 46,5%, istoric 62,8%, știri 56,8%, ml 50,2%, revenire 50,2%, maeștri 43,7%, relații 38,2%, trend 37,6%; piața a urcat în 49,8% din cazuri. Cifra de pornire pentru U2.
- Poziții de studiu închise: 296 (242 pe stop, 54 la timp; 54 în ultima oră). SHORT 255, -3,05% în medie; LONG 41, -1,62%.

**Reluarea regulii pe barele live (fără viitor, cost din spreadul de atunci)**
- Ce se ia: E_long / E_short din `cost.scor_economic` (comision 5 + alunecare 3 pb pe sens + jumătate de spread la intrare și la ieșire + funding pe 6 h). Rezultatul: mijlocul Kraken (`spread_istoric`) unde există la ambele capete, altfel prețul mark, pe 6 h.
- Piețe eligibile pe bară: spread < 1% și volum 24 h ≥ 250k USD → 84 (din 225); la 100k → 113, la 1M → 50.
- 42 de bare, 36 cu rezultat pe 6 h:

| Regula | Intrări | Pe zi | LONG / SHORT | Direcție corectă | Net mediu / median pe mijloc |
|---|---|---|---|---|---|
| Înainte (pragul 0,35) | 0 | 0 | 0 / 0 | – | – |
| Cea mai bună după E_net, latura modelului | 14 | 8,0 | 3 / 11 | 25% | -77 / -174 pb |
| **Cea mai bună după E_net, latura alternată (aleasă)** | 14 | 8,0 | 7 / 7 | 50% | +248 / -60 pb |
| Piață și latură la întâmplare (200 de extrageri) | 14 | 8,0 | – | – | -27 pb (p5…p95: -139…+92) |

- Media alternatei e trasă de STRK (două SHORT-uri de +1.800 pb, mișcare reală de -18% în 6 h). Pe 12 intrări nu se poate spune că alegerea câștigă. Se poate spune că latura modelului greșește: 3 din 12 corecte, în aceeași lună în care piața a urcat. De aceea alternanța: învățarea vede ambele laturi.
- Pe toate cele 36 de bare (fără ritm), cea mai bună pe fiecare latură față de media pieței eligibile: LONG +63 pb (mediana -42) față de -23; SHORT +124 pb (mediana -94) față de -33. Coada groasă (piețe volatile) e prețul alegerii după |mișcarea așteptată|.

**Schimbarea (o singură): U1 — intrări de învățare în contul principal, doar în simulare (`engine.py`)**
- Când nicio candidată nu trece pragul (după consens, cost și al doilea creier), `trade()` cheamă `_intrare_invatare()`. Cel mult o intrare pe bară, dacă:
  - sunt sub 8 intrări în ultimele 24 h (toate, și cele peste prag);
  - au trecut cel puțin 3 h de la ultima intrare (8/zi, răspândite).
- Latura: cea cu mai puține intrări de învățare în 24 h; la egalitate, cea cu E_net maxim. Piața: E_net maxim pe acea latură, spread < 1%, volum ≥ 250k USD, piață activă, fără poziție deschisă. Dacă riscul o refuză (grup corelat), următoarea din primele 5.
- Mărimea: `RiskGate.size` cu 25% din riscul pe tranzacție (0,25% din capital ≈ 24,7 USD), înjumătățită de la -7%. Opt stopuri într-o zi = -2%, sub stopul zilnic de 3%. Limitele lui Cosmin, plafonul de levier, grupurile corelate și bugetul zilei rămân exact cum sunt.
- Ieșirea: la stop sau după 6 bare (orizontul predicției, `_amana_iesirea` la spread anormal rămâne). Nu iese la „schimbare direcție”, pentru că a intrat tocmai sub prag. Intrările normale: neschimbate (24 h).
- Marcarea: `why` începe cu „[învățare]”, apoi latura, E_net, câte piețe lichide, semnalul AI față de prag, vocile. Pâlnia (`funnel["invatare"]`) spune de ce a intrat sau nu.
- În mod real nu se întâmplă nimic (verificare dublă: setarea și brokerul).
- Cifra: intrări pe zi în contul principal 0 → 8 (reluare pe 42 de bare, 7 LONG / 7 SHORT). Netul pe mijloc nu e încă demonstrat (12 intrări, mediana -60 pb). Se măsoară live din registru: `trades.why LIKE '[învățare]%'`.
- Test: `tests/test_ai_17.py` (6 verificări). Pică pe codul vechi („lipsește intrarea de învățare (U1)”). Toate cele 40 de suite trec cu cp1252 (4,5 minute). Verifică:
  - nimic peste prag → o intrare, E_net maxim pe latură, risc ≤ 0,25%, marcată în registru;
  - ritmul: la 1 h nu; la 3 h a doua, pe latura opusă; la 8 în 24 h nu mai intră;
  - mod real: nimic;
  - ieșirea la 6 bare, nu la semnal opus de 0,9; o poziție normală la fel de veche rămâne;
  - cu candidate peste prag nu se adaugă nicio intrare de învățare.

**Pentru alte culoare:**
- Contabilitate (U5): P&L pe zi separat pe „învățare” (`why` începe cu „[învățare]”) și „peste prag”.
- Radar (U4): motivul fiecărei intrări e în `why`; pâlnia are `invatare`, `intrari_24h`, `invatare_24h`, `invatare_eligibile`.
- Laborator (U3): brațul „Activitate minimă 5/zi” are acum un echivalent live în contul principal, cu 25% risc și ieșire la 6 h.

**De urmărit la rularea următoare:** instalată sau respinsă; câte intrări de învățare în primele ore (așteptat: una la 3 ore), latura și netul pe mijloc al celor închise. Apoi U2: ponderile vocilor după direcția realizată în 48–72 h, pe mijloc, cu cifra de pornire de mai sus (ansamblu 46,5% corect pe 24 h).

## 2026-12-08 16:11 — [AI] rularea 18: U2 — ponderile după direcția din ultimele 48–72 h nu ajută (20 de variante, 6 luni de verificare); de acum, fiecare tranzacție închisă are explicația „de ce” și fiecare voce își vede live direcția corectă

**Rularea 17, verificată:** instalată (ec6d2e100609 la 13:34:27 UTC, „merge bine” la 13:44:29). Prima intrare de învățare la 13:34:45 UTC: NATGAS LONG, E_net +11 pb, cel mai bun LONG din 69 de piețe lichide, risc 24,74 USD (25%), levier 3×; încă deschisă. Contul principal: 0 → 1 intrare în 24 h. Următoarea poate intra după 16:34 UTC (pasul de 3 h). Între timp au trecut LAB (baf35e80eeca), CONT (7793494bf9ac) și 2572872ad2dc („merge bine” la 14:40).

**Studiul orar (copie memorie.db, 14:11 UTC)**
- Capital 9.894,18 (-1,06%). Contul principal: 1 intrare în 24 h (NATGAS, învățare), 0 în ultima oră, 6 în total. Acoperire: 0 rânduri.
- Ultima reantrenare: v3, 8.12 10:50 UTC; următoarea 9.12 ~10:50.
- Direcția corectă pe 24 h (|semnal| > 0,05; pe mijloc unde există, altfel mark; 24 de bare; piața a urcat în 55,0%):

| Voce | Corect | Spune „sus” | Piața sus (aceleași perechi) | Deriva | Net virtual |
|---|---|---|---|---|---|
| ansamblu | 40,4% | 0,8% | 58,8% | -58,0 pp | -98 pb |
| știri | 83,6% (378, 7 bare) | 0% | 16,4% | -16,4 pp | +129 pb |
| istoric (fără vot) | 61,0% | 91,7% | 55,0% | +36,7 pp | +10 pb |
| revenire | 45,0% | 0,1% | 55,0% | -54,9 pp | -80 pb |
| maeștri | 38,8% | 11,8% | 56,0% | -44,2 pp | -106 pb |
| ml | 38,5% | 0% | 61,5% | -61,5 pp | -113 pb |
| relații | 34,5% | 11,7% | 57,0% | -45,3 pp | -128 pb |
| trend | 34,2% | 15,9% | 55,4% | -39,6 pp | -128 pb |

- Pozițiile de studiu, 24 h: 269 închise, latura corectă 25,7% (piața a urcat în 75,1% din ele). SHORT 253: 23,7% corect, -282 pb; LONG 16: 56,2%, +20 pb. 12 în ultima oră.

**Încercarea 1, respinsă: ponderile vocilor după direcția din ultimele 48–72 h (U2, cum era scris)**
- Reluare walk-forward pe barele live: 31 de bare cu cel puțin 6 bare cunoscute înainte; la bara t intră doar rezultatele cu ts + 6 h ≤ t. Aceleași voci salvate; mijloc unde există, altfel mark. Ponderea = ponderea de acum × exp(η × k × (scor − referință)), k = bare / (bare + 6).

| Varianta | Direcție corectă, toate / lichide | Net virtual, toate / lichide | Piețe cu |s| ≥ 0,05 (studiu) |
|---|---|---|---|
| Acum | 42,5% / 43,0% | -93,5 / -42,5 pb | 3.836 |
| Direcția 72 h, η 2–8 (cu sau fără istoric la vot) | 40,6–42,2% / 42,1–43,3% | -94,8…-99,3 / -41,3…-45,2 | 3.784–3.933 |
| Direcția 72 h, η 16, istoric la vot | 44,0% / 45,8% | -80,1 / -14,1 | 1.791 (-53%) |
| Direcția 48 h, η 4–8 | 40,6–41,7% | -96,9…-99,3 | 3.784–3.812 |
| Brier pe mijloc 72 h, η 1–10 | 37,2–42,4% / 38,7–43,3% | -94,3…-116,3 | 3.469–3.922 |
| Net virtual 72 h, η 1 | 41,5–41,6% | -96,3…-97,9 | 3.781–3.899 |
| Net virtual 72 h, η 3, istoric la vot | 48,4% / 52,6% | -60,7 / +15,5 | 1.664 (-57%) |
| Net virtual 72 h, η 10 | 53,2% / 54,6% | -1,2 / +39,8 | 891 (-77%) |

- De ce nu merge: toate vocile de preț au același nivel comun (ml spune „sus” în 0% din cazuri, revenire în 0,1%). Reponderarea mută doar între voci care spun același lucru. Semnul ansamblului se schimbă abia când știri și istoric (semnale mici, ±0,02–0,05) iau aproape toată ponderea; atunci |semnal| scade sub 0,05 pe majoritatea piețelor și pozițiile de studiu ar scădea cu 53–77%. Nu intră (fără tăieri din studiu). Plus: 31 de bare dintr-o singură perioadă, 20 de variante, deci câștigul variantelor „net” e în eșantion. Trimise Laboratorului ca braț (JURNAL_LABORATOR.md, „Propuneri”).

**Încercarea 2, respinsă: corectarea derivei (fiecare voce mutată spre nivelul realizat de piață în 72 h, sau spre zero)**
- Spre nivelul realizat, φ 0,5 / 1: direcție 31,4% / 43,6%, net -143 / -80 pb, studiu 3.124 / 2.669. Spre zero, φ 0,5 / 1: 40,0% / 35,4%, net -105 / -118 pb.
- Fracția de piețe care urcă pe bară sare de la 0,84 la 0,09 în 12 ore (6–8.12): cine învață direcția pe 72 h rămâne în urmă.

**Verificarea pe 6 luni (6.06 → 8.12, 4.263 de bare, piețe cu ≥ 250k USD în 24 h):** direcția pieței din ultimele 24 / 48 / 72 h prezice direcția următoarelor 6 h? Nimerit 47,9% / 50,5% / 50,0%; IC Spearman -0,050 / -0,036 / -0,061 (barele se suprapun). Nu. Cu rularea 11 (nivelul comun din antrenare: ρ +0,013, 49,0% pe 498 de bare): nici nivelul vechi, nici unul învățat pe 72 h nu prezice piața la 6 h. De aceea intrările de învățare (U1) rămân alternate LONG/SHORT.

**Schimbarea (o singură): U2 — de ce a urcat sau a scăzut piața la fiecare tranzacție închisă și direcția live a fiecărei voci (`brain.py`)**
- `explica_tranzactii()`: pentru fiecare tranzacție închisă, un rând în tabelul nou `jurnal_ai_tranzactii`, scris o singură dată:
  - mișcarea pieței pe durata poziției, pe mijloc / mark (fără saltul bid/ask), de la ultima bară închisă înainte de intrare la ultima dinainte de ieșire;
  - partea BTC: β pe cele 336 h dinaintea intrării × mișcarea BTC; restul e propriu pieței;
  - știrile pieței și cele macro, de la 6 h înainte de intrare până la ieșire (cea mai importantă apare în text);
  - vocile barei pe care s-a decis (|s| > 0,05): care au nimerit, care au greșit; latura corectă sau nu, P&L, „învățare” sau nu; o frază în română.
  - Nu în `jurnal_ai`: acela e setul de învățare al celui de-al doilea creier (`meta.py` îl citește cu SELECT *, o coloană de text ar intra în trăsături).
- `directie_voci()`: pe 24 h și 72 h, pentru fiecare voce, direcția corectă (pe toate perechile și „o bară = un vot”), deriva (spune „sus” − piața sus, pp) și netul virtual în pb al fiecărei predicții (6 h, -16 pb − spread; sămânța pentru U8). Plus pozițiile de studiu (latura corectă, LONG/SHORT, voce cu voce) și tranzacțiile contului (voce cu voce). Mijloc unde există, altfel mark (corelația randamentelor pe 6 h cu mijlocul: 0,991 pe 5.874 de perechi, față de 0,946 la închidere).
- O dată pe bară, din `learn_from_outcomes()`; apare în `brain.status()["directie_voci"]`, cu ultimele 5 explicații. Pe copie: 0,38 s + 0,12 s.
- Nu schimbă nicio decizie, pondere, prag, tranzacție, poziție de studiu sau limită.
- Cifra, pe copia reală: tranzacții închise explicate 0/5 → 5/5; direcția corectă live pe voce: înainte nicăieri (statusul avea doar IC), acum pe 24 h și 72 h, pe 8 voci + ansamblu. Ce spun cele 5 SHORT din 6–7.12:
  - 4 au pierdut pe latura greșită. BTC explică +184…+306 pb din mișcarea lor (β 0,75–0,95), partea proprie a fost -163…+45 pb;
  - singurul câștig (NVDAX, +56 USD): piața -394 pb, din care propriu -549 pb, cu 9 știri pe piață; toate cele 6 voci au nimerit;
  - voce cu voce, pe cele 5: relații 2 corecte / 3 greșite; trend 1 / 3; restul 1 / 4.
- Test: `tests/test_ai_18.py` (3 verificări). Pică pe codul vechi („lipsește U2…”). Toate cele 45 de suite trec cu cp1252 (7,5 minute). Verifică:
  - direcția pe mark: vocea care ghicește saltul are 48,9%, cea care vede mark-ul 100%; „mereu jos” = 100 − piața sus, cu deriva exactă; fără viitor (cu „acum” mutat 20 de bare înapoi);
  - explicația: β 2,00 din 336 h, BTC +150 pb, propriu +58 pb, o știre pe piață și una macro, trend a nimerit, ml a greșit; o singură dată; cele deschise sau închise după „acum” nu se explică;
  - în status o dată pe bară; ponderile neatinse.

**Pentru alte culoare:**
- Radar (U4): `creier.directie_voci` are direcția corectă pe 24 h a fiecărei voci și netul virtual; `ultimele_explicatii` spune, după închidere, ce a mers și ce nu.
- Laborator: propunerea „ponderi rapide după netul virtual pe 72 h”, ca braț cu cont propriu.
- Contabilitate: explicația folosește același β (336 h) ca situația P&L.

**De urmărit la rularea următoare:**
- instalată sau respinsă; prima explicație nouă (NATGAS se închide pe la 19:34 UTC);
- direcția corectă pe 24 h a ansamblului (40,4% acum) și netul virtual;
- următorul punct: U8 (fiecare predicție ca tranzacție virtuală pe mijloc, la scară; sămânța e `net_pb` de aici). Nivelul comun învățat nu ajută (6 luni), deci câștigul trebuie căutat în ordinea dintre piețe.

**Verificat după instalare (17:04 local, 66c5e9e9f505):** „Actualizare instalată” la 14:49:21 UTC, toate testele trecute; „merge bine” la 14:59:23. Aplicația a repornit la 14:49:18 (195 de piețe), fără erori în log. După bara de 14:00 (închisă la 15:00): `jurnal_ai_tranzactii` are 5 rânduri (cele 5 SHORT din 6–7.12).
- De reparat la rularea următoare (U1, partea mea): Contabilitatea (C3) arată că la NATGAS (intrarea de învățare) stopul ar costa 35,67 USD față de riscul declarat de 24,74 USD (1,44×): spreadul de 0,59%, alunecarea și comisioanele nu intră în mărime. Mărimea intrărilor de învățare trebuie să scadă costul dus-întors din distanța până la stop (sau spreadul maxim să fie mai mic de 1%).

## 2026-12-08 17:11 — [AI] rularea 19: pierderea reală la stop = riscul declarat (C3): mărimea pozițiilor noi include costul execuției; NATGAS 1,44× → 1,00×

**Rularea 18, verificată:** instalată (66c5e9e9f505 la 14:49:21 UTC, „merge bine” la 14:59:23). `jurnal_ai_tranzactii` are 5 rânduri (cele 5 SHORT din 6–7.12); NATGAS, încă deschisă, se explică la închidere. Efectul pe același calcul (`directie_voci`, 24 h, pe mijloc/mark), rularea 18 → acum:
- ansamblu 40,4% → 38,7% direcție corectă (3.525 de cazuri, 23 de bare), net virtual -98 → -110 pb; spune „sus” în 0,9% din cazuri, piața a urcat în 60,5% (deriva -59,7 pp);
- istoric 61,0% → 56,7% (spune „sus” în 100% din cazuri); știri 83,6% → 65,5% (doar 29 de cazuri cu |s| > 0,05); ml 38,5% → 39,7% (spune „sus” 0%); trend 37,5%, relații 38,3%, maeștri 38,9%, revenire 43,2%.
- Măsura nu schimbă nimic din decizie; arată că înclinarea „scade” a vocilor e aceeași. Pe 6 luni ea nu prezice piața (rularea 18), deci nu se corectează prin ponderi.

**Studiul orar (copie memorie.db, 15:12 UTC)**
- Capital 9.896,18 (24 h: +1,90 USD; 7 zile: -1,04%). Contul principal: 0 intrări în ultima oră, 1 în 24 h (NATGAS LONG [învățare], 13:34 UTC, încă deschisă), 6 în 7 zile. Următoarea intrare de învățare: la bara de ~17:00 UTC (pas 3 h). Acoperire: 0 rânduri.
- Ultima reantrenare: v3 „campion”, 8.12 10:50 UTC.
- Poziții de studiu închise în 24 h: 227 (70,9% pe stop). SHORT 216: -2,61% în medie, 15,7% câștigătoare; LONG 11: +1,81%, 72,7%.
  - pe tărie: |s| 0–0,10 → -1,24% (107); 0,10–0,15 → -3,42% (92); 0,15–0,20 → -3,54% (27). Cu cât vocile sunt mai sigure, cu atât pierderea e mai mare: tăria e tot înclinarea comună „scade”, nu o informație despre piață;
  - pe spread: < 0,1% → -0,85% (45); 0,1–0,3% → -1,49% (83); 0,3–1% → -2,70% (77); > 1% → -7,86% (22);
  - pe clasă: tradiționale -6,77% (18), crypto -2,11% (197), acțiuni -0,54% (12).

**Problema (găsită de [CONT], controlul C3, și notată la rularea 18):** mărimea se făcea doar pe distanța până la stop (`RiskGate.size`: risc / distanță). Comisioanele (2 × 5 pb), alunecarea (2 × 3 pb) și jumătatea de spread de la intrare și de la ieșire veneau peste. Riscul declarat (`risk_usd`) nu era pierderea reală la stop.

Reluare pe cele 6 tranzacții ale contului (spreadul din `inregistrari` la intrare, formula C3):

| # | Piața | Spread | Stop | Risc declarat | Pierdere la stop înainte | Acum |
|---|---|---|---|---|---|---|
| 1 | SPX SHORT | 0,39% | 3,40% | 47,26 | 55,10 (1,166×) | 47,37 (1,002×) |
| 2 | COINX SHORT | 0,11% | 2,63% | 48,97 | 54,07 (1,104×) | 49,03 (1,001×) |
| 3 | NVDAX SHORT | 0,08% | 2,35% | 49,18 | 54,23 (1,103×) | 49,23 (1,001×) |
| 4 | CRCLX SHORT | 0,09% | 2,64% | 49,16 | 53,88 (1,096×) | 49,22 (1,001×) |
| 5 | BCH SHORT | 0,31% | 4,33% | 48,33 | 53,69 (1,111×) | 48,43 (1,002×) |
| 6 | NATGAS LONG [învățare] | 0,59% | 1,69% | 24,81 | 35,67 (1,437×) | 24,75 (0,997×) |

- Opt stopuri de învățare într-o zi: -2,85% înainte (aproape de stopul zilnic de 3%), -1,98% acum.

**Schimbarea (o singură): mărimea pozițiilor noi se face pe stop + costul execuției (`risk.py`, `engine.py`)**
- `RiskGate.size(..., cost_frac=0)`: noționalul = riscul / (distanța stopului + costul dus-întors). Fără `cost_frac` (laboratorul, testele vechi), exact ca înainte. Un cost peste 10% e tratat ca eroare de date (plafon `COST_MAX`, același și în `risk_usd`).
- `Engine._cost_executie`: costul e `cost_pb` din scorul economic (același model ca brokerul: comision + alunecare pe ambele sensuri, jumătate de spread acum, jumătate din spreadul estimat la ieșire); fără scor, 16 pb + spreadul de acum.
- Intrările peste prag și cele de învățare (U1) trec prin el; `risk_usd` = unități × preț × (stop + cost) = pierderea reală la stop.
- Nu se schimbă: limitele lui Cosmin (1%, 3%, 10%, levierul), numărul intrărilor, latura, piața, stopul, ieșirea, pozițiile de studiu. Bugetul zilei și grupurile corelate văd același risc în USD ca înainte (doar unitățile scad), deci nu refuză nimic în plus. Adăugările (piramidarea) rămân ca înainte.
- Cifra: pierderea la stop / riscul declarat 1,10–1,44× → 0,997–1,002× (6 din 6 tranzacții); NATGAS: 424,8 → 294,8 unități la același risc de ~24,8 USD.
- Test: `tests/test_ai_19.py` (3 verificări). Pică pe codul vechi („pierderea reală la stop e 1,33 × riscul declarat”). Toate cele 50 de suite trec cu cp1252. Verifică:
  - învățarea la spread 0,59%: C3, rulat exact cum îl rulează Contabilitatea, dă 1,00× și „eficient”; pierderea ≤ 0,25% din cont;
  - peste prag, spread 0,4%: 2 din 2 intrări deschise (niciuna tăiată), 0,998×, C7 rămâne eficient;
  - `RiskGate`: fără cost, aceleași unități; cu 75 pb, pierderea la stop = exact bugetul; refuzurile de buget neschimbate.

**Pentru alte culoare:**
- Contabilitate: C3 pe pozițiile deschise devine „eficient” de la prima intrare nouă; NATGAS (deschisă cu codul vechi) rămâne excepție până la închidere (~19:34 UTC). `risk_usd` include acum costul. Pe pozițiile închise, C3 împarte la unități × |intrare − stop| (nu la riscul declarat), deci raportul acolo nu se schimbă cu mărimea: la spread 0,59% iese ~1,21× chiar dacă pierderea = riscul declarat. Dacă vreți aceeași măsură: riscul declarat se poate salva în `executii` la intrare.
- Laborator: brațul „ca producția de acum” folosește `RiskGate.size` fără cost, deci pozițiile lui sunt cu ~10–30% mai mari decât ale producției la spread mare. Dacă vreți aceeași mărime: `cost_frac = cost_pb / 1e4`.

**De urmărit la rularea următoare:**
- instalată sau respinsă; prima intrare de învățare de după instalare: C3 ≤ 1,02×;
- apoi U8 (fiecare predicție ca tranzacție virtuală pe mijloc, la scară), cu întrebarea de mai sus: tăria semnalului ordonează piețele sau doar înclinarea comună?

## 2026-12-09 18:11 — [AI] rularea 20: R8 — precizia vocilor pe context (regim, BTC, volatilitate, știre, clasă, oră), reverificată la fiecare bară; ordinea din context intră în decizie doar prin poarta pe date nevăzute

**Pauză și reluare:** sarcina [AI] n-a mai rulat de la 8.12 17:11. Între timp: aplicația a fost oprită pe 9.12 de la 08:42 la 15:59 UTC (7,3 h fără bare: în `predictions` lipsesc barele 08:00–14:00). Sesiunea principală a făcut R1. Supraveghetorul a fost pornit de două ori (15:59:38 și 16:01:41 UTC). Al doilea a căzut în buclă cu codul 3 (portul ocupat) și a respins R1 la 16:30:04, chiar dacă testele trecuseră. Am anunțat pe telefon la ~16:22 UTC. După 16:31 nu mai apare niciun eveniment al lui. Sesiunea principală a pus în `run.py` verificarea „aplicația rulează deja”.

**Rularea 19, verificată (mărimea include costul execuției):** instalată (c5234ed8b843, 8.12 16:26 UTC). Efectul, controlul C3 al [CONT]:
- poziții deschise cât aplicația a mers: pierdere la stop / risc declarat 1,001–1,029× pe 8.12 (7 poziții) și 0,987× pe 9.12 (METAX). Înainte: 1,10–1,44×;
- stopuri executate cu aplicația pornită: BTC #7 −24,33 USD, XAU #18 −24,45, ETH #22 −24,15, la riscuri declarate de ~24,2–24,8 USD, deci ≤ 1,0×;
- excepțiile din C3 pe 9.12 nu vin din mărime: CRCLX #20 (3,41×, −78,11 USD) și XRP #24 (1,40×) au trecut de stop cât aplicația era oprită și s-au închis la repornire (16:11 UTC). Propun pentru [CONT]: C3 să le numere separat, „închis după întrerupere”.

**Studiul orar (copie memorie.db, 16:22 UTC)**
- Capital 9.689,82 USD (7 zile −3,1%). Contul principal:
  - 18 intrări în 24 h, toate de învățare (9 LONG / 9 SHORT); 1 în ultima oră (RAY LONG [învățare], 16:11 UTC); 25 în 7 zile;
  - închise în 24 h: 19, 8 pe plus, −107,10 USD. LONG 9: +77,27 (5/9). SHORT 10: −184,37 (3/10), din care −109,57 din cele două stopuri de după oprire.
- Reantrenare: v4 „campion”, 9.12 16:09 UTC (AUC 0,526).
- Direcția pe 24 h (21 de bare verificate, piața a urcat în 39,8% din perechi):
  - ansamblu 60,0% (net virtual −39,9 pb); ml 70,3% (−8,2 pb); maeștri 60,4%; revenire 60,2%; trend 59,9%; relații 56,7%;
  - istoric 39,8% (spune „sus” în 100% din cazuri);
  - vocile de preț spun tot „scade” (sus în 0–9% din cazuri). Azi piața a scăzut, deci au nimerit: aceeași înclinare, altă zi.
- Pozițiile de studiu, 24 h: 240 închise, toate SHORT, medie −1,77%, 21,7% pe plus; latura corectă 45,4%, net −177 pb.

**Încercarea 1, respinsă: ponderi pe context pentru DIRECȚIA vocilor (R8 cum era scris, față de U2 simplu)**
- Cum am testat: walk-forward pe 44 de bare live (6.12 19:00 → 9.12 07:00, toate perechile cu rezultat pe mijloc/mark). La bara t intră doar rezultatele cu ts + 6 h ≤ t.
- Contextele: regimul (GMM), BTC pe 24 h (> +1% urcă, < −1% scade, altfel lateral), terțila volatilității pe 24 h în bară, cu sau fără știre, clasa, ora (Asia / Europa / America). Contracția: (nimerite + 30 × media vocii) / (n + 30).
- Ponderea = ponderea de acum × exp(η × (precizie − 0,5)).

| Varianta | Piețe cu \|s\| > 0,05 | Direcție corectă | Net virtual |
|---|---|---|---|
| Decizia de acum | 7.210 | 51,5% | −63,6 pb |
| U2 simplu (direcția pe 72 h), η 4 / 8 / 16 | 7.140 / 5.839 / 309 | 50,9 / 47,8 / 36,2% | −64,8 / −79,2 / −149,2 |
| Context, η 4 / 8 / 16 | 7.140 / 5.531 / 320 | 50,9 / 46,9 / 42,2% | −64,9 / −87,2 / −85,6 |
| 50% context + 50% U2, η 8 | 5.682 | 47,3% | −84,2 |

- Ansamblul spune „sus” în 0,0% din cazuri în TOATE variantele. Toate vocile cu vot spun „scade” (același nivel comun), deci reponderarea mută doar între voci care spun același lucru. La η mare, ponderea fuge spre vocile rare (știri, Kronos), semnalul scade sub 0,05 și pozițiile de studiu se taie cu până la 96%. Nu intră.

**Încercarea 2: contextul pe partea care ALEGE piețele (precizia relativă)**
- Precizia relativă: abaterea vocii de la media ei pe bară, față de abaterea pieței de la mediana barei. Nivelul comun iese din ambele.
- Precizia relativă pe 61 de bare (tabelul live de acum), pe 10.584 de cazuri: trend 49,2%, revenire 47,3%, relații 49,8%, știri 49,3% (pe acțiuni 38,2%), maeștri 48,9%, ml 49,8%. Nicio voce nu ordonează piețele mai bine decât o monedă; revenire și știrile pe acțiuni le ordonează invers.
- Walk-forward, aceleași 44 de bare (nivelul ansamblului neschimbat, contextul ponderează doar abaterile):

| Varianta | IC (Spearman pe bară) | Ordine corectă | Top 3 LONG − top 3 SHORT, 6 h | Piețe cu \|s\| > 0,05 |
|---|---|---|---|---|
| Decizia de acum | −0,046 | 48,5% | −67 pb | 7.210 |
| Precizie relativă globală, fără context, η 20 | −0,035 | 48,9% | −49 pb | 7.351 |
| Context, media pe dimensiuni, η 20 | −0,030 | 49,0% | −37 pb | 7.360 |
| Context, suma pe dimensiuni, η 20 | −0,033 | 49,9% | −7 pb | 7.407 |

- Diferența de IC (context, media, η 20): +0,016 pe bară, mai bună în 34 din 44 de bare, ambele jumătăți pozitive (+0,027 / +0,005). Cu suma, a doua jumătate e negativă (−0,007), deci rămâne media. η 40: +0,021, la fel de instabil.
- Cu funcțiile din aplicație (volatilitatea și BTC din lumânări, iar contextul dă doar ORDINEA, cu valorile semnalului de acum):
  - IC −0,042 → −0,033; direcția 51,4% → 51,4%; net virtual −64,0 → −63,5 pb; aceleași 7.342 de piețe peste 0,05 (aceleași valori);
  - DAR cea mai bună piață lichidă pe fiecare latură, adică ce aleg tranzacțiile de învățare: LONG −13 → −35 pb, SHORT −2 → −39 pb (44 de bare, câte o piață).
- Verdictul: ordonare puțin mai bună în ansamblu, extremele mai slabe, tot sub zero. Nedovedit. Cum cere R8 („combinația se alege pe date nevăzute”), alegerea o face o poartă pe rezultate live, nu eu.

**Schimbarea (o singură): R8 — precizia pe context la fiecare bară, ordinea din context ca umbră verificată și poarta spre decizie (`brain.py`)**
- `precizie_context()`: la fiecare bară completă (o dată, în `decide`), din predicțiile cu rezultat cunoscut (ts + 6 h ≤ bara), pe 14 zile, pe mijloc/mark. Pentru fiecare voce cu vot: precizia relativă globală și pe fiecare context (regim, BTC 24 h, volatilitate, știre, clasă, oră), cu contracția n/(n + 30). În `status()["context_voci"]`: tabelul, contextul de acum (azi: regim 3, BTC „urcă”, Europa) și poarta. Durează 0,5 s pe copie.
- `_combina_context()`: aceeași medie ca acum, plus abaterea fiecărei voci ponderată cu exp(20 × (precizia ei în contextul pieței − 0,5)). Rezultatul dă doar ORDINEA piețelor. Valorile semnalului de acum (nivelul, tăria, câte piețe trec 0,05 / 0,35, deci și pozițiile de studiu) se dau piețelor în ordinea din context.
- Umbra `ansamblu_context` intră în `predictions` la fiecare bară și se verifică după 6 h ca orice predicție.
- `poarta_context()`: o dată pe bară, pe ultimele 7 zile verificate. Ordinea din context intră în decizie numai cu:
  - cel puțin 48 de bare;
  - IC mai mare, cu t ≥ 2 ajustat pentru suprapunerea de 6 h (n/6 bare independente);
  - net virtual cel puțin egal.
  Se reverifică la fiecare bară și se poate închide la loc. Cu poarta deschisă, decizia fără context se salvează ca `ansamblu_simplu`, ca acea comparație să continue.
- Reluarea deciziei rămâne exactă: cu poarta deschisă, tabelul și contextul fiecărei piețe se salvează în `ponderi_decizie` (~14 KB pe bară).
- Ce se schimbă acum în decizie: nimic până la poartă. Pe copie, semnalul e identic pe 178 din 178 de piețe, cu aceleași 96 de piețe peste 0,05; poarta e închisă (0 bare de umbră). Cel mai devreme se poate deschide după 48 de bare de umbră verificate (~11.12, dacă aplicația merge neîntrerupt).
- Nu schimbă: limitele lui Cosmin, numărul intrărilor sau al pozițiilor de studiu (aceleași valori ale semnalului și cu poarta deschisă), U1, U2, ponderile învățate, rețeaua.
- Test: `tests/test_ai_22.py` (4 verificări). Pică pe codul vechi („lipsește R8…”). Toate cele 56 de suite trec cu cp1252. Verifică:
  - tabelul: trend > 85% pe crypto și < 15% pe acțiuni, ml invers; o piață cu o singură bară rămâne la media vocii (contracție); fără rezultate din viitor; istoric nu intră;
  - umbra: pe crypto ordinea urmează trend, pe acțiuni ml; aceleași valori (câte piețe peste 0,05 / 0,1 / 0,35: identic); decizia neschimbată cu poarta închisă și egală cu umbra cu poarta deschisă; sub 12 bare, nimic;
  - reluarea: 41 din 41 de piețe identice, cu poarta închisă și cu ea deschisă;
  - poarta: se deschide cu 60 de bare și o umbră mai bună; rămâne închisă cu 30 de bare, cu umbra mai slabă sau cu bare încă neverificate.

**Pentru alte culoare:**
- Radar: `creier.context_voci` are, pe fiecare voce, precizia relativă pe context (procente), contextul de acum și poarta (bare, IC decizie / context, t, net). Bun pentru „ce voce merită crezută pe piața asta, acum”. Umbra `ansamblu_context` apare în `predictions` lângă `ansamblu_rang`.
- Contabilitate: C3 pe 9.12 are două excepții din oprirea aplicației (#20 3,41×, #24 1,40×), nu din mărime.
- Laborator: nimic nou; poarta folosește aceeași regulă de 6 h pentru suprapunere ca registrul.

**De urmărit la rularea următoare:**
- instalată sau respinsă; câte bare de umbră `ansamblu_context` sunt verificate; poarta (IC decizie / context, t, net);
- R2 (rețeaua în decizii): R1 e bifat de sesiunea principală, deci `neuronal.py` e liber.

**Verificat după instalare (19:11 local):**
- b6ad4fa45218 instalat la 17:07:46 UTC, cu toate testele trecute pe Windows; proba se termină la 17:17:46.
- Aplicația merge după repornire: 195 de piețe, știri, rețeaua (8 neuroni), prețuri la minut, nicio eroare în jurnal. COINX SHORT [învățare] a intrat la 17:07:01, cu codul vechi.
- Prima bară cu umbra `ansamblu_context` e cea de 17:00 UTC, decisă la ~18:00 UTC. Bara de 16:00 fusese decisă înainte de instalare.
- După 16:31 nu mai apare niciun eveniment al celui de-al doilea supraveghetor.

## 2026-12-09 19:11 — [AI] rularea 21: R2 — rețeaua pierde la alegerea intrărilor de învățare (−126 față de +49 pb pe 61 de bare); comparația live și poarta sunt gata, NEÎNCĂRCATE (garda)

**Rularea 20, verificată:** instalată (b6ad4fa45218, împreună cu [RADAR] R4, la 17:07:46 UTC, „merge bine” la 17:17:49). Umbra `ansamblu_context`: 0 bare încă. Prima bară de după instalare e cea de 17:00, decisă la ~18:00 UTC. Poarta R8 e închisă, deci decizia e aceeași. Efectul se măsoară la rularea următoare.

**Studiul orar (copie memorie.db, 17:13 UTC)**
- Capital 9.682,45 USD. Contul principal:
  - 1 intrare în ultima oră (SHORT, de învățare); 19 în 24 h, toate de învățare (9 LONG / 10 SHORT); 26 în 7 zile;
  - închise în 24 h: 19, 8 pe plus, −107,10 USD. LONG +77,27 (5/9), SHORT −184,37 (3/10).
- Acoperire: 23 de rânduri. Reantrenare: v4, 9.12 16:09 UTC (AUC 0,526).
- Direcția pe 24 h (21 de bare, piața a urcat în 39,8%): ml 70,3% (net −8,1 pb), maeștri 60,4%, revenire 60,3%, ansamblu 60,1% (−39,9 pb), trend 59,9%, relații 56,7%, istoric 39,8%. Cifrele sunt aceleași ca la 16:22: după oprirea 08:42–15:59 nu s-a verificat nicio bară nouă.
- Pozițiile de studiu, 24 h: 256 închise, toate SHORT, latura corectă 46,5%, net −167 pb.

**Studiul R2: poate rețeaua să aleagă intrările de învățare?**

1. Rețeaua salvată (8 neuroni, 20 de încercări), pe cele 14 zile nevăzute la antrenare (25.11 → 9.12, 331 de bare):

| Piețe | IC pe închidere | IC pe mijloc |
|---|---|---|
| toate (178) | +0,106 (t 4,6) | +0,012 (t 0,5) |
| tranzacționabile (spread < 1%, volum ≥ 250k USD) | +0,044 | +0,024 (t 0,8) |
| netranzacționabile | +0,137 | +0,005 |

- 89% din IC-ul ei e saltul bid/ask, ca la experți (rularea 15).
- Pe piețele tranzacționabile, cincimea cea mai LONG face cu 14,8 pb mai puțin decât cea mai SHORT (pe mijloc, față de mediana barei).

2. Alegerea intrării de învățare, pe aceleași 61 de bare live (6.12 19:00 → 9.12 07:00):
- aceleași piețe eligibile (spread < 1%, volum ≥ 250k USD);
- pe mijloc, după cost (16 pb + jumătate de spread la intrare și jumătate la ieșire);
- E_net refăcut din predicțiile salvate, cu formula din `cost.scor_economic` (spreadul de ieșire = cel de intrare).

| Latura | E_net | Rețeaua | Media piețelor eligibile | Rețeaua mai bună |
|---|---|---|---|---|
| LONG | +16,8 pb | −39,2 pb | −29,8 pb | în 45,9% din bare |
| SHORT | +81,1 pb | −212,9 pb | −23,6 pb | în 44,3% din bare |
| ambele | +49,0 pb | −126,1 pb | | diferența −175 pb, t ajustat −1,1 |

- Rețeaua alege monedele cele mai volatile (RIVER de 15 ori, MUBARAK de 11 ori). E_net alege piețele ieftine (BTC de 29 de ori, WTIOIL 20, STRK 19) și bate media piețelor cu +47 / +105 pb.

3. Rețeaua reantrenată pe copie, pe aceleași 14 zile nevăzute, aceleași trăsături (1 / 8 neuroni):

| Antrenată pe | IC pe mijloc, tranzacționabile | Q5 − Q1 pe mijloc | Perechea top 1 LONG + SHORT, net |
|---|---|---|---|
| închidere, toate piețele (ca acum) | +0,008 / +0,004 | −29,6 / −25,9 pb | −60,1 / −72,8 pb |
| închidere, doar tranzacționabile | +0,040 / +0,036 | −8,6 / −3,0 pb | −76,8 / −25,2 pb |
| mijloc, doar tranzacționabile | +0,041 / +0,042 (t 1,2–1,3) | −5,6 / −7,7 pb | −23,2 / −51,4 pb |

- Antrenată pe piețele pe care se tranzacționează, ordinea pe mijloc crește de 5–10 ori. Extremele rămân însă sub mijloc, iar perechea nu acoperă costul. Nedovedit; e pasul următor pentru rețea.

**Verdict:** cifrele nu o arată încă. Pentru „intră când cifrele o arată” e nevoie de o comparație live, pe aceleași ore, și de o poartă.

**Schimbarea (o singură, gata și testată, NEÎNCĂRCATĂ): R2 — rețeaua concurează live cu E_net la alegerea intrărilor de învățare și alege numai prin poartă (`brain.py`, `engine.py`)**
- De ce n-am încărcat: garda. La 17:29 UTC (testele trecute), aeef1ed8ab56 ([CONT] R6) era în probă, iar eb94a2fde4d5 (`neuronal.py`, „martor”) fusese detectat la 17:27. eb94a2fde4d5 a fost instalat la 17:35:59, cu proba până la 17:45:59. La 17:44:20, după 15 minute de așteptare, era tot în probă.
- Pachetul e în `ai_gata\rularea21\` (`brain.py`, `engine.py`, `test_ai_23.py`). Rularea următoare îl încarcă după gardă, dacă `brain.py` și `engine.py` sunt neschimbate pe calculator; altfel reface schimbarea peste versiunea nouă.
- `Engine._eligibile_invatare`: filtrul piețelor de învățare, scos într-o funcție, neschimbat (fără poziție sau acoperire, active, spread < 1%, volum ≥ 250k USD, E_net pe ambele laturi). Îl folosesc intrarea și umbra.
- `Engine._umbra_retea`, o dată pe bară nouă, înaintea tranzacționării:
  - pe aceleași piețe eligibile, pentru LONG și pentru SHORT: piața aleasă de E_net și piața aleasă de rețea;
  - rețeaua dă ultima prezicere din `neuronal_pred`, veche de cel mult 2 bare, niciodată din viitor;
  - rândurile intră în tabelul nou `retea_invatare`, o dată pe bară. Sub 10 piețe cu prezicere nu se scrie nimic.
- `brain.poarta_retea`, o dată pe bară:
  - pe ultimele 7 zile verificate (ts + 6 h ≤ acum): netul fiecărei alegeri, pe mijloc (altfel mark), după 16 pb + spread;
  - diferența pe bară, rețea − E_net. Poarta se deschide cu ≥ 48 de bare și t ajustat (n/6) ≥ 2;
  - în `status()["retea_invatare"]`: bare, net E_net / rețea, diferența, t, plus detaliul pe latură.
- `_intrare_invatare`, cu poarta deschisă: pe latura din U1, piața cu prezicerea rețelei cea mai mare (LONG) sau cea mai mică (SHORT). `why` spune „aleasă de rețea (poarta R2: +x pb față de E_net pe n bare, t …)”. Cu poarta închisă, totul rămâne ca înainte.
- Nu schimbă:
  - numărul intrărilor: aceeași regulă U1 (pas 3 h, ținta 8 în 24 h, latura alternată);
  - mărimea (25%, cu costul), limitele lui Cosmin, pozițiile de studiu, decizia ansamblului.
- Cifra:
  - înainte, rețeaua se judeca doar pe toate piețele și pe închidere (IC live +0,051); nu exista nicio comparație cu E_net;
  - acum: la fiecare bară, pe piețele intrărilor, pe mijloc, după cost;
  - retro, pe 61 de bare: E_net +49,0 pb, rețeaua −126,1 pb, deci poarta ar sta închisă (t −1,1);
  - azi: 0 bare live, poarta închisă, decizia neschimbată. Cel mai devreme se poate deschide după 48 de bare verificate (~12.12, dacă aplicația merge neîntrerupt).
- Test `tests/test_ai_23.py` (8 verificări). Pică pe codul vechi („lipsește R2…”). Toate cele 59 de suite trec cu cp1252, pe codul unit cu `neuronal.py` (eb94a2fde4d5) și R6 [CONT] (`contabilitate_controale.py`, `test_cont_03/05`). Verifică:
  - poarta: cu o rețea informativă pe 60 de bare se deschide (t 6,7); netul pe mijloc e exact (16 pb + spread; `last` greșit cu 1% nu intră); fără viitor (la 40 de bare intră 35, închisă); cu o rețea inversată sau la întâmplare rămâne închisă; sub 10 piețe nu se scrie nimic;
  - motorul: umbra pe aceleași piețe eligibile, iar prezicerea din viitor e ignorată; cu poarta închisă, intrarea rămâne pe E_net maxim; cu poarta deschisă, aceeași latură U1, piața rețelei, o singură intrare, marcată în `why`; `status()` are `retea_invatare`.

**Pentru alte culoare:**
- Radar: `creier.retea_invatare` arată rețeaua față de E_net la intrările de învățare (pe mijloc, după cost) și poarta. Cardul „Prezicerile rețelei” poate arăta și ce ar fi ales pentru învățare (`retea_invatare`).
- Laborator: concluzia [RADAR] („rețeaua inversată pe piețele tranzacționabile”) se confirmă și la alegerea intrărilor: −126 pb față de +49 pb.

**De urmărit la rularea următoare:**
- întâi încărcarea pachetului din `ai_gata\rularea21\` (garda, apoi re-stage `brain.py` / `engine.py`); apoi primele rânduri în `retea_invatare` (2 laturi × 2 surse pe bară) și prima verificare după 6 h;
- umbra R8 `ansamblu_context`: câte bare sunt verificate;
- pasul următor pentru rețea (`neuronal.py`): antrenare doar pe piețele tranzacționabile, cu eticheta pe mijloc, iar neuronii se acceptă după aceeași măsură. Pe 14 zile nevăzute, IC-ul pe mijloc a crescut de la +0,004–0,008 la +0,036–0,042.

## 2026-12-09 20:11 — [AI] rularea 22: R2 încărcat (rețeaua concurează cu E_net la intrările de învățare, prin poartă); M1 pentru rețeaua orară gata: IC pe mijloc, pe piețele tranzacționabile, −0,000 → +0,035

**Rularea 21, încărcată acum:** pachetul din `ai_gata\rularea21\` așteptase din cauza gărzii. `brain.py` era neschimbat pe calculator. În `engine.py`, [LAB] schimbase între timp doar `_gate_real` (U7), peste aceeași bază. Am luat pachetul și am pus în el `_gate_real` de pe calculator; restul fișierului e identic. Încărcat la 18:59 UTC, după „merge bine” 651d5cdbdfdd ([CONT], 18:58:37). Am așteptat de la 18:45 (cod nou detectat la 18:39:56, probă până la 18:58:35).
- Teste: toate cele 61 de suite trec cu cp1252 pe codul unit. Peste `contabilitate_lab.py` și `web.py` ale [CONT] trec și `test_cont_07`, `test_ai_23`, `test_radar_06`.

**Studiul orar (copie memorie.db, 18:25 UTC, ultima bară 17:00)**
- Capital 9.678,00 USD (7 zile: 9.994,24 → −3,2%). Contul principal:
  - 3 intrări de la 16:00 UTC, toate de învățare: RAY LONG, COINX SHORT, IOTX LONG. În 24 h: 20 de intrări, toate de învățare (10 LONG / 10 SHORT); în 7 zile: 27 (22 de învățare);
  - închise în 24 h: 19, 8 pe plus, −107,10 USD. LONG +77,27, SHORT −184,37.
- IOTX LONG [învățare] (17:57 UTC) are E_net +590 pb, deși semnalul e −0,07. Explicația e fundingul: −0,98%/h. IOTX a urcat cu ~120% la 11:00 UTC, iar volumul pe 24 h a crescut de 70 de ori. E_net presupune că fundingul rămâne același 6 h. De urmărit dacă fundingul extrem se ține sau se întoarce, împreună cu prețul (B06).
- COINX SHORT (17:07 UTC, imediat după repornire): „cel mai bun din 2 piețe lichide”. După repornire, tickerele erau încă incomplete, deci U1 a ales din 2 piețe în loc de ~65.
- Reantrenare: v4, 9.12 16:09 UTC (AUC 0,526), neschimbat.
- Direcția pe 24 h (21 de bare, pe mark; piața a urcat în 20,8% din cazuri): ansamblu, maeștri, ml și revenire ~71%, trend 70,0%, relații 66,1%, știri 49,7%, istoric 29,1% (spune „sus” în 100% din cazuri). E aceeași înclinare spre „scade”, de data asta pe o zi în care piața a scăzut.
- Pozițiile de studiu, 24 h: 262 închise, toate SHORT, medie −1,63%, 24,4% pe plus.
- Umbra R8 `ansamblu_context`: 1 bară salvată (17:00), 0 verificate. Rețeaua: 9 neuroni, 23 de încercări.

**Studiul M1 („fără avantaj artificial”, primul punct [AI] din mandatul din 9.12)**

1. Ponderile vocilor învață pe închidere (scorul Brier din `realized`). Le-am comparat cu aceleași ponderi învățate pe mijloc/mark: 61 de bare (6.12 19:00 → 9.12 07:00), 10.464 de perechi.
   - Eticheta sus/jos diferă între închidere și mijloc în 9,8% din cazuri. Pe spread: < 10 pb 5,4%; 10–30 pb 9,2%; 30–100 pb 13,9%; > 100 pb 17,2%.
   - Dar scorul Brier al fiecărei voci se schimbă cu cel mult 0,0007, iar ponderile-țintă rămân aceleași la a treia zecimală (0,124–0,127). Semnalele sunt aproape de 0,5.
   - Concluzie: mutarea ponderilor pe mijloc e corectă, dar acum nu schimbă nimic. Nu e prioritatea.
2. Rețeaua orară. Ținta pornea de la închiderea barei t, care e și în intrări (randamentul pe 1 h). Antrenare pe copie: 8 neuroni, 6 epoci, 2 inițializări, aceleași 14 zile nevăzute (330 de bare):

| Varianta | IC toate / închidere | IC tranz. / închidere | IC tranz. / MIJLOC | Q5 − Q1 pe mijloc |
|---|---|---|---|---|
| ca acum (închiderea t, toate piețele) | +0,089 | +0,017 | −0,000 | −23,6 pb |
| ținta de la bara următoare | +0,073 | +0,032 | +0,021 | −14,0 pb |
| doar piețe tranzacționabile | +0,064 | +0,032 | +0,019 | −17,3 pb |
| ambele | +0,048 | +0,039 | **+0,035** (t 1,0) | −11,8 pb |

   - IC-ul „frumos” (toate piețele, pe închidere) scade de la 0,089 la 0,048, pentru că acolo era saltul bid/ask. IC-ul care se poate câștiga (piețe tranzacționabile, pe mijloc) crește de la 0 la +0,035.
   - Extremele rămân sub mijloc (Q5 − Q1 negativ). Încă nu acoperă costul; e un pas, nu un câștig dovedit.

**Pregătit pentru rularea următoare (NEÎNCĂRCAT, ca să rămână o singură schimbare pe rulare): M1 pentru rețeaua orară**
- Pachetul e în `ai_gata\rularea22\`: `neuronal.py` și `test_ai_24.py`. Baza e `neuronal.py` de acum, mtime 1796836743180.
- Ce schimbă:
  - `ORA["intarziere"] = 1`: ținta e ln(c[t+7] / c[t+1]), ca la rețeaua la minut; embargoul și verificarea se fac după 7 bare;
  - `tranzactionabile()`: volum în USD pe ultimele 24 de bare ≥ 250k și spread Kraken (`spread_istoric`, la închiderea barei) < 1% unde se cunoaște. Folosește doar trecutul;
  - antrenarea și validarea (deci și acceptarea neuronilor) se fac doar pe aceste rânduri. Fără destule rânduri tranzacționabile, rețeaua învață mai departe pe toate piețele;
  - prezicerile se fac în continuare pentru toate piețele (umbra, radarul și R2 le folosesc).
- `test_ai_24` (3 verificări) pică pe codul vechi („lipsește M1…”). Verifică:
  - un salt al ultimei tranzacții din bara t nu mai schimbă ținta;
  - pe prețuri care doar sar în spread, „IC-ul prezis” e +0,239 cu ținta veche pe toate piețele și +0,010 acum;
  - filtrul nu folosește viitorul; fără piețe tranzacționabile, rețeaua nu se oprește.
- Trec și `test_ai_20`, `test_ai_21`, `test_radar_06`. Toată suita se rulează la încărcare.

**Pentru alte culoare:**
- Radar: `creier.retea_invatare` (R2) apare de la prima bară după instalare: alegerea E_net și alegerea rețelei, pe fiecare latură, verificate după 6 h pe mijloc.
- Contabilitate: IOTX #27 încasează funding de ~1%/h (LONG la funding −0,98%/h). E bun pentru a verifica dacă fundingul simulat se înregistrează corect la o rată extremă.
- Laborator: fundingul extrem ca eveniment (|funding| > 0,5%/h după un salt de preț). Încasezi fundingul și riști întoarcerea prețului; merită un braț cu control, B06.

**De urmărit la rularea următoare:**
- R2 instalat sau respins; primele rânduri în `retea_invatare` (2 laturi × 2 surse pe bară);
- încărcarea M1 din `ai_gata\rularea22\` (garda, apoi re-stage `neuronal.py`); după instalare, `filtru` și `intarziere` în rezultatul pasului orar și IC-ul live pe mijloc al rețelei;
- U1 după repornire: să aștepte tickerele complete (COINX din 2 piețe).

**Verificat după încărcare (21:11 local):**
- Codul unit [LAB] + [RADAR] + [AI] (6b2003b27f6d) a fost detectat la 18:59:38 și instalat la 19:08:50 UTC, cu toate testele trecute pe Windows. Proba ține până la 19:18:50.
- Aplicația a repornit la 19:08:48 și merge: 195 de piețe, știri, prețuri la minut (360 de lumânări, 0 erori), pasul rețelei (9 neuroni, 25 de încercări). Nicio eroare în jurnal.
- Contul principal, în ultimele 24 h: 19 intrări, toate de învățare (10 LONG / 9 SHORT). Ultima: WTIOIL LONG la 18:48:56. Închise: 18, 8 pe plus, −82,77 USD.
- Primele rânduri în `retea_invatare` apar la bara de 19:00, decisă la ~20:00 UTC.

## 2026-12-10 06:11 — [AI] rularea 23: U1 pe calea rapidă la știri — intrarea de învățare se alegea dintr-o singură piață (5 din 33 de intrări); acum din toată lista (58–70 de piețe)

**Pauză:** sarcina [AI] n-a rulat de la 9.12 21:11 până la 10.12 06:11 local (9 h). În acest timp n-a venit cod nou: ultimul eveniment al supraveghetorului e „6b2003b27f6d merge bine”, la 19:18:53 UTC. Aplicația a mers fără întrerupere: barele 19:00 → 03:00 UTC sunt în `predictions` și în `retea_invatare`.

**Rularea 22 (R2), verificată:** instalată în 6b2003b27f6d (19:08:50 UTC, „merge bine” la 19:18:53).
- `retea_invatare`: 36 de rânduri pe 9 bare (19:00 → 03:00 UTC), câte 4 pe bară (2 laturi × E_net / rețea), cu 58–70 de piețe eligibile.
- Primele 3 bare verificate (pe mijloc, după cost): E_net −21,5 pb, rețeaua +5,8 pb. Diferența e +27,3 pb, cu t 0,52. LONG: −126,4 / −8,7 pb; SHORT: +83,3 / +20,3 pb.
- Poarta e închisă (3 din cele 48 de bare). E prea puțin pentru o concluzie; retro, diferența era −175 pb.
- Umbra R8 `ansamblu_context`: 11 bare salvate, 5 verificate. IC 0,205 (decizia) / 0,194 (contextul), t −0,77; net −107,5 / −107,8 pb. Poarta e închisă.
- M1 pentru rețeaua orară (`ai_gata\rularea22\`) n-a fost încărcat: rularea asta a găsit o eroare în deciziile live, care are prioritate. `neuronal.py` e încă neschimbat pe calculator (mtime 1796836743180).

**Studiul orar (copie memorie.db, 04:12 UTC, ultima bară 03:00)**
- Capital: 9.743,44 USD (24 h: 9.814,91 → −0,73%). Contul principal:
  - 1 intrare în ultima oră (XAU SHORT [învățare], 03:45 UTC); 19 în 24 h, toate de învățare (9 LONG / 10 SHORT); 38 în 7 zile (33 de învățare);
  - închise în 24 h: 18, din care 9 pe plus, −18,79 USD. LONG: +89,13 (5/10). SHORT: −107,92 (4/8);
  - deschise: NVDAX S, XRP S, RAY L, COINX L, ETH S, XAU S.
- Acoperire: 37 de rânduri. Reantrenare: v4, 9.12 16:09 UTC (AUC 0,526); următoarea e pe la 10.12 16:09.
- Direcția pe 24 h (16 bare, pe mijloc; piața a urcat în 51,3% din cazuri):
  - ml 52,4% (−68,2 pb), istoric 51,3% (spune „sus” în 100% din cazuri), știri 50,3%, maeștri 49,5%, revenire 48,6%, ansamblu 47,9% (−81,6 pb), relații 45,6%, trend 45,1%;
  - ansamblul spune „sus” în 0,1% din cazuri. Înclinarea spre „scade” rămâne, deși piața a fost laterală.
- Pozițiile de studiu, 24 h: 291 închise, toate SHORT; latura corectă 49,5%, net mediu −208 pb.
- Tranzacțiile din 24 h, voce cu voce (17): ml 8 nimerite / 5 greșite, revenire 8/8, maeștri 7/7, istoric 8/8, trend 4/8, relații 4/11.

**Găsit: intrări de învățare alese „din 1 piață lichidă”**
- La o știre importantă, `fast_news` recalculează doar piețele cu știre și apela `trade` numai cu ele. Când nimic nu trece pragul, intrarea de învățare (U1) se alegea din această listă, adesea dintr-o singură piață.
- În registru (8.12 → 10.12), 5 din 33 de intrări de învățare au fost alese „din 1–2 piețe lichide”:
  - NVDAX L (8.12 20:22), CRCLX S (9.12 04:53), COINX S (9.12 17:07), NVDAX S (9.12 22:15), COINX L (10.12 00:52);
  - toate sunt acțiuni xStocks cu știri și toate au intrat în afara orelor bursei americane.
- E_net la intrare: mediana −20,7 pb, față de −14,2 pb la cele 28 alese din 58–70 de piețe.
- Rezultat: cele 3 închise au dat −5,48, −78,11 (CRCLX, ieșită după oprire) și −4,15 USD. Celelalte 24 închise au în medie +0,36 USD.
- Exemplu: la 22:15 UTC a intrat NVDAX SHORT (E_net −20,7 pb, „din 1 piață”). La bara 21:00, alegerea E_net pe lista completă era XAUT SHORT (−13,9 pb, din 58 de piețe).

**Schimbarea (o singură): pe calea rapidă, intrarea de învățare alege din toată lista (`engine.py`)**
- `trade(decided, candles, toate=None)`:
  - ieșirile și intrările peste prag folosesc `decided`, ca înainte;
  - intrarea de învățare folosește `toate`, când e dată.
- `fast_news` trimite `toate=self.decisions`: piețele recalculate acum plus restul, de la ultima bară completă.
- Nu se schimbă:
  - bara normală (aceeași intrare);
  - numărul intrărilor: aceeași regulă U1, 24 pe zi și cel mult una pe oră;
  - mărimea, limitele lui Cosmin, pozițiile de studiu, decizia ansamblului, R2.
- Cifra: pe calea rapidă, U1 alege acum din toată lista (azi 58–70 de piețe), nu dintr-o singură piață. Calea rapidă a dat 5 din 33 de intrări (15%).
- Test `tests/test_ai_25.py` (2 verificări). Pică pe codul vechi („…aleasă din 1 piață(e) (eligibile în total: 12)”). Verifică:
  - o știre pe piața cea mai slabă duce la intrarea cu E_net maxim din 12 piețe, pe latura din U1; pragul se aplică tot doar piețelor recalculate (`analizate` = 1);
  - bara normală dă aceeași intrare, iar o listă completă goală înseamnă „ca înainte”.
- Toate cele 65 de suite trec cu cp1252. Încărcat la 04:55 UTC; în acel moment nu era nicio actualizare în probă.

**Pentru alte culoare:**
- Contabilitate: intrările de învățare din calea rapidă se recunosc în `why` după „din 1 piețe lichide” (#11, #20, #26, #32, #35). E util pentru C3 și pentru „învățare” pe sursă.
- Radar: `funnel["analizate"]` rămâne numărul piețelor recalculate pe calea rapidă (1 la o știre pe o singură piață). Nu e o eroare a pâlniei.
- Știri: știrile de noapte pe xStocks declanșează calea rapidă. Intrarea nu mai e legată de piața cu știre.

**De urmărit la rularea următoare:**
- instalată sau respinsă; prima intrare de învățare din calea rapidă (`Reacție rapidă …` în jurnal, în același minut cu „Deschis … [învățare]”) trebuie să arate „din 5x–7x piețe”;
- încărcarea M1 (rețeaua orară) din `ai_gata\rularea22\`: garda, apoi re-stage pentru `neuronal.py`;
- R2: barele verificate în `retea_invatare` (acum 3) și diferența rețea − E_net.

**Verificat după încărcare (07:13 local):**
- Codul a fost unit cu [RADAR] rularea 9 (`radar_generatii.py`, `index.html`, `test_radar_08`), încărcat de acel culoar la 04:53 UTC, cu un minut înaintea mea. Pe codul unit trec `test_radar_07/08` și `test_ai_17/25`.
- Supraveghetorul a detectat 51d0caf18334 la 04:54:29, după ce `engine.py` ajunsese pe calculator (04:54:06). A fost instalat la 05:02:51, cu toate testele trecute pe Windows, și a primit „merge bine” la 05:12:54.
- Aplicația merge după repornire: 195 de piețe, știri, prețuri la minut (60 de piețe, 0 erori), rețeaua (10 neuroni, 35 de încercări). Nicio eroare în jurnal; seriile Fed n-au putut fi descărcate (rețea), iar aplicația folosește ultimele valori.
- IOTX LONG [învățare] a intrat la 05:00:13, cu codul vechi, pe calea normală („din 71 de piețe”). Prima intrare pe calea rapidă cu codul nou se verifică la rularea următoare.

## 2026-12-10 07:11 — [AI] rularea 24: M1 pentru rețeaua orară, încărcat — ținta de la bara următoare, învățare doar pe piețele tranzacționabile (IC pe mijloc +0,001 → +0,037)

**Rularea 23:** instalată în 51d0caf18334 („merge bine” la 05:12:54 UTC; detaliile sunt în secțiunea „Verificat după încărcare” de mai sus).
- Efectul nu se poate măsura încă: de la instalare (05:02) până la copie (05:12) n-a fost nicio intrare pe calea rapidă.
- Cât contează: în ultimele 2 ore, calea rapidă a recalculat de 13 ori toate cele 178 de piețe și de 2 ori doar 1–2 piețe (03:33, 04:22). Doar acest al doilea caz e cel reparat.

**Studiul orar (copie memorie.db, 05:12 UTC, ultima bară 04:00)**
- Capital: 9.733,74 USD (24 h: 9.800,83 → −0,68%). Contul principal:
  - 1 intrare în ultima oră: IOTX LONG [învățare] la 05:00 UTC, E_net +370 pb, din fundingul de −0,77%/h;
  - 24 h: 19 intrări, toate de învățare (10 LONG / 9 SHORT); 7 zile: 39 (34 de învățare);
  - închise în 24 h: 18, din care 9 pe plus, −21,14 USD. LONG: +89,13. SHORT: −110,27;
  - deschise: XRP S, RAY L, COINX L, ETH S, XAU S, IOTX L.
- Acoperire: 38 de rânduri. Reantrenare: v4, 9.12 16:09 UTC (AUC 0,526); următoarea pe la 16:09 UTC.
- Direcția pe 24 h (16 bare, pe mijloc; piața a urcat în 53,5% din cazuri):
  - istoric 53,5% (spune „sus” în 100% din cazuri), știri 51,9%, ml 49,8%, maeștri 47,4%, revenire 46,4%, ansamblu 46,1% (net −88 pb), relații 43,2%, trend 42,3%;
  - ansamblul spune „sus” în 0,1% din cazuri.
- Pozițiile de studiu, 24 h: 294 închise, toate SHORT; latura corectă 48,6%, net mediu −220 pb.
- Tranzacțiile din 24 h, voce cu voce: istoric 10 nimerite / 8 greșite, ml 8/7, maeștri 7/8, revenire 8/10, trend 4/10, relații 4/13.
- R2 (`retea_invatare`): 10 bare salvate, 4 verificate. E_net +36,3 pb, rețeaua −39,3 pb (t −0,36). Poarta e închisă.
- R8 (`ansamblu_context`): 6 bare verificate, IC 0,233 / 0,224, net −94,0 / −94,2 pb. Poarta e închisă.
- Rețeaua orară, live (jurnal, 05:03): IC +0,122 pe 3.204 preziceri, direcție 58%. Cifra e pe închidere și pe toate piețele, deci conține saltul bid/ask (rularea 22). Schimbarea de azi o corectează.

**Reverificat pe datele de acum, înainte de încărcare (M1 pentru rețeaua orară)**
- Același set pentru toate variantele: 14 zile nevăzute (327 de bare), doar piețele tranzacționabile (23.384 de rânduri). Ținta e pe mijlocul cotației Kraken (`spread_istoric`), pe 6 h. Rețea nouă de 8 neuroni, 6 epoci, 2 inițializări (media):

| Varianta | IC pe mijloc, intrare la t | IC pe mijloc, intrare la t+1 (t) | Q5 − Q1 pe mijloc |
|---|---|---|---|
| ca acum (ținta de la închiderea t, toate piețele) | +0,001 | −0,002 (−0,08) | −26,4 pb |
| ținta de la bara următoare | +0,020 | +0,014 (0,44) | −21,5 pb |
| doar piețele tranzacționabile | +0,024 | +0,016 (0,49) | −14,3 pb |
| **ambele (M1, încărcat)** | **+0,037** | **+0,032 (1,01)** | **−10,0 pb** |

- Cifra din rularea 22 (+0,035) se confirmă cu 14 ore în plus.
- Extremele sunt încă sub mijloc (Q5 − Q1 negativ), deci nu acoperă costul. Rețeaua rămâne în umbră. R2 și M8 [LAB] o folosesc doar prin porți.

**Schimbarea (o singură): pachetul din `ai_gata\rularea22\`, peste `neuronal.py` neschimbat de pe calculator (mtime 1796836743180)**
- `ORA["intarziere"] = 1`: ținta e ln(c[t+7] / c[t+1]). Embargoul și verificarea live se fac după 7 bare.
- `tranzactionabile()`: volum ≥ 250k USD pe 24 de bare și spread < 1% (doar trecutul). Antrenarea, validarea și acceptarea neuronilor se fac pe aceste rânduri. Sub 3.000 / 500 de rânduri, rețeaua învață mai departe pe toate piețele.
- Prezicerile se fac în continuare pentru toate piețele: radarul, R2 și M8 [LAB] le citesc la fel.
- În rezultatul pasului orar (dicționarul întors de `pas`) apar `filtru` și `intarziere`.
- Nu se schimbă: decizia, tranzacțiile, numărul intrărilor, limitele, pozițiile de studiu.
- Test `tests/test_ai_24.py` (3 verificări). Pică pe codul vechi („lipsește M1: ținta rețelei orare pornește încă de la închiderea barei t”). Pe prețuri care doar sar în spread, „IC-ul prezis” e +0,239 cu ținta veche și +0,010 acum.
- Toate cele 69 de suite trec cu cp1252 (cu `OMP_WAIT_POLICY=PASSIVE`). Am verificat și peste `laborator.py` + `test_lab_01/03/04/05/06/12`, venite de la [LAB] la 05:14 UTC (M8 citește `neuronal_pred`).
- De așteptat după instalare: IC-ul live al rețelei scade de la ~+0,12, pentru că saltul bid/ask iese din țintă. Nu e o stricăciune. Cifra care contează e IC-ul pe mijloc, pe piețele tranzacționabile (radarul R4, `/api/retea`).

**Pentru alte culoare:**
- Radar (R4): după instalare, `ic_live_24h` din `neuronal_istoric` amestecă 30 h de etichete vechi (închiderea t) cu etichete noi (t+1). Se curăță singur în ~30 h.
- Laborator (M8): brațele `exp_m8_ora` primesc de acum preziceri antrenate pe piețele tranzacționabile, cu ținta de la bara următoare. Rândurile de dinainte de instalare sunt pe vechea țintă.
- Contabilitate: IOTX LONG [învățare] a intrat de 3 ori din funding (−0,7…−1,1%/h din 9.12 16:00). E un caz bun pentru verificarea fundingului încasat în registru, la o rată extremă.

**De urmărit la rularea următoare:**
- instalată sau respinsă; în jurnal, „Rețeaua care crește singură” fără eroare. Semnul că filtrul lucrează: `randuri` în `neuronal_istoric` scade de la ~438.000 la ~174.000;
- prima intrare de învățare pe calea rapidă după rularea 23 („din 5x–7x piețe”);
- R2: barele verificate și diferența rețea − E_net, acum cu rețeaua M1.

**Verificat după încărcare (07:54 local):**
- b304543abb26 (M1 pentru rețeaua orară) a fost detectat la 05:34:27 UTC. A fost instalat la 05:43:15, cu toate testele trecute pe Windows, și a primit „merge bine” la 05:53:18.
- Aplicația merge după repornire: 195 de piețe, știri, prețuri la minut (60 de piețe, 0 erori). Nicio eroare în jurnal.
- Primul pas al rețelei pe codul nou (05:43:49): 11 neuroni (neuronul nou a fost păstrat, 37 de încercări). Rânduri de antrenare: 437.983 → 173.704, deci filtrul „piețe tranzacționabile” lucrează.
- IC pe 14 zile nevăzute: +0,111 → +0,031. E așteptat: cel vechi era pe închidere și pe toate piețele, cu saltul bid/ask; cel nou e pe piețele tranzacționabile, cu ținta de la bara următoare.
- IC live (+0,122) încă amestecă etichetele vechi. Se curăță în ~30 h.

## 2026-12-10 08:11 — [AI] rularea 25: M1 pentru experți — eticheta de la bara următoare (ansamblul pe mijloc: IC +0,005 → +0,007, top 3 + ultimele 3 net −47,3 → −16,7 pb)

**Rularea 24 (M1 rețeaua orară), verificată pe datele de acum:** instalată în b304543abb26 („merge bine” la 05:53:18 UTC).
- Pașii rețelei pe codul nou: 04:00 și 05:00 UTC, fără eroare; rânduri de antrenare 437.983 → 173.716 (filtrul lucrează); 11 neuroni, 38 de încercări.
- IC pe 14 zile nevăzute (piețe tranzacționabile, ținta de la t+1): +0,031 → +0,039 la pasul următor. IC live (+0,128) încă amestecă etichetele vechi; se curăță în ~30 h.
- R2 (`retea_invatare`): 5 bare verificate; E_net +29,1 pb, rețeaua −8,2 pb (t −0,19). Poarta e închisă.
- Rularea 23 (calea rapidă): de la instalare (05:02), o intrare de învățare pe calea rapidă: XRP SHORT la 05:53 UTC, „din 71 de piețe” (cu recalculare completă, 178 de piețe). Cazul reparat (știre pe 1–2 piețe) n-a mai apărut.
- Între timp, [CONT] a mutat execuția simulării pe mijlocul cotației (instalat 06:03 UTC); [ȘTIRI] GDELT (06:13 UTC, în probă la copie).

**Studiul orar (copie memorie.db, 06:12 UTC, ultima bară 05:00)**
- Capital: 9.741,49 USD (24 h: 9.789,42 → −0,49%). Contul principal:
  - 1 intrare în ultima oră: XRP SHORT [învățare] la 05:53 UTC (E_net −14,3 pb, din 71 de piețe);
  - 24 h: 19 intrări, toate de învățare (9 LONG / 10 SHORT); 7 zile: 40 (35 de învățare);
  - închise în 24 h: 19, din care 9 pe plus, −8,11 USD. LONG: +103,34. SHORT: −111,45;
  - deschise: COINX L, ETH S, XAU S, IOTX L, XRP S.
- Acoperire: 41 de rânduri. Reantrenare: v4, 9.12 16:09 UTC (AUC 0,526, nevalidat: DSR max 0,05); următoarea pe la 16:09 UTC.
- Direcția pe 24 h (16 bare, pe mijloc; piața a urcat în 54,7% din cazuri):
  - istoric 54,7% (spune „sus” în 100%), știri 51,0%, ml 50,3%, maeștri 45,9%, revenire 45,2%, ansamblu 44,0% (net −95,8 pb), relații 40,5%, trend 38,4%;
  - ansamblul spune „sus” în 0,1% din cazuri.
- Pozițiile de studiu, 24 h: 298 închise, toate SHORT; latura corectă 48,0%, net mediu −225,8 pb.
- Tranzacțiile din 24 h, voce cu voce (18): istoric 10 nimerite / 7 greșite, ml 7/7, revenire 7/10, maeștri 6/8, relații 3/13, trend 2/10.
- R8 (`ansamblu_context`): 7 bare verificate, IC 0,231 / 0,225, net −85,6 / −85,5 pb. Poarta e închisă.
- Pe mijloc, live, 7 zile (66 de bare, până la 9.12 19:00, cât acoperă `spread_istoric`): ansamblu −0,062, revenire −0,069, ml −0,004, istoric +0,020.

**Studiul: eticheta experților de la închiderea t sau de la bara următoare (ultima parte din M1)**
- Metoda: ultimele 30 de zile cu mijloc Kraken (9.11 18:00 → 9.12 18:00, 721 de bare) sunt nevăzute; antrenarea pe tot ce e înainte, purjare 7 bare, parametrii din producție, o bară din două. Verificarea numai pe piețele tranzacționabile (volum ≥ 250k USD pe 24 de bare, spread < 1%): 49.911 rânduri. Ținta verificării: mijlocul Kraken de la t la t+6.
- A = eticheta de acum, ln(c[t+6]/c[t]); B = ln(c[t+7]/c[t+1]).

| Expert | IC pe mijloc A → B | IC pe închidere A → B | Q5 − Q1 pe mijloc A → B |
|---|---|---|---|
| trend | +0,013 → +0,016 | +0,022 → +0,022 | −20,1 → −5,9 pb |
| revenire | +0,007 → +0,002 | +0,023 → +0,014 | −15,3 → −10,3 pb |
| relații | +0,003 → −0,002 | +0,021 → +0,009 | −27,1 → −19,3 pb |
| maeștri | +0,000 → +0,015 | +0,003 → +0,017 | −13,3 → −6,8 pb |
| ml | −0,011 → −0,016 | +0,002 → −0,009 | −18,9 → −12,9 pb |
| **ansamblu (media rangurilor)** | **+0,005 → +0,007** (t 0,22 → 0,35) | +0,021 → +0,019 | top 3 + ultimele 3, net pe mijloc: **−47,3 → −16,7 pb** (120 de episoade) |

- Cu intrarea la t+1, IC-ul ansamblului pe mijloc: +0,001 → +0,005.
- Rata de bază („sus”, ponderată): 48,80% → 48,92%. Nivelul comun rămâne același, deci numărul pozițiilor de studiu (|s| ≥ 0,05) nu scade.
- Ce înseamnă: pe închidere, partea din salt scade (revenire +0,023 → +0,014, relații +0,021 → +0,009). Pe mijloc, IC-ul rămâne mic (t < 1), dar extremele greșesc mai puțin: Q5 − Q1 e mai bun la 5 din 5 experți (media −18,9 → −11,0 pb). Nu acoperă încă costul.
- Încercarea C (B + antrenare doar pe piețele tranzacționabile) n-a fost comparabilă: filtrul de spread are istoric doar din 9.10, deci antrenarea a avut 26.832 de rânduri în loc de 319.197. Notată, nu folosită.

**Schimbarea (o singură): eticheta experților pornește de la bara următoare (`features.py`, `brain.py`)**
- `features.INTARZIERE_ETICHETA = 1`: `fwd = ln(c[t+1+h] / c[t+1])`, iar `fwd_norm` la fel, pe noua etichetă. Ultimele h + 1 bare n-au etichetă.
- `brain.purjare_ms(h, bar)` = (h + 1) bare. Antrenarea scoate de acum și bara în plus dinaintea fiecărei perioade de test: nicio etichetă din antrenare nu se termină în test (înainte, ultima se termina exact la începutul testului).
- Rezultatul antrenării spune ce etichetă s-a folosit (`eticheta`).
- `studiu_oof` (măsura de la reantrenare) citește mijlocul pe aceeași fereastră ca eticheta (t+1 → t+7), ca să difere doar sursa prețului. În plus, `ic_bara_ansamblu_mijloc_de_la_t` măsoară de la mijlocul barei deciziei, de unde pornește execuția simulării.
- Intră la reantrenarea de azi (~16:09 UTC). Modelul n-a fost validat niciodată (DSR ≤ 0,07), deci noua versiune devine campion ca până acum.
- Nu se schimbă: trăsăturile, decizia până la reantrenare, pragurile, limitele lui Cosmin, U1 (numărul intrărilor de învățare), pozițiile de studiu (aceeași rată de bază), rețeaua, laboratorul.
- Test `tests/test_ai_26.py` (3 verificări). Pică pe codul vechi („lipsește M1: eticheta experților pornește încă de la închiderea barei t”). Verifică:
  - pe prețuri care doar sar între bid și ask, corelația falsă dintre r1 și etichetă: −0,335 → +0,014;
  - purjarea de 7 bare: ultima etichetă din antrenare se termină cu o bară înaintea testului;
  - cele 48 de trăsături sunt identice cu și fără etichetă și cu lumânările tăiate la bara deciziei (fără viitor).
- Toate cele 74 de suite trec cu cp1252, pe codul unit cu [LAB] `laborator.py` + `test_lab_09/13` (venite la 06:24 UTC). Încărcat la 06:44 UTC, după „merge bine” 100bf560c1e9 (06:44:12).

**Pentru alte culoare:**
- Radar / Laborator: după reantrenarea de la ~16:09 UTC, `frontiera_oof` și Sharpe-ul experților din `models` sunt pe eticheta de la t+1 (fără salt). Comparația cu v1–v4 nu e directă: acelea aveau saltul în etichetă.
- Laborator: brațele care folosesc `semnal`/`semnal_rang` primesc din seara asta experți fără „saltul revine”. Comparația corectă e pe mijloc.

**De urmărit la rularea următoare:**
- instalată sau respinsă;
- reantrenarea v5 (~16:09 UTC): `eticheta` în rezultat, IC pe mijloc din `frontiera_oof["pe_mijloc"]` față de v4, numărul pozițiilor de studiu pe bară înainte/după;
- M1 rămas: un test pe toată decizia (știri, funding, relații, regim) că nicio intrare nu folosește informație de după bară.

**Verificat după încărcare (08:57 local):**
- 4007f65949b5 (eticheta experților de la t+1) a fost detectat la 06:44:58 UTC și instalat la 06:55:03, cu toate testele trecute pe Windows. Proba ține până la 07:05:03; „merge bine” se verifică la rularea următoare.
- Aplicația merge după repornire (06:55:00): 195 de piețe, știri, prețuri la minut (60 de piețe, 0 erori), rețeaua (12 neuroni, 41 de încercări, IC pe 14 zile nevăzute +0,030). Nicio eroare în jurnal.
- Rularea 23, confirmată live: la 06:44:53 UTC, o știre a recalculat doar 3 piețe pe calea rapidă, iar intrarea de învățare AAPLX LONG a fost aleasă „din 70 de piețe lichide” (înainte: din cele 3).
- Contul principal: 20 de intrări în ultimele 24 h, toate de învățare.
