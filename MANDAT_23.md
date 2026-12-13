# Mandatul 23 — mecanismele pierderilor sistematice, refuzul tranzacțiilor neprofitabile

Exclusiv simulare. Nicio cheie, niciun broker real, nicio schimbare a setărilor sau limitelor proprietarului, LIVE închis.
Bază de audit: 8ecb04d (instalat pe stație, „merge bine”, 13.12 20:36 UTC). Pachetul M23: toate sumele SHA256 verificate.

## 1. Reproduceri independente (înainte)

| Probă | Rezultat pe 8ecb04d | Identic cu pachetul |
|---|---|---|
| `probe23.py` | panoul: 3 exerciții / 0 peste prag; tipul real: 2 avantaj + 1 învățare impusă; o tranzacție străină mută „P&L M15” de la −1,11 la +8,75; M15 adevărat −1,128615; radarul scoate A din univers când randamentul lui la 6 h e 0 | da (JSON identic) |
| `proba_referinta23.py` | referința iese din conturi și din eligibilitate de la al 4-lea model | da |
| `impuls23.py` | rotație −2.507,11 · diferență −2.087,16 · bandă −1.795,38 USD | da (JSON identic) |

## 2. Diagnosticul pe baza noastră (`diagnostic23.py`, copie prin API-ul de backup SQLite, cu WAL)

Copie: 1,06 GB în 17,4 s, momentul de sfârșit 1797193738417 (13.12 20:28 UTC). Registru complet pe toate episoadele închise.

| Fereastră | Episoade M15 închise | Net M15 (registru) | Profit factor | În afara M15 |
|---|---:|---:|---:|---:|
| 24 h | 195 | −42,70 USD | 0,36 | — |
| 72 h | 201 | −42,70 USD | 0,36 | 28 tranzacții, −118,00 USD |
| de la activarea profilului (34 h) | 201 | −42,70 USD | 0,36 | 3 tranzacții, −16,36 USD |

Pe tip (72 h, registru): avantaj 7 → −3,74 · explorare 181 → −37,44 · învățare impusă 13 → −1,52 USD.
Pe estimare: E_net negativ 194 episoade → −38,96 USD (91% din pierdere); E_net pozitiv 7 → −3,74.
Reintrări ≤ 60 s după stop: 60 episoade → +0,99 USD (fără dovezi că reintrarea în sine pierde); restul: 141 → −43,69.
Acoperirea BTC (fără trade_id, separat): −22,82 USD în 72 h (comisioane −17,85, rezultat −5,01, finanțare +0,04).

**Contaminarea panoului confirmată pe stație:** `SUM(trades.pnl)` pe 72 h = −161,23 USD (panoul arăta −160,94); M15 din tabel −33,20; M15 din registru −42,70.

**UNI #214:** deschisă 13.12 05:30 UTC (explorare, E_net −16,9 pb, versiunea m17-portofoliu-1), finanțată orar până la 09:00 UTC, apoi absentă din pozițiile brokerului (`simulare.json`), cu rândul din `trades` rămas deschis și fără ieșire în registru: poziție orfană. Registrul = numerarul (reconcilierea trece), deci orfana nu se vedea în controale.

**Diferența de −1,05 USD:** nu apare în copia noastră (registrul nu are fluxuri cu trade_id inexistent; zero episoade cu registru incomplet). Rămâne de verificat pe extrasul folosit în pachet; nu s-a făcut nicio corecție pentru ea.

## 3. Corecții integrate (după)

