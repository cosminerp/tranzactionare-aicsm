# Mandatul 18 — ce s-a executat, ce s-a măsurat, ce încă nu se poate demonstra

Bază: `20a4b73` (aceeași cu baza auditată). Totul rulează numai în simulare. Contul principal (de învățare, 10–100 de poziții) a
rămas neschimbat: e martorul de control. Remedierile rulează în portofolii paralele, cu registre separate (`m17_*`, `m18_*`). Au
rămas neatinse cheile, limitele lui Cosmin, capitalul inițial și orice cale spre bani reali.

## 1. Probele auditului — reproduse, apoi remediate

| Caz de control | Înainte (baza 20a4b73) | După (M18) |
|---|---|---|
| Cont paralel „știri”: preț fix, știre pozitivă neschimbată, reevaluare generală contrară | 6 închideri „închisă de reevaluare” + 7 intrări în 7 bare: **−0,32724 USD** | 1 intrare, 1 închidere la orizont: **−0,05454 USD** (cât controlul cu semnale concordante) |
| Verdict cu 35 de închideri câștigătoare și 6 poziții deschise pe minus | „avantaj confirmat: stiri” (închis +1,40, capital −2,44) | „fără verdict” (verdictul se ia pe capitalul la lichidare, pe zile complete) |
| Repetarea apelurilor interne (deschide / închide) | a doua deschidere debitează din nou comisionul; închiderea repetată creează 2 închideri | INSERT ignorat = debit zero; o copie închisă sau înlocuită nu se mai poate închide |
| Contul principal: același LONG, orizont 6 h, 18 h de cotații constante | 3 rotații, registrul **−0,16362** față de −0,05454 pentru un singur LONG | neschimbat (martorul); aceeași probă pe politica `m18`: 1 intrare, continuare fără execuție, **−0,05454** |

Pe datele reale ale stației, auditul rotației contului principal (`audit_m18.rotatii`, toate tranzacțiile închise până la 13.12 07:00):
15 ieșiri urmate de reintrare pe același activ și în același sens, cel mult la bara următoare. Costul plătit doar pentru a ieși și
a reintra a fost **28,12 USD**: 9,43 USD comisioane și 18,68 USD spread + alunecare, pe ambele execuții. Din acestea, 15,46 USD vin
din 8 perechi „timp expirat” → reintrare. Suma nu este economia garantată: păstrarea poziției ar fi purtat în continuare riscul ei.
Comparația corectă se face pe politica `m18` față de `corectat`, pe aceleași bare.

## 2. Ce s-a schimbat în cod

- `politici_m17.py` (versiunea `politici-m18-1`):
  - `deschide` și `inchide` se execută o singură dată (rowcount). `inchide` șterge numai copia activă (politică, simbol, ora intrării);
  - finanțarea se integrează până la stopul din `pas_tick`;
  - `m17_inchise` primește `mid0` / `mid1`, ca să se poată reconstitui costul ambelor execuții;
  - politica **`m18`** folosește aceeași selecție și aceeași mărime ca `corectat`. La orizontul de 6 h, predicția se încheie și se
    arhivează în `m18_predictii`. Poziția continuă fără nicio execuție dacă decizia proaspătă o alege din nou în același sens.
    Vârsta, stopul și riscul nu se resetează, iar limita absolută este `tinere_max_bare`. La inversare, poziția se închide și abia
    bara următoare decide sensul nou. Dacă evaluatorul de ieșire ar închide poziția chiar la intrare, `m18` se abține și
    înregistrează conflictul. După stop, durata maximă sau invalidare, reintrarea în același sens e blocată pe bara curentă și pe
    cea următoare;
  - politica **`stiri`** iese numai la invalidarea știrii: sens schimbat sau valoare sub jumătate din prag. Aceeași știre nu
    redeschide teza pe care a închis-o;
  - martorul **`vol_simplu`** intră pe cele mai volatile 10 piețe, în sensul ultimelor 6 h, cu risc egal;
  - **verdictul** (`verdict_capital`) se calculează pe capitalul la lichidare (`m18_capital`, la fiecare bară):
    - pozițiile LONG se evaluează la bid, iar cele SHORT la ask, cu alunecare și comision de ieșire;
    - intră și finanțarea nedecontată;
    - se folosesc numai zilele UTC complete de la lansarea comună;
    - lacunele se marchează și nu se maschează;
    - testul folosește diferențe zilnice pereche, cu bootstrap pe blocuri centrat sub H0 și Holm pe toate comparațiile cu
      martorii: numerar, M17 înghețat, aleator și volatilitate simplă;
    - criteriul cere și `net_cost_plus50 > 0`;
    - verdictul vechi, pe închideri, a rămas doar informativ.
