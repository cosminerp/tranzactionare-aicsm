# Mandatul 24 — învățare la 6 ore, efect economic pe agent / rol / generație, restanțele M23 (A–D)

Exclusiv simulare. Nicio cheie, niciun ordin real, nicio majorare a levierului, nicio rescriere a pierderilor, LIVE închis.
Bază: 232b3db (M23, instalat pe stație „merge bine” 13.12 21:53 UTC). Pachetul M24: sume SHA256 verificate; `M24.patch` s-a aplicat curat.
Manifestul pe cerințe: `MANDAT_24_manifest.json` (stări separate: implementat / testat local / instalat / observat / validat economic).

## 1. Ce e în Git, ce rulează, ce produce deja rezultate

| Nivel | Stare |
|---|---|
| Git | `main` = ramura `m24` (5 commituri peste 232b3db), toate cele 247 de teste locale trec |
| Stație | vezi secțiunea 7 (instalare prin supraveghetor; SHA testat = SHA instalat) |
| Rezultate | vezi secțiunea 7; dovezile cer patru termene de 6 h (≈ 24 h) — codul 2 al verificării înseamnă acumulare, nu eroare |

## 2. Învățarea autonomă la 6 ore (patch + completări)

- Un singur fir (`m24-6h`), verificare la 5 minute, termene UTC 00/06/12/18, fereastră de publicare 5–45 min, fără reconstituire după termen; ratatele se marchează; registrul lateral `date/m24/m24-r1.db`. Oprire: setarea `cercetare_m24` (implicit pornită); revenirea = versiunea bună anterioară a supraveghetorului.
- Reantrenare Ridge pe ≤ 45 de zile la fiecare termen, zece eliminări pe sursă (coloana din modelul M24) **plus** zece eliminări ale efectului **total** al sursei (cu căile derivate care o reutilizează: `rang`, `retea`) — diferența coloană vs sursă e afișată; valorile marginale nu se adună.
- Martori: activul uniform (aceeași oră și sens) și **refuzul aleator la aceeași frecvență** (valoarea așteptată exactă k/n), plus numerarul.
- Pași automați după fiecare ciclu: controlul rolurilor, conturile zilnice, compensarea paralelă, registrul agenților, ipoteza, curba de progres, verificarea stației, sănătatea procesului → `date/m24/stare_m24.json`, afișat în panou (secțiunea M24).

## 3. Restanțele M23 — criterii de acceptare

### A. Episoadele de stop
- `stop_ev`: inițializarea (la deschidere), fiecare mutare (înainte / după, motivul, prețul observat și ora lui, bid/ask), declanșarea (preț observat, preț de referință al execuției, cotația, execuția efectivă, întârzierea). Scrierea vine după aplicarea stopului și nu ridică excepții: protecția nu așteaptă jurnalul. Idempotent (eveniment dublat), persistent la repornire.
- `traseu(trade_id)`: intenție ↔ ordin ↔ execuții ↔ finanțare ↔ decizie ↔ stopuri, cu lacunele scrise (ex. tranzacții dinainte de M24: inițializare neînregistrată; declanșare fără eveniment: ordinea intrabar necunoscută, interval incert). Compensările orfanelor separat de execuțiile observate; ora ultimei finanțări nu e ora ieșirii.
- Reintrări: `clasifica_reintrare` (59.999 / 60.000 intră, 60.001 nu; sens schimbat; suprapunere) și `compara_reintrari` (pierderi evitate, profit abandonat, cost al refuzului) — pe fereastra veche (copia M23) și pe una nouă, datată, prin jobul de pe stație.
- Teste: `test_m24_rest.TestStop` (prag, sens, dublură, repornire, cotă absentă, gol de preț).

