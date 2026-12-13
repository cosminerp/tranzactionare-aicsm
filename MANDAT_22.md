# Mandatul 22 — implementare (13.12.2026)

Exclusiv simulare: niciun ban real, nicio cheie nouă, niciun levier modificat, nicio protecție dezactivată, nicio resetare, nicio predicție modificată retroactiv. Laboratorul (10–100 de exerciții) rămâne în limitele lui. Datele și istoricul sunt intacte: tabelele vechi nu se șterg, iar `cont.db` (M21, gol) rămâne pe loc.

## 0. Baza și reproducerea
- **Baza auditului este c7e69bb.** Lucrul pornește de la bbcfa4e, care conținea deja o primă corecție a buclei, găsită pe stație la 18:00 UTC.
- **Toate scripturile pachetului rulează identic pe c7e69bb** (`OPENBLAS_NUM_THREADS=1`): `proba_ceas22`, `probe_cont22`, `reluare_cont_m21`, `scoruri22`, `experiment22`, `test_experiment22`, `punte22`, `panou22` + `verifica_panou22.js`. `git apply --check reparatie_ceas22.patch` trece pe c7e69bb.
- **Defecte reproduse independent:**
  - **Ceasul:** la prima oră 01 UTC, cu 0 și 30 s durată suplimentară, bucla trece doar prin orele impare și ratează toate ferestrele 00/06/12/18. Comportamentul e identic cu `ceas_inainte.json`.
  - **Contul:**
    - cotația întârziată lasă poziția deschisă la +151 s;
    - finanțarea lipsă apare ca „deja executat”, cost 0, variație „definitivă” −3,00;
    - două cohorte opuse: contul ia prima după hash, iar API-ul folosește `total_logit_economic@xxxxxx` în timp ce panoul caută cheia simplă.
    
    Toate erau prezente și pe bbcfa4e.
  - **Reluarea:** 3.816,67 / 3.551,69 USD (omite ultima fereastră și traversează 30 octombrie).

## 1. Programare (commit dca4208)
- **Termene orare absolute.** Bucla așteaptă în felii de cel mult 30 s, recitind ceasul sincronizat cu Kraken, așa că suspendarea Windows și salturile de ceas în ambele sensuri sunt observate.
- **Fereastra de emitere de 60 s și toleranța de cotație de 120 s** sunt păstrate.
- **Repornirea în fereastră** (până la +45 s) încă onorează termenul curent.
- **Un termen depășit nu e rulat retroactiv.** Fiecare oră sărită apare în jurnal ca „ratat”, cu motivul, iar predicțiile eligibile devin `lipsa21`.
- **Între ore:** instantanee la cel mult 5 minute, oprite cu 90 s înaintea orei. Ultimul instantaneu nu mai poate împinge bucla peste ora fixă.
- **Jurnalul `termen21`** (doar adăugare, SHA) are un rând pe oră UTC: programat, început, final, durata pe etape, decalajul ceasului, cohortele eligibile, emise, ratate, starea și motivul.
- **Supraveghetorul independent** rulează în firul motorului, nu în cel al emitentului, la fiecare minut. Dă alertă dacă un termen 00/06/12/18 lipsește la +5 minute sau dacă nicio oră nu a fost onorată în 75 de minute. Publică următorul termen, ultimul termen onorat și ratările pe 72 h în `supraveghere_m21.json` și în panou.
- **Antrenarea** (prima cohortă și provocatorul săptămânal) rulează într-un fir separat, deci emiterea și cotațiile nu mai așteaptă după ea.
- **Amprenta întregului flux de predicție** (`sha_flux`: trăsături + model + emitere + registru + colector) se salvează pe cohortă. O cohortă cu alt cod sau alte variabile nu mai emite și nu e reutilizată.
- **Test `test_m22_ceas.py`:**
  - proba auditului (6/6);
  - toate cele 24 de ore de pornire × 72 h, cu întârzieri fluctuante;
  - suspendare de 3 h (3 ore „ratate”, zero cicluri retroactive);
  - ceas care sare înapoi (zero dubluri);
  - repornire la +20 s (onorat) și la +55 s (neîncercat);
  - rețea blocată 2 h;
  - câmpurile jurnalului;
  - supraveghetorul.
  
  `proba_ceas22.py --strict` trece pe noul cod.

