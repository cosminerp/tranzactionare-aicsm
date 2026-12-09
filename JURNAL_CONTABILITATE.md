# Jurnal contabilitate și control — [CONT] (sarcina de la :47)

Culoarul: registrul contabil, reconcilierea, situația P&L, testarea controalelor, schema datelor, cazurile de regresie ale simulatorului.
Ordinea din PLAN_CERCETARE.md: P0.1 → P0.2 → P0.4 → P0.6, apoi cazurile de regresie din protocol (secțiunea D).

## Rularea 1 — 8.12, 08:47 (ora României)

Prima rulare a culoarului (la 07:47 folderul nu era conectat; reluată după ce Cosmin a dat acces).

**Studiu (copia memorie.db + WAL, simulare.json din 8.12):**
- 5 tranzacții în total, toate SHORT, deschise pe 6.12 seara și închise pe 7.12 (2 stop-loss, 3 timp expirat). Σ `trades.pnl` = -99,94 USD.
- Numerar 9.894,276843 USD. 10.000 + Σ pnl = 9.900,06, deci abatere -5,7832 USD (cu P&L nerotunjit).
- Explicația, refăcută independent din date:
  - comisioanele de intrare = Σ entry × size × 0,0005 = 4,1589 USD (corect și la adăugări, pentru că `entry` e media ponderată);
  - fundingul = Σ pe bare b din (intrare, ieșire]: side × size × închiderea barei care se termină la b × rata cu eticheta b = 1,6268 USD.
  - Rest: -0,0000 USD. Varianta cu închiderea barei următoare (ts ≤ b) dădea 1,6305 (rest 0,0037): motorul folosea ultimul preț cunoscut la b.
- `acoperire` e gol (acoperirea a fost adăugată după cele 5 tranzacții); `simulare.json` nu are încă cheia `acoperire`.
- Nicio tranzacție din 7.12 dimineața (0 în ultimele 24 h, vezi [AI] 05:25).

**Schimbarea:** registrul append-only + reconcilierea pe bară + reconstituirea istoricului (vezi AUDIT 08:52).
- Cifra: abatere -5,78 → -0,0000 USD.
- Deficiență găsită și reparată: `apply_funding` nu persista numerarul → fundingul se pierdea la repornire.
- Deficiență notată, nereparată: `trades.pnl` exclude comisionul de intrare, deci „P&L total” din panou (-99,94) e cu 4,16 mai bun decât realitatea (-105,72 = 9.894,28 - 10.000). Se rezolvă în situația P&L (P0.2), din registru.
- Încercare: niciuna respinsă; skill folosit: finance:reconciliation (clasificare: diferență de timp / ajustare / de investigat → `diferenta_neexplicata`).

**De verificat la rularea 2:**
1. În `date\supraveghetor.json`: actualizarea instalată sau respinsă.
2. În `log`: rândul „Registrul contabil reconstituit din istoric: 5 tranzacții, 21 rânduri, funding pe 57 bare; numerar neexplicat -0.0000 USD”.
3. Tabelul `reconciliere`: un rând pe bară, toate `ok=1`.
4. Dacă abaterea crește de la o bară la alta, de comparat `jurnal_contabil` cu simulare.json, pe tip.

**Următorul pas (P0.2):** situația P&L pe zi/săptămână din registru (brut la mid, comisioane, spread + alunecare, funding, acoperire, net; LONG/SHORT; beta × BTC față de selecție), plus un card mic în panou. Pentru spread + alunecare trebuie salvat și prețul mid la intrare/ieșire (acum `trades.entry` e deja prețul de execuție).

## Rularea 2 — 8.12, 14:47 (ora României)

(Rulările de la 09:47–13:47 nu au avut loc: folderul nu era conectat; acces cerut și primit la 14:47.)