- `amplitudine_m18.py` folosește modelul de amplitudine din pachet (SHA-256 `cf71174f…`, verificat la încărcare), cu **influență
  zero**. Scorează cele 6 contracte la 00/06/12/18 UTC și refuză seriile incomplete sau nesincronizate. Fiecare scor se maturizează
  după 6 h, iar raportul conține Brier, calibrarea și rezultatele pe grupe.
- `audit_m18.py` măsoară rotația contului principal, cu costurile ambelor execuții.
- `/api/m18` și secțiunea „Progresul economic (M18)” din pagină afișează, pentru fiecare politică:
  - variația capitalului la lichidare;
  - câștigul median și pierderea medie;
  - profit factor și R pe riscul inițial;
  - netul fără cele mai bune 5 tranzacții;
  - reintrările și continuările fără execuție.

  Pe același ecran apar și rotația contului principal și modelul de amplitudine.

## 3. Verificarea independentă a pachetului

- `SHA256SUMS` se potrivește. `verifica_model.py`, `verifica_audit.py` și `studiu_m18.py` au fost reproduse identic: același model
  și aceleași grupe (798 / 466). Brier e 0,1924 pentru model, față de 0,2073 pentru rata constantă.
- Am verificat dacă rezultatul persistă după controlul pe simbol. În fiecare simbol, sfertul de sus după model a depășit 39 pb mai
  des decât sfertul de sus după volatilitatea pe 24 h: +4,7 puncte procentuale în medie, pe toate cele 6 simboluri. Brier-ul
  modelului, 0,1924, e sub rata constantă pe simbol calculată în eșantion, 0,2036.
- Concluzia: avantajul de **amplitudine** există pe aceste 6 contracte și persistă după controlul pe simbol. Avantajul de
  **direcție** nu este demonstrat: intrarea mecanică în sensul ultimelor 6 h dă −32,88 pb după cost.

## 4. Ce NU s-a făcut încă și de ce

- Colectarea incrementală Kraken Futures (mark, tranzacții, bid/ask, adâncime, finanțare) și preantrenarea istorică pentru
  `model_economic`: neîncepute. Necesită descărcări de la furnizor, care trec prin stație.
- Chronos-2 și evaluarea Kronos cu și fără: neîncepute. GPU-ul a fost verificat (vezi raportul stației).
- Alocarea proporțională cu avantajul conservator, pragul dependent de sumă la suplimentări, ordinele pasive cu coadă și acoperirea
  BTC în conturi paralele: neimplementate în acest pas. Ordinea mandatului pune întâi execuția și verdictul.
- Etichetarea la ieșire (semnal greșit / mișcare prea mică / costuri / profit cedat): neimplementată.
- Niciun rezultat economic nu e încă demonstrat. Verdictul cere cel puțin 7 zile complete comune, iar promovarea spre bani reali
  păstrează minimul de 90 de zile și 620 de tranzacții. Nicio promovare nu este automată.

## 5. Revenire

Fiecare pas e un commit separat. Pentru revenire se folosește `git revert <commit>`; supraveghetorul reinstalează versiunea
anterioară după teste. Tabelele `m18_*` și coloanele noi `mid0` / `mid1` sunt aditive: versiunea veche le ignoră. Nu se șterge
nimic din registre.

## 6. Remedieri după instalare (13.12)

- **Bucla motorului** nu mai poate muri la o excepție. La 11:58, după o eroare „database is locked”, o a doua excepție apărută
  chiar în tratarea ei a oprit firul. Acum fiecare cădere se scrie în jurnal cu stiva completă, iar bucla repornește după 5 s.
- **Cauza lacătului:** primul stop dintre bare a încercat să scrie în tabelele și coloanele M18 înainte ca baza să fie adusă la
  zi. DELETE-ul a reușit, INSERT-ul a eșuat, iar tranzacția a rămas deschisă. `pas_tick` aduce acum baza la zi înainte de orice
  scriere, iar `pas` și `pas_tick` anulează scrierea începută la orice eroare.
- **Supraveghetorul** (`run.py`) respinge o versiune dacă în proba de 10 minute apar cel puțin 5 erori „database is locked” sau o
  cădere a buclei. Regula se aplică abia după următoarea pornire a supraveghetorului, pentru că `run.py` e procesul-părinte.