## 2. Contabilitate (commit e1a0710)
- **Scadența e stocată pe poziție și simbol.** O poziție nereconfirmată se închide **exact o dată** la prima cotație validă de după scadență, oricât de târziu, și se păstrează cotația reală a ieșirii. Nu se deschide nimic retroactiv. Costul acestor ieșiri apare separat în raport.
- **Coadă persistentă de reîncercări:** termenele de 24 h neexecutate se reiau până la emitere + 120 s, apoi se execută cu ce există.
- **Execuția e separată de decontare.** Fiecare segment de cantitate are început și final, iar decontarea orară folosește rata relativă a orei × prețul mark de referință al **acelei ore**, nu prețul final.
  - Grila e verificată exact: o oră pe fiecare oră fixă, fără dubluri, iar LONG plătește rata pozitivă.
  - Orele nedecontate lasă contul „provizoriu” și se reiau chiar după închiderea cantității.
  - Aceeași convenție e folosită în registru, cont și reluare.
- **Evaluarea la lichidare** folosește ultima cotație a fiecărui activ și e marcată „proaspătă” doar dacă toate cotațiile au cel mult 10 minute.
- **Cohorte:**
  - Fiecare cohortă are contul ei (`cont_<ID>.db`).
  - Referința e declarată explicit prin ID complet (`referinta_m21.json`), cu reguli versionate R1/R2 și istoric. Nicio alegere după hash, după ultimul model afișat sau după rezultat.
  - Lipsurile se numără per cohortă, iar metricile prospective au cheie simplă pentru cohorta cerută.
- **Reconcilierea:**
  - capital inițial + realizat + latent − comisioane − alunecare − finanțare decontată − costul ieșirii ipotetice = capital la lichidare;
  - spreadul e deja în bid/ask, așa că apare informativ și nu se scade a doua oară;
  - `latent_usd` nu mai e `None`.
- **Variante pe același flux de semnale:**
  - rotație;
  - diferență;
  - beneficiu marginal (v_long, v_short, cost și banda cunoscute la decizie);
  - **2/3 din limită** (martorul);
  - **rang** (ipoteza §5.3).
- **Teste:** `test_m22_cont.py` (24) acoperă reproducerile transformate în regresii, inclusiv după repornire. `test_m21_flux.py` a fost adaptat.

## 3. Reluarea (exploratorie, refăcută)
`instrumente/reluare_cont_m21.py` folosește un calendar complet. 30 octombrie lipsește din cohortă și e raportat: pozițiile expiră și se închid, nu se prelungesc. Ultima fereastră se închide la cotația de la +24 h. Reluarea scoate și o reconciliere pe tranzacție (`--reconciliere`).

| Variantă (101 ferestre complete) | Înainte (M21) | După (M22) | Pachetul M22 |
|---|---:|---:|---:|
| Rotație | 3.551,69 | **3.818,56** | 3.818,56 |
| Diferență | 3.816,67 | **4.083,54** | 4.083,54 |
| 2/3 din limită | — | **2.722,22** | 2.722,22 (egal) |
| Rang după scor | — | **2.850,95** | 2.850,95 (favorit) |
| Marginal (bandă inițială 8 pb) | = diferență, fără funcție | 4.083,54; 132 de refuzuri, 0 păstrări | — |

- **Diferența dintre înainte și după e o schimbare a măsurării, nu o îmbunătățire a prognozelor.** Puntea pachetului o explică: +222,76 eliminarea expunerii din 30 octombrie, +46,14 ultima fereastră, −0,22 costurile ieșirilor, −1,81 finanțarea.
- **Varianta marginală** nu a găsit nicio abținere cu valoarea păstrării peste bandă: valorile v_long/v_short la abțineri sunt negative. Funcția ei e verificată separat, pe cazuri de păstrare și de refuz.

## 4. Experimente (commit 27c9d75)
- **§5.1 Sumele mici** (`sume_mici_m22.py`, `/api/m22/sume_mici`):
  - semnalele limitate de lot, buget, corelație, prag, orizont, cost, lipsa avantajului și poziție existentă, din refuzurile pe care M15 le scrie deja la fiecare rulare;
  - riscul la stop, expunerea nominală, marja și P&L-ul, separate;
  - confirmarea că profilul M15 e efectiv activ (setare + rulări recente).
  
  Mizele nu sunt multiplicate.
