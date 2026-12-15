# Audit 15.12.2026 — învățarea M26, registrul economic, mărimea M15: corecții și dovezi

Ramura de lucru: `audit/invatare`, pornită din referința auditului `6256917`. Nimic nu e instalat în aplicația de pe stație; nu
s-a făcut merge în `main`. Probele de pe Windows au rulat pe copii izolate (`D:\AITrading_lucru\auditbench`, `auditsuita`), cu date
temporare, prin coada de lucrări — fără atingerea aplicației, a contului, a setărilor sau a supraveghetorului.

Stări folosite: **implementat** (cod în ramură) · **testat local** (Linux, Python 3.13 / SQLite 3.53) · **verificat pe stație**
(Windows 11, Python 3.12.10, SQLite 3.49.1, 12 procesoare logice; copie izolată) · **instalat** (nu, la nicio corecție) ·
**validat prospectiv** (nu: cere date viitoare).

## Reproducere (înainte de corecții, pe 6256917)

`instrumente/audit/probe_tai.py` (proba din pachet, adaptată numai la API-urile redenumite):

| Probă | Înainte | După (local și pe stație) |
|---|---|---|
| mărime M15, aceleași 120 de închideri, 6 zile | 1,5 → 8 | 1 (istoricul nu e dovadă nouă) |
| vârf 100 → 110 → 104 în 40 s | vârf 100, k 1,5 | vârf 110, frână corectă |
| închidere „viitoare” la replay | citită (121/120) | exclusă |
| 5 zile comune, 0 minute comune | t = 38,18 | „date comune insuficiente” |
| specialist în observator | evaluat [+1, −1], aplicat [−1, −1] | refuzat (paritate) |
| repornire cu 2 intrări confirmate | 0 urmărite, 0 rezultate | 2 urmărite, 2 rezultate |
| termen amânat, apoi p99 0,05 s | „termen deja rulat” | rulat la reîncercare, aceeași limită a datelor |
| 40 de zile fără date | 13 mutații arhivate, 0 propuneri | 0 arhivate, 10 propuneri |
| retenție 100 zile / 1.000 poziții | 30/300, apoi 21/210 | 100/1.000 și după curățare |
| etichete disponibile la termen +600 s | incluse | 0 |
| registrul CFO pe conexiune `mode=ro` | 8 instrucțiuni CREATE (eșec cu SQLite 3.55) | 0 scrieri |

## Corecții (fișier → schimbare → test)

**§1 Păstrarea rezultatelor** — `registru_m26.py` (nou): registru economic durabil, append-only (trigger), import repetabil cu
numărare + amprentă sha256, `import_log`; `observator_m26.Partitii.sterge_vechi` șterge o partiție brută numai după import verificat,
altfel o păstrează și semnalează; `raport_m26.economic` citește registrul ∪ partițiile (toată istoria; `economic_30z` = raportul scurt),
incertele excluse din verdict și numărate pe cauze, finanțarea separată (decontată / anunțată / lipsă), stări distincte
„date insuficiente” / „evaluat” / verdict, evaluarea protocolului (martori, cost +50 %, fără cele mai bune 5 zile, Holm).
Repornire: tabela `econ_viu` persistă emiterea și intrarea; reluarea păstrează id-urile și orele; intrare pierdută (> 30 s) sau ieșire
târzie (> 300 s) → incert, fără preț inventat. Spațiu < 2 GiB → cercetarea grea oprită și semnalată. Defect găsit pe parcurs: o
partiție veche se închidea chiar la deschidere (scrierea reviziilor pe zile vechi eșua) — reparat.
Teste: `tests/test_audit_m26.py` (100 de zile, import dublu, praguri 89/90 zile și 619/620 poziții, trecere 2026 → 2027, partiție
nevalidabilă, repornire înainte/după intrare și înainte de decontare, reconciliere unică).

**§2 Cronologie și selecție** — `generatii_m26.py`: `_citeste(..., limita)` cere `label_end ≤ limita`, `label_available_at ≤ limita`
și `emis_la ≤ limita` pentru antrenare, notare și specialiști (fișele numai după maturizarea orizontului); versiunile au `limita_info`,
`calc_start`, `calc_end`, `publicat_la` (migrare prin coloane noi); notarea prospectivă numai pentru prognoze emise după publicare;
ceas injectabil; înghețatul nu e retrodatat. Perechile: intersecția exactă de minute cu aceeași mască (`scor.masca`), zile cu ≥ 6 h
comune, excluse publicate; dispersie zero → fără test. `_p_unilateral` = Student exact (SciPy); Holm monoton. Specialistul pe segment
nu se promovează și observatorul îl refuză până la paritate. Istoricul vechi e marcat „pre-audit”, nerecalculat.

