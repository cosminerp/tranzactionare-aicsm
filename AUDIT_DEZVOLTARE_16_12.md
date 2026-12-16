# Electric Wall TAI · audit de dezvoltare din 16 decembrie 2026

**Verdictul economic rămâne nedovedit.** Pe scenariul artificial cu inversare, versiunea corectată reduce pierderea de la 213,30 la 182,01 USD. Regula de pauză testată separat ar fi redus pierderea la 42,94 USD. Numerarul ar fi încheiat cu 0 USD. Modelul nu a depășit acest reper în scenariul respectiv.

Lucrul s-a făcut exclusiv în clona `D:\ElectricWallTAI-dev`, pe ramura locală `dev/electric-wall-tai-validation`. Nu am consultat datele instalării, setările sau cheile brokerului. Nu am lansat serviciile instalate, nu am trimis ordine și nu am publicat schimbările. Publicarea către `origin` este dezactivată local printr-o destinație de push nefuncțională.

## 1. Ce versiune am verificat

| Ramură din depozit | Vârf | Relație cu baza aleasă |
|---|---|---|
| `audit/invatare` | `0366f1e` | Baza de lucru. Include M27–M30 și protecția împotriva atribuirii profitului pe capital mixt. |
| `main` | `1f05c99` | Are un commit distinct, numai pentru mandatul și manifestul M24. Ramura de audit are 34 de commituri distincte. |
| `integrare/monitor-ai` | `6256917` | Inclusă integral, cu 26 de commituri în urma bazei. |
| `codex/monitor-ai` | `600f5cb` | Modificarea este echivalentă cu `3840118` din istoria bazei, verificată prin Git. |
| `m25` | `36971fe` | Inclusă integral. |
| `m24` | `b95ca3c` | Inclusă integral. |

Am inventariat static cele 204 module Python ale aplicației, lansatorul și cele 22 de fișiere Python din instrumente și lucrările de modelare. Inventarul local [arhitectura.json](rapoarte/arhitectura.json) listează importurile, clasele și funcțiile. Analiza manuală a urmărit fluxurile din tabelul următor. Inventarierea automată nu echivalează cu o demonstrație a corectitudinii fiecărei linii.

## 2. Unde se iau deciziile și unde se măsoară

| Componentă | Rol și limite |
|---|---|
| `run.py`, `engine.py`, `store.py` | Supraveghere, cicluri de piață și stocare SQLite. Supraveghetorul poate instala și reveni la versiuni, de aceea am rulat testele direct, în copii temporare. |
| `wsfeed*.py`, `cotatii_m26.py`, `features.py`, `news.py`, `stiri_*` | Cotații, bare închise, știri recepționate și indicatori. Ora recepției contează separat de momentul programat al deciziei. |
| `brain.py`, `cost.py`, `model_economic.py`, `neuronal.py` | Experți pe familii de trăsături, ponderi pe regim, estimarea costului, modele de probabilitate și rețea adaptivă în cercetare. O direcție corectă poate rămâne neprofitabilă după costuri. |
| `company/academy.py`, `coordinator.py`, `influenta.py`, `invatare.py` | 20 de birouri și 10 roluri pe birou. Candidații sunt comparați cu reperul pe aceleași momente. Politica experimentală are versiuni, ponderi și revenire după degradare. |
| `company/orchestration.py`, `risk_control.py`, `finance.py` | Oportunități, alocare, veto de risc și contabilitate în contul distinct al companiei. Capitalul este împărțit între ciclurile suprapuse. |
| `portofoliu_m15.py`, `reevaluare_m16.py`, `marime_ai.py`, `risk.py`, `broker.py` | Portofoliul simulat M15, reevaluarea pozițiilor, dimensionare și execuții. Factorul adaptiv existent poate ajunge la 8× bugetul de bază în simulare. Plafoanele proprietarului au rămas neschimbate. |
| `emitent_m21.py`, `registru_m21.py`, `continuare_m25.py` | Separă semnalul înregistrat, ora executabilă, rezultatul și reviziile de finanțare. Compară politici de ieșire pe intrări comune. |
| `observator_m26.py`, `model_m26.py`, `generatii_m26.py` | Observații la secundă, prognoze la minut pentru următoarele 60 de minute. După maturizare se actualizează ponderile. La șase ore se antrenează candidați. Promovarea de cercetare se examinează săptămânal. |
| `companie_spot.py`, `portofoliu_spot.py` | Simulare spot cu numerar, doar LONG. Registrul propriu nu se însumează cu M15 sau cu portofoliile companiei. |
| `cercetare_istorica.py`, `autopsie_m26.py`, `lectii_tranzactii.py` | M28 testează variații cronologic. M29 caută erori recurente și le verifică separat. M30 explică episoadele. O prioritate istorică oferă acces la un test, fără autoritate asupra ordinelor. |
| `contabilitate*`, `validare*`, `raport_m26.py`, `monitor.py`, `web.py` | Registru, reconciliere, comparații statistice și interfață. Poarta de bani reali este separată de verdictul M26 și de rezultatele spot. |