- **§5.2 Durata** (`durata_m22.py`, tabelul `durata22`). La maturizarea fiecărei predicții economice de 24 h, inclusiv abținerile, se calculează:
  - ieșirea la +6 h față de cea la 24 h;
  - traiectoria orară, excursia favorabilă și adversă;
  - profitul cedat, costul ieșirii și oportunitatea ratată.
  
  Martorul fără intervenție e contul de referință.
- **§5.3 Conturile „doua_treimi” și „rang”** rulează prospectiv pe același flux, cu aceleași limite. Ipoteza e preînregistrată: în reluare, +128,73 USD, cu interval −0,33…+3,05 pe zi, care include zero. Nimic nu e validat.
- **§5.4 Învățarea după intrare** (tabelul `post22`):
  - La prima oră după intrare + 6 h (cel mult +8 h, fără retrodatare) se salvează, înaintea rezultatului, informațiile cunoscute atunci: direcția, volatilitatea, beta, mișcarea BTC, amplitudinea reziduală, spreadul și rezultatul latent.
  - Știrile cu ora recepției nu sunt încă disponibile în registrul M21; sunt marcate ca atare.
  - Ținta: valoarea păstrării până la termen față de lichidarea la +6 h, după costurile încă evitabile, fără a dubla comisionul de deschidere.
  - Modelul ridge e antrenat săptămânal, numai pe rezultate mature (cel puțin 200). Recomandările sunt **observaționale**: nu adaugă la pierzătoare, nu relaxează stopul și nu acționează conturile.

## 5. Interfață (commit ab75fb2)
- **Panoul M21** arată, pe variantă:
  - capitalul la lichidare, variația, realizat / latent;
  - comisioane + alunecare, finanțarea decontată (marcată „provizoriu” când e cazul), costul ieșirii ipotetice;
  - scăderea maximă în perioadă și la evaluare.
  
  Sunt afișate și cohorta de referință care conduce contul (ID complet) și programul: următorul termen, ultimul termen onorat, ratările, alertele, plus jurnalul termenelor.
- **Pagina `/static/m22.html`** e funcționalitatea din `Electric_Wall_TAI_22.html`, legată la sursele locale:
  - istoricul (reluarea pachetului);
  - simularea prospectivă (`/api/m22/episoade`, numai din registru);
  - exercițiile (laboratorul M15).
  
  Clic pe o poziție deschide evoluția orară, procentul din poziție și din cont. Publicarea zilnică automată arată ferestrele onorate și, separat, direcția, selecția, durata, dimensionarea și economiile de execuție.
- **Teste:** `test_m22_panou.py` + `verifica_panou_m22.js` (DOM simulat: 287 de poziții, 3.818,56 / −354,21 / 185,18 USD, 57 / 51, tab-urile).

## Ipoteze respinse (date istorice, exploratorii; niciuna activată)
| Politică | Față de referința 24 h |
|---|---:|
| Modelul de continuare din pachet | −508,43 USD, scădere mai mare (10,79%) |
| Reducere la jumătate când e pe minus la 6 h | −775,73 USD (IC pe zi −13,15…−2,39) |
| Ordine inversă a scorurilor | −187,29 USD față de ponderile egale |
| Ieșire la 6 h | −3.898,37 USD (fără cele mai bune 5 zile: −931,69) |

SHORT permanent (+5.000,58 USD) are altă expunere și alt risc (scădere de 20,19%). E control descriptiv, nu strategie de adoptat.

## Validare (neschimbată, fără promovare)
- Cel puțin 90 de zile distincte și 620 de poziții mature pe politica evaluată.
- Blocuri zilnice, Holm, cost +50%, zile extreme, regimuri de piață și scăderea capitalului.
- Intervalul avantajului net trebuie să excludă zero după corecții și să reziste fără cele mai bune 5 zile.
- Până atunci, politica de referință nu se schimbă. Nicio activare LIVE.

## Revenire
- Supraveghetorul revine singur dacă testele sau proba de 10 minute eșuează.
- Manual: `git revert ab75fb2 27c9d75 e1a0710 dca4208`.
- Fișierele din `date/m21/` (registru, conturi, jurnal) sunt doar-adăugare și nu sunt citite de motorul de ordine.
