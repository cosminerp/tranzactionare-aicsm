# Mandatul final 12 — Recepția companiei autonome (sesiunea principală, 11.12.2026)

Primit la 09:48 (ora României), referință de audit 027c659, peste implementările mai noi de pe stație. Banii reali, cheile,
seiful Windows, modul și limitele proprietarului nu au fost atinse. Totul de mai jos rulează în simulare / umbră.

## §1 — Cine lipsește din 200 (instantaneu real, bara 07:00 UTC, citit pe stație la 10:02)
Modulul `company/recensamant.py` (recensamant-1). Instantaneul se îngheață automat o dată pe bară (`rec_instantanee`), din pasul
periodic al aplicației (`generatia.pas_periodic`); lucrarea de verificare `m12_rec_2` l-a calculat pe baza reală, numai citire.

**200 definite = 130 au emis + 70 nu au emis** (egalitatea verificată; o singură stare terminală pe rol).
- 130 au emis cu model învățat (toți au și martorul); 0 numai cu martorul.
- 70 nu au emis, două cauze, fiecare cu exemplu verificat pe alimentarea biroului:
  - **60 · fără instrument listat** — birourile E04 Industrie, E05 Energie, E06 Sănătate, E08 Comunicații, R04 Agricultură,
    S02 Valoare relativă: niciun contract în fotografia motorului (Kraken Futures). Exemplu E04-R01: listate 0, cu preț 0.
    Nerecuperabilă de aplicație; etichetate **univers de studiu**, separat de decizia executabilă. S02 nu are prin construcție
    instrumente proprii (arbitrajul statistic lucrează pe perechi din alte birouri) — deficiență de proiectare, consemnată.
  - **10 · sesiune închisă** — I02 Indici internaționali (EWY, EWZ): 2 contracte listate, 0 cu 24 h de lumânări complete,
    bursa americană închisă la ultima lumânare. Recuperabilă: sarcină automată cu termen la deschiderea bursei + 2 h.
- Măsuri suprapuse (separat): eligibile acum 130 · au emis cu martor 130 · cu model învățat 130 · joburi de reantrenare în
  24 h 18 · antrenări încheiate cu artefact în 24 h 759 (în `acad_modele`, nu deduse din emitere) · roluri cu model antrenat
  în 24 h 10 (modelele academiei sunt pe ROL, comune birourilor) · candidați în examen 400 (la toți cei 200 de analiști) ·
  pondere activă în politica simulată 0 · decizii efectiv schimbate 0.
- Alimentarea pe birou e verificată înainte de a declara un contract lipsă: listare, mapare (explicită / implicită), sesiune,
  cotație la T − 1 h, continuitate (sursă întârziată ≠ birou gol), funding (R05), știri (R06), etichete mature.
- Pagină: blocul „Cine lipsește din 200”; clic pe orice cifră = toate ID-urile cu motivul individual.

## §2 — Capacitatea reală a stației
- **Registrul surselor** (`company/surse.py`): preț, bid/ask, instantaneu cu volum, funding, știri pe sursă, calendare — acoperire,
  întârziere pe instrument, publicare separată de prima recepție, **liniștită ≠ căzută** (citire reușită fără nimic nou vs. nicio
  citire reușită în 6 h). Calendarele: declarate neconectate (nicio sursă autorizată gratuită integrată).
- **Alternativele validate**: Qwen nevalidat → reperul pe reguli (`stiri_stare`), impactul înregistrat (aport zero). Kronos:
  serviciul de pe placă (`kronos_serviciu.py`, rotație, pozițiile vii întâi); fără placă → calea veche pe procesor, plafonată la 30.
- **Randamentul pe calculator**: pe resursă (cpu, citire_db, gpu_kronos, llm, verificare) — lucrări, minute medii, eșuate.
- **Inventarul plafoanelor** 05–12 clasificat (prezentare / capacitate tehnică măsurată / condiție statistică / regulă de risc):
  `TRUNCHIERI.md`, secțiunea M12. Plafonul arbitrar de cercetare (Kronos `head(30)`) a fost înlocuit în M11; restul sunt clasificate
  și motivate. **Lipsă**: o coadă unică de ipoteze cu concurență adaptivă și checkpoint (azi: academia își generează ipotezele
  per analist, gen-1 are 4 locuri, lucrările au coada lor) — vezi matricea.
- Nota statistică afișată: mii de evaluări în aceeași zi ≠ mii de zile independente (examenele = bootstrap pe zile).

## §3 — Influența acordată și retrasă automat (`company/influenta.py`, influenta-1)
**Traseul în referință, verificat pe stație:** `acad_stare.influenta` pornea „niciuna” la fiecare bară și nota din sumar era fixă —
dar coordonatorul de birou (`coordinator.decide_ctl`, coord-ctl-1) folosea deja versiunea „principală” a fiecărui rol cu pondere
întreagă, CRO-ul îi aproba pozițiile, iar administratorul de poziții (`positions.pas`) le transforma în **ordine simulate** în contul
virtual „firma:regula-simplă” (`pm_propuneri → pm_ordine → pm_executii`). Câmpul era deci greșit; acum e calculat. CIO-ul politicii
învățate (`invatare.py`) citește numai gen-1; contul motorului (hârtia aplicației) nu e atins de academie.
- **Experimentul virtual al fiecărui candidat eligibil** (încercare activă cu model învățat care a emis): aceeași firmă CU el și FĂRĂ el
  (coord-ctl-1, aceleași reguli înghețate, același buget de 10% pe poziție), pe aceleași bare, LONG / SHORT / CASH, net din
  etichetele mature după costuri; proveniența fiecărei bare (reluare / prospectiv).