| Constatare | Corecție | Verificare |
|---|---|---|
| Etichetele M15 (P0.2) | radarul ia tipul din `m15_intentii` prin trade_id (simbol și sens verificate); E_net se salvează nerotunjit cu descompunerea (mișcare / taxe+alunecare / spread / finanțare) în `m23_enet` | `test_m23`: avantajul apare „peste prag”, E_net 12,345678 salvat exact |
| Contaminarea `sume_mici` (P0.3) | numai episoadele M15 legate prin trade_id, sume din registru (inclusiv reduceri parțiale), tranzacțiile străine separat, media net/risc inițial pe episod, marja pe levierul efectiv al poziției; stări separate: abținere / fără execuție / date insuficiente / complet; fără registru complet nu se dă rezultat final | `test_m22_panou`: străina +9,87 nu mai mută cifra M15 (−0,628615) |
| Supraveghere (P0.4) | indicator ușor la fiecare ciclu: ultima cotație, ultimul termen, versiunea fluxului, referința; stări „învechit” / „neconfirmat” / „ok”; un termen onorat fără predicții și fără abțineri explicite nu e succes | `test_m23` |
| Referința M21 (P0.5) | `referinta23.patch` integrat: referința + ultimele 3 cohorte, verificare la pornire; concurenții retrași își termină pozițiile și decontarea independent de eligibilitate (bug găsit și reparat: înainte rămâneau deschise) | `test_m23` (strict 5/5, poziție retrasă închisă la scadență) |
| Orfane (P0.1/P0.6) | detecție la fiecare bară; compensare justificată (închidere la închiderea orară din momentul dispariției, brut și comision în registru, numerar ajustat egal); fără preț → rămâne nereconciliată și blochează intrările economice noi; ieșirile nu se amână | `test_m23` |
| Selecția radarului (§4.1) | universul se fixează din ce se știa la decizie; randamentul zero rămâne zero, rezultatul absent rămâne în univers; amprentă SHA a selecției înainte de rezultate | `test_m23`: amprentă identică la rezultat schimbat / zero / șters / nul |
| Reintrarea după stop (P1) | `stop23.patch` integrat ca braț opt-in `m23_stop_semnal_nou` (implicit oprit) | 5 refuzuri, 5 admiteri, alt activ admis, 11 tranzacții, teză nouă |
| Regulile CRO din 13.12 | devin braț opt-in `m23_cro` (implicit oprit): pragurile fuseseră alese pe captura zilei, iar intervalul impulsului include zero — M23 interzice alegerea automată a impulsului pe baza capturii | `test_cro_m22` (pornite: 7/7; implicit: niciun refuz CRO) |

## 4. Poate AI-ul să refuze tranzacțiile neprofitabile? (§4.4, `instrumente/m23/experiment_refuz23.py`)

Aceleași 814 intrări candidate (impulsul 6 h, 1 LONG + 1 SHORT pe termen, 407 termene, 1.09–12.12), selecție înghețată (SHA 8a1f591854cd4327) înainte de rezultate.

| Braț | Net USD | Interval zilnic 95% |
|---|---:|---|
| Numerar | 0,00 | — |
| A — execută tot | −2.507,11 (brut −91,99, costuri 2.403,87) | [−32,61; −16,27] |
| B — refuz calibrat walk-forward (prag 0 fixat dinainte) | −608,62 (675 refuzate, 139 executate) | [−10,74; −1,85] |
| C — refuz aleator, același număr pe latură și zi (1000 trageri) | medie −495,03 [−889,88; −101,99] | — |
| Martor expunere egală, sens aleator | −2.444,78 | — |

**Verdict: nedovedit.** B pierde de 4 ori mai puțin decât A, dar numai pentru că tranzacționează mai puțin: refuzul aleator cu același număr face la fel (B la percentila 29 din trageri). Brutul impulsului e practic zero; costurile sunt mecanismul pierderii sistematice. Nicio activare; numerarul rămâne alegerea contului economic până când un braț bate atât numerarul, cât și refuzul aleator, pe 90 de zile / 620 de poziții mature.

## 5. HYPE, LTC, XAU — de unde vine estimarea negativă

Din motivele salvate (E_net, spread) și costul fix dus-întors al motorului (2 × 0,05% comision + 2 × 0,03% alunecare = 16 pb):
XAU SHORT E_net −18,5 pb, spread 2,9 → mișcare + finanțare ≈ +0,4 pb; LTC SHORT E_net −11,8, spread 7,4 → ≈ +11,6 pb;
HYPE SHORT E_net −9,0, spread 3,4 → ≈ +10,4 pb. Estimarea e negativă din cauza costurilor (16 pb + spread), nu a mișcării prognozate.
De la această versiune descompunerea exactă se salvează pe fiecare intrare (`m23_enet`).

## 6. Validare tehnică vs economică

Tehnic: toate cele 244 de teste trec local; pe stație supraveghetorul rulează suita completă înainte de instalare.
Economic: nicio strategie nu are avantaj după costuri dovedit; contul M15 pierde −0,21 USD pe episod, 91% din pierdere vine din exercițiile cu E_net negativ (păstrate prin mandat: laboratorul de 10–100 de exerciții în limitele existente). Nu se declară profitabilitate.

## 7. Revenire

Supraveghetorul păstrează versiunea bună anterioară (8ecb04d / fcaa4758492a) și revine automat dacă noua versiune pică testele sau proba de 10 minute. Manual: `git revert` pe commiturile M23. Brațele noi sunt implicit oprite (`m23_cro`, `m23_stop_semnal_nou`); tabela `m23_enet` e doar adăugată.