**Verificarea rulării 1:** instalată 06:57:34 UTC (d5a9a86105dc), „merge bine” 07:07:36. Log: „Registrul contabil reconstituit din istoric: 5 tranzacții, 21 rânduri, funding pe 57 bare; numerar neexplicat -0.0000 USD”. `reconciliere`: 6 bare (06:00–11:00 UTC), 6/6 `ok=1`, abatere -1,8e-12 USD. Producția nu a mai tranzacționat din 7.12 09:00 UTC (0 poziții), deci abaterea nu avea cum să crească.

**Studiu (copia memorie.db + WAL de la 12:49 UTC):** cele 5 tranzacții SHORT din 6–7.12, descompuse după protocol („Cum verifici dacă există alfa”):

| # | Piață | β BTC (336 h) | BTC în timpul poziției | Brut la mijloc | Factor | Selecție | Spread+alun. (estimat) | Comisioane | Funding | Net |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | SPX | 0,95 | +1,76% | -50,12 | -23,27 | -26,85 | -4,94 | -1,42 | -0,94 | -57,42 |
| 2 | COINX | 0,75 | +2,54% | -49,60 | -35,35 | -14,25 | -2,48 | -1,89 | +0,16 | -53,80 |
| 3 | NVDAX | 0,59 | +2,54% | +59,48 | -31,29 | +90,77 | -2,44 | -2,06 | -0,08 | +54,89 |
| 4 | CRCLX | 0,81 | +2,54% | -28,45 | -38,47 | +10,02 | -1,97 | -1,88 | -0,74 | -33,03 |
| 5 | BCH | 0,82 | +3,85% | -13,93 | -34,99 | +21,06 | -1,29 | -1,12 | -0,02 | -16,35 |
| Σ | | | | **-82,62** | **-163,37** | **+80,75** | **-13,11** | **-8,37** | **-1,63** | **-105,72** |

- Netul = numerarul (9.894,28 − 10.000 = -105,72) exact. Panoul arăta -99,94 (Σ `trades.pnl`, fără comisioanele de intrare și funding).
- Concluzie: pierderea din 7.12 vine din piață (BTC +1,8…+3,9% cât au stat shorturile deschise: factor -163,37), nu din alegere: selecția a fost +80,75 (3 din 5 pozitive). Acoperirea BTC (adăugată după aceste tranzacții) ar fi scos tocmai componenta de factor. Costurile: 22,9 USD din 105,72 (22%).
- Spread + alunecare pentru aceste 5: estimat din formula simulatorului (execuție = referință × (1 ± (3 pb + spread/2))) cu spreadul orar Kraken (`spread_istoric`), pentru că mijlocul la execuție nu se salva.
- 7.12 față de 6.12: Δ capital -200,40 USD = factor -163,37 + selecție +80,75 + cost -13,16 + funding -1,63 + nerealizat -103,00 (6.12 se încheiase cu +51,50 nerealizat).