### B. Fiecare voce, agent și generație
- R08: schimbarea se numără și la mărime (`coordinator.schimbare`): 10% → 5% fără alt simbol/sens = schimbare.
- Post-CRO: brațul fără rol trece prin **același** control de risc, cu limitele aplicate pe pierderile **proprii** ale brațului; diferența post-CRO apare lângă cea pre-CRO; braț incomplet → necunoscut.
- Registrul unic (`agenti_m24`, `/api/m24/agenti`): roluri, stare, încercări, candidați ai generațiilor, versiuni de modele, voci, rețea, surse derivate — agentul separat de rol; R04/R05: unde se oprește măsurarea; lipsă = None cu motiv, niciodată 0.
- Teste: voce identică, voce cu pondere zero, recepție după decizie (predicția emisă nu se reconstruiește), R08 la mărime, registru fără zerouri inventate.

### C. Închiderea zilnică a conturilor
- Raport 1 (`reconciliere_zilnica`): între închideri orare persistente ale brokerului (`date/m24/inchideri.db`): variația capitalului la lichidare = realizat la execuție + comisioane + finanțare + hedge + variația pozițiilor deschise + hedge deschis + externe + alte fluxuri + reziduu. Reziduu > 0,01 USD sau prețuri lipsă → „blocat”; soldurile nu se ajustează. Ziua parțială, zilele fără poziții și închiderile lipsă sunt marcate.
- Raport 2 (`componente_episoade`): ordine înghețată piață → selecție → momentul intrării → durată → execuție → interacțiuni (+ alocarea ca reîmpărțire), comisioane și finanțare separat; repartizare pe ziua decontării, cu ziua deciziei alături. Identitatea aritmetică e testată.
- Raport 3: contribuția vocilor/rolurilor (registrul agenților, candidatul M24), separat.

### D. Compensarea la expirare, în paralel
- `compensare_m24`: brațul „diferență” lângă rotația integrală (portofoliul real), stare persistentă, idempotent; nucleul = funcția de loturi din patch. Condiții: expirare fără stop, semnal nou pe bară ulterioară, E_net > 0, aceeași cotație (≤ 120 s), aceeași direcție, durata cumulată ≤ 24 h, stopul cel mai protector. Diferența raportată separat pe brut (mișcarea mijlocului în gol), cost (execuție + comisioane pe partea comună) și finanțare. Fără ordine către broker.
- Teste: cantitate identică, creștere, reducere, reversare, stop, cotație veche, fără informație nouă, repornire / dublare.

## 4. Experimentul M23 corectat (§3)

`instrumente/m23/experiment_refuz23.py`: deciziile se îngheață pe toți candidații eligibili (816), rezultatele lipsă se marchează după (2); încălzirea e separată.

| Caz | Net USD |
|---|---:|
| A integral (814 cu rezultat) | −2.507,11 |
| B raportat | −608,62 |
| B în încălzire (60 de intrări, fără decizia modelului) | −87,27 |
| B după antrenare (79 executate, 675 refuzate) | −521,35 |
| Martor exact k/n după antrenare | −406,16 |
| B − martor | −115,19 (interval zilnic 95% ≈ [−6,2; +3,0], 45 de zile cu alegere) |

Identic cu verificarea independentă din mandat. Verdict: **nedovedit**; inversarea nu se activează. Testul „rezultat șters” confirmă că deciziile deja emise nu se schimbă.

## 5. Ipoteza principală și progresul

`date/m24/ipoteza_m24.json` (scrisă o singură dată, cu amprentă): selecția relativă după eliminarea mișcării comune bate activul uniform la aceeași oră și sens, după costuri. Curba 7 / 30 / 90 de zile: termene, poziții mature, capital net, scădere maximă, diferența față de activul uniform cu interval pe blocuri de 7 zile, p ajustat Holm. Poarta (90 de zile, 620 de poziții, net peste numerar, limita inferioară > 0, costuri +50%, fără cele mai bune 5 zile) e necesară, nu suficientă; fără promovare automată.

## 6. Recepția automată