## 3. Ce se știe despre cont

În [MANDAT_17.md](MANDAT_17.md), copia din 12 decembrie consemnează o variație de **−398,24 USD** de la 10.000 USD, adică −3,98%. Brutul realizat a fost −279,17 USD, comisioanele −84,53 USD, finanțarea +80,28 USD, acoperirea BTC −114,72 USD și pozițiile deschise −0,10 USD. Suma se reconciliază. Documentul corectează atribuirea anterioară către M15. Schimbarea de la instalarea M15 era numai −2,24 USD pe baza registrului și a evaluării pozițiilor.

Pe 59 dintre cele 85 de închideri pentru care existau cotații reconciliate, spreadul și alunecarea au costat 65,27 USD. Acest cost este deja reflectat în prețul de execuție. Adăugarea lui a doua oară ar dubla pierderea. În [MANDAT_26.md](MANDAT_26.md) apar 14.832 de exemple, precizie 51,31% față de 49,89%, dar un Brier mai slab, 0,250510 față de 0,250359. La 15 decembrie documentul încă menționa o diferență registru–broker de −1,05 USD.

Aceste valori sunt istorice. Depozitul exclude `date/`, jurnalele operaționale și modelele antrenate pe stație. Soldul curent, pierderea maximă curentă și rezultatele pe piețele reale nu au fost recalculate.

## 4. Modificări în ramura locală

- **Învățare M12.** Examenul cere perechi cu aceeași proveniență și rezultate finite, emise și maturizate până la termen. După o creștere a ponderii, un nou pas cere șapte zile noi cu contribuție netă cumulată pozitivă. Voturile concurente ale unui rol sunt normalizate când suma depășește 100%.
- **Selecție M28.** Sunt eliminate etichetele sosite în ziua următoare și motivele deduse ulterior în M29. Fereastra de 14 zile cere 14 zile calendaristice disponibile. Ultimele două zile încheiate rămân rezervate în comparația M28. Primul rezultat reușit pe configurație și zi rămâne fix pentru acea versiune a codului.
- **Prioritate la cercetare.** Fiecare piață are propria familie de teste. Se folosesc diferențe zilnice ale scorului Brier, un test bilateral cu ajustare Holm și minimum cinci zile. Pentru bonus se cer și log-loss cel puțin la fel de bun, net orar mediu superior bazei și pozitiv inclusiv la costuri cu 50% mai mari. Refuzurile rămân în numitor. Estimarea folosește spreadul observat și costurile implicite, fără finanțare sau garanție de execuție. Un rezumat ulterior termenului sau din altă versiune a codului nu influențează alegerea.
- **Raport M26.** Totalurile descriptive includ valori provizorii marcate. Verdictul folosește numai ore complet decontate, pragul existent de 90 de zile și 620 de poziții, costuri cunoscute și dispersie măsurabilă. Rezultatul modelului trebuie să rămână pozitiv la costuri majorate și fără cele mai bune cinci zile. Diagnosticul spot al generațiilor aplică doar LONG și costurile implicite spot. Scorurile economice vechi rămân separate.
- **Execuție M27.** Ora efectivă a deciziei este păstrată. O cotație primită înaintea latenței de două secunde nu mai umple poziția. Aceeași verificare se aplică orizontului de ieșire. Se verifică vechimea individuală, lichiditatea, numerarul rezervat și taxa. Lipsa capitalului curent blochează intrările noi.
- **Pauza experimentală.** La fiecare decizie, sistemul salvează ce ar fi făcut dacă ar fi păstrat numerarul după minimum 20 de închideri, cel puțin cinci zile negative din ultimele șapte zile UTC complete și net cumulat negativ. Pozițiile de referință continuă să fie evaluate. Rezultatele se citesc din `pauza_umbra` în raportul spot. Nu există promovare automată.
- **Resurse.** M26 păstrează ordinea actualizărilor și refolosește tablourile numerice. M28 împarte loturile pe zi și fereastră, propagă erorile între lucrători, eliberează memoria după ultima utilizare și respectă plafonul de fire chiar la reluare. Telemetria lipsă sau din viitor nu justifică o creștere.
- **Reproductibilitate.** Git păstrează modelul fix M18 cu LF pentru aceeași amprentă SHA-256 pe Windows. Testele academiei folosesc catalogul actual și mulțimea exactă de perechi mature. Testul de revenire exclude directorul rapoartelor din copia de probă.