**§3 Mărimea M15** — `marime_ai.py` v2: o creștere cere un bloc nou de ≥ 100 de tranzacții închise după creșterea precedentă;
numai poziții M15 (`m15_intentii`) cu riscul inițial imuabil și cantitate neschimbată; `exit_ts ≤ acum`; dubluri, restart, schimbarea
zilei nu creează dovadă; vârful la fiecare apel, persistat; stare veche/coruptă → bază. `/api/marime_ai` arată factorul aplicat,
sursa, vechimea, blocul nou și motivul; cardul „Învățare” îl arată numai în simulare. Test: `tests/test_marime_ai.py`.

**§3B Registrul CFO** — `company/finance.py`: `registru()` și `verifica()` fără DDL; schemă lipsă → „date indisponibile” cu motiv.
Test cu trasare SQL: `tests/test_audit_finance_citire.py`.

**§4 Învățare care se reia** — termen amânat: stare persistentă pe etapă (`etapa`), pauză progresivă, maximum 6 încercări, apoi
rulare fără antrenare; companie consumă termenul numai după rulare. Fără date: nașterile se amână cu motiv; candidații neantrenați
devin `fara_date` (nu rezultat negativ) și ipoteza rămâne disponibilă. Bugete separate: 8 concurenți + 3 martori. CPU atribuit
pe fir (`thread_time`), timp monoton.

**§5 Resurse** — lotul unei ferestre se citește o dată pe termen; antrenarea în 1/2/4 lucrători, scriere deterministă, buget
comun de fire BLAS; lucrătorii se aleg după latența observatorului (4 sub 0,8 s, 2 sub 0,9 s, apoi 1; amânare peste 1 s).
Măsurare: `instrumente/audit/benchmark_antrenare.py`.

| Lot (195 piețe, 4 configurații, 3 repetări intercalate, mediane) | Serial înainte | 1 lucrător | 2 lucrători | 4 lucrători | Modele identice |
|---|---|---|---|---|---|
| Stație, 7 zile, 390.780 exemple | 31,16 s | 28,36 s | 19,59 s (−37 %) | 15,74 s (−49,5 %) | da |
| Stație, 12 h, 28.080 exemple | 1,61 s | 1,44 s | 1,27 s | 1,12 s (−30 %) | da |
| Local (2 procesoare), 12 h | 0,77 s | 0,78 s | 0,55 s (−28 %) | — | da |

Observatorul pe stație: p99 al pasului ≈ 0,51 s și CPU sistem 2,3 % în repaus; 0,52 s și 19,8 % în timpul măsurării (fără secunde
ratate noi: 263 în ambele citiri).

**§6 Interfață** — cardul „Învățare” în Ansamblu: ultima generație și ce a antrenat, următorul termen și de ce așteaptă,
concurenți/martori, factorul M15 (simulare).

## Ce nu s-a făcut (neverificat / rămas)

- Instalarea pe stație: neactivată (mandatul o interzice fără acordul proprietarului).
- Coada de cercetare istorică (§4 ultimul punct) și comparația CPU/GPU pe Quadro M4000 (§5): neimplementate.
- Alertele în curs și ferestrele de etichetare după o întrerupere lungă: neverificate separat.

## Suita completă (verificat pe stație, copii izolate, 4 procese simultane)

| Copie | Scripturi | Trecute | Durată |
|---|---|---|---|
| înainte (codul instalat) | 263 | 263 | 867 s |
| după (codul instalat + ramura audit) | 265 | 265 | 836 s |

Cele două scripturi noi: `test_audit_m26.py`, `test_audit_finance_citire.py` (`test_marime_ai.py` rescris). Pe stație SQLite 3.49.1
nu reproduce eșecul `test_radar_17/19` din auditul Linux (SQLite 3.55); testul cu trasare SQL dovedește că pe calea de citire nu mai
există nicio scriere, indiferent de versiune. `test_comp_08` trece pe stație (spațiu liber suficient; rezerva de 20 GiB neschimbată).
Probele după corecții (`instrumente/audit/probe_tai.py`) rulate pe stație: toate scenariile au rezultatul corect din tabelul de sus.