- Verificarea `verifica_statie24` rulează din firul M24 al motorului la fiecare ciclu (imediat după instalare) și din supraveghetorul `run.py` la 10 minute (activă de la următoarea repornire a supraveghetorului: procesul lui nu își reîncarcă propriul cod). Codul 2 = acumulare de dovezi, fără reporniri; motivul, ultima încercare și următoarea acțiune sunt publicate.
- Sănătate: decalajul ceasului față de serverul Kraken, durata ciclului M24, CPU, memoria, ținerile lungi ale lacătului SQLite; „presiune” la ciclu > 120 s sau CPU > 90%. Toate calculele M24 citesc baza printr-o conexiune separată numai-citire (fără lacătul motorului); scrierile merg în fișiere laterale.
- Ora României cu ora de vară la afișarea termenelor (EET / EEST).

## 7. Pe stație

- **Instalat:** eafcdbbbadd0 (commiturile 75f111a…b95ca3c) — testele stației au trecut, instalat 13.12 22:48 UTC, „merge bine” 22:58 UTC. A doua livrare (registrul generațiilor în bani, CPU/memorie fără psutil, tabelul agenților compact) urmează același drum; starea ei e în manifest.
- **Observat în funcționare (22:55 UTC):** firul `m24-6h` rulează; termenul de 18:00 marcat corect „ratat” (pornire după fereastră, fără reconstituire); `/api/m24`, `/api/m24/stare`, `/api/m24/agenti` (216 agenți, 112 cu efect în USD), `/api/m24/conturi`, `/api/m24/control` răspund; panoul arată secțiunea în browserul real, fără derulare orizontală a paginii; ciclul complet 47,7 s la primul pas, apoi < 1 s; decalajul ceasului față de serverul Kraken 15 ms. Verificarea: cod 2 („insuficient: sub patru termene”) — acumulare de dovezi, următorul termen 00:00 UTC (02:00 EET), fără reporniri.
- **UNI #214:** compensată automat de M23 (ieșire 13.12 09:00 UTC, 3,998, net −0,62 USD), cu notele de compensare separate în registru.
- **Reintrări (A), copia M23 vs fereastră nouă:** după stop ≤ 60 s — 28 episoade, +2,74 USD (refuzul ar fi evitat 9,11 USD de pierderi și ar fi abandonat 11,85 USD de profit → refuzul ar fi costat 2,74 USD); fereastra nouă (până la 13.12 22:55 UTC): 29 episoade, +2,70 USD. După expirare: 32 → −1,74 USD (nou: 44 → −3,64 USD). Nu se atribuie stopurilor reintrările de alt tip.
- **Compensarea la expirare (D):** 219 perechi evaluate retroactiv pe istoricul existent, 0 eligibile (nicio redeschidere cu semnal nou confirmat pe aceeași cotație după o expirare); brațul continuă prospectiv.
- **Convenția finanțării (§5):** `funding.rate` e relativă orară; câmpul `inst21.funding_rel` din registrul M21 e de fapt **absolut** (USD/contract; −0,3108 la BTC = −6,51·10⁻⁶ × 47.754) și nu e folosit în niciun calcul. Rata afișată live între 22:00 și 23:00 UTC = rândul `funding` cu ts 21:00 (BTC, ETH, XRP, DOGE). Scenariile M24 iau rândurile (T, T+6h]; dacă rândul T e rata decontată la T+1h, fereastra e decalată cu o oră. Efectul e mic (≈10⁻⁵/h), dar convenția rămâne marcată „de confirmat” până la un ciclu întreg de decontare observat; nu am schimbat-o fără dovadă. Nicio rată necunoscută nu e tratată ca zero (rândurile lipsă scot scenariul din antrenare).
- **Primul termen M24 (14.12 00:00 UTC):** emis — 22 de bare, 174 de piețe, 3.863 de rânduri de antrenare; maturizare la 06:00+1 h. Verificarea: cod 2, 2 termene înregistrate (unul ratat la pornire), următoarea acțiune: termenul de 06:00 UTC (08:00 EET).
- **A doua livrare** (f2c9a8d422ec): instalată, „merge bine” 13.12 23:51 UTC. CPU raportat (3,4%), ciclul M24 0,07 s; memoria pe Windows fără psutil — corectată în a treia livrare (9f23e65), în testare pe stație.
- **Registrul generațiilor în bani** (față de numerar, 500 USD/sens): G1-DIR 521 de intrări → −2.147,87 USD; G1-EXE 4 intrări → +70,40 USD; G1-ACT, G1-STI, G1-STI-QWEN fără emisii cu sens la 6 h (motiv afișat).
- **Prima reconciliere orară (23:00→00:00 UTC):** blocată cu reziduu +0,0123 USD. Cauza tehnică: fluxurile se luau până la ora rotunjită, iar fotografia se face la :00:xx — corectat (ora reală a fotografiei, a treia livrare). În aceeași fotografie apare o **abatere constantă registru − numerar = −1,054675 USD**: aceasta e diferența de −1,05 USD din M23. Istoria reconcilierilor o localizează: 0,00 la 08:00 UTC pe 13.12, −1,0547 la 10:00 UTC; între ele aplicația a repornit la 09:19 UTC, exact momentul în care UNI #214 a dispărut din pozițiile brokerului. Registrul e complet; numerarul încărcat la repornire e cu 1,05 USD mai mic. Nicio ajustare a soldurilor; raportul zilnic separă acum variația abaterii de reziduu. Cauza exactă a stării încărcate la 09:19 rămâne deschisă (blocaj declarat în manifest).
- **Spread_istoric:** pe 4–6 ore observate, diferența minimă față de cotațiile observate apare la decalaj −1 h pentru BTC/ETH/XRP/SOL și 0 h pentru DOGE: eșantion prea mic pentru o concluzie; verificarea continuă.