## 5. Rezultate financiare reproduse în clonă

Modelul M26 a fost antrenat pe 2.000 de observații artificiale și înghețat înainte de test. Am generat 240 de momente la două ore, fiecare cu 8 simboluri. Semnalul predictiv introdus deliberat își inversează sensul la jumătate. Aproximativ o cincime dintre cotațiile de intrare sunt prea vechi. Modelul vede aceeași informație în ambele variante. Simularea folosește taxa implicită din cod de 80 puncte de bază pe latură, 3 puncte alunecare și prețurile bid/ask. Acestea sunt ipotezele proiectului, nu o verificare a tarifului actual al brokerului.

| Model de execuție | Închise | Anulate | Brut USD | Costuri USD | Net USD | Scădere maximă la închideri |
|---|---:|---:|---:|---:|---:|---:|
| Inițial | 238 | 0 | −5,39 | 207,90 | −213,30 | 3,00% |
| Corectat | 194 | 44 | −13,73 | 168,28 | −182,01 | 2,46% |
| Inițial, taxe și alunecare +50% | 85 | 0 | +0,65 | 87,72 | −87,06 | 1,13% |
| Corectat, taxe și alunecare +50% | 68 | 17 | +0,80 | 70,14 | −69,34 | 0,89% |

La cost normal rata câștigătoare scade de la 37,82% la 36,60%, iar factorul de profit de la 0,328 la 0,303. Reducerea pierderii de 31,29 USD vine din mai puține execuții și costuri. Procentele de scădere folosesc un reper de 10.000 USD și soldul la închideri. Nu surprind pierderea maximă în interiorul orei. În scenariul cu taxe majorate se recalculează și selecția, și mărimea poziției, deci nu se compară aceeași expunere.

În proba inițială, regula de pauză ar fi omis 56 din 194 de poziții, cu un net de −42,94 USD. Am definit regula după observarea inversării. Pentru o verificare separată am păstrat parametrii neschimbați și am folosit cinci serii noi pe fiecare regim, cu semințele 101–105. Tabelul arată medii USD pentru fiecare serie.

| Regim sintetic | Baza corectată | Cu pauză | Diferență |
|---|---:|---:|---:|
| Semnal persistent | +151,90 | +151,90 | 0,00 |
| Semnal urmat de inversare | −170,99 | −36,57 | +134,42 |
| Semnal inversat urmat de revenire | −156,92 | −61,67 | +95,25 |
| Zgomot fără avantaj | −169,41 | −38,92 | +130,49 |

Nicio economie din acest tabel nu reprezintă profit de piață. Testul are două instantanee de execuție, fără model complet de adâncime, mișcare intrabar sau coadă de ordine. Reperul fără tranzacții rămâne superior în trei dintre cele patru regimuri medii. Regula de pauză trebuie urmărită prospectiv, inclusiv în perioade de revenire rapidă, când poate rata câștiguri.

## 6. Resurse măsurate local

Windows, 12 procesoare logice, Python 3.12.10, SQLite 3.49.1, NumPy 2.5.5, pandas 3.1.2 și SciPy 1.18.1. Rezultatele de mai jos provin din ultima rulare a fiecărei probe. Timpii variază cu sarcina stației.