**Schimbarea (PLAN P0.2):** situația P&L pe zi și pe săptămână + execuțiile cu mijlocul cotației (vezi AUDIT 16:05).
- `pariuai/contabilitate_pnl.py` (nou): liniile brut la mijloc (factor β×BTC + selecție), spread + alunecare, comisioane, funding, acoperire, ajustări, net realizat (= Σ registru), nerealizat (= Δ equity − net realizat), variația capitalului; LONG/SHORT; variația față de perioada anterioară pe cauze + efectul numărului de tranzacții (Δn × media anterioară) și al rezultatului mediu. β din 336 h încheiate înainte de intrare (fără viitor). `descompune_tranzactie()` = funcția pură, de folosit și în laborator.
- Tabel nou `executii` (append-only): fiecare intrare/adăugare/ieșire/acoperire cu prețul de referință (ultima tranzacție), mijlocul cotației (`tickers[s]["mid"]`), prețul de execuție, cost față de mijloc și cost față de referință. Motorul dă mijlocul printr-un rând în `engine.py` (`paper.mijloc_fn`).
- Panou: card „Situația P&L” (Azi / Ieri / Săptămâna / De la start), `/api/pnl` (cache 60 s, 0,03 s pe copia reală).
- Cifra: P&L afișat -99,94 → -105,72 USD (= numerarul), descompus în 7 linii; control identitate pe 11 perioade (7 zile + 4 săptămâni): abatere 0,00 USD; spread + alunecare: nemăsurat → -13,11 USD (estimat) și exact, față de mijloc, pentru orice execuție de acum înainte.
- Test `tests/test_cont_02.py` (8; pică pe codul vechi: modulul lipsește). Include cazurile de regresie din protocol: piață plată = cost complet (-2,60 USD pe 1.000 USD dus-întors la spread 10 pb), simetrie LONG/SHORT (identic la 1e-9).
- Atins în afara culoarului (minim): `engine.py` 1 rând (`mijloc_fn`), `web.py` (`/api/pnl`), `static/index.html` (cardul + `loadPnl`).
- Cardul verificat în Chromium (Playwright) la 1366×768 și 1920×1080: 0 derulare orizontală, 0 erori JS.
- Încărcarea a întârziat: 3 actualizări ale altor culoare (13:08, 13:26, 13:45 UTC) au atins `engine.py`, `web.py`, `index.html`; schimbarea refăcută peste versiunile noi, apoi toate cele 42 de suite rulate din nou cu cp1252 (toate trec; plus lab_08 și stiri_08 cu fișierele de la 13:45). În cloud (2 nuclee) suita completă durează ~23 min.

**Deficiențe notate (pentru rulările următoare):**
1. `broker._fill` umple la ultima tranzacție ± (alunecare + spread/2); protocolul cere mijloc ± spread/2 + alunecare. De acum `executii.cost_usd − cost_model_usd` măsoară exact diferența pe fiecare execuție; după ~20 de execuții reale: corectura în `_fill` (cu cifra înainte/după).
2. KPI „P&L total” din panou folosește încă Σ `trades.pnl` (fără comision de intrare și funding). Cardul nou arată cifra corectă; KPI-ul e pe culoarul Radar (de anunțat).
3. Laboratorul ține doar `pnl` net pe tranzacție (`lab_tranzactii`): pentru aceeași descompunere pe strategii trebuie să salveze și costul de execuție față de mijloc și fundingul separat (propunere pentru [LAB]: apel `descompune_tranzactie`).
4. Mesajul orar: `contabilitate_pnl.text_scurt()` e gata, nelegat încă de notificări.

**Următorul pas:** P0.4 testarea controalelor (stop pe poziție, stop zilnic -3%, stop total -10%, levier, buget de risc, poarta pentru bani reali, acoperirea), pe eșantion din registru + `executii`.

## Rularea 3 — 8.12, 15:47 (ora României) — P0.4 testarea controalelor

Rularea 2 (P0.2) era încă în lucru la pornire, așa că n-am reluat P0.2, cum cerea nota ei. A încărcat la 16:03:43, cât lucram eu: instalată la 16:11:44 (7793494bf9ac), „merge bine” la 16:21:46. Am lucrat pe fișiere separate (modul nou și `tests/test_cont_03.py`), cu o modificare mică în `broker.py`. Schimbarea mea am refăcut-o peste `broker.py` al rulării 2, apoi am rulat din nou toate cele 45 de suite. Încărcată la 16:22, după probă.