- **Voturi duplicate**: același cu firma în ≥ 95% din bare = fără informație; doi candidați ai aceluiași analist identici = numai primul;
  voturile R06 din birouri diferite din aceeași știre = grup înregistrat (`inf_duplicate`).
- **Pondere în politica simulată `pol-acad`** (versionată): +0,25 la fiecare reevaluare, numai cu ≥ 14 zile prospective pereche, limita
  inferioară bootstrap pe zile > 0 și Holm; motiv, termen de reevaluare (7 zile), revenire automată la regresie; se numără și barele
  cu pondere schimbată și poziție egală. Dacă nimeni nu trece: criteriul picat al fiecăruia și data probei următoare (`inf_examen`).
- **Nivelul exact** în `acad_stare.influenta`: `ordin_simulat:<versiune>` (folosit de coordonator, iar fără el decizia biroului se schimbă
  în ultimele 24 h, cu propuneri în contul virtual al firmei) / `politica_simulata:<versiune>` sau `politica_simulata:pol-acad:w` /
  `experiment_virtual` / `cercetare` / `niciuna`; nota din sumar e calculată. Candidatul care e deja versiunea principală nu e numărat
  drept vot nou.
- **Poarta de bani reali** verificată separat (modul din setări): închisă; trecerea rămâne decizia proprietarului.

**Pe stație (11:30):** 280 de candidați în experimente, ~13.000 de decizii pereche; examenul: 257 examinați, 0 trec (137 sunt deja
versiunea principală, 120 au sub 14 zile prospective).

## §4 — Generația următoare și organizarea (`company/organizare.py`, organizare-1)
- **Nașterile**: academia creează singură ipoteza următoare la retragerea unui candidat (părinte, declanșator = eroarea măsurată,
  criteriul de respingere = REGULI), fără editarea configurației; identitatea = sha1(analist|model), deci o singură identitate și o
  singură emisie după repornire (chei primare). Prima naștere autonomă și ultima: în `/api/organizare` → `nasteri`.
- **Birou virtual**: misiune distinctă (același rol pe birouri diferite) + candidați utili și complementari (corelația zilnică a
  contribuțiilor < 0,5); duplicatul (≥ 0,9) e refuzat cu motiv. Calificare față de cel mai bun membru și de biroul părinte, pe zile
  prospective; ciclul creat → activ → evaluat → calificat / suspendat / arhivat, istoric append-only, aceeași identitate după repornire.
- **Departament**: ≥ 2 birouri calificate ale aceleiași familii, păstrat numai dacă decizia comună bate traseul direct la CIO.
- Teste sintetice: specializarea utilă apare, duplicatul e refuzat (`test_org_01.py`).
- **Pe stație:** 169 de ipoteze născute automat; **primul birou virtual autonom VB-R10-9d46ee63** („specialist SHORT pe toate piețele”,
  4 candidați complementari din C01, C02, E03, R03), creat la 11:19 fără editare manuală.

## §5 — Recepția end-to-end (`company/trasabilitate.py`)
Lanțul de 17 verigi (sursă → … → următoarea decizie), fiecare cu sursa de adevăr, cheia comună, ceasul și detaliul; o verigă lipsă
= deficiență cu motiv; o verigă al cărei moment nu a sosit = „în așteptare”. Pe legăturile cu efect economic, alternativa fără
informație pe aceleași prețuri (coordonatorul fără rolul de știri; CIO fără eveniment = CASH). Comparația bază ↔ API ↔ ecran:
`test_rcp_01.py` (bază = API) și ecranul citit în aplicație.

### Probele de incident (automate, rulate de supraveghetor la fiecare schimbare de cod)
| Incident | Recuperare + fără dubluri verificată de |
|---|---|
| rețea (429 / timeout la surse) | `test_ai_13/20/21/23/24` (surse de știri), incidentele `pol_incidente` (`test_inv_01`) |
| știre duplicată | `test_stiri_01` (aceeași poveste), `test_inf_01` (voturi din aceeași știre) |
| cotație veche | `test_rec_01` (sursă întârziată ≠ birou gol), `test_ciclu_01` (date lipsă/vechi) |
| disc sub rezervă | `test_comp_08` (executantul refuză sub 20 GB) |
| worker oprit | `test_comp_08` (cursa de pe Windows), `test_kronos_svc` (serviciul repornit, 3 eșecuri/3 h = oprit) |
| regresie de model | `test_inf_01` (pondere retrasă), academia (`regresie` după promovare), `test_inv_01` (revenire) |
| ordin parțial | `test_capacitate_01` (ordin parțial sintetic), `test_ai_10`, `test_cont_13/22` |
| restart | `test_rec_01`, `test_inf_01`, `test_org_01`, `test_comparatie_m11`, `test_capacitate_01` (fără dubluri) |

**Pe stație:** știrea dd21a05f72b2d55c (BTC) 12 / 17 verigi, impulsul XLM → STRK 12 / 17; lipsesc, cu motiv: execuția și poziția
(CIO a ales CASH), lecția (nicio lecție pe celula deciziei), candidatul antrenat pe acel rezultat și decizia lui următoare (maturitate).

## §6 — Proba finală
Verificatorul independent (proces separat, numai citire) e programat de aplicație la pornire și la 4 ore (`verif_<bloc>`), cu
dovezile păstrate local (`D:\AITrading_lucru\verificare\verificare_<ms>.json`). Recepția (`/api/receptie`, prima secțiune a paginii)
închide separat cele trei verdicte; „autonom = DA” cere toate probele verificatorului, pasul periodic viu și ≥ 24 h pe ACEEAȘI
versiune de cod (fiecare actualizare = segment nou, marcat). Examenele economice rulează automat la termenele lor și continuă după
proba operațională.