| Piețe | Actualizare inițială | Actualizare nouă | Timp economisit | Pas observator p99 | Pas maxim |
|---|---:|---:|---:|---:|---:|
| 100 | 36,09 ms | 10,26 ms | 71,6% | 57,23 ms | 63,22 ms |
| 195 | 58,39 ms | 17,36 ms | 70,3% | 98,32 ms | 107,19 ms |
| 390 | 125,30 ms | 34,89 ms | 72,2% | 173,14 ms | 218,57 ms |

Primele două coloane de timp sunt mediane din 11 repetări intercalate, după încălzire. Am verificat egalitatea tuturor parametrilor modelului inițial și optimizat după fiecare actualizare. Celelalte două coloane descriu un test distinct, cu 200 de pași pe dimensiune. Procesul Python al acestui test a consumat 9,78 secunde CPU în 16,87 secunde de timp real și a avut un vârf de 177,9 MiB RAM. La 195 de piețe, proba scurtă estimează 15,49 MB/zi pentru datele de test ale observatorului. Estimarea nu acoperă întreaga aplicație sau baza de știri.

În proba separată de antrenare pe 28.080 de exemple și patru configurații, mecanismul de paralelizare deja existent a înregistrat 1,682 s serial, 1,514 s cu lot comun și un lucrător, 1,276 s cu doi și 1,173 s cu patru. Modelele au fost identice. O rulare concurentă a testului de sarcină a depășit o secundă la pasul maxim înaintea optimizării. Verificarea finală a trecut. Latența procesului instalat, GPU-ul și sarcina continuă de 24 de ore nu au fost măsurate.

## 7. Teste și reproducere

**271 din 271 de scripturi de test distincte au o rulare reușită**, incluzând noul script cu 14 verificări. Rezultatul este cumulat pe loturi și reluări pe durata dezvoltării. Nu a fost o singură execuție integrală după ultima editare. Primele eșecuri au inclus limita de 360 s pentru simulările lungi, izolarea proceselor secundare, fișierul M18 convertit la CRLF, așteptări vechi din academie și copierea recursivă a rapoartelor. Probele afectate au fost reluate după corecții.

În verificarea M26 cu piață artificială și repornire, cele 14.231 de exemple notate au produs exact 14.231 de actualizări. Schimbarea viitorului nu a alterat prognozele anterioare. Proba cu finanțare întârziată a creat 232 de revizii fără mutarea execuțiilor. Testul M21 a folosit un broker fictiv și un ceas injectat.

În această clonă, din rădăcina proiectului, comenzile PowerShell de mai jos folosesc copiile locale ale celor două module inițiale. Scripturile de comparație încarcă exclusiv fișiere Python de încredere din revizia de bază.

```powershell
.\.venv\Scripts\python.exe -I -X utf8 tests\test_selectie_sigura.py
.\.venv\Scripts\python.exe -I -X utf8 instrumente\audit\benchmark_online.py --baza rapoarte\baza\pariuai\model_m26.py
.\.venv\Scripts\python.exe -I -X utf8 instrumente\audit\simulare_spot.py --baza rapoarte\baza\pariuai\portofoliu_spot.py
.\.venv\Scripts\python.exe -I -X utf8 instrumente\audit\simulare_spot.py --verificare
```

Dovezile complete sunt locale și ignorate de Git. Se pot consulta [sinteza testelor](rapoarte/sinteza-teste.json), [comparația online](rapoarte/online-final.json), [antrenarea pe lot](rapoarte/benchmark-initial.json), [sarcina observatorului](rapoarte/sarcina.log), [resursele procesului](rapoarte/resurse.json), [simularea financiară](rapoarte/simulare-final.json) și [cele 20 de probe](rapoarte/scenarii.json).

## 8. Ce ar schimba verdictul

Pentru o concluzie pe piețe observate este necesar un export separat și anonimizat, fără setări sau credențiale, cu deciziile marcate temporal, cotațiile de intrare și ieșire, costurile, finanțările decontate, capitalul și jurnalul contabil. Rezultatele de explorare trebuie separate de cele ale strategiei. O perioadă viitoare rezervată evaluării trebuie să compare pe aceleași momente modelul, numerarul și reperul fără pauză. Până atunci, testele susțin funcționarea mecanismelor și reducerea consumului de calcul. Profitabilitatea rămâne o ipoteză.