**Studiu (copia memorie.db + WAL de la 15:49, simulare.json, stare.json, setari.json):**
- 6 tranzacții: cele 5 din 6–7.12 și NATGAS [învățare] LONG, deschisă la 15:34. Numerar 9.893,5403 = registru (abatere 0,0000, 7 reconcilieri, toate ok).
- Stopuri: SPX și COINX au ieșit la stop cu alunecare medie 20,1 pb peste stop. NVDAX, CRCLX și BCH nu și-au atins stopul inițial în nicio bară întreagă (cel mai aproape: CRCLX, 45,53 față de 45,71).
- Stop zilnic: cea mai mare scădere într-o zi -1,63% (prag -3%). Stop total: -2,52% față de maxim (prag -10%). Maximul din stare.json (10.145,84) ≥ maximul pe minut (10.141,38).
- Levier: utilizare maximă 27,7% din 3×. Risc: în medie 47,1% din bugetul de 1% (0,5% pe vechile tranzacții, 0,25% la învățare). Bani reali: 0 tranzacții.
- **Deficiență de proiectare găsită:** `risk_usd` (unități × preț × distanța stopului) nu include jumătatea de spread, alunecarea și comisioanele la intrare și la ieșire. NATGAS: risc declarat 24,74 USD, pierdere reală la stop 35,72 USD (1,44×; spread 0,59%). Opt stopuri de învățare „-2%” ar însemna, la acest spread, 285,8 USD = -2,89%, aproape de stopul zilnic de 3%. Iar `RiskGate.room_left` socotește bugetul zilei tot din `risk_usd`.

**Schimbarea:** `pariuai/contabilitate_controale.py` (nou). La fiecare reconciliere pe bară (`PaperBroker.reconciliaza` → `testeaza_controale`) se testează 10 controale:
- C0 reconcilierea; C1 stop prezent; C2 stop executat (nicio bară întreagă peste stopul inițial fără închidere); C3 pierderea reală la stop față de riscul declarat; C4 stop zilnic; C5 stop total (și maximul ținut corect); C6 levier; C7 buget de risc; C8 poarta pentru bani reali; C9 acoperirea BTC (raport 0,3–2 ± 25%, fără acoperire orfană).
- Rezultat pe control: eficient / deficiență / deficiență de proiectare / fără populație. Se scrie în tabelul `controale_test` (un rând pe zi și control) și în `snapshot()["contabilitate"]["controale"]`. O deficiență nouă intră o singură dată în log („Testarea controalelor [CONT]: …”, warn).
- Doar citire: limitele vin din setari.json printr-o listă albă de chei, fără `config.load()` (adică fără seiful Windows) și fără chei.
- Durată: 9 ms pe copia reală.

**Cifra:** controale testate după fapt 0 → 10. Pe copia reală: 8 eficiente, 1 deficiență de proiectare (C3, NATGAS 1,44×), 1 fără populație (C9: nicio poziție crypto de la v1.7).

**Test:** `tests/test_cont_03.py` (7; pică pe codul vechi, unde modulul lipsește). Toate cele 44 de suite trec cu cp1252.

**De verificat la rularea 4:**
1. În supraveghetor: instalată sau respinsă.
2. În log: „Testarea controalelor [CONT]: C3 …” la prima bară după instalare, apoi nu se mai repetă.
3. În `controale_test`: 10 rânduri pe zi.
4. `/api/pnl` (rularea 2) și `snapshot()["contabilitate"]["controale"]` merg amândouă.
5. Următorul punct: U5 (P&L pe zi separat pe „învățare” / „peste prag”, filtrul `trades.why LIKE '[învățare]%'`), apoi P0.6 SCHEMA_DATE.md.

**Propunere pentru [AI] (U1) și laborator, fără să le schimb eu fișierele:** riscul declarat al unei poziții să includă costul execuției: (spread/2 + 0,03%) × 2 + comision dus-întors, pe noțional. Atunci 25% din risc înseamnă cu adevărat 0,25% din capital la stop, iar bugetul zilei (`room_left`) e corect. Nu taie din tranzacții, doar micșorează mărimea pe piețele cu spread mare.

## Rularea 4 — 8.12, 16:47 (ora României) — U5: situația P&L pe „învățare” și „peste prag”

**Verificarea rulării 3:** instalată 14:30:15 UTC (2572872ad2dc), „merge bine” 14:40:18. Pe copia de la 14:48 UTC `controale_test` nu exista încă: controalele se testează după reconcilierea barei, iar ultima reconciliere fusese bara 13:00, scrisă la 14:00:09, înainte de instalare. Prima bară după instalare e cea de la 15:00 UTC; verificarea ei e mai jos, la pasul 6.