## 8. Migrare și revenire

Toate adăugările sunt reversibile: tabela `stop_ev` (DROP TABLE), fișierele din `date/m24/` (ștergere), câmpul `w_cro` adăugat în JSON-ul brațelor fără rol (ignorat de consumatorii vechi). Revenire: supraveghetorul revine automat la versiunea bună anterioară (456c1acc352d, M23) dacă testele sau proba de 10 minute pică; manual, `git revert` pe cele 5 commituri M24. Cercetarea se oprește cu `cercetare_m24 = false`.

## 9. Observat în funcționare (15.12.2026, 00:55 UTC)

- `verificare.cod = 0` — minim tehnic observat: 4 termene, 2 evaluate, 4 amprente de date distincte, fără probleme deschise.
- Progres cohorta m24-r1: 3 termene, 1 poziție maturizată, net −32,13 USD (costuri incluse), 2 abțineri explicite, 1 termen ratat („în afara ferestrei”). `refuz_aleator` și diferența față de uniform: încă nedisponibile (0 zile cu martor).
- Voci (USD pe termenele cu date): ml +4,50; maeștri −0,86; relații −30,36; trend/revenire/rang −32,13; știri −58,20; kronos fără date.
- Agenți: C01-R01 (trend) 3 schimbări de decizie, efect post-CRO −10,03 USD; C01-R02 (revenire) −11,26 USD post-CRO.
- Compensare: brațul „diferență” 3 acțiuni, economie de cost +0,13 USD față de rotația integrală.
- Conturi: 13.12 și 14.12 reconciliate pe componente, dar **blocate** cu reziduu +0,0123 USD și −0,0336 USD (> toleranța 0,01). Soldurile nu se ajustează; abaterea registru–numerar este constantă (−1,0547 USD) pe ambele zile, deci reziduul nu vine din ea. De investigat: rotunjirea hedge-ului deschis la preț live.
- Studiul convenției finanțării (ts T vs rata live la T+1h…T+2h): neexecutat în această verificare.
- Verdict economic: nedovedit (necesită 90 de zile și pragurile din ipoteza_m24.json).