**Studiu (copia memorie.db + WAL de la 14:48 UTC):**
- 6 tranzacții: 5 peste prag (SHORT, 6–7.12, închise) și 1 de învățare (NATGAS LONG, deschisă la 13:34 UTC). Numerar 9.895,47 = registru (23 de rânduri, abatere 0,00).
- NATGAS [învățare]: comision de intrare -0,74 și funding +1,93 USD într-o singură oră. Rata a fost -0,132%/h: shorturile plătesc longurile. În 7 zile, NATGAS are a 5-a cea mai mare rată |medie| din 178 de piețe (0,032%/h). Nerealizat la închiderea de 14:00: -7,28 USD.
- Intrări azi: 1 de învățare + 0 peste prag. U1 permite cel mult o intrare la 3 h, deci de la instalare (13:27 UTC) până la 24:00 încap cel mult 4 intrări azi. Ținta „≥ 5/zi” se poate atinge abia de mâine.
- Din cele 5 SHORT peste prag, direcția a fost nimerită la mijloc doar la NVDAX (1/5), care e și singura pe plus net.

**Schimbarea (U5, P-URGENT):** `contabilitate_pnl.py`
- Fiecare zi și săptămână are `pe_tip`: aceleași linii, separat pentru „învățare” (`why` începe cu „[învățare]”; merge și cu ţ cu sedilă sau fără diacritice) și pentru „peste prag”.
- Liniile pe tip: net realizat (rândurile registrului ale tranzacțiilor de acel tip, inclusiv comisionul și fundingul pozițiilor încă deschise), brut la mijloc = factor + selecție, spread + alunecare, comisioane, funding, intrări, închise, câștigătoare, direcția nimerită la mijloc și net pe tranzacție închisă.
- Control nou, inclus în `control.ok`: Σ tipuri + acoperire + rânduri fără tranzacție = net realizat, cu abatere ≤ 0,01 USD.
- `pe_tip_total` dă totalul de la start, iar `deschise_pe_tip` dă nerealizatul pozițiilor deschise, numai din bare încheiate. `text_scurt` (rândul pentru mesaj) are și tipurile.
- Panou: în cardul „Situația P&L”, tabelul „Pe tip” (zilele / Săpt. / Total: net cu numărul de închise, plus rândul Intrări „învățare + peste prag”). Detaliile apar la trecerea cu mouse-ul, iar dedesubt: pozițiile deschise pe tip și netul pe tranzacție.
- Atins în afara culoarului: doar `static/index.html` (cardul meu). `web.py` a rămas neschimbat, pentru că `/api/pnl` întoarce deja situația.

**Cifra:** P&L pe tip: nemăsurat → măsurat pe 11 perioade + total, pe copia reală:
- peste prag: -105,72 USD (5 închise, 1/5 pe plus, -21,14 pe tranzacție; brut la mijloc -82,62 = factor -163,37 + selecție +80,75; cost -21,48; funding -1,63);
- învățare: +1,20 realizat (0 închise; funding +1,93, comision -0,74), -7,28 nerealizat;
- identitatea pe tip: abatere 0,00 USD pe 11/11 perioade. Calculul durează 0,045 s.
- Cardul a fost verificat în Chromium la 1366×768 și 1920×1080: 0 derulare orizontală, 0 erori JS. La 390 px pagina avea deja 449 px lățime înainte de schimbare; tabelele mele stau în `.scroll`.

**Test:** `tests/test_cont_04.py` (4 teste; pică pe codul vechi: `tip_tranzactie` lipsește). Toate cele 50 de suite trec cu cp1252, inclusiv `test_stiri_09` cu fișierele [ȘTIRI] de la 15:20 UTC. Încărcată la 15:41 UTC, după proba [ȘTIRI] (a56660e6724b, „merge bine” 15:37:45).
