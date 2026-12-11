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

## Rularea 5 — 9.12, 18:47 (ora României) — R6: bilanțul pauzei și controalele după pauză

**Verificarea rulării 4 (U5):** a fost instalată pe 8.12 la 15:48:42 UTC (882a290b8f61) și a primit „merge bine” la 15:58:44. Pe copia de azi (16:40 UTC):
- învățare: -103,37 USD (19 închise, 8 pe plus, -5,42 USD pe tranzacție);
- peste prag: -105,72 USD (5 închise);
- identitatea pe tip: abatere 0,00 USD pe toate perioadele, calculată în 0,33 s.

**Studiu (copia memorie.db + WAL de la 16:40 UTC):**

Reconcilierea pe toată pauza (8.12 15:40 UTC → acum):
- 18 bare reconciliate, toate 18 ok, abatere maximă 1,8e-12 USD.
- Registrul: -206,29 USD = tranzacții -93,67, comisioane -26,43, funding +13,54, acoperire -99,73 (P&L -88,78, comisioane -10,95). Capitalul: 9.896,27 → 9.687,75.

Fereastra lipsă: 9.12, 08:00–15:00 UTC, 7 bare fără aplicație. Ultimul semn de viață a fost la 08:42; supraveghetorul a pornit din nou la 15:59. Cinci poziții au rămas deschise fără stopuri și fără ieșire la timp:
- CRCLX SHORT: stopul de 47,26 a fost depășit la 09:00, iar poziția s-a închis la repornire (16:11) la 50,17: -78,49 USD, față de un risc de 23,03 USD (3,41×);
- XRP SHORT: -32,03 USD (1,40×);
- RAY LONG: +29,37 USD (12,2 h);
- ETH LONG: +63,31 USD (8,6 h);
- METAX LONG: -2,30 USD.
- Total: net -20,14 USD, pierdere peste riscul declarat 64,60 USD, ieșiri întârziate cu până la 6,2 h. La repornire s-a închis și acoperirea: -62,39 USD (BTC +4,8% în fereastră).
- Protocolul („Cazuri de regresie”) cere ca fereastra să fie marcată lipsă, fără fill retrospectiv. Motorul a făcut corect asta: la repornire a umplut la primul preț executabil. Doar că fereastra nu era marcată nicăieri, iar C2/C3 o raportau ca deficiență a stopului.

Tranzacțiile de învățare (19 închise, 8.12 13:34 → 9.12 16:11), descompuse cu β×BTC pe 336 h, la mijlocul cotației:

| | n | pe plus | brut la mijloc | factor | selecție | spread + alunecare | comisioane | funding | net |
|---|---|---|---|---|---|---|---|---|---|
| LONG | 9 | 5 | +105,64 | +165,15 | -59,50 | -21,27 | -14,17 | +16,65 | **+86,85** |
| SHORT | 10 | 3 | -167,15 | -96,30 | -70,84 | -10,89 | -12,59 | +0,82 | **-189,80** |
| Σ | 19 | 8 | -61,51 | +68,84 | -130,35 | -32,16 | -26,75 | +17,47 | **-102,95** |

De ce a pierdut SHORT mai mult (cifra „de 6 ori” din PLAN era din `trades.pnl`, fără comisioane și funding, la 08:06):
1. **Piața a urcat:** BTC 46.338 → 50.550 (+9,1%) în pauză. 5 din 10 SHORT au ieșit pe stop (-185,34 USD), față de 0 din 9 LONG. Factorul β×BTC a fost -96,30 la SHORT și +165,15 la LONG.
2. **Fereastra lipsă a mărit diferența.** Fără ea (14 tranzacții): LONG -3,53 (6), SHORT -79,29 (8). În ea: LONG +90,38, SHORT -110,52.
3. **Selecția a fost negativă pe ambele laturi** (-59,50 la LONG, -70,84 la SHORT): alegerea după „E_net maxim” n-a bătut piața. Toate intrările de învățare aveau E_net < 0 (-8,0 … -22,6 pb).
4. **Stopurile pe aur erau strânse:** XAU SHORT #18 la 1,04%, ieșit pe stop în 1,45 h (-25,36); XAUT la 0,70%.
5. **Costurile:** 58,91 USD (spread + comisioane), adică 57% din pierdere. Fundingul a adus +17,47 (NATGAS +12,88).

C9 („acoperirea 0,06 din expunere”) nu era o abatere a motorului. Controlul vechi compara acoperirea cu noționalul brut și număra o poziție abia după o oră.
- Cazul de la 8.12 20:00: WTIOIL LONG 1.711 USD (clasat „crypto”, beta 0,06, ridicată la plafonul de 0,3) și ENA SHORT 351 USD, deschis la 19:32. Ținta motorului ≈ -113 USD, acoperirea -106 USD: în bandă.
- Refăcut față de ținta motorului: 0 abateri din 16 momente.
- Problema reală e de proiectare: WTIOIL (de două ori) și XAUT, cu beta 0,06–0,09, sunt acoperite cu 0,3. Asta adaugă 514–878 USD risc BTC, cu efect estimat -11,22 USD.
- Cauza: `exchange.asset_class` clasează drept „crypto” WTIOIL, BRENTOIL, XCU, XAUT, PAXG, USDT și USDC, iar `Engine._compute_betas` ridică orice beta sub 0,3 la 0,3.

C2 rămas (#9 XAU SHORT): bara 8.12 22:00 are maximul 3.818,97 pe un volum de 2,92, cu închiderea la 3.761,96. E o singură tranzacție subțire, pe care motorul (ultimul preț, citit la secundă) n-a văzut-o. Un stop pe bursă declanșat pe mark n-ar fi pornit. Notat, nereparat (de măsurat pe mark la rularea următoare).

**Schimbarea (R6):** `pariuai/contabilitate_controale.py`
- **C10 nou, „Continuitatea”:** barele fără reconciliere dintre prima și ultima bară reconciliată (7 zile) formează o fereastră lipsă. Pe fiecare fereastră: pozițiile deschise, stopurile depășite în fereastră, pierderea peste riscul declarat, întârzierea ieșirilor față de 6 h și netul. O fereastră cu poziții deschise înseamnă deficiență (în log, o singură dată).
- **C2 / C3:** depășirile de stop dintr-o fereastră lipsă și pierderile la stop ale pozițiilor prinse în ea se atribuie lui C10 (`depasiri_in_fereastra_lipsa_C10`, `atribuite_C10`), nu mai apar ca deficiențe ale stopului.
- **C4 / C5:** la o limită ≥ 100%, rezultatul e „dezactivat de Cosmin (demo)”, nu „eficient”. Cifra arată ce ar fi făcut 3% / 10% (limitele cerute de poarta pentru bani reali).
- **C9:** compară acoperirea cu ținta motorului (`Engine.hedge_target`): -Σ latură × noțional × beta. Beta e calculată ca în motor: 600 h, cel puțin 100 de randamente, plafonată la 0,3–2, o dată pe zi, din barele încheiate (fără viitor). Pozițiile se numără de la intrare; banda e 35%. Deficiența de proiectare: o piață cu beta brută < 0,15 acoperită cu plafonul de 0,3 (USD de BTC în plus și efectul estimat).
- Doar citire. Nu schimbă limite, poziții, decizii sau acoperirea. Calculul durează 0,04 s pe copia reală.

**Cifra (aceeași copie, aceeași clipă):**
- C9: 10 excepții din 22 (alarme false, raportul 0,06) → 0 abateri din 16 momente + 3 deficiențe de proiectare (WTIOIL ×2, XAUT; -11,22 USD);
- fereastra lipsă: nemarcată → C10: 7 bare, 5 tranzacții, net -20,14, peste risc 64,60 USD;
- C2: 3 → 1 (fitilul XAU); C3: 2 → 0 (CRCLX 3,41× și XRP 1,40× trec la C10);
- C4 / C5: „eficient” la 100% → „dezactivat de Cosmin (demo)”; cu 3% / 10%: 0 din 4 zile, scăderea maximă 4,49% < 10%;
- rezumat: 7 eficiente și 3 deficiențe (C2, C3, C9) → 6 eficiente, 2 dezactivate și 3 deficiențe cu cauza reală (C2 fitil, C9 proiectare, C10 aplicația oprită).

**Test:** `tests/test_cont_05.py` (4 teste; pică pe codul vechi: C10, `DEZACTIVAT` și `beta_btc` lipsesc). `test_cont_03` e actualizat la 11 controale. Toate cele 56 de suite trec cu cp1252. Pe codul unit cu [AI]/[RADAR] b6ad4fa45218 (brain.py, radar_retea.py, web.py, index.html) trec și `test_ai_22`, `test_radar_06`, `test_cont_03` și `test_cont_05`. Încărcată la 17:18 UTC, după „merge bine” b6ad4fa45218 (17:17:49); un singur supraveghetor în `supraveghetor.json` (fără „cod 3” de la 16:30).

**Propuneri (fără să le schimb):**
- [AI]: clasa „traditional” pentru WTIOIL, BRENTOIL și XCU și o clasă separată pentru XAUT, PAXG, USDT și USDC; sau acoperire doar la beta brută ≥ 0,15. Efect pe pauză: -11,22 USD estimat, plus comisioanele acoperirii.
- Pentru Cosmin / `run.py`: aplicația a stat 7,3 h. Pe bani reali stopurile stau pe bursă (`RealBroker.open` le pune odată cu intrarea), dar ieșirile la 6 h nu. Poarta pentru bani reali să ceară 0 ferestre lipsă cu poziții deschise în ultimele 30 de zile (C10).

**De verificat la rularea 6:**
1. În supraveghetor: instalată sau respinsă.
2. În `controale_test`: 11 rânduri pe zi; C10 „deficiență” cu fereastra de 9.12 08:00–15:00; C4/C5 „dezactivat de Cosmin (demo)”.
3. În log, o singură dată: „Testarea controalelor [CONT]: … C10 …”.
4. Următorul punct: P0.6 SCHEMA_DATE.md; C2 pe mark (fitilul XAU).

**După încărcare (pasul 6):**
- aeef1ed8ab56 (schimbarea mea): instalată la 17:26:33 UTC, toate testele au trecut pe Windows. Aplicația merge: capital 9.681,05 la 17:28, fără erori în log.
- În probă, a fost înlocuită de eb94a2fde4d5 (alt culoar; conține și fișierele mele), instalată la 17:35:59, tot cu toate testele trecute. Proba se termină la 17:45:59.
- Versiunea bună era încă b6ad4fa45218. **La rularea 6:** dacă `supraveghetor.json` arată o revenire la b6ad4fa45218 sau mai veche, fișierele mele trebuie reîncărcate (`contabilitate_controale.py`, `test_cont_03.py`, `test_cont_05.py`).
- Prima testare a controalelor pe codul nou e la bara 17:00 UTC, scrisă la ~18:00.

## Rularea 5b — 9.12, 18:47 (ora României, a doua instanță a aceleiași rulări) — reparația P0.2: mijlocul real la execuții

**Ce s-a întâmplat:** sarcina [CONT] de la 18:47 a rulat de două ori în paralel. Am făcut amândouă același studiu și aceeași schimbare R6 (C9 pe β, C4/C5 dezactivate, C10 continuitatea). Cealaltă instanță a încărcat-o prima, la 17:18 UTC (aeef1ed8ab56, rularea 5 de mai sus). A mea, terminată și testată (toate cele 58 de suite trec cu cp1252 pe codul unit cu b6ad4fa45218), **n-am mai încărcat-o**: ar fi suprascris o schimbare echivalentă aflată în probă. Diferențele de metodă, de reluat doar dacă e nevoie:
- C9 pe β măsurat pe 336 h (ca situația P&L) și dollar-offset pe fereastră (contabilitatea de acoperire, 80–125%): pe pauză, acoperirea a făcut −77,82 USD brut față de +66,38 USD efectul pieței pe pozițiile crypto acoperite, adică **dollar-offset 117%, eficientă**. Pe regula motorului: 0 abateri din 24 de bare (raport 0,92–1,22, median 1,03).
- C10 din golurile din `equity`: 8 ore nesupravegheate din 40 cu poziții deschise. Acoperirea în fereastră, din închideri: −57,95 USD (realizat la repornire: −62,39). Ieșirile la timp întârziate (RAY, METAX, ETH): +60,03 USD.

**Deficiența găsită numai de această instanță (rularea 2, P0.2, stricată de la început):** toate cele **61 de execuții** din 8–9.12 (19 intrări, 19 ieșiri, 23 de acoperiri) au `executii.sursa_mijloc = 'ref'`. Mijlocul a fost înlocuit cu prețul de referință, așa că spreadul plătit față de mijloc nu s-a măsurat niciodată (cost = model, 4,61 pb în medie).
- Cauza: `engine.paper.mijloc_fn` citește `tickers[s]["mid"]`. Doar REST-ul (`exchange.tickers`) pune `mid`. Fluxul WebSocket (`wsfeed.TickerFeed`) nu-l punea, iar `{**rest, **ws}` acoperă tickerul REST cu cel din flux.

**Schimbarea:** `pariuai/wsfeed.py`, un câmp: `"mid": (bid + ask) / 2` (None fără bid/ask; nu se inventează). Folosit numai la înregistrarea execuției (`executii`); prețul de execuție (`broker._fill`) rămâne neschimbat.
- Cifra: execuții cu mijlocul real 0 din 61 → toate de acum (cu bid/ask în flux). Pe exemplul din test (XRP, spread 30 pb): costul față de mijloc 0,26 USD, față de modelul pe ultimul preț 0,36 USD. Deficiența 1 din rularea 2 (`_fill` pe ultimul preț în loc de mijloc) devine măsurabilă: după ~20 de execuții „cotatie”, diferența `cost_usd − cost_model_usd` decide corectura.
- Test `tests/test_cont_06.py` (2; pică pe codul vechi cu `KeyError: 'mid'`).
- Atins în afara culoarului: `wsfeed.py`, un câmp nou în ticker, fără alt efect.

**Teste și încărcare:** toate cele 58 de suite trec cu cp1252 pe codul unit cu b6ad4fa45218 (cu `wsfeed.py` nou). Pe codul de acum (eb94a2fde4d5, cu R6 al celeilalte instanțe și `neuronal.py`) + `wsfeed.py` + `test_cont_06`, înainte de încărcare trecuseră 44 din 59, toate cele atinse (`test_cont_01…06`, `test_ai_19…21`, `test_audit`, `test_v16…19`, `test_simulare`), 0 picate. Restul, la pasul 6. Garda: eb94a2fde4d5 a primit „merge bine” la 17:46:01 UTC; `wsfeed.py` era neschimbat pe calculator (mtime 8.12). Încărcat la 17:46 UTC.

**De verificat la rularea 6:** în `executii`, rândurile noi au `sursa_mijloc = 'cotatie'`. Apoi: media `cost_usd` față de `cost_model_usd` pe ele.

**După încărcare (pasul 6):**
- Pe codul de acum, toate cele 59 de suite trec (0 picate). b17379ad2473 a fost instalată la 17:55:14 UTC, cu toate testele trecute pe Windows, și a primit „merge bine” la 18:05:17: e noua versiune bună.
- Aplicația merge: log fără erori, `equity` scris la 17:58.
- Prima execuție după instalare, IOTX [învățare] LONG la 17:57:42, are `sursa_mijloc = 'cotatie'`. Execuțiile cu mijlocul real: 0/62 → 1/1.
- Pe ea, prima cifră reală:
  - cost față de mijloc: 112,5 pb (3,09 USD);
  - modelul, față de ultimul preț: 46,8 pb (1,29 USD);
  - ultimul preț era cu 65,7 pb peste mijloc (spread 87 pb, piață în salt);
  - o cumpărare reală la ofertă plătește ~spread/2 + alunecare = 46,5 pb față de mijloc. `_fill` (ultimul preț ± ...) a plătit aici cu ~66 pb mai mult decât ar fi plătit o execuție reală.
- Deficiența 1 din rularea 2 se poate măsura acum. Decizia după ≥ 20 de execuții „cotatie”: `_fill` = mijloc × (1 ± (spread/2 + alunecare)), cu cifra înainte/după.
- Controalele R6 (cealaltă instanță) încă nu rulaseră pe o bară nouă: ultima reconciliere era bara 16:00, scrisă înainte de instalarea lor. Verificarea lor rămâne la rularea 6.

## Rularea 6 — 9.12, 19:47 (ora României) — M10: laboratorul pe aceeași bază (netul corect, selecția fără factorul BTC)

**Verificarea rulărilor 5 și 5b:**
- b17379ad2473 (`wsfeed.py` cu `mid`, împreună cu U7 [LAB]) a fost instalată la 17:55:14 UTC și a primit „merge bine” la 18:05:17.
- Execuții cu mijlocul real: 1 din 1 după instalare (IOTX, 17:57:42, `cotatie`; cifra e la pasul 6 al rulării 5b). Până la 18:35 nu a mai fost alta.
- R6 rulează pe codul nou: `controale_test` are 11 controale pe zi. C10 e deficiență (fereastra 08:00–15:00), C4 și C5 apar „dezactivat de Cosmin (demo)”, C9 e deficiență de proiectare (3: WTIOIL ×2 și XAUT), C3 e eficient (CRCLX și XRP sunt atribuite lui C10), iar C2 are o singură deficiență (fitilul XAU #9).

**Vulnerabilități verificate în cod (mandatul, punctul 10; auditul extern n-a sosit):**
1. **V1, comisionul de intrare lipsește din rezultatul pe tranzacție.** `laborator._close` scrie `lab_tranzactii.pnl/ret` (și `lab_mijloc`) fără comisionul de intrare, scăzut doar din numerar la deschidere: fiecare tranzacție a laboratorului apare cu exact 5,0 pb mai bună. La producție, `trades.pnl` nu are nici comisionul de intrare, nici fundingul (cardul P&L și KPI-ul iau deja netul din registru). → corectat acum la citire.
2. **V2, comparația cu aleatorul pe net, cu direcția pieței inclusă.** Brațele și aleatorul au laturi diferite: un braț numai SHORT pierde când piața urcă. → reparat acum (selecția).
3. **V3, stopul simulării pe ultima tranzacție, cel real pe mark.** `engine.tick` compară stopul cu `last`, iar `exchange.place_orders` pune stopul real cu `triggerSignal: "mark"`. Simularea nu imită banii reali: un fitil subțire (XAU #9: 1,5% pe volum 2,92) închide în simulare, nu pe bursă. `engine.py` e al culoarului [AI]: propunere.
4. **V4, umplerea pornește de la ultima tranzacție, nu de la cotație.** `broker._fill` = last × (1 ± (3 pb + spread/2)); protocolul cere ask/bid + alunecare. La stopuri e pesimistă cu ~spread/2. De măsurat pe execuțiile „cotatie”.
5. **V5, fundingul se plătește pe oră întreagă, nu continuu** (protocolul: 15 minute = 0,025 USD la 1.000 USD și 1 pb/h). Măsurat pe cele 24 de tranzacții: perceput 15,84 USD, pro rata 15,93 USD; eroarea absolută 1,33 USD (0,055 USD pe tranzacție). Mică, deci nereparată.
6. **V6, `PaperBroker.update_stop` recalculează `risk_usd` fără costul execuției** (adăugat de [AI] pentru C3). După ce stopul se mută, bugetul zilei subestimează riscul cu costul de ieșire. E în `broker.py` (culoarul meu): de reparat la o rulare următoare.
7. **V7, `{**rest, **ws}` n-are prospețime pe simbol.** Un ticker WebSocket rămas vechi pe o piață acoperă REST-ul proaspăt, iar stopul și umplerea se fac pe preț vechi. Nemăsurabil acum: vârsta mesajelor nu se salvează.
8. **V8, laboratorul dimensionează fără cost** (`notional = risc / stop`), producția cu cost (C3, de la 8.12). Brațul „ca producția” nu mai e la fel ca producția.

**Studiu (copia de la 17:53 UTC: 158 de tranzacții de laborator, 8.12 11:00 → 9.12 16:00; 24 ale producției).** Fiecare tranzacție a laboratorului e refăcută din formulele lui și descompusă cu aceeași funcție ca producția (`descompune_tranzactie`). Valorile sunt în pb din noționalul de intrare:

| | n | L/S | net raportat | net corect | factor β×BTC | selecție (t) | vs aleator: selecție, percentila | net: percentila |
|---|---|---|---|---|---|---|---|---|
| Producția: învățare | 19 | 9/10 | −73 | −73 | +24 | −81 (−2,2) | −91, p6 | p46 |
| Producția: peste prag | 5 | 0/5 | −153 | −153 | −206 | +81 (0,8) | +71, p73 | p26 |
| U3 Top 2 după E_net | 36 | 0/36 | −98 | −103 | −140 | **+56 (1,7)** | +46, **p86** | **p23** |
| U3 control aleator | 34 | 13/21 | −63 | −68 | −50 | +10 (0,2) | control | |
| D2 reversia șocului (B05) | 14 | 6/8 | −125 | −130 | −90 | −13 (−0,2) | −53, p13 | p33 |
| D2 control aleator | 12 | 5/7 | −103 | −108 | −125 | +40 (0,7) | control | |
| D2 rangul AI | 10 | 5/5 | −369 | −374 | −123 | **−222 (−1,8)** | −262, **p0** | p0 |

- Top 2 pierde din factor, nu din alegere: e 36/36 SHORT, iar BTC a urcat. Pe net e sub aleator (p23), pe selecție peste el (p86). Verdictul laboratorului, „percentila 27,5 față de aleator”, e confundat de latură.
- Rangul AI (D2) e anti-selectiv: −222 pb (t −1,8), sub toate cele 2.000 de eșantioane ale aleatorului.
- Producția, învățare: selecția −81 pb (t −2,2, p6). Alegerea după „E_net maxim” a ales sub aleator pe aceleași piețe lichide (comparația cu aleatorul U3 e pe perioade diferite).
- Calitatea refacerii: identitatea brut + execuție + comisioane + funding = net la 0,00 USD; netul corect = pnl − comisionul de intrare, exact. La cele 96 de ieșiri pe închidere, umplerea dedusă din pnl e la 1,0 pb (mediana) de formula laboratorului (p90 5,2 pb). Cele 62 de ieșiri pe stop sunt refăcute din spreadul orar și marcate „estimat”. Calculul durează 0,10 s.

**Schimbarea:** `pariuai/contabilitate_lab.py` (nou), doar citire.
- `LaboratorPeAceeasiBaza`: tranzacțiile laboratorului din ultimele 30 de zile, refăcute cu formulele `laborator.py` (umplere la închidere ± (alunecare + spread/2), comision la intrare și la ieșire, funding pe barele ținute) și descompuse cu `contabilitate_pnl.descompune_tranzactie`. β pe 336 h dinaintea intrării, fără viitor.
- Producția (învățare / peste prag) vine din registrul contabil, pe aceeași bază.
- Pe braț: net raportat și net corect, brut = factor + selecție (t), execuție, comisioane, funding, câștigătoare.
- Față de controlul aleator (coșurile relative cu D2, restul cu U3): diferența de selecție, t Welch, percentila pe selecție și pe net (bootstrap, 2.000 de eșantioane, sămânță fixă).
- `/api/pnl_lab` (cache 5 minute), plus tabelul „Pe aceeași bază” în cardul „Situația P&L”: producția și brațele cu cel puțin 5 tranzacții. Verificat în Chromium la 1366×768 și 1920×1080: 0 derulare orizontală, 0 erori JS.
- Atins în afara culoarului (minim): `web.py` (endpointul) și `static/index.html` (tabelul din cardul meu, `renderPnlLab`). `laborator.py` a rămas neatins.

**Cifra:**
- netul pe tranzacție al laboratorului: −99,0 → −104,0 pb (158 de tranzacții, exact −5,0 pb fiecare); câștigătoare 68 → 67;
- U3 Top 2 față de aleator: percentila 23 pe net → 86 pe selecție (+56 față de +10 pb).

**Test:** `tests/test_cont_07.py` (6 verificări; pică pe codul vechi: modulul lipsește). Toate cele 61 de suite trec cu cp1252, pe codul de acum (b17379ad2473). Încărcat la 18:40 UTC; nu era nicio actualizare în probă (ultima: „merge bine” la 18:05:17). Piața sintetică: BTC urcă, brațul SHORT pe piața rămasă în urmă: net −136 față de −8 pb (p2), selecție +66 față de +2 pb (p98). Stopul e refăcut exact, iar fundingul și unitățile sunt ca în laborator.

**Propuneri, fără să le schimb:**
- [LAB]: în `_close`, pnl − `p["units"] * p["entry"] * FEE` (V1); percentila față de aleator și promovarea pe selecție, sau cu un aleator pe aceeași latură (V2); mărimea pe stop + cost, ca producția (V8).
- [AI]: stopul simulării pe `mark` (V3); prospețime pe simbol la `{**rest, **ws}` (V7); rangul AI e anti-selectiv în D2.


**După încărcare (pasul 6):**
- 651d5cdbdfdd a fost instalată la 18:48:35 UTC, cu toate testele trecute pe Windows, și a primit „merge bine” la 18:58:37: e noua versiune bună.
- Aplicația merge: log fără erori, `equity` scris la 18:53, intrare de învățare WTIOIL LONG la 18:48:56.
- Pe copia de la 18:53 (210 tranzacții de laborator, 24 ale producției; 0,11 s): U3 Top 2 rămâne la percentila 26 pe net și 90 pe selecție. Selecția lui e +56 pb, față de +1 la aleator.

**De verificat la rularea 7:**
1. Tabelul „Pe aceeași bază” apare în panou, iar `/api/pnl_lab` răspunde.
2. V6 (`update_stop` păstrează costul în `risk_usd`, în `broker.py`), apoi V4 după ≥ 20 de execuții „cotatie”.
3. P0.6 SCHEMA_DATE.md.

## Rularea 7 — 10.12, 06:47 (ora României) — M10/V4: execuția simulării pornește de la mijlocul cotației (ask/bid + alunecare)

**Verificarea rulării 6:**
- 651d5cdbdfdd a primit „merge bine” la 18:58:37 UTC. Peste ea s-a instalat 6b2003b27f6d ([LAB] + [RADAR] + [AI]), cu „merge bine” la 19:18:53. De atunci, niciun alt eveniment: nicio actualizare a vreunui culoar între 9.12 19:18 și 10.12 04:51 UTC.
- Aplicația merge: `memorie.db` scris la 04:51, reconcilierea pe bară OK (ultima, bara 03:00: abatere 0,00 USD, 350 de rânduri), 11 controale pe 10.12.
- `contabilitate_lab` pe copia de la 04:52 (0,14 s): U3 Top 2 are 50 de tranzacții (1 LONG / 49 SHORT). Net −78 pb, din care factor −80 și selecție +23 pb (t 0,8). Față de aleator: percentila 29 pe net și 81 pe selecție (la rularea 6: 26 / 90, pe 36 de tranzacții). Producția: învățare 28 de tranzacții, peste prag 5.
- Execuțiile cu mijlocul real („cotatie”): 1 → 35 (de la 9.12 17:57 la 10.12 04:16 UTC). V4 se poate măsura acum.

**Studiu V4 (cele 35 de execuții „cotatie”: 12 intrări, 9 ieșiri, 14 acoperiri):**
- `broker._fill` pornea de la ultima tranzacție: last × (1 ± (3 pb + spread/2)). Ultima tranzacție sare însă între bid și ask, iar uneori e mai veche decât cotația. Protocolul cere altceva: „la long plătești ask la intrare și primești bid la ieșire”.
- Ultimul preț era la marginea cotației sau în afara ei în 22 din 35 de execuții. Exemple: IOTX ieșire cu +190 pb peste mijloc (spread 87 pb), WTIOIL cu ±8 pb (spread 1,5–3,9 pb).
- Costul execuției față de mijloc: **8,63 USD, contra 15,65 USD** dacă execuția ar fi fost la ask/bid + 3 pb (adică −45%). În pb: media 4,75 față de 9,86; abaterea standard 37,0 față de 15,4 (aceasta din urmă vine numai din spread).
- **7 din 35 de execuții erau mai bune decât mijlocul**, imposibil pentru un ordin la piață. Două tranzacții întregi au avut costul execuției negativ, deci au fost plătite de săritura prețului: IOTX #27 −0,90 USD și WTIOIL #28 −1,20 USD.
- Pe cele 7 tranzacții complete cu mijloc la ambele capete, costul execuției a fost 2,68 USD; real ar fi fost 10,54 USD.
- Media săriturii e −5,1 pb în favoarea noastră (mediana −0,1; t ≈ −0,8). Deci e mai ales zgomot, nu un avantaj sistematic dovedit. Zgomotul e însă de ±37 pb pe execuție și intră direct în netul fiecărei tranzacții. Mandatul, punctul 1, cere eliminarea avantajului artificial din bid/ask bounce.

**Schimbarea** (`pariuai/broker.py`, partea de execuție a simulării):
- `PaperBroker._pret_executie`: în simulare, execuția e mijloc × (1 ± (3 pb + spread/2)), adică ask/bid + alunecare. Se aplică la intrări, ieșiri (inclusiv stop), adăugări și acoperire.
- Când nu există mijloc valid (lipsă, 0 sau la peste 5% de referință, același prag ca la înregistrare), rămâne formula veche. Pe bani reali (`mode = "real"`) nu se schimbă nimic.
- Mijlocul se citește o singură dată, iar `_executie` îl înregistrează pe cel folosit (nu unul citit o clipă mai târziu). Ca urmare, `executii.cost_usd` = exact costul modelului, mereu ≥ 0.
- Nu schimbă decizii, mărimi, stopuri, limite sau numărul de tranzacții. Stopul se declanșează în continuare pe ultimul preț (V3 ține de [AI]).

**Cifra (aceleași 35 de execuții, refăcute):**
- costul față de mijloc: 8,63 → 15,65 USD (= modelul, 15,66);
- execuții mai bune decât mijlocul: 7 → 0;
- abaterea standard a costului: 37,0 → 15,4 pb;
- pe cele 7 tranzacții complete: 2,68 → 10,54 USD.
- Extrapolat (cu prudență, t −0,8): ~80 de execuții pe zi × 0,2 USD = ~16 USD/zi, adică ~0,16% din capital pe zi pe care simularea nu-l plătea. Ținta e 0,2–0,5%/zi.

**Cazurile de regresie din protocol (secțiunea D), în `tests/test_cont_08.py`** (6 teste; 5 pică pe codul vechi, iar cel de bani reali trece pe ambele, ca gardă):
1. Piață plată cu spread constant: pierderea = costul complet, adică 21 / 36 / 56 pb la 5 / 20 / 40 pb de spread (exact cifrele protocolului), LONG și SHORT, oricum ar sări ultimul preț. Pe codul vechi: 16 pb în loc de 21.
2. Simetrie LONG/SHORT fără cost: ±70,00 USD = exact mișcarea mijlocului (vechi: ±65, mișcarea ultimului preț).
3. Gap −8% peste stopul de −2%: ieșire la primul bid − alunecare (91,9264; vechi 92,0263).
4. Execuțiile reale IOTX #27 și WTIOIL #28: −2,10 → +4,05 USD față de mijloc.
5. Bani reali și lipsa mijlocului: neschimbate.
6. Mijlocul înregistrat = cel folosit; Σ registru = numerar.
- Rămase din protocol: funding pe 15 minute (V5, eroare 0,055 USD pe tranzacție, nereparată); zero volum = zero fill (excluderea din studiu, [AI]); întreruperea feedului (marcată de C10); acoperirea numărată o dată (deja în situația P&L).
- Actualizate (comportamentul s-a schimbat intenționat): `test_cont_06` (costul XRP 0,26 → 0,36 USD, exact modelul) și `test_cont_02` (mijlocul din testul cu funding urmează acum prețul, ca în motor).

**Propuneri (fără să le schimb):**
- [LAB]: `laborator.py` umple la închiderea barei ± (alunecare + spread/2). E aceeași problemă: închiderea e o ultimă tranzacție. De umplut la mijlocul din `spread_istoric` (bid/ask orar), ca `experiment_scenarii` (M3).
- [AI]: V3, adică stopul simulării pe `mark` (ca pe bursă) sau pe bid/ask, nu pe ultimul preț. Acum un preț vechi sau o săritură declanșează stopul.

**Stare:** încărcat la 05:54 UTC, după „merge bine” b304543abb26 (05:53:18). Erau neschimbate pe calculator `broker.py`, `test_cont_02.py` și `test_cont_06.py`; `test_cont_08.py` e nou. Pe codul unit cu actualizările din 10.12 dimineață au trecut toate cele 70 de suite cu cp1252, 0 picate: 69 în rularea completă pe `engine.py`, `laborator.py`, `radar_generatii.py`, `stiri_miscari.py`, `web.py`, `index.html` și testele lor, apoi, după `neuronal.py` [AI] (b304543abb26), `test_ai_20/21/23/24`, `test_lab_11/12`, `test_radar_06/07/08` și `test_cont_02/06/08`. **Pentru o altă instanță [CONT]: V4 e făcut în rularea 7. Urmează V6 sau P0.6.**

**După încărcare (pasul 6):**
- 51558f6712a4 (cu schimbarea mea și cu [ȘTIRI] GDELT) a fost instalată la 06:03:37 UTC, toate testele trecute pe Windows. La 06:13:39 a fost înlocuită, în probă, de 2e80c04daef9 (alt culoar; conține și fișierele mele, `broker.py` neschimbat de la 05:53:58), tot cu toate testele trecute. Proba se termină la 06:23:39. Versiunea bună e încă b304543abb26.
- Aplicația merge: repornită la 06:03:34, log fără erori, `equity` scris la 06:06.
- Primele execuții pe codul nou (06:04:01) au mijlocul real și execuția exactă:
  - RAY ieșire: mijloc 1,2053, execuție 1,20434 = mijloc × (1 − 3 pb − spread/2); cost față de mijloc 0,65 USD = modelul. Ultimul preț (1,202) era sub bid, deci codul vechi ar fi vândut la 1,2010 și ar fi costat 2,85 USD. Săritura lovește în ambele sensuri, acum e scoasă.
  - BTC acoperire: 48.801,64 = 48.786,5 × (1 + 3 pb + spread/2); 0,24 USD.
- **De verificat la rularea 8:**
  1. Dacă `supraveghetor.json` arată o revenire la b304543abb26 sau mai veche, reîncarc `broker.py`, `test_cont_02.py`, `test_cont_06.py` și `test_cont_08.py`.
  2. În `executii` de la 06:03:37: `cost_usd` = `cost_model` față de mijloc, 0 execuții mai bune decât mijlocul.
  3. Următorul punct: V6 (`update_stop` fără costul ieșirii în `risk_usd`) sau P0.6 SCHEMA_DATE.md.

## Rularea 8 — 10.12, 07:47 (ora României) — P0.6: schema datelor (SCHEMA_DATE.md) și controlul C11

**Verificarea rulării 7:**
- V4 (`broker._pret_executie`, execuția simulării de la mijlocul cotației) a fost încărcat de rularea 7 la 05:53:58 UTC, cu `test_cont_08`. A intrat în 51558f6712a4, instalată la 06:03:37 cu toate testele trecute pe Windows.
- La 06:04:07 a urmat 2e80c04daef9 ([RADAR], `radar_laborator.py`), instalată la 06:13:39, cu toate testele trecute. Proba ei se termină la 06:23:39. Versiunea bună era încă b304543abb26.
- Efectul V4, pe copia de la 06:43, cu 2 execuții după instalare:
  - RAY ieșire și BTC acoperire, `cost_usd` 0,646 + 0,243 = 0,889 USD, adică exact modelul (spread/2 + 3 pb);
  - 0 execuții mai bune decât mijlocul;
  - eșantionul e mic, se reia la rularea următoare.
  - Observație: `cost_model_usd` este costul față de ultimul preț (`contabilitate.inregistreaza_executie`), nu „modelul”. Până la V4 cele două coincideau. Acum poate fi negativ: RAY −1,57 USD, pentru că ultimul preț era sub bid. E documentat așa în schemă, iar în interogarea standard coloana se numește `fata_de_ultimul`.

**Studiu (copia de la 05:53 UTC, `memorie.db` + WAL):**
- Baza are 44 de tabele și 365 de coloane, scrise de 17 module din cinci culoare. Nicio descriere nu exista.
- Timpul e în ms în 43 de coloane și în **secunde în 6**: `equity.ts`, `log.ts`, `models.ts`, `lab_incercari.ts`, `lab_strategii.adaugat`, `studiu_piete.adaugat`. Codul de acum le tratează corect (verificat: `contabilitate_controale`, `contabilitate_pnl`, `radar_generatii`, `panou`). Capcana rămâne pentru orice interogare nouă.
- Latura e text în `trades.side` (`long`/`short`) și ±1 în `lab_tranzactii`, `studiu_pozitii`, `executii.sens`.
- `vol24` are două sensuri: în `inregistrari` e volumul pe 24 h în USD (1,08 … 8,6e8); în `jurnal_ai` și `studiu_pozitii` e volatilitatea (0 … 0,15).
- `trades.pnl` nu are comisionul de intrare și fundingul. Pe registru, netul pe latură e: LONG +119,62 USD (14 tranzacții), SHORT −277,12 USD (20).
- Calitatea datelor (doar raport, alt culoar):
  - `studiu_pozitii`: 43 de poziții pe 6 piețe cu spread > 5% (CHF 25, spread mediu 13,8%; GBP 14, spread 8,2%) au ret mediu −11,9%. Sunt 6% din poziții, dar dau 36% din Σ ret (−5,13 din −14,39). Fără ele, media e −1,34% în loc de −1,97%. Propunere [AI]/[LAB]: excluderea din studiu a piețelor cu spread > 5% (permisă de reguli).
  - `inregistrari`: contractele cu scadență (ex. `BTC/USD:USD-261208`, expirat pe 8.12) apar cu spread de 1.280 pb.
  - `daily`: 3 rânduri au o/h/l = 0 (doar închiderea: ^VIX, AAVE-USD, SHIB-USD).
  - `news`: 0 știri cu `avail_ts < ts`, deci fără viitor.

**Schimbarea:**
- `pariuai/contabilitate_schema.py` (nou, doar citire). Conține:
  - `TABELE`: fiecare tabel cu scopul, cine scrie, regimul (append-only / upsert / păstrare N zile), cheia și fiecare coloană cu unitate și sens;
  - `INTEROGARI`: 16 interogări standard ale studiului orar (sold registru, reconciliere, P&L pe zi și tip, net pe tranzacție, net pe latură, cost de execuție, controale, capital, bare lipsă, funding, acoperire, laborator, voci, știri legate, spread, avertismente);
  - `CAPCANE`: 10 capcane;
  - `verifica()` și `genereaza_md()`.
- **C11 „Schema datelor documentată”** în `contabilitate_controale`, la fiecare bară. Raportează:
  - tabelele și coloanele nedocumentate;
  - coloanele documentate dispărute;
  - unitatea de timp pe ultimele 50 de valori (ms / s / AAAA-LL-ZZ);
  - interogările standard care nu se mai compilează.
  - O deficiență intră o dată în log. Nu blochează nimic: un culoar care adaugă un tabel nu pică testele, ci primește o deficiență C11 până îl descrie.
- `EXPLAIN QUERY PLAN` cu versiunea schemei în comentariu. Fără ea, cache-ul sqlite3 lasă să treacă o coloană redenumită (găsit în test).
- Între timp, în aceeași dimineață, alte culoare au adăugat **8 tabele noi**: `comp_cicluri`, `comp_instrumente`, `comp_oportunitati`, `comp_portofoliu`, `comp_puls` (compania în umbră), `levier_istoric`, `levier_umbra` ([AI] M12) și `lab_univers` ([LAB]). Exact cazul pentru care există C11. Le-am descris din definițiile lor înainte de încărcare: în total 52 de tabele descrise.
- `SCHEMA_DATE.md` în folderul aplicației, generat din modul (1.155 de rânduri).
- Teste: `test_cont_03` și `test_cont_05` actualizate (11 → 12 controale).

**Cifra (copia reală):**
- tabele documentate: 0/44 → 44/44; coloane: 0/365 → 365/365;
- coloane de timp verificate: 0 → 52, cu 0 greșite;
- interogări standard: 0 → 16/16;
- C11 durează 2,5 ms pe bară; toate cele 12 controale, 0,04 s;
- pe copie, C11 e eficient (populație 112), iar C0–C10 rămân neschimbate (C2 1, C9 4, C10 1).

**Test:** `tests/test_cont_09.py` (5 verificări; pică pe codul vechi: modulul lipsește). Ce acoperă:
- 32 de tabele create cu instrucțiunile CREATE ale aplicației, inclusiv cele 8 noi (dacă modulele lor există), toate documentate;
- 8 abateri prinse: tabel și coloană nedocumentate, coloană redenumită împreună cu interogarea ei, secunde ↔ ms, zi greșită;
- C11 eficient, apoi deficiență, cu o singură intrare în log;
- toate cele 16 interogări rulează pe date sintetice: netul = −13,195 față de `trades.pnl` −10,00;
- MD complet.

**Teste și încărcare:**
- Pe codul unit cu toate actualizările din 10.12 până la 07:31 UTC au trecut **toate cele 81 de suite** cu cp1252, 0 picate. Actualizările unite: V4, [ȘTIRI] GDELT și `stiri_alias`, [RADAR] `radar_laborator`, `radar_marime` și `radar_tranzactii`, [AI] `brain`, `features`, `engine`, `levier` și `company\`, [LAB] `laborator` și `validare_oportunitati`.
- Ultimele rulate, pe versiunile finale: `test_cont_01…09`, `test_ai_26/27`, `test_comp_01`, `test_lab_09/13/14`, `test_radar_10`, `test_stiri_12/13`.
- Durata: ~1 h 45 min pe 2 nuclee. `test_ai_*` antrenează creierul, 15–20 min fiecare. O repornire a mediului la 07:35 a oprit `test_v16/17`, care au fost reluate.
- `test_stiri_01/02` picaseră doar la 12 în paralel (limită de timp) și au trecut la reluare.
- Garda: aa3f9a47f541 a primit „merge bine” la 08:00:54. `contabilitate_controale.py`, `test_cont_03.py` și `test_cont_05.py` erau neschimbate pe calculator (9.12). **Încărcat la 08:01:40 UTC.**
- Nota rulării 9 („rularea 8 nu e pe calculator”) era corectă la 07:42. Acum e depășită: P0.6 e încărcat.

**După încărcare (pasul 6):**
- 2ba50574dcbc (P0.6) a fost instalată la 08:11:48 UTC, cu toate testele trecute pe Windows, și a primit „merge bine” la 08:21:52. E noua versiune bună.
- Aplicația merge: repornită la 08:11:45, log fără erori, `equity` scris la 08:11.
- Pe copia live de la 08:12, `verifica()` dă:
  - **52/52 tabele și 441/441 coloane documentate**. Cele 8 tabele noi (`comp_*`, `levier_*`, `lab_univers`) apăruseră deja în bază; fără descrierea lor de dinainte de încărcare, C11 ar fi avut 8 excepții din prima bară;
  - 63 de coloane de timp verificate, 0 greșite;
  - 16/16 interogări.
- Primul rând C11 în `controale_test` vine la bara 09:00 UTC.

## Rularea 9 — 10.12, 08:47 (ora României) — M10/V6: după mutarea stopului, riscul rămâne pierderea reală la stop

**Verificarea rulărilor 7 și 8:**
- V4 (rularea 7) merge pe calculator: cele 3 execuții de după instalare (06:03:37 UTC → 06:44) au toate mijlocul real („cotatie”) și costul exact al modelului (mijloc × (3 pb + spread/2), abatere maximă 1e-13 USD); 0 execuții mai bune decât mijlocul. RAY ieșire 0,65 USD, BTC acoperire 0,24, AAPLX intrare 1,12: în total 2,01 USD, față de 5,22 cu formula veche (ultimul preț). Încă puține: reverific la ≥ 20 de execuții.
- **Rularea 8 (P0.6, SCHEMA_DATE.md + C11) nu ajunsese pe calculator la 07:30 UTC:** lipsesc `contabilitate_schema.py`, `tests/test_cont_09.py`, `SCHEMA_DATE.md`, iar `contabilitate_controale.py` e cel din 9.12. Între timp s-au instalat 4007f65949b5 ([AI]+[ȘTIRI]), 5bd91e88aef3 ([RADAR]) și 69e4f2d2bead ([AI]/[LAB]), fără fișiere [CONT]. Dacă lipsesc și la rularea 10, P0.6 se reface (numărul `test_cont_09` rămâne rezervat pentru el).

**Studiu (copia de la 06:44 UTC, 6 poziții deschise, 41 de tranzacții):**
- `PaperBroker.update_stop` recalcula `risk_usd = side × (intrare − stop) × unități`, fără comisioane, alunecare și jumătatea de spread de la ieșire (V6, găsit la rularea 6). La deschidere riscul e pierderea reală la stop (C3, 8.12), deci prima mutare a stopului îl scădea brusc.
- Pe cele 6 poziții reale, `update_stop` chemat pe ACELAȘI stop: Σ risc 146,09 declarat → 135,77 USD, față de 145,66 USD pierderea reală la stop (proiecția C3). Cel mai mult la AAPLX #41: 19,56 față de 22,71 USD (−14%).
- Pe zero pierdere (ce face `_trail` după un câștig egal cu riscul): riscul devenea 0,00 USD, deși la stop s-ar pierde 10,04 USD (comisioane + alunecare + spread; 0,92–3,17 USD pe poziție). C3 sare pozițiile cu riscul 0 („fără populație”), deci exact pozițiile mutate nu mai erau controlate.
- Istoric: o singură mutare de stop din 41 de tranzacții (IOTX #37, 10.12 ~04:00). „Stop de protecție a profitului” a închis cu −0,20 USD fără funding: un salt al ultimului preț pe o piață cu spread 5,2% (bara 02:00) a urcat stopul peste intrare, iar ieșirea s-a făcut sub el (spread 1,17%). E V3 (stopul pe ultimul preț, [AI]).
- Cu limitele de acum (stop zilnic 100%), riscul nu poate refuza nicio intrare: bugetul zilei e ~9.700 USD, iar riscul deschis ~146 USD. Cu limitele porții (3%), o poziție pe zero pierdere ține 1–3 USD din 300.

**Schimbarea (`pariuai/broker.py`, culoarul meu):**
- `PaperBroker.risc_la_stop(simbol)`: pierderea dacă poziția se închide la stop, cu aceeași definiție ca la deschidere și ca proiecția C3: intrare − execuția la stop (bid/ask − alunecare) + comisioanele de intrare plătite + comisionul de ieșire; 0 dacă stopul păstrează câștig și după costuri. Spreadul e cel al ultimei bare (`inregistrari`, aceeași sursă ca C3); fără date, 0,0005.
- `update_stop`: `risk_usd = risc_la_stop(...)`. Stopul pe câștig peste costuri eliberează în continuare bugetul (riscul 0).
- `add` (piramidare, încă nefolosită: 0 adăugări): riscul nu scade sub pierderea reală la stop a poziției mărite (`max(vechi + adăugare, real)`).
- Pe bani reali (`LiveBroker.update_stop` → `super()`) se schimbă doar cifra riscului, nu ordinele. Nu schimbă decizii, mărimi, stopuri, limite sau numărul de tranzacții.
- Atins în afara culoarului (minim): `tests/test_audit.py`, o aserțiune din `test_piramidare` („riscul == 0 pe zero pierdere” → „0 < riscul < 0,5% din noțional”: doar costurile).

**Cifra (copia reală, aceleași 6 poziții):**
- `update_stop` pe același stop: Σ risc 135,77 → 145,66 USD = pierderea reală (abatere 0,00 USD; înainte −9,89 USD, −6,8%);
- pe zero pierdere: 0,00 → 10,04 USD = pierderea reală;
- C3 pe pozițiile mutate: 0/6 → 6/6 controlate, toate x = 1,000 (eficient).

**Test:** `tests/test_cont_10.py` (6 verificări; pe codul vechi pică toate 6):
1. același stop, LONG/SHORT, spread 2 / 50 / 122 pb: riscul rămâne cel de la deschidere (< 0,5%) și = exact numerarul pierdut la închiderea pe stop;
2. zero pierdere: riscul = costurile pierdute la stop (vechi 0);
3. stop peste costuri → 0; stop la +5 pb (sub costuri) → > 0;
4. C3 vede poziția pe zero pierdere, x = 1,000;
5. piramidare: riscul după adăugare (17,27 USD) acoperă pierderea reală la stop (vechi 14,75);
6. AAPLX #41 real: 22,71 USD (vechi 19,56), pe zero pierdere 3,17 (vechi 0,00).

**Propuneri, fără să le schimb:**
- [AI]: V3 la IOTX #37: stopul de protecție a profitului s-a mutat după un salt al ultimului preț (spread 5,2%) și a închis pe pierdere. `_trail` pe mijloc (sau `best` doar din bare cu spread normal) l-ar fi evitat.
- [AI]: eticheta „stop de protecție a profitului” (`in_profit = side × (stop − intrare) > 0`) ignoră costurile: #37 a ieșit cu −0,20 USD. Cu `broker.risc_la_stop(...) == 0` eticheta ar fi corectă.

**Stare (07:57 UTC): gata, neîncărcat.** Pe 5bd91e88aef3 plus schimbarea au trecut toate cele 77 de suite cu cp1252 (`test_audit`, `test_v16` și `test_v17` reluate singure: la 6 în paralel pe 2 nuclee depășeau 25 de minute la antrenarea creierului). Pe codul de pe calculator de la 07:31 UTC ([AI] `engine.py` cu `_companie`, `levier.py`, `company\`, [LAB] `laborator.py`, `validare_oportunitati.py`) au trecut `test_comp_01`, `test_ai_17/19/27`, `test_cont_01…08` și `10`, `test_audit`, `test_v16/17`, `test_lab_09/13/14` și `test_radar_10`; `broker.py` și `test_audit.py` sunt neschimbate pe calculator (05:53:58 și 7.12). Garda a fost ocupată toată fereastra (07:40–07:57): 69e4f2d2bead în probă până la 07:48:56, aa3f9a47f541 în teste de la 07:39:27, instalată la 07:50:51, în probă până la 08:00:51. N-am încărcat.
- Pachetul e pe calculator în `cont_gata\rularea9\` (`pariuai\broker.py`, `tests\test_audit.py`, `tests\test_cont_10.py`, `CITESTE.txt`).

**Pentru instanța [CONT] de la 09:47 (rularea 10):** V6 e făcut aici; nu-l reface. Pași:
1. Re-stage `pariuai\broker.py` și `tests\test_audit.py`. Dacă sunt neschimbate (05:53:58 UTC și 7.12), copiază peste ele fișierele din `cont_gata\rularea9\` și adaugă `test_cont_10.py`, după gardă. Altfel, refă schimbarea peste versiunea nouă (`risc_la_stop`, `_spread_ultim`, `update_stop`, `add`).
2. Apoi intrarea [CONT] în AUDIT.md (textul e mai jos).
3. Rularea 8 (P0.6) nu e pe calculator. Dacă `contabilitate_schema.py` tot lipsește, P0.6 se reface (`test_cont_09` e rezervat pentru el).

Textul pentru AUDIT.md: „[CONT] (10.12) — V6: după mutarea stopului, `risk_usd` rămâne pierderea reală la stop. Fișiere: `pariuai/broker.py` (`risc_la_stop`, `update_stop`, `add`), `tests/test_cont_10.py` (nou), `tests/test_audit.py` (o aserțiune din `test_piramidare`). De ce: `update_stop` recalcula riscul fără comisioane, alunecare și spread; la zero pierdere devenea 0, iar C3 nu mai vedea poziția. Cifra pe cele 6 poziții reale: după `update_stop` pe același stop, Σ risc 135,77 → 145,66 USD = pierderea reală (−6,8% → 0,00); pe zero pierdere 0,00 → 10,04 USD; C3 pe pozițiile mutate 0/6 → 6/6 (x = 1,000). Nu schimbă decizii, mărimi, stopuri, limite sau numărul de tranzacții (stopul zilnic e 100%). Detalii: JURNAL_CONTABILITATE.md, rularea 9.”

**[Rularea 8, 08:02 UTC] Pentru rularea 10:** P0.6 (`contabilitate_schema.py`, C11, `test_cont_09.py`, `SCHEMA_DATE.md`) a fost încărcat la 08:01:40 UTC. Nu-l reface.
- Dacă `date\supraveghetor.json` arată o respingere, pachetul e în `cont_gata\rularea8\` (aceleași 6 fișiere): reparația e prima treabă, apoi reîncărcarea.
- V6 (rularea 9, `cont_gata\rularea9\`) nu atinge fișierele P0.6. Se încarcă după gardă, ca separat.
- C11 numără acum 12 controale. `test_cont_10` nu depinde de numărul lor. Verificat: pachetul `cont_gata\rularea9\` peste P0.6 trece `test_cont_03`, `05`, `09` și `10`, cu cp1252.

## Rularea 10 — 10.12, 09:47 (ora României) — V6 + reparația C11 (gata, NEÎNCĂRCAT: garda ocupată)

**Pentru instanța [CONT] următoare: încarcă pachetul `cont_gata\rularea10\` după gardă** (citește `CITESTE.txt`). Nu reface V6 și nici C11. Verifică întâi că `pariuai\broker.py` nu are `risc_la_stop` și că `contabilitate_controale.py` nu are `DOC_INCOMPLETA`. Fișierele și mtime-urile de bază sunt în `CITESTE.txt`. `contabilitate_schema.py` se schimbă des (alte culoare își descriu acolo tabelele): din el se ia doar fraza din `genereaza_md`.
- Textul pentru AUDIT.md e la finalul secțiunii.
- `test_cont_10` și `test_cont_11` sunt ale acestui pachet. K2 (rularea 11) are `test_cont_12`, A5 (rularea 12) are `test_cont_13`.

**Verificarea rulărilor 7–9 (copia de la 07:52 UTC):**
- **V4** (rularea 7, execuția de la mijlocul cotației): 9 execuții după instalare (06:03:37 → 07:51). Costul față de mijloc este exact cel din model (mijloc × (3 pb + spread/2)), cu abaterea maximă 0,000 USD. Nicio execuție nu e mai bună decât mijlocul.
  - Înainte: din 41 de execuții cu cotație, 7 erau mai bune decât mijlocul; Σ cost 10,28 USD, față de 17,79 USD cât cere modelul.
- **P0.6** (rularea 8): ajuns la 08:01:40, „merge bine” la 08:21:52.
  - Pe copia live de la 09:20: C11 eficient, 55/55 tabele, 484/484 coloane, 68 de coloane de timp, 0 greșite, 16/16 interogări.
  - Primul rând C11 (bara 09:00) e „eficient”, 0 din 138.
- **V6** (rularea 9): nu e pe calculator.
- Am refăcut P0.6 de la zero (52 de tabele / 441 de coloane, C11, `test_cont_09`) până să văd că rularea 8 îl încărcase la 08:01. Varianta mea e abandonată. Învățat: înainte de un punct mare, re-listează `pariuai\` (o instanță mai veche poate încă rula).

**Problema găsită: C11 bloca celelalte culoare.**
- Cum era: P0.6 număra ca deficiență orice tabel sau coloană nouă nedescrisă. `test_cont_09` cerea ca toate tabelele create de codul de acum (store, levier, company, neuronal, scenarii) să fie documentate.
- Simulat pe o copie a codului:
  - un tabel nou în `levier.SCHEMA` ([AI]) → pică `test_cont_09`;
  - un tabel nou în `store.py` → pică `test_cont_03`, `05` și `09`.
  - Supraveghetorul ar fi respins actualizarea acelui culoar și i-ar fi șters fișierele noi.
- S-a văzut deja de trei ori azi: [AI] la 08:45 (`comp_candidati*`), [LAB] la 10:00 (`lab_levier`) și [LAB]/K3 la 10:28 (`comp_manifest`, `comp_maturizare`) au trebuit să-și scrie tabelele în `contabilitate_schema.py` (fișierul [CONT]) ca să le treacă actualizarea.

**Schimbarea (în pachet):**
- **V6** (din rularea 9, neschimbat): `broker.py` (`risc_la_stop`, `_spread_ultim`, `update_stop`, `add`) și o aserțiune în `test_audit.py`.
- **`contabilitate_controale._c11`:**
  - tabel sau coloană nouă fără descriere → „documentație incompletă”: intră o dată în log și în `controale_test`, dar nu e deficiență și nu intră în `deficiente` sau în rezumat;
  - coloană documentată dispărută, unitate de timp greșită sau interogare standard stricată → deficiență, ca înainte;
  - `cifra` are acum `de_documentat` și `grave`.
- **`test_cont_09`:** verifică pe instrucțiunile CREATE ale bazei reale din 10.12, 07:52 (52 de tabele, 441 de coloane, fixe). Abaterile se măsoară față de starea de pornire. Pe codul de acum, ce e nou e doar raportat.
- **`test_cont_11.py` (nou, 2 verificări):**
  1. în proces: tabel + coloană noi → „documentație incompletă” (2, o dată în log, deficiențe 0 → 0); coloană documentată redenumită → deficiență;
  2. pe o copie a codului cu un tabel nou în `store.py` și un tabel + o coloană nouă în `levier.SCHEMA`: `test_cont_03`, `05` și `09` trec.
  - Pe codul de dinainte pică ambele verificări (`DOC_INCOMPLETA` lipsește; în copie pică `test_cont_03`, `05` și `09`).
- `contabilitate_schema.py`: doar fraza din antetul `SCHEMA_DATE.md`. `SCHEMA_DATE.md` e regenerat (58 de tabele descrise; pe copia de la 09:20: 55/55).

**Cifra:**
- Testele [CONT] care pică atunci când alt culoar adaugă un tabel nedescris: **3/3 → 0/3**.
- Pe baza reală, C11 rămâne eficient (55/55 tabele, 484/484 coloane, 4 ms). C0–C10 neschimbate (C2 1, C9 4, C10 1).
- **V6** pe cele 4 poziții deschise (copia de la 07:52), cu `update_stop` pe același stop: Σ risc 88,38 USD față de 95,95 USD cât ar pierde la stop (−7,9%); acum 95,95 = pierderea reală. Pe zero pierdere: 0,00 → 7,52 USD.
- Stopul zilnic e 100%, deci bugetul nu se strânge: nu se taie nicio tranzacție.

**Testele (cloud, cp1252, OMP_NUM_THREADS=1):**
- pe codul de pe calculator de la 10:00 UTC + pachetul: 76/76 de suite rapide (inclusiv `test_cont_01…11`, `test_comp_02`, `test_lab_16`);
- pe codul de la 09:00 + pachetul: suitele lente trec: `test_audit` 2.161 s, `test_v16` 1.311 s, `test_v17` 1.122 s, `test_v18` 1.055 s, `test_v19` 546 s, `test_simulare` 1.093 s, `test_radar_01`, `test_ai_11/12/15` (+ `test_ai_01/03/04/06` pe codul de la 07:52 + pachetul);
- pe schema de la 10:28: `test_cont_03/05/09/10/11` trec.
- Notă pentru rulările următoare: fără `OMP_NUM_THREADS=1`, 2 suite lente în paralel pe 2 nuclee depășesc 30 de minute (`test_audit`, `test_v17`).

**De ce n-am încărcat:**
- garda a fost ocupată toată fereastra mea: 2ba50574dcbc, a0092f29c8ef, dd2f7f3d5c99, ede3289d4448, c80cccfd5758, 8f883f87b230 în teste sau probă în timp ce rulau suitele mele;
- la 10:29:02 a venit 3f5d218640fa, în probă până la 10:51:35. Am așteptat 15 minute (10:29–10:44), apoi m-am oprit.

**Text pentru AUDIT.md (la încărcare):** „[CONT] (10.12) — V6 + C11 care nu mai blochează alte culoare. Fișiere: `pariuai/broker.py` (V6: `risc_la_stop`, `update_stop`, `add`), `pariuai/contabilitate_controale.py` (C11: tabel / coloană nouă = „documentație incompletă”, nu deficiență), `pariuai/contabilitate_schema.py` (o frază), `SCHEMA_DATE.md`, `tests/test_cont_09.py` (pe baza din 10.12), `tests/test_cont_10.py` și `tests/test_cont_11.py` (noi); în afara culoarului, `tests/test_audit.py` (o aserțiune). De ce: (1) `update_stop` lăsa riscul fără costuri, 0 pe zero pierdere; (2) un tabel nou nedescris în `store.py` sau `levier.py` pica `test_cont_03/05/09` și ar fi respins actualizarea altui culoar ([AI], [LAB] și K3 au scris azi în `contabilitate_schema.py` ca să treacă). Cifra: risc după `update_stop` 88,38 → 95,95 USD = pierderea reală (4 poziții), 0 → 7,52 USD pe zero pierdere; testele [CONT] care pică la un tabel nou al altui culoar: 3/3 → 0/3; C11 pe baza reală tot eficient (55/55, 484/484). Nu schimbă decizii, mărimi, stopuri, limite sau numărul de tranzacții. Detalii: JURNAL_CONTABILITATE.md, rularea 10.”

## Rularea 11 — 10.12, 10:47 (ora României) — ÎN CURS (notă la 09:10 UTC): K2, CFO și CRO ai companiei

**Pentru instanța [CONT] de la 11:47 (rularea 12):** rularea 11 face **K2** (`company/finance.py` nou, `company/risk_control.py`, 2 rânduri în `company/orchestration.py`, `contabilitate_schema.py` +2 tabele, `tests/test_cont_12.py`). Nu-l reface. Pachetul gata e în `cont_gata\rularea11\` (cu `CITESTE.txt`); suitele rulează în cloud (~1 h 45). Dacă la 11:47 `pariuai\company\finance.py` lipsește de pe calculator și nu există o secțiune „Rularea 11” completă mai jos, încarcă pachetul după gardă (refă unirea dacă `orchestration.py` / `contabilitate_schema.py` s-au schimbat după 08:45 UTC). Numărul `test_cont_12` e al lui K2; `test_cont_10` (V6) și `test_cont_11` (reparația C11) rămân rezervate rulării 10, care încă nu e pe calculator (`broker.py` 05:53:58, `contabilitate_controale.py` 08:01:35).

## Rularea 12 — 10.12, 11:47 (ora României) — A5: poarta pentru bani reali numără numai tranzacțiile primare

**Verificarea rulărilor anterioare:** rularea 8 (P0.6) e singura instalată din ultimele cinci; V6 + C11 (rularea 10) și K2 (rularea 11) nu erau pe calculator la 09:51 UTC (`broker.py` 05:53:58, `contabilitate_controale.py` 08:01:35, `company\finance.py` lipsă; instanțele lor încă rulau suitele). Le-am lăsat lor (fișiere diferite de ale mele). Registrul la 09:52 UTC: 10.000 + Σ `jurnal_contabil` (416 rânduri) = numerarul (9.700,52 USD), abatere 0,00; ultima reconciliere pe bară e cea de la 08:00 UTC (bara 09:00 lipsește: repornirea de la 09:41).

**Problema (auditul 7ef2fed, A5):** `Engine._gate_real` număra pentru „620 de tranzacții (protocol)” toate închiderile din simulare: `SELECT … FROM trades WHERE exit_ts IS NOT NULL AND mode='simulare'`. Protocolul („Verdictul de promovare”) cere „≥ 620 de tranzacții PRIMARE închise … nu număra hedge, fill parțial, rollover sau poziție de studiu” și „publică separat long primar și short primar, P&L, n”.

**Studiul pe copia reală (09:54 UTC):**
- 44 de tranzacții în simulare, 39 închise: **5 primare** (toate SHORT, intrate pe 6.12 20:42–21:00 UTC, −99,94 USD) și **34 de învățare** (U1, 25% din risc: 17 LONG +43,31 / 17 SHORT −160,57 USD); 5 de învățare deschise.
- În afara `trades`: 45 de ajustări de acoperire BTC (−84,87 USD) și 768 de poziții de studiu.
- Nicio intrare primară din 6.12 21:00 UTC (3,5 zile); ritmul cerut de protocol: 620 / 90 = 6,89 primare pe zi. Toate intrările de după sunt de învățare (12,45 pe zi în total).
- Un rând din `trades` = un episod pe simbol după netting (o poziție pe simbol; `add` actualizează același rând), deci rândul închis e unitatea cerută de protocol.

**Schimbarea:**
- `pariuai/contabilitate_poarta.py` (nou): `cohorta(store, mod)` — primare / învățare (eticheta „[învățare]”, aceeași ca `engine.ETICHETA_INVATARE`), pe laturi, P&L pe latură, primare deschise, ajustări de acoperire, poziții de studiu, cât mai lipsește; `rand_poarta(c)` — rândul poarții.
- `pariuai/engine.py` (în afara culoarului, 3 rânduri în `_gate_real`): rândul „620” vine din cohortă; poarta întoarce și `cohorta`. Numai citire: nu schimbă decizii, mărimi, stopuri, limite, opțiuni sau numărul de tranzacții.
- Panoul arată rândul nou fără alte schimbări (`#gate` afișează `cerinta` / `valoare`).

**Cifra (aceeași copie):** rândul „620” al poarții: **39 → 5 primare** („5 primare (LONG 0: +0.00 USD / SHORT 5: −99.94 USD); în afara cohortei: 34 de învățare, 45 ajustări de acoperire, 768 poziții de studiu”); lipsesc 615. Poarta rămâne închisă (era și înainte, pe 7 rânduri). Pe un cont sintetic cu 100 de zile de avantaj și 700 de închideri de învățare, vechiul cod deschidea poarta; acum o ține închisă numai rândul „620”.

**Test:** `tests/test_cont_13.py` (4 verificări; pe codul vechi pică la prima: rândul număra 700 și era „ok”):
1. 700 de învățare + 0 primare, 100 de zile cu avantaj: rândul „620” închis, singurul rând picat;
2. 619 primare → închis (lipsește 1); 620 → trece; LONG 400 (+800,00) / SHORT 220 (−220,00) separat; 300 de învățare, 50 de acoperiri, 80 de poziții de studiu, 7 primare deschise nu se numără;
3. cazul real din 10.12: 5 primare (SHORT, −99,94), nu 39; 34 de învățare (−117,26);
4. modul real nu intră în simulare; `why` None / spații = primară; poarta serializabilă (JSON).
`test_lab_10` (poarta [LAB]) trece neschimbat. `test_cont_13` trece și cu pandas 2.2.3.

**Propuneri, fără să le schimb:**
- [LAB] (`validare_poarta`): statistica poarții (LCB, DSR, MDD) se calculează pe tot contul, deci include intrările de învățare (34 din 39 de închideri). Pentru candidatul înghețat, protocolul cere seria lui; cohorta de aici dă filtrul (`contabilitate_poarta.este_invatare`).
- [AI]: 0 intrări primare în 3,5 zile; ceasul celor 620 stă la 5. Ritmul cerut e 6,89 pe zi.
- Rândul „90 de zile” numără de la primul rând din `equity`; protocolul cere 90 de zile consecutive ale candidatului înghețat.

**Stare:** toate cele 88 de suite trec cu cp1252 pe codul de pe calculator de la 09:52 UTC (87 + `test_cont_13`; `test_audit` 853 s, `test_v16/17` ~765 s, `test_simulare` 700 s). Încărcat la 10:29 UTC, după „merge bine” 8f883f87b230 (10:28:01): `pariuai\contabilitate_poarta.py` (nou), `pariuai\engine.py` (bază 09:29:33, neschimbată până la încărcare), `tests\test_cont_13.py` (nou). Numărul `test_cont_13` e al rulării 12.

**Verificat pe stație (10:44 UTC):** instalat în 3f5d218640fa la 10:41:35 (împreună cu [LAB] K3; „toate testele au trecut”), în probă până la 10:51:35; aplicația merge (log 10:41:51–10:42:22, 0 erori); `engine.py` de pe calculator = cel încărcat. Pe baza de la 10:43: rândul porții „5 primare (LONG 0: +0.00 USD / SHORT 5: −99.94 USD); în afara cohortei: 34 de învățare, 45 ajustări de acoperire, 772 poziții de studiu”.

**Pentru instanța [CONT] următoare:** A5 rămâne nebifat până intră K2 (rularea 11). Dacă `date\supraveghetor.json` arată o respingere după 10:29 UTC, fișierele sunt în `cont_gata\rularea12\`. Rândul porții se verifică în panou: „5 primare (LONG 0 … / SHORT 5 …)” la 10.12.

## Rularea 13 — 10.12, 12:47 (ora României) — ÎN CURS (notă la 11:35 UTC): încarc pachetul rulării 10 (V6 + C11)

**Pentru instanța [CONT] de la 13:47 (rularea 14):** rularea 13 încarcă `cont_gata\rularea10\` (V6 + C11), neschimbat, după gardă; nu-l reface și nu-l încărca în paralel. Suitele rulează în cloud pe codul de la 10:52 UTC + pachet (`test_cont_03/05/09/10/11/13` trec; `test_audit` 1.575 s, `test_v16` 236 s trec; `test_v17` reluat singur: în paralel a depășit 30 de minute în cloud). Dacă la 13:47 `pariuai\broker.py` nu are `risc_la_stop` și nu există mai jos o secțiune „Rularea 13” completă, încarcă tu pachetul după gardă (bazele: `broker.py` 05:53:58, `contabilitate_controale.py` 08:01:35, `contabilitate_schema.py` 10:28:20, `test_audit.py` 7.12, `test_cont_09.py` 08:01:35 UTC). K2 (rularea 11) tot nu e pe calculator (`company\finance.py` lipsă); `orchestration.py` s-a schimbat la 10:28:19, deci K2 trebuie reunit.
- Pe copia reală de la 10:52 UTC, C11 vechi a dat deja o alarmă falsă pe bara 10:00 („deficiență, 9 din 148”: cele 9 tabele `acad_*` ale Academiei, nedescrise); cu pachetul e „documentație incompletă”, 0 grave.

## Rularea 11 — rezultat (11:51 UTC): K2, CFO și CRO ai companiei — GATA, NEÎNCĂRCAT (garda ocupată toată fereastra)

**Verificarea rulărilor 8–10:**
- P0.6 (rularea 8): pe calculator din 08:11:48 UTC (2ba50574dcbc, „merge bine” 08:21:52). Pe copia de la 08:52, `verifica()` dă 52/52 de tabele, 441/441 de coloane, 63 de coloane de timp (0 greșite) și 0 excepții.
- V6 (rularea 9) și reparația C11 (rularea 10) **nu sunt pe calculator** la 09:04 UTC: `broker.py` e cel din 05:53:58, `contabilitate_controale.py` cel din 08:01:35. Rularea 10 a scris ultima dată în jurnal la 08:22 UTC; garda a fost ocupată până la 09:06 (a0092f29c8ef, apoi dd2f7f3d5c99). Nu le-am atins (alte fișiere decât K2), ca să nu dublez o încărcare a rulării 10.

**De ce K2:** e primul punct [CONT] nebifat al planului (COMPANIA, Cosmin 10.12 09:06). Compania în umbră n-avea cont: nicio equity, niciun P&L în USD, iar CRO primea mereu `pierdere_zi_pct = pierdere_totala_pct = 0` (stopul ei nu putea acționa).

**Studiu (copia de la 08:52 UTC: 84 de cicluri, 79 evaluate, 331 de poziții, 325 maturizate):**
- Capitalul nu era alocat o singură dată: un ciclu ține pozițiile 6 h, deci sunt vii 6 cicluri deodată. Citit ca „fiecare ciclu = tot capitalul” (cum raportează `net_companie_pb`), expunerea simultană ajungea la **6,0×** capitalul (în medie 2,19×; peste 1× la 51 din 84 de bare). Pe 7.12 ar fi fost −1.124,87 USD (−11,2%): stopul zilnic și cel total atinse, nevăzute.
- Cu tranșe (fiecare ciclu primește 10.000 / 6 = 1.666,67 USD, ponderile CRO se aplică tranșei): expunerea maximă 1,0×.

**Schimbarea:**
- `pariuai/company/finance.py` (nou, CFO):
  - contul virtual: 10.000 USD, fără fluxuri externe, tranșe de 10.000 / 6;
  - registrul `comp_registru`, append-only (declanșatoare SQLite): la maturizare, 4 rânduri pe poziție: brut (mijloc→mijloc), comision (intrare + ieșire), spread (spread/2 + alunecare, la intrare și la ieșire), funding. Formulele sunt cele ale motorului de scenarii, deci Σ = noțional × netul realizat, exact;
  - `verifica()`: Σ pe birouri = total; Σ pe poziție = sursa (`comp_portofoliu`); Σ pe ciclu = tranșa × `net_companie_pb`; capitalul alocat ≤ 1; zero fluxuri externe; pozițiile fără preț de ieșire;
  - `situatie()`: equity, drawdown, pe tip, pe birou, pe latură, pe zi. Nerealizatul nu intră.
- `pariuai/company/risk_control.py` (CRO):
  - `stare_cont(T)`: equity-ul realizat până la T (ts + 6 h ≤ T), pierderea zilei (față de 00:00 UTC) și cea totală (față de vârf, ca stopul contului demo);
  - `limite_efective`: 3% / 10% certificate sau ale proprietarului, dacă sunt mai stricte. Valorile de pe demo (100%) nu slăbesc nimic. Din `setari.json` se citesc doar cele două stopuri (fără `config.load`, fără seif);
  - `betas` (β față de BTC din 336 h de randamente la mijloc, fără viitor) și `stres_comun` (BTC ±10%);
  - registrul `comp_risc` pe fiecare bară;
  - `evalueaza(..., limite)`: motivul veto-ului spune pierderea și limita.
- `pariuai/company/orchestration.py` (în afara culoarului, minim; variabila CRO se numește `st_cro`, ca să nu se confunde cu `st` din bucla birourilor):
  - `_con` creează cele 2 tabele;
  - `_bara` dă CRO pierderile din `stare_cont` și scrie `comp_risc`; o eroare lasă verdictul ca înainte;
  - `ciclu` cheamă `finance.inregistreaza` după evaluare, într-un try separat.
- `contabilitate_schema.py`:
  - +2 tabele K2 și unitatea „%”;
  - am descris, din definițiile lor, cele **16 tabele `acad_*`** ale Academiei și ale coordonatorului ([LAB] K3, instalate pe calculator la 09:29 și 10:52 UTC fără descriere). Fără ele, C11 ar fi avut 16 excepții;
  - fraza rulării 10 din antetul MD;
  - `SCHEMA_DATE.md` regenerat: 78 de tabele, 1.691 de rânduri.

**Cifra (copia reală, înainte → după):**
- Contul companiei: inexistent → 325 de poziții, 1.300 de rânduri. Equity 10.000 → **9.696,37 USD (−3,04%)**, drawdown maxim −3,06%.
- Pe tip: brut −115,67, comision −50,46, spread + alunecare −146,92, funding +9,42 = **−303,63 USD**. Costurile (197,38 USD) sunt 65% din pierdere.
- Pe zi (UTC, la realizare): 7.12 −187,48 (−1,87%), 8.12 −103,16 (−1,05%), 9.12 +12,43 (+0,13%), 10.12 −25,42 (până la 06:00).
- Pe latură: LONG 288 de poziții −290,66; SHORT 37, −12,97.
- Pe birou: E03 +13,58 (singurul pe plus), C03 −97,87, C01 −58,47, C04 −53,07, C02 −42,47, R03 −39,65, R01 −8,12, E02 −7,29, E01 −6,37, I01 −3,90.
- Identitățile, toate ok:
  - Σ birouri − total: 0,00;
  - poziție − sursă: max 1,8e-15 USD;
  - ciclu − evaluare: 46 de cicluri, max 7,1e-15;
  - fluxuri externe: 0; poziții fără preț de ieșire: 0;
  - capital alocat: 6,0× → 1,0×.
- CRO, reluat bară cu bară (registrul cunoscut la T):
  - pierderi reale la 84/84 de bare (înainte: 0 la toate);
  - ziua cea mai rea −1,98%, totalul cel mai rău −3,06%, deci **0/84 de stopuri**: nicio decizie schimbată pe istoric.
- Stresul BTC −10%: în medie −1,78% din equity, cel mai rău −6,14%. La **24/84 de bare** ar depăși stopul zilnic (3%). β median 0,57 (p10 0,15, p90 0,78) pe 105 piețe.
- C11 pe copie, după un ciclu al companiei și un pas al Academiei cu codul final: 75/75 de tabele, 683/683 de coloane, 104 coloane de timp (0 greșite), 16/16 interogări. Pe baza veche erau 52/52; fără descrierile noi ar fi fost 59/75.

**Test:** `tests/test_cont_12.py` (6 verificări; pe codul vechi pică la import):
1. descompunerea = motorul de scenarii (LONG/SHORT, 4 cazuri);
2. registrul pe compania sintetică: 4 rânduri pe poziție, identitățile (abatere 0), append-only, idempotent;
3. 6 cicluri suprapuse: 6,0× → 1,0×;
4. o pierdere de −4,1% azi: CRO dă veto la bara următoare (deși demo are 100%), nu și la bara de dinainte (fără viitor); `comp_risc` pe fiecare bară;
5. limitele: 100% → 3/10; proprietarul 2/8 → 2/8;
6. stresul: β ETH estimat 2,03 (adevărat 2,0), fără istoric β implicit.
- Trece și cu pandas 2.2.3.

**Teste și unire:**
- Pe codul de la 08:45 + K2: toate suitele trec cu cp1252. `test_audit`, `test_simulare` și `test_v16…19` au depășit 40 de minute la rularea în paralel (antrenarea creierului pe 2 nuclee) și au trecut reluate singure.
- Între timp au venit 6 actualizări ale altor culoare: [RADAR] 09:07; [LAB] K3 09:29; [LAB] / [CONT] A5 / [RADAR] 10:28; [ȘTIRI] / [LAB] 10:52; [AI] K1 r28 / [LAB] A3 11:29. Unirea:
  - `orchestration.py`: 3 căi (git merge-file), fără conflicte, peste K3 (manifest, maturizare) și K1 r28;
  - `contabilitate_schema.py`: peste `lab_levier`, `comp_manifest`, `comp_maturizare`, `lab_examen2*`.
- Pe codul final (tot ce era pe calculator la 11:29 + K2) trec 17 suite cu cp1252: `test_cont_03/05/09/12/13`, `test_comp_01/02/03`, `test_radar_11/12/13`, `test_lab_15/17/18`, `test_ai_28/29/30`. Pe codul de la 10:28 + K2 trec 84 de suite. Celelalte 8 (`test_ai_01/03/04/06/11/12/15`, `test_cont_01`: antrenarea lungă a creierului) au trecut pe codul de la 08:45, iar fișierele lor nu s-au schimbat de atunci.
- Și cu pachetul rulării 10 deasupra (V6 + C11) trec `test_cont_01…12`, `test_comp_01/02` și `test_radar_11/12`.
- Notă pentru [AI]: `company/desks.py:25` dă FutureWarning cu pandas 2.2 (`fillna` pe coloane object).

**Statut K2:** IMPLEMENTAT ÎN COD ✔, TESTAT SINTETIC ✔, TESTAT PE REPLAY REAL ✔, VERIFICAT PE STAȚIE după instalare, VALIDAT STATISTIC (nu se aplică).
- Rămân din K2: stresul comun ca limită (azi doar măsurat: ca limită ar fi redus expunerea la 24/84 de bare, deci întâi trebuie măsurat costul); reparațiile §1.4 care țin de contabilitate și risc (V6 e gata, în `cont_gata\rularea9\`).

**Pentru alte culoare (fără să schimb):**
- [RADAR] K5: „net pe bară” și „expunerea medie 44%” sunt pe ciclu (tot capitalul pe fiecare ciclu). Efectul real pe capital e 1/6 din „net pe bară”, iar expunerea simultană a fost în medie 2,19×. Propun ca panoul să arate equity-ul CFO: `finance.situatie(con)`.
- [AI] K1/K6: cele 37 de SHORT au pierdut 12,97 USD, cele 288 de LONG 290,66 USD.

**Stare (11:51 UTC): gata, neîncărcat.**
- Garda a fost ocupată toată fereastra de 15 minute (11:36–11:51 UTC): a5e654042c9f ([AI] K1 r28, [LAB] A3) era în teste de la 11:29:39, instalată la 11:42:54 și în probă până la 11:52:54. N-am încărcat.
- Pachetul final e în `cont_gata\rularea11\` și înlocuiește pachetul de la 09:10. Este unit peste codul de pe calculator de la 11:29 UTC; `CITESTE.txt` dă bazele (mtime și octeți) fiecărui fișier.

**Pentru rularea 13 (V6 + C11, în curs) și rularea 14:**
1. `cont_gata\rularea11\pariuai\contabilitate_schema.py` e un supraset, cu baza 11:29:10 UTC (56.429 octeți, cu `lab_examen2*` de la [LAB] A3). Conține:
   - fraza rulării 10 din antetul MD;
   - cele 2 tabele K2;
   - cele 16 tabele `acad_*` (alarma falsă C11 „9 din 148” de la bara 10:00 dispare).
   Rularea 13 îl poate încărca în locul schemei din `cont_gata\rularea10\`, care are baza 08:45 și ar șterge `comp_manifest`, `comp_maturizare`, `lab_levier` și `lab_examen2*`. Tabelele K2 descrise înainte de cod nu dau nicio alarmă.
2. Rularea 14 (sau rularea 13, dacă încă rulează) încarcă K2 după gardă:
   - `pariuai\company\finance.py` (nou), `pariuai\company\risk_control.py`, `pariuai\company\orchestration.py`, `tests\test_cont_12.py` (nou), `SCHEMA_DATE.md` și, dacă n-a intrat deja, `contabilitate_schema.py`;
   - dacă `orchestration.py` s-a schimbat după 11:29:10 UTC (36.619 octeți), unirea se face pe 3 căi (`git merge-file`). Modificările K2 sunt 5 bucăți mici: importurile `_cfo`/`_cro`, cele 2 `executescript` din `_con`, `st_cro` + `evalueaza(..., limite)` în `_bara`, `scrie_risc` înainte de `commit` și `rez["cfo"]` în `ciclu`;
   - `risk_control.py` are baza din 7.12 (2.664 octeți);
   - apoi intrarea [CONT] în AUDIT.md: textul de mai jos, cu ora încărcării.
- Bifa din PLAN (K2, „Progres”) se pune după instalare.

Textul pentru AUDIT.md este cel de mai jos, între ghilimele.

„[CONT] HH:MM (10.12) — K2: CFO și CRO ai companiei. Contul virtual, registrul append-only și stopurile calculate din equity-ul companiei. Fișiere: `pariuai/company/finance.py` (nou), `pariuai/company/risk_control.py` (`stare_cont`, `limite_efective`, `betas`, `stres_comun`, `scrie_risc`, `evalueaza(..., limite)`), `pariuai/contabilitate_schema.py` (+2 tabele K2, unitatea „%”, descrierea celor 16 tabele `acad_*` ale [LAB] K3, pentru C11), `SCHEMA_DATE.md` (regenerat), `tests/test_cont_12.py` (nou); în afara culoarului, minim: `pariuai/company/orchestration.py` (`_con` creează tabelele; `_bara` trimite CRO pierderile din `stare_cont` și scrie `comp_risc`; `ciclu` cheamă `finance.inregistreaza` într-un try separat).
- De ce: K2 e primul punct [CONT] nebifat.
  - Compania n-avea cont: nici equity, nici P&L în USD.
  - CRO primea mereu pierderea 0, deci stopul ei nu putea acționa.
  - Capitalul nu era alocat o singură dată: 6 cicluri de câte 6 h sunt vii deodată. Expunerea simultană ajungea la 6,0× capitalul (în medie 2,19×, peste 1× la 51 din 84 de bare).
- Ce face:
  - fiecare ciclu primește o tranșă de 10.000 / 6 USD virtuali;
  - la maturizare, fiecare poziție are 4 rânduri append-only (brut, comision, spread + alunecare, funding), cu formulele motorului de scenarii;
  - identitățile: Σ birouri = total, poziție = sursă, ciclu = evaluare, capital ≤ 1, zero fluxuri externe;
  - CRO vede pierderea zilei și pe cea totală, din ce era realizat la bară. Limitele sunt 3% / 10%, sau ale proprietarului dacă sunt mai stricte; cele de pe demo (100%) nu intră;
  - `comp_risc` pe bară, cu stresul BTC ±10%.
- Cifra (copia de la 08:52, 325 de poziții maturizate):
  - cont inexistent → equity 9.696,37 USD (−3,04%), drawdown maxim −3,06%;
  - pe tip: brut −115,67, comision −50,46, spread + alunecare −146,92, funding +9,42; costurile sunt 65% din pierdere;
  - LONG −290,66 (288 de poziții), SHORT −12,97 (37);
  - E03 e singurul birou pe plus (+13,58);
  - identitățile: abatere 0,00 USD; capital alocat 6,0× → 1,0×;
  - CRO cu pierderi reale la 84/84 de bare (înainte 0 la toate): ziua cea mai rea −1,98%, deci 0 stopuri, nicio decizie schimbată pe istoric;
  - stresul BTC −10%: în medie −1,78%, cel mai rău −6,14%; peste stopul zilnic la 24/84 de bare (doar măsurat, nu limită);
  - C11 pe copie, cu Academia: 75/75 de tabele, 683/683 de coloane, 104 coloane de timp, 0 greșite (fără descrieri: 59/75).
- Test: `test_cont_12` (6 verificări; pică pe codul vechi). Toate suitele trec cu cp1252; pe codul final, unit cu 3 căi peste [LAB] K3 / A3 și [AI] K1 r28, trec 17 suite ale companiei, ale schemei și ale panoului. Trece și cu pandas 2.2.3.
- Nu schimbă contul demo, deciziile lui, tranzacțiile, mărimile, limitele lui Cosmin sau pozițiile de studiu. Ideile companiei se scriu și se evaluează ca înainte; un veto păstrează rândurile din portofoliu (cu w_cro 0).
- Statut: IMPLEMENTAT ÎN COD, TESTAT SINTETIC, TESTAT PE REPLAY REAL; VERIFICAT PE STAȚIE după instalare. Detalii: JURNAL_CONTABILITATE.md, rularea 11.”

## Rularea 14 — 10.12, 13:47 (ora României) — A8, pasul 1: măsurătorile pe stație și C12 „Stopurile verificate la timp”

**Verificarea rulărilor anterioare (11:51 UTC):**
- Rularea 12 (A5, numărătorul porții) e instalată și merge (3f5d218640fa, „merge bine” 10:51:39).
- Rularea 13 (V6 + C11, `cont_gata\rularea10\`) și rularea 11 (K2, `cont_gata\rularea11\`, pachet final 11:45 UTC) încă nu sunt pe calculator: `broker.py` 05:53:58, `contabilitate_controale.py` 08:01:35, `company\finance.py` lipsă. Instanțele lor rulează încă (CITESTE.txt K2 rescris la 11:51). Nu le-am refăcut și nu le-am încărcat.
- Registrul: 10.000 + Σ `jurnal_contabil` (433 de rânduri) = 9.698,64 USD = numerarul din simulare.json, abatere 0,00. Reconcilierea pe bară: ultima la bara 10:00, abatere 0,00. C0–C11 neschimbate (C2 1, C9 4, C10 1; C11 vechi „deficiență” 9 din 153: cele 9 tabele `acad_*`, pe care le repară pachetul rulării 10).

**Studiul (copia de la 11:52 UTC):**
- Stopurile se verifică numai în `Engine.tick`, în aceeași buclă cu bara (`on_bar`), știrile și reacțiile. Nimic nu măsura cât stau neverificate, cât durează pașii, CPU, RAM sau latența deciziei. A8 și mandatul §10 cer p50/p95/p99 și „întreruperea feedului, restartul … nu trebuie să blocheze controlul pozițiilor”.
- **10.12 08:15:58–08:24:44 UTC: `tick` a picat de 75 de ori la rând** (Kraken 503 la `/tickers`, la ~7 s: 2 s așteptare + 5 s pauză după eroare). 8,8 minute fără verificarea stopurilor, cu 4 poziții deschise (XAU, XRP, AAPLX, SOL). Niciun stop nu a fost depășit în fereastră (lumânările de 1 minut), dar niciun control nu a marcat-o: C10 vede doar barele fără aplicație, iar barele s-au reconciliat normal.
- `equity` primea un rând numai dacă bucla nimerea primele 3 s ale minutului (`now % 60 < 3`): **59 din 1.180 de minute lipseau în 24 h (5,0%)**, împrăștiate pe toată ora, plus golul de 11 minute al căderii. C4/C5 și curba din panou citesc din `equity`.
- Intrările de învățare apar la minute oarecare (:17, :26, :31…), pe calea rapidă a știrilor, nu la bară: latența „bară → decizie” trebuie măsurată separat pe barele noi.
- Baza: 264,6 MB + WAL 10,4 MB; cele mai mari: `candles` 53 MB (+25 index), `funding` 32 MB (+28 index), `acad_prognoze` 18 MB, `spread_istoric` 16 MB.

**Schimbarea:**
- `pariuai/contabilitate_performanta.py` (nou):
  - `instaleaza(engine)` învelește, numai în firul buclei, `tick`, `on_bar`, `trade`, `check_important_news`, `news.collect`, `news.update_reactions`. Funcția e aceeași, excepțiile trec neschimbate; apelurile din alte fire nu se măsoară.
  - După fiecare `tick` reușit: „bucla” (intervalul de la verificarea reușită precedentă) și, cu poziții deschise, „stopuri”. Peste 60 s = gol, cu cauza: tick eșuat ×n / bucla ocupată (bara, știrile, reacțiile) / neexplicat (alte fire, baza blocată) / repornire (din ultimul minut `equity` al procesului anterior, limita de jos).
  - „decizie_dupa_inchidere” (închiderea barei → decizia ei; fără prima bară după repornire) și „bara_pana_la_decizie”.
  - La 10 minute: un rând pe pas în `performanta` (INSERT OR IGNORE): n, erori, p50/p95/p99/max exacte, histograma logaritmică (se unește pe zile) și rândul „proces” (CPU %, RAM, fire, memorie.db + WAL). La o repornire se pierd cel mult 10 minute de măsurători.
- `contabilitate_controale.py`: **C12 „Stopurile verificate la timp”**, pe ultimele 24 h: populația = verificările cu poziții deschise; excepțiile = golurile de peste 60 s; „deficiență de proiectare” când toate golurile vin din pașii buclei (același fir). Cifra: p50/p95/p99/max ale stopurilor, latența deciziei, p95 ale pașilor, tick-uri eșuate, CPU, RAM, baza, creșterea pe zi. Apare numai după prima fereastră măsurată, deci pe bazele testelor rămân 12 controale (`test_cont_03/05/09` și pachetul rulării 10 neatinse).
- `engine.py` (în afara culoarului, 2 locuri): în `run`, `instaleaza(self)` după pornire (5 rânduri, cu try); în `tick`, `equity` se scrie la primul tick din fiecare minut, nu doar în primele 3 s (3 rânduri).
- `contabilitate_schema.py`: tabelul `performanta` în `TABELE` (12 coloane), pentru C11. SCHEMA_DATE.md nu l-am regenerat (îl regenerează rulările K2 / C11, care îl rescriu oricum).
- Nu schimbă nicio decizie, intrare, ieșire, stop, mărime, limită sau numărul de tranzacții.

**Cifra (cazul real reprodus în test, aceleași momente):**
- căderea de la 08:15:58: **nemarcată → C12 „deficiență”, 1 gol de 528 s, 4 poziții, cauza „tick eșuat ×75”** (neexplicat 0 s: 75 × (5 + 2) s);
- pași măsurați: 0 → 10 (bucla, stopuri, tick, bara, bara_pana_la_decizie, decizie_dupa_inchidere, tranzactionare, stiri, stiri_rapide, reactii) + proba procesului;
- `equity`: un rând la secunda 30 și 64 a minutului (vechi: 0) → țintă 0 minute lipsă din 1.180 (vechi 59).
- Cifrele de pe stație (p50/p95 ale stopurilor, latența deciziei, CPU, RAM) apar după prima fereastră de 10 minute de la instalare.

**Test:** `tests/test_cont_14.py` (10 verificări; pe codul vechi pică la import: modulul lipsește; verificarea `equity` pică separat). Cronometrul și golurile, fereastra (p50/p95/p99 exacte, histograma la ±10%), căderea reală de la 08:15:58, C12 în testarea controalelor (12 controale fără măsurători, 13 cu ele, o dată în log), bara de 70 s = „deficiență de proiectare”, repornirea (240 s cu 3 poziții; scurtă / fără poziții: nu), motorul real cu `SyntheticExchange` (alt fir nemăsurat, excepția 503 trece și e numărată), schema documentată.
- Toate cele 100 de suite trec cu cp1252 (OMP_WAIT_POLICY=PASSIVE, ~5 min). Combinat cu pachetul rulării 10 (V6 + C11, schema unită pe fraza din `genereaza_md`): `test_cont_02/03/05/08/09/10/11/13/14` și `test_audit` trec.

**Încărcarea (12:18 UTC, după „merge bine” d245e1eb33d3 la 12:17:08):**
- `contabilitate_controale.py` (bază 08:01:35), `contabilitate_schema.py` (bază 11:29:10), `contabilitate_performanta.py` și `tests\test_cont_14.py` (noi) au intrat din prima.
- `engine.py` a fost respins la mtime: [LAB] (rularea 21, `validare_cotatii`) îl scrisese la 12:17:52. Am refăcut unirea pe 3 căi (fără conflicte; 3 bucăți [LAB] + 2 [CONT]) și l-am scris la 12:18:19, înainte de „Cod nou detectat” (9d0e66dff345, 12:18:40).
- Pe codul combinat (tot ce era pe calculator la 12:18 + [LAB] r21 + acest pachet) trec toate cele 101 suite cu cp1252.
- Copia pachetului: `cont_gata\rularea14\` (cu `CITESTE.txt`).

**Pentru instanța [CONT] următoare:**
1. Verifică în `performanta` primele ferestre: `SELECT pas, n, erori, p50_ms, p95_ms, max_ms FROM performanta ORDER BY fereastra DESC LIMIT 12` și C12 în `controale_test` (apare la prima reconciliere după prima fereastră scrisă).
2. Cifrele de urmărit: p50/p95/max „stopuri” (ținta: max < 60 s), „decizie_dupa_inchidere” p95, „bara” p95 (cât blochează bara stopurile), „tick” erori, CPU și RAM; minutele lipsă din `equity` (vechi 59 din 1.180 în 24 h).
3. Pasul 2 al A8 se alege din cifre: dacă golurile vin din bară / reacții (același fir), verificarea stopurilor într-un fir separat; dacă vin din `tick` eșuat, stopurile pe ultimul preț WebSocket sau pe `mark` când REST pică.
4. K2 (rularea 11) și V6 + C11 (rularea 10) încă nu sunt pe calculator. `contabilitate_schema.py` are acum și `performanta` (mtime nou, după 12:18): schema din `cont_gata\rularea11\` se unește pe 3 căi cu baza 11:29:10 (copia veche e baza), nu se copiază peste.

**Verificat pe stație (12:41 UTC):** 9d0e66dff345 (acest pachet + [LAB] r21) instalată la 12:32:06 cu toate testele trecute pe Windows, „merge bine” la 12:42:10. Log fără erori noi (doar „Academia: database is locked”, ca înainte). Prima fereastră din `performanta` (12:32–12:40, 192 de verificări cu poziții deschise):
- **stopuri: p50 2,01 s, p95 2,12 s, max 31,9 s; 0 goluri peste 60 s**; `tick` p50 0,9 ms, p95 6,8 ms, max 265 ms, 0 erori;
- **`news.collect` ține bucla 12,3–12,4 s la fiecare apel (4 apeluri în 8 minute)**: aici sunt maximele stopurilor neverificate; `on_bar` (prima bară după repornire) 17,6 s; reacțiile 1,8 s; calea rapidă 0,2–0,4 s; `trade` 24–27 ms;
- procesul: CPU 35% dintr-un nucleu (12 nuclee), RAM 468 MB, 6 fire, baza 265,7 MB + WAL 10,4 MB;
- `equity`: 11 rânduri din 11 minute (12:31–12:41).
- C12 apare la prima reconciliere de după 12:40 (bara 12:00, la ~13:00 UTC).
- **Pentru pasul 2 al A8 (cifra de bătut):** stopuri max 31,9 s / fereastră, din care ~12 s la fiecare 2 minute vin din `news.collect` în firul buclei. Mutată într-un fir separat (ca `_academie` / `_neuronal_minut`), maximul ar coborî spre ~2–3 s.
- **Pentru rularea 15:** K2 (rularea 11) rămâne de încărcat (n-am apucat: garda a fost ocupată de propria actualizare până la 12:42, iar la 12:42:56 a venit d9506c55316f). `orchestration.py` (11:29:10) și `risk_control.py` (7.12) au încă bazele din `cont_gata\rularea11\CITESTE.txt`, deci se copiază; `contabilitate_schema.py` se unește pe 3 căi (baza 11:29:10).

## Rularea 13 — rezultat (12:42 UTC): V6 + C11 + schema unită — ÎNCĂRCAT

**Verificarea rulărilor anterioare:**
- A5 (rularea 12): „merge bine” 3f5d218640fa la 10:51:39 UTC (rândul porții: 5 primare).
- C12 / A8 (rularea 14): instalat în 9d0e66dff345 la 12:32:06 UTC, în probă până la 12:42:06.
- V6 + C11 (rularea 10) nu era pe calculator; K2 (rularea 11) nici atât (`company\finance.py` lipsă).
- Registrul (copia de la 12:26 UTC): Σ `jurnal_contabil` (447 de rânduri, cu capitalul inițial) = numerarul 9.707,26 USD, abatere 0,00.

**Studiul (copii reale de la 10:52 și 12:26 UTC; cod vechi față de nou, pe aceeași copie):**
- **C11 dădea alarme false pe stație.** Pe bara 10:00 UTC: „deficiență, 9 din 148 — tabel nedocumentat: acad_bare”. Pe copia de la 12:26: „deficiență 16/167”.
  - Cauza: cele 16 tabele `acad_*` ale Academiei (companie / [AI]) nu erau descrise în `contabilitate_schema`.
  - Nimic nu era stricat: 0 coloane dispărute, 0 unități greșite, 16/16 interogări.
- **V6:** `update_stop` pe același stop, pe cele 7 poziții deschise (toate de învățare):
  - Σ risc: vechi 154,72 USD, față de 169,46 USD cât s-ar pierde la stop (−8,7%); acum 169,46 USD, adică pierderea reală.
  - Pe zero pierdere: 0,00 → 14,93 USD.
  - Cele mai mari abateri: TRX 19,90 → 24,79 USD; AAPLX 19,56 → 22,84 USD.
  - Pe copia de la 10:52 (6 poziții): 133,56 → 142,11 USD; pe zero pierdere 0,00 → 8,51 USD.
- Stopul zilnic e 100% (setarea lui Cosmin pe demo), deci bugetul nu se strânge și nu se taie nicio tranzacție.

**Schimbarea (o singură încărcare, unită peste tot ce era pe calculator la 12:26 UTC):**
- `pariuai/broker.py`: V6 din pachetul rulării 10, neschimbat (`risc_la_stop`, `_spread_ultim`, `update_stop`, `add`).
- `pariuai/contabilitate_controale.py`: C11 din pachetul rulării 10 (tabel / coloană nouă = „documentație incompletă”). Unit pe 3 căi, fără conflicte, peste C12 al rulării 14 (12:18:05).
- `pariuai/contabilitate_schema.py`: schema din `cont_gata\rularea11\`, care conține fraza C11, 2 tabele K2 și 16 tabele `acad_*`. Unită pe 3 căi, fără conflicte, cu baza 11:29:10 și peste `performanta` al rulării 14. În total sunt descrise 79 de tabele.
- `SCHEMA_DATE.md`: regenerat pe copia de la 12:26.
- Teste: `tests/test_cont_09.py` (pe baza din 10.12), `tests/test_cont_10.py` și `tests/test_cont_11.py` (noi).
- În afara culoarului: `tests/test_audit.py`, o aserțiune.
- K2 (codul companiei: `finance.py`, `risk_control.py`, `orchestration.py`, `test_cont_12`) NU intră aici: rămâne în `cont_gata\rularea11\`, de încărcat separat. Tabelele K2 descrise înainte de cod nu dau nicio alarmă.

**Cifra (copia de la 12:26 UTC, cod vechi → nou):**
- C11: „deficiență 16/167” → **„eficient 0/197”**: 76/76 de tabele, 682/682 de coloane, 105 coloane de timp verificate (0 greșite), 16/16 interogări.
- Deficiențe în testarea controalelor: **4 → 3**. Rămân C2 1/47, C9 4/35 (de proiectare) și C10 1/54.
- V6: riscul după `update_stop` = pierderea reală la stop (abaterea −8,7% → 0,00); pe zero pierdere 0,00 → 14,93 USD.
- Testele [CONT] care pică atunci când alt culoar adaugă un tabel nedescris: 3/3 → 0/3 (`test_cont_11`).

**Testele (cloud, cp1252, OMP_NUM_THREADS=1), pe codul final (tot ce era pe calculator la 12:26 + schimbarea):**
- toate cele **103 suite** `tests\test_*.py` trec;
- `test_cont_10` și `test_cont_11` pică pe codul de pe calculator (riscul 20,40 față de 21,80 USD; `DOC_INCOMPLETA` lipsește) și trec pe cel nou.
- Lecție pentru toate culoarele: cu **`OMP_WAIT_POLICY=PASSIVE`**, suitele lente rulează de 10–30 de ori mai repede în cloud: `test_audit` 1.575 s → 139 s, `test_v17` > 1.800 s → 42 s, `test_simulare` 1.322 s → 58 s. Fără el, firele OpenMP stau în așteptare activă și își iau procesorul una alteia.
- Pe codul de la 10:52 UTC + pachet trecuseră deja 88 de suite din 89, plus `test_v17` rulat singur (413 s).

**Propuneri, fără să le schimb:**
- [CONT] la rularea următoare: K2 (`cont_gata\rularea11\`). Schema lui e deja pe calculator, deci rămân doar `company\finance.py`, `risk_control.py`, `orchestration.py` (unire pe 3 căi, baza 11:29:10) și `test_cont_12.py`.
- Toate culoarele: cine adaugă un tabel îl descrie în `contabilitate_schema.TABELE`. Altfel apare în C11 ca „documentație incompletă”, dar testele nu mai pică.

**Stare:** încărcat la 12:42:40 UTC, imediat după „merge bine” 9d0e66dff345 (12:42:10). Toate mtime-urile de bază au fost verificate chiar înainte, la 12:42:22 (`broker.py` 05:53:58, `contabilitate_controale.py` și `contabilitate_schema.py` 12:18:05, `test_audit.py` 7.12, `test_cont_09.py` și `SCHEMA_DATE.md` 08:01:35). Copia e în `cont_gata\rularea13\` (cu `CITESTE.txt`). Supraveghetorul a detectat codul nou la 12:42:56 (d9506c55316f). Verificarea pe stație urmează mai jos. Notă pentru rularea 15: schema K2 (din `cont_gata\rularea11\`) e deja pe calculator prin această încărcare; pentru K2 rămân numai `company\finance.py`, `risk_control.py`, `orchestration.py` și `test_cont_12.py` (bazele lor din `CITESTE.txt` al rulării 11). `contabilitate_schema.py` nu mai trebuie unit.

**Verificat pe stație (13:08 UTC):**
- Instalat în d9506c55316f la 12:56:24, cu „toate testele au trecut”, împreună cu [ȘTIRI] r22 și [AI] r31. Proba s-a încheiat la 13:06:24 fără respingere. Supraveghetorul testează deja 543440719ae9 (12:56:54), care include și acest pachet.
- Pe calculator, fișierele sunt identice cu cele încărcate.
- Aplicația merge: log 12:56:20–12:57:22 fără avertismente sau erori.
- Pe bara 13:00 (prima cu codul nou):
  - **C11 „eficient 0/202”** (pe bara 12:00 era „deficiență 16/165”);
  - C12 eficient 0/529;
  - C3 eficient 0/12.
- Pentru rularea 15: la prima mutare de stop de după instalare, verifică în `simulare.json` că `risk_usd` = pierderea reală la stop (`broker.risc_la_stop`). Eu n-am verificat încă o mutare pe stație.

## Rularea 15 — 10.12, 14:47 (ora României) — K2 încărcat: CFO și CRO ai companiei (pachetul rulării 11)

**Verificarea rulărilor anterioare (12:56 UTC):**
- Rularea 13 (V6 + C11 + schema unită) și [ȘTIRI] r22: instalate în d9506c55316f la 12:56:24 UTC („toate testele au trecut”), în probă până la 13:06:24.
- Rularea 14 (A8 pasul 1, C12): pe stație din 12:32 („merge bine” 9d0e66dff345, 12:42:10). Fereastra 12:40 din `performanta`: stopuri p50 2,01 s, p95 2,12 s, max 14,9 s (fereastra 12:30: 31,9 s), 0 goluri peste 60 s; `news.collect` 12,35 s la fiecare apel (5 în 10 min), deci rămâne cauza maximelor. C12 încă nu apare în `controale_test` (ultima testare: bara de la 12:00 UTC).
- Registrul (copia de la 12:53 UTC): 10.000 + Σ `jurnal_contabil` (449 de rânduri) = 9.709,88 USD = numerarul din simulare.json, abatere 0,00.
- Pe bara de la 13:00 (prima cu d9506c55316f): C11 „eficient 0/202” (pe bara 12:00: „deficiență 16/165”), C12 „eficient 0/529”, C3 „eficient 0/12” (verificarea instanței rulării 13, mai sus).
- 543440719ae9 ([AI] r31, `academy.py`) a fost instalată la 13:11:03 și a primit „merge bine” la 13:21:07. Codul ei era deja în copia mea de la 12:53.

**Încărcarea: 13:21:40 UTC**, imediat după „merge bine” 543440719ae9 (13:21:07). Bazele au fost verificate chiar înainte, la 13:21:20: `orchestration.py` 11:29:10 / 36.619 octeți; `risk_control.py` 7.12 / 2.664 octeți; `finance.py` și `test_cont_12.py` lipseau. Toate 4 au fost scrise din prima, cu `expectedMtimeMs`. Pachetul rămâne în `cont_gata\rularea11\`.

**Schimbarea: K2 (pachetul `cont_gata\rularea11\`), neschimbat.** Bazele de pe calculator erau cele din `CITESTE.txt`: `orchestration.py` 1796902150640 / 36.619 octeți, `risk_control.py` 1796887628107 / 2.664 octeți. Deci fișierele s-au copiat, fără unire. Schema K2 (`comp_registru`, `comp_risc`) era deja pe calculator prin rularea 13.
- `pariuai/company/finance.py` (nou, CFO), `pariuai/company/risk_control.py` (CRO: `stare_cont`, `limite_efective`, `betas`, `stres_comun`, `scrie_risc`, `evalueaza(..., limite)`), `pariuai/company/orchestration.py` (5 bucăți mici, în afara culoarului), `tests/test_cont_12.py` (nou).

**Cifra pe copia de la 12:53 UTC (89 de cicluri, 325 de poziții maturizate), cod vechi → nou:**
- contul companiei: inexistent → 325 de poziții, 1.300 de rânduri în registru; equity 10.000 → **9.696,37 USD (−3,04%)**, drawdown maxim −3,06%;
- pe tip: brut −115,67, comision −50,46, spread + alunecare −146,92, funding +9,42 USD; costurile (197,38) sunt 65% din pierdere;
- LONG 288 de poziții −290,66 USD; SHORT 37, −12,97 USD; E03 singurul birou pe plus (+13,58);
- identitățile: Σ birouri − total 0,00; poziție − sursă max 1,8e-15; ciclu − evaluare 46 de cicluri, max 7,1e-15; 0 fluxuri externe;
- capitalul alocat simultan: **max 6,0× → 1,0×** (în medie 2,08×; peste 1× la 51 din 89 de bare);
- CRO, reluat bară cu bară: pierderea reală nenulă la 74/89 de bare (vechi: 0 la toate); ziua cea mai rea −1,98%, totalul −3,06% → 0 stopuri, nicio decizie schimbată pe istoric;
- C11 cu tabelele K2 create: 79/79 de tabele, 725/725 de coloane, 110 coloane de timp (0 greșite), 16/16 interogări.

**Observație pentru [LAB] (fără să schimb; corectată la 13:38: e întârziere, nu oprire):** pe copia de la 12:53, maturizarea companiei stătea de la ciclul 10.12 02:00 UTC. `lab_scenarii` h=6 se oprește la 10.12 01:00 (h=1 la 06:00), deși lumânările sunt până la 11:00. `comp_maturizare` 02:00–05:00 = „pending”, cu 0 etichete. Deci 7 poziții (02:00–07:00) n-au `realizat_pb`, iar CFO nu le poate înregistra. Din 02:00 la 11:00, compania a avut `brut_cro` > 0 numai la 4 din 10 bare.

**Test:** `tests/test_cont_12.py` (6 verificări). Pe codul vechi pică la import: `cannot import name 'finance'`. Toate cele **106 suite** trec cu cp1252 pe codul de pe calculator de la 12:53 UTC, plus K2 (OMP_WAIT_POLICY=PASSIVE; `test_audit` 58 s).

**Pentru instanța [CONT] următoare (rularea 16):**
1. Verifică instalarea K2 în `date\supraveghetor.json` (cod nou după 13:21:40) și, după primul ciclu al companiei, `SELECT COUNT(*), SUM(suma_usd) FROM comp_registru` (325 de poziții / −303,63 USD la prima trecere) și `SELECT * FROM comp_risc ORDER BY ts DESC LIMIT 3`.
2. V6 pe stație: la prima mutare de stop după 12:56, `risk_usd` din `simulare.json` = `broker.risc_la_stop`.
3. Pasul 2 al A8: `news.collect` (12,35 s / apel, la ~2 min) în firul buclei → maxime de 15–32 s fără verificarea stopurilor. Ținta: stopuri max < 3 s.

**Verificat pe stație (13:38 UTC):**
- K2 a fost instalat în 88eec1902b23 la 13:36:46 („toate testele au trecut”, deci și `test_cont_12` pe Windows), în probă până la 13:46:46. Detectat la 13:22:08.
- Aplicația merge: log 13:36:08–13:37:36 numai cu `info`. A închis SOL la timp (+6,95 USD); prețurile la minut au 0 erori.
- CFO, pe baza de la 13:37: `comp_registru` are 1.324 de rânduri = **331 de poziții**, Σ −309,28 USD.
  - Equity 9.690,72 USD (−3,09%), drawdown maxim −3,17%.
  - Pe tip: brut −118,09, comision −51,12, spread + alunecare −149,95, funding +9,87.
  - LONG 289 de poziții −302,79 USD; SHORT 42, −6,49 USD.
  - `verifica()`: ok la toate cele 6 identități.
- `comp_risc` încă gol: se scrie la prima bară nouă a companiei (14:00 UTC).
- `lab_scenarii` h=6 a ajuns la 05:00 (era 01:00), deci maturizarea companiei e întârziată, nu oprită: 02:00–05:00 sunt acum „complete”.
- V6 pe stație: nicio mutare de stop după 12:56 (cele 7 poziții au `stop` = `stop0`). Rămâne de verificat de rularea 16.

## Rularea 16 — 10.12, 15:47 (ora României) — A8, pasul 2: știrile în firul lor, stopurile nu mai așteaptă după ele

**Verificarea rulărilor anterioare:**
- K2 (rularea 15): instalat în 88eec1902b23 la 13:36:46 UTC, „merge bine” la 13:46:51. [ȘTIRI] r23 (e65dea0a78a3) a fost instalat la 14:02:34, în probă până la 14:12:34.
- Registrul (copia de la 13:52 UTC): 10.000 + Σ `jurnal_contabil` (460 de rânduri) = 9.718,98 USD = numerarul din simulare.json, abatere 0,00.
- CFO: `comp_registru` neschimbat față de 13:37 (1.324 de rânduri, Σ −309,28 USD). `comp_risc` e încă gol, dar nu e o eroare: ultimul ciclu al companiei (bara 12:00) a fost scris la 13:11:39, înainte de K2. Primul rând CRO vine cu ciclul barei 13:00, după 14:00 UTC.
- V6: în continuare nicio mutare de stop după 12:56 (6 poziții, toate cu `stop` = `stop0`). Rămâne de verificat.

**Studiul (măsurătorile pasului 1 de pe stație, `performanta`, ferestrele 12:30–13:40 UTC):**
- 1.603 verificări ale stopurilor cu poziții deschise: p50 1,9 s, p95 2,2 s, **p99 15,0 s, max 44,8 s**.
- **34 de intervale peste 5 s** (toate și peste 10 s). În același timp au rulat 33 de citiri de știri în buclă (`news.collect`, în medie 10,9 s, p50 12,3 s, la fiecare 2 minute) și 6 bare (`on_bar` 12,5–21,3 s).
- Timpul în care stopurile au așteptat după știri: 361 s din 80 de minute (7,5%). Un stop atins în acest timp se execută la prețul de la verificarea următoare (`fill = min(px, stop)`), deci mai prost.
- `news.collect` nu atinge brokerul (numai fluxuri + `stiri_vazute` / `news` prin `Store`, cu blocare). Poate rula deci în alt fir, fără risc pentru poziții. Bara (`trade` deschide / închide) rămâne în buclă.

**Schimbarea:**
- `pariuai/contabilitate_fir.py` (nou): `FirSecundar(nume, functie, interval_s)`. `pas()` la fiecare trecere a buclei pornește citirea în firul ei (cel mult una deodată, cadența de 120 s de la pornire, ca `last_news`) și predă buclei rezultatele terminate.
- `pariuai/engine.py` (`Engine.run`, 2 bucăți mici, în afara culoarului): citirea trece prin `_fir_stiri`. Mesajul „N știri noi” și calea rapidă `check_important_news` rămân în firul buclei, ca înainte. O excepție a citirii nu mai oprește bucla 5 s. Dacă modulul nu pornește, citirea rămâne în buclă, ca înainte.
- `pariuai/contabilitate_performanta.py`: cronometrul măsoară `news.collect` și în firul ei, dar n-o mai pune pe seama buclei. C12 are cifre noi: `stopuri_peste_5s` și `stopuri_peste_10s`.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, sursă, oră de disponibilitate a știrilor sau setare și nu adaugă tabele.

**Cifra:**
- Testul pe bucla reală (`Engine.run`, citire de 3 s): intervalul maxim dintre două `tick` **≥ 5,0 s → 2,00 s**; citirea rulează în alt fir; „2 știri noi” și calea rapidă rămân în firul buclei, o singură dată.
- Pe stație, înainte (80 de minute): 34 de intervale > 5 s, p99 15,0 s, max 44,8 s, 361 s de așteptare după știri.
- Ținta după instalare: 0 s după știri. Rămân doar barele (~1 pe oră, 12–21 s) și reacțiile (1,6–6,5 s pe oră), deci aproximativ 34 → 6–8 intervale > 5 s în 80 de minute.
- Verificarea pe stație se face cu C12 (`stopuri_peste_5s`, `stopuri_p99_s`, `stopuri_max_s`) pe ferestrele de după instalare.

**Test:** `tests/test_cont_15.py` (3 verificări). Pe codul vechi pică: „news.collect rulează în firul buclei: stopurile așteaptă după știri”. Toate cele **110 suite** `tests\test_*.py` trec cu cp1252 (OMP_WAIT_POLICY=PASSIVE), pe codul de pe calculator de la 13:52 UTC (inclusiv [ȘTIRI] r23) + schimbarea.

**Stare:** încărcat la 14:13:20 UTC, imediat după „merge bine” e65dea0a78a3 (14:12:38). Bazele au fost verificate chiar înainte, la 14:12:55: `engine.py` 12:18:19 / 92.194 octeți, `contabilitate_performanta.py` 12:18:05 / 25.284 octeți; `contabilitate_fir.py` și `test_cont_15.py` nu existau. Toate 4 au fost scrise din prima, cu `expectedMtimeMs`. Copia e în `cont_gata\rularea16\`. Verificarea pe stație urmează mai jos.

**Pentru rularea 17:**
1. C12 pe ferestrele de după instalare: `stopuri_peste_5s` și `stopuri_max_s` față de 34 / 44,8 s.
2. `comp_risc` după ciclul barei 13:00 (`SELECT * FROM comp_risc ORDER BY ts DESC LIMIT 3`).
3. V6 la prima mutare de stop.
4. Pasul 3 al A8: bara (12–21 s). O verificare a stopurilor între etapele lui `on_bar` (lumânări, voci), sub aceeași blocare cu `trade`, sau `update_reactions` în același fir secundar.

**Verificat pe stație (14:41 UTC):**
- Instalat în 29bd4db047c0 la 14:28:43 („toate testele au trecut”), împreună cu [RADAR] r18, și „merge bine” la 14:38:47. Detectat la 14:13:39. Pe codul combinat (e65dea0a78a3 + [RADAR] r18 + [CONT] r16) trec și în cloud toate cele 111 suite.
- Aplicația merge: log 14:28:41–14:41 fără avertismente sau erori. Din firul știrilor au venit 5 mesaje „N știri noi”, iar calea rapidă rulează în buclă („Reacție rapidă la știri: 178 piețe recalculate în 527 ms”, 14:31:30).
- **Fereastra 14:30–14:40, prima completă după instalare, cu 5 citiri de știri (12,4 s p50, max 13,1 s, măsurate în firul lor):**
  - verificările stopurilor cu poziții: **294** (în ferestrele comparabile dinainte, cu 5 citiri și fără bară: 263–270);
  - intervale peste 5 s: **5 → 0**;
  - maxim: **14,8–17,8 s → 4,4 s** (2 s de așteptare plus calea rapidă la știri, 2,2 s, rămasă în buclă);
  - p95 2,13 s (înainte 2,10–2,12 s).
- Ferestrele comparabile dinainte: 12:40, 13:20, 13:40, 13:50 și 14:10 au câte 5 intervale > 5 s și max 14,8 / 14,8 / 17,8 / 15,0 / 15,0 s.
- CRO (K2) pe stație: primul rând `comp_risc` e la bara 13:00, scris la 14:03:08:
  - equity 9.690,72 USD;
  - pierderea zilei −0,32%, totală −3,09%;
  - limitele companiei 3% / 10% (nu cele 100% de pe demo);
  - 0 stopuri.
  - `comp_registru` e neschimbat: 1.324 de rânduri, −309,28 USD.
- V6: încă nicio mutare de stop după 12:56. Rămâne pentru rularea 17.

## Rularea 17 — 10.12, 16:47 (ora României) — A8, pasul 3: lumânările barei și reacțiile la știri în firele lor

**Verificarea rulărilor anterioare (14:52 UTC):**
- Rularea 16 (A8 pasul 2, știrile în firul lor): instalată în 29bd4db047c0 la 14:28:43 UTC, „merge bine” la 14:38:47. Pe stație, a doua fereastră completă după instalare (14:40–14:50): 296 de verificări ale stopurilor cu poziții, **max 2,6 s, p99 2,3 s, 0 intervale peste 5 s** (prima, 14:30: max 4,4 s). Înainte, în ferestrele comparabile: max 14,8–17,8 s, câte 5 intervale > 5 s.
- Supraveghetorul: 106d048e8b03 ([RADAR] r18 + [ȘTIRI] r24) instalată la 14:54:27; 2e0a3d606c3e detectată la 14:54:57 și instalată la 15:10:03, în probă până la 15:20:03.
- C12 pe bara 14:00 (ultima testare din copie): eficient 0/1.870, 0 goluri; C0 0/23; C11 0/210; rămân C2 1/48, C9 4/36 (de proiectare), C10 1/56.
- V6: tot nicio mutare de stop după 12:56 (nicio poziție nu a ajuns la câștig egal cu riscul). Rămâne de verificat.

**Studiul (`performanta`, 12:30–14:50 UTC):**
- După pasul 2, singurele intervale lungi dintre verificările stopurilor vin din bară (`on_bar`) și din reacțiile la știri (`news.update_reactions`, o dată pe oră, 1,6–6,5 s), ambele în firul buclei.
- Bara întreagă măsurată (13:00 UTC, singura bară nouă fără repornire în fereastră): **21,3 s în buclă; decizia la 13,1 s de la începutul barei, 13,7 s după închiderea ei**. Barele de după reporniri: 12,4–18,1 s. Nu se știa unde se duc secundele: cronometrul vedea bara ca un singur pas.
- Prima etapă a barei e descărcarea lumânărilor (`update_candles`: ~178 de piețe prin rețea, 8 fire), apoi trăsăturile, vocile, decizia, tranzacționarea și laboratorul. Descărcarea scrie doar în `candles` (prin `Store`, cu blocare), la fel ca firele care rulează deja în paralel (prețurile la minut, academia, cotațiile). Nu atinge brokerul, deci poate rula în alt fir. Decizia și tranzacționarea rămân în firul buclei.
- `update_reactions` citește din bază și scrie doar `INSERT OR REPLACE INTO reactions`, deci e la fel de sigur în alt fir.
- O descărcare blocată (rețea, Kraken) ținea înainte toată bucla, deci și stopurile. Acum bucla merge mai departe.

**Schimbarea:**
- `pariuai/engine.py` (în afara culoarului, 3 bucăți mici în `Engine.run` și 4 rânduri în `on_bar`):
  - când bucla e în urmă cu o bară, lumânările se descarcă în firul „pariuai-lumanari” (`FirSecundar`, cel mult o descărcare deodată);
  - cât durează, bucla verifică stopurile la ~2 s; așteptarea de 2 s devine `asteapta(2)` pe firul descărcării, deci bara pornește imediat ce lumânările sunt gata (decizia nu întârzie);
  - `on_bar` rulează în firul buclei, cu semnalul `_lumanari_descarcate`, fără a doua descărcare. Apelat direct (teste, alte căi), descarcă ca înainte;
  - o decizie cerută de o știre în timpul descărcării se face de bara de după descărcare (nu o a doua descărcare);
  - o descărcare eșuată dă „Eroare temporară (lumânări)” și se reîncearcă după 30 s, ca înainte;
  - reacțiile la știri (o dată pe oră, aceeași cadență `last_react`) rulează în firul „pariuai-reactii”.
- `pariuai/contabilitate_fir.py`: `asteapta(timeout)`.
- `pariuai/contabilitate_performanta.py`: etapele barei în `performanta`: `lumanari` (în firul ei), `trasaturi`, `voci`, `laborator`; `reactii` măsurate în firul lor; C12 arată p50/p95 pe fiecare etapă.
- `pariuai/contabilitate_schema.py`: descrierea coloanei `performanta.pas`.
- Nu schimbă nicio decizie, intrare, ieșire, stop, mărime, limită, sursă, setare sau numărul de tranzacții. Nu adaugă tabele.

**Cifra:**
- Bucla reală (`Engine.run`, `SyntheticExchange`, descărcare de 3 s, reacții de 2 s, o știre care cere decizia în timpul descărcării), cod vechi → nou:
  - verificări ale stopurilor în timpul descărcării: **0 → 1** (din 2 s în 2 s);
  - intervalul maxim dintre `tick`: **7,4 s → 2,3 s**;
  - bara pornește la 0 ms după descărcare.
- Pe stație: bara 13:00 = 21,3 s în buclă, cu descărcarea inclusă. Partea care iese din buclă = `lumanari` p50, măsurată de acum (prima cifră: bara de după instalare).
- Etape măsurate în bară: 1 → 5 (bara, lumânări, trăsături, voci, laborator). De aici se alege pasul 4 (ținta mandatului: decizia sub 1 s p95, acum 13,7 s).

**Test:** `tests/test_cont_16.py` (5 verificări). Pe codul vechi pică: „lumânările barei se descarcă în firul buclei: stopurile așteaptă după bară”. Toate cele **113 suite** `tests\test_*.py` trec cu cp1252 (OMP_WAIT_POLICY=PASSIVE), pe codul de pe calculator de la 14:52 UTC + schimbarea.

**Stare:** încărcat la 15:20:31 UTC, imediat după „merge bine” 2e0a3d606c3e (15:20:07). Bazele au fost verificate chiar înainte, la 15:20:21: `engine.py` 14:13:11 / 93.138 octeți, `contabilitate_fir.py` și `contabilitate_performanta.py` 14:13:11, `contabilitate_schema.py` 13:21:38; `test_cont_16.py` nu exista. Toate 5 au fost scrise din prima, cu `expectedMtimeMs`. Copia e în `cont_gata\rularea17\` (cu `CITESTE.txt`). Verificarea pe stație urmează mai jos.

**Pentru rularea 18:**
1. `SELECT fereastra, pas, n, p50_ms, max_ms FROM performanta WHERE pas IN ('lumanari','trasaturi','voci','laborator','bara','bara_pana_la_decizie','decizie_dupa_inchidere') ORDER BY fereastra DESC LIMIT 20`: cât din cele 21,3 s ale barei a ieșit din buclă (`lumanari`) și care e etapa următoare de mutat sau de grăbit (`laborator` / `voci` / `trasaturi`).
2. C12: `stopuri_max_s` pe ferestrele cu bară (înainte: 21,3 s la 13:00; 23,3–52,6 s în ferestrele cu reporniri).
3. Pasul 4 al A8, ales din cifre: dacă `laborator` e mare, `lab.step` în firul lui (nu atinge brokerul); dacă `voci` / `trasaturi` domină latența deciziei (13,7 s), decizia din fotografia pregătită înainte de închiderea barei.
4. V6 la prima mutare de stop; C9 (de proiectare): WTIOIL / BRENTOIL / XCU / XAUT / PAXG sunt clasate „crypto” și acoperite cu beta 0,3 deși beta măsurată e −0,19…0,19. Studiul de azi (6 luni, ferestre de 6 h, beta din cele 600 h dinainte): pe aceste piețe beta brută reduce varianța reziduală cu 6–15% (USDT / USDC 90–98%); pe crypto adevărate cu beta mică plafonul 0,3 e mai bun (−0,3…−5,8%). Pe toate împreună: −0,2% (IC95 −0,1…+0,6), deci regula „beta brută” peste tot e nedovedită; corect e pe clasă (mărfuri / aur tokenizat / stablecoin fără acoperire BTC sau cu beta brută).

**Verificat pe stație (15:47 UTC):**
- Instalat în 8fb35083d90a la 15:36:18 UTC („toate testele au trecut”, deci și `test_cont_16` pe Windows), „merge bine” la 15:46:22. Detectat la 15:20:53.
- Log 15:36:16–15:41: numai `info`. Bara de după repornire a închis ETH la timp (15:37:06). Știrile vin din firul lor, iar calea rapidă rulează în buclă (560 ms).
- Fereastra 15:30–15:40 (bara de după repornire):
  - **lumânările: 14,4 s, în firul lor**, deci scoase din buclă;
  - **bara în buclă: 10,5 s**, din care trăsăturile 3,5 s și vocile 0,05 s; laboratorul 0 s (bara era deja procesată de procesul anterior). ~7 s rămân pe etape nemăsurate încă: citirea lumânărilor din bază, decizia, jurnalele, beculețele;
  - reacțiile: 2,8 s, în firul lor;
  - stopuri: max 12,6 s, p95 2,1 s, 94 de verificări cu poziții.
- Comparația, tot pe bara de după repornire (cod vechi, fereastra 15:10): bara 29,2 s în buclă, cu descărcarea inclusă, plus reacțiile 7,4 s în buclă → **gol de 69,9 s fără verificarea stopurilor, cu 4 poziții** (excepție C12). Cod nou: max 12,6 s, 0 goluri.
- Barele de după reporniri pe codul vechi (7 bare, 12:30–15:10): 12,4–29,2 s în buclă.
- Pentru rularea 18: prima bară nouă întreagă (16:00 UTC) dă `laborator` și latența deciziei (`decizie_dupa_inchidere`; înainte: 13,7 s). Cele ~7 s nemăsurate din bară sunt următoarea țintă a pasului 4.

## Rularea 18 — 10.12, 17:47 (ora României) — N2 (Mandatul 03): puntea „Azi” la cent, reperul zilei fotografiat

**Verificarea rulărilor anterioare (16:03 UTC):**
- Rularea 17 (A8 pasul 3): instalată în 8fb35083d90a la 15:36:18, „merge bine” la 15:46:22.
  - Ferestrele 15:40 și 15:50 (fără bară, câte 5 citiri de știri): stopuri **max 2,75 / 2,51 s**, p95 2,12 / 2,11 s, 0 intervale > 5 s, 296–297 de verificări.
  - Bara 16:00 UTC: procesul care a decis-o a fost oprit la 16:02:40 de instalarea 00ac8daa543e (sesiunea principală, navigarea §1), iar fereastra lui (16:00–16:10) s-a pierdut nescrisă. `performanta` 16:00 are doar bara reluată a procesului nou: bara în buclă 13,95 s, lumânări 19,5 s în firul lor, trăsături 5,7 s, voci 0,04 s, stopuri max 16,0 s.
  - Latența deciziei (`decizie_dupa_inchidere`) s-a măsurat o singură dată (13:00: 13,7 s). Toate celelalte bare de după 13:00 au căzut în ferestre cu reporniri. Lecția: cronometrul pierde fereastra în curs la oprirea procesului. Pentru rularea 19: scrierea ferestrei parțiale la ieșire.
- Registrul (copia de la 16:02 UTC): 10.000 + Σ `jurnal_contabil` (489 de rânduri) = 9.695,67 USD = numerarul din `simulare.json`, abatere 0,00.
- C11 pe aceeași copie: 82/82 de tabele, 760/760 de coloane, 120 de coloane de timp (0 greșite), 16/16 interogări.

**Studiul (N2):**
- Puntea „Azi”, rulată cu codul de pe calculator (`istoric.citeste`) pe copia de la 16:02, cu pozițiile din `simulare.json`:
  - reper 9.703,10 USD;
  - nicio măsurare din `equity` nu e egală cu referința (prima a zilei: 9.702,97 USD la 00:01:00), deci ora reperului e ghicită;
  - **neatribuit +0,32 USD, nereconciliat**, cu nota „evaluarea acoperirii la reper nu e în registre”.
- Aceeași metodă pe zilele trecute: 9.12 **+3,70 USD** (acoperirea +0,0305 BTC: +3,97), 7.12 +0,23, 8.12 0,00 (fără poziții), 6.12 −28,41 (prima zi, pornire la 20:43).
- Cauza: `Engine._risk_gate` păstra doar suma referinței. Identitatea brokerului (capital = numerar + Σ evaluări) face puntea exactă, dacă din clipa reperului se știu numerarul (adică ultimul rând din registru inclus în el) și evaluările la prețurile folosite.

**Schimbarea:**
- `pariuai/contabilitate_reper.py` (nou):
  - `fotografiaza`: ts, capital, numerar, `jurnal_id_max`, fiecare poziție și acoperire cu prețul de marcaj și evaluarea. O poziție fără preț e evaluată la intrare, ca în `PaperBroker.equity`;
  - tabelul append-only `reper_zi`;
  - `din_baza` / `valabila`: fotografia se folosește numai dacă ziua, modul și capitalul sunt egale cu referința de acum.
- `pariuai/engine.py` (`_risk_gate`, 10 rânduri, în afara culoarului): la ziua nouă, după `capital_inceput_zi`, scrie în `stare.json` `reper_zi_ts` și `reper_zi_detaliu`, plus un rând în `reper_zi`. Pe modul real nu scrie nimic. Referința, limitele și deciziile nu se schimbă.
- `pariuai/istoric.py` (`instantaneu` și `_punte`, fișierul sesiunii principale, cerut explicit de N2). Pentru „Azi”, puntea pornește din fotografie (întâi din bază, apoi din stare):
  - registrul = rândurile cu id > `jurnal_id_max`;
  - evaluarea la reper = cea din fotografie, cu tot cu acoperire;
  - fără fotografie valabilă: metoda veche, neschimbată. După „Repornește simularea”, fotografia veche e ignorată.
- `SCHEMA_DATE.md` regenerat (+ `reper_zi`).

**Cifra:**
- Testul (brokerul real și `Engine._risk_gate` real; 2 poziții, una fără preț de marcaj și acoperirea BTC; marcajul ≠ lumânarea; după reper: o închidere, o deschidere, funding și acoperirea redusă): neatribuit **+6,20 USD (metoda veche) → +0,0005 USD**, reconciliat la cent.
- Replay pe pozițiile reale (3 poziții + acoperirea BTC din `simulare.json`, copia de la 16:02):
  - fotografia: abatere −0,004 USD (rotunjirea la cent a capitalului);
  - după mișcarea prețurilor, funding și o închidere: **neatribuit −0,001 USD, reconciliat la cent**. Pe codul vechi, azi: +0,32 USD.
- Pe calculator, prima fotografie vine la 11.12 00:00 UTC, la prima verificare de risc a zilei. Până atunci, „Azi” rămâne pe metoda veche (+0,32 USD), cu notele ei.

**Test:** `tests/test_cont_17.py` (14 verificări). Pe codul vechi pică la „motorul scrie ORA reperului în stare (`reper_zi_ts`) și fotografia completă”. Toate cele **116 suite** trec cu cp1252 pe codul de la 16:02 + schimbare. Toate cele **120** trec pe codul unit (cu [RADAR] r20, [LAB] r24 și `company` de la 16:13) + schema unită.

**Stare:**
- Încărcat la 16:13:17 UTC, imediat după „merge bine” 00ac8daa543e (16:12:44), cu `expectedMtimeMs`: `contabilitate_reper.py`, `test_cont_17.py`, `engine.py`, `istoric.py`, `SCHEMA_DATE.md`.
- `contabilitate_schema.py` (descrierea `reper_zi`) a fost respins pentru mtime: [LAB] îl scrisese la 16:13:16. Versiunea unită a trecut cele 120 de suite, dar garda era ocupată (521fac42ad40, detectat la 16:13:45 și în probă până la 16:39:27). Copia unită e în `cont_gata\rularea18\` (cu `CITESTE.txt`).
- Până la încărcare, C11 va arăta `reper_zi` ca „documentație incompletă” (nu ca deficiență), de la primul rând (11.12 00:00 UTC).

**Verificat pe stație (16:33 UTC):**
- 521fac42ad40 (cu [RADAR] r20, [LAB] r24 și pachetul acesta) a fost instalat la 16:29:27, cu „toate testele au trecut” (deci și `test_cont_17` pe Windows), și e în probă până la 16:39:27.
- Log 16:29:24–16:30:11: numai `info`. COINX a fost închis la timp (+15,02 USD), iar prețurile la minut au 0 erori.
- Registrul: 10.000 + Σ (493 de rânduri) = 9.709,48 USD = numerarul, abatere 0,00.
- `reper_zi` nu există încă și `stare.json` e neschimbat: corect, prima fotografie vine la ziua nouă.
- 16:39:32 UTC: „merge bine” 521fac42ad40, acum versiunea bună.

**Pentru rularea 19:**
1. Încarcă `cont_gata\rularea18\contabilitate_schema.py` dacă baza e tot 1796919196260 / 76.882 octeți; altfel adaugă doar blocul `reper_zi` înaintea lui `executii`.
2. A8: cronometrul să scrie fereastra în curs la oprirea procesului (`atexit` / `Engine.stop`), ca bara decisă înaintea unei instalări să nu se piardă. Apoi `laborator` și `decizie_dupa_inchidere` pe o bară nouă fără repornire.
3. După 11.12 00:00 UTC: `SELECT zi, ts, capital, numerar, evaluare_pozitii, evaluare_acoperiri FROM reper_zi`, iar puntea „Azi” de pe calculator trebuie să fie „reconciliat la cent”.
4. Restul N2: identificatorul stabil oportunitate → decizie → ordin → execuții → marcaje → rezultat; registrul cu capital comun (net, rotație, expunere, drawdown, timp în piață, zile independente).

## Rularea 19 — 10.12, 18:47 (ora României) — P1 (Mandatul 04 §3): v2 judecat din contul lui, limitele fiecărui verdict, reconstituirea după repornire

**Verificarea rulărilor anterioare (16:53 UTC):**
- Rularea 18 (N2): instalată în 521fac42ad40 la 16:29:27, „merge bine” la 16:39:32. Apoi 31c9ad8ca153 ([AI] r35, [ȘTIRI] r26, [LAB] r25): instalat la 16:57:45, „merge bine” la 17:07:49.
- Registrul (copia de la 16:53 UTC): 10.000 + Σ `jurnal_contabil` (493 de rânduri) = 9.709,48 USD = numerarul din `simulare.json`, abatere 0,00.
- `reper_zi`: încă niciun rând (corect, prima fotografie vine la 11.12 00:00 UTC).
- C12 (bara 15:00): o deficiență veche (golul de 69,9 s de la 15:10, pe codul de dinainte de rularea 17).
- `comp_risc.limite` scria amprenta limitelor IMPLICITE (`versiune_limite()`), nu a celor aplicate. Azi e aceeași (3% / 10%), dar cu un stop al proprietarului de 1% ar fi fost greșită. Reparat în schimbarea de mai jos.

**Studiul (copia reală de la 16:53 UTC):**
- Portofoliul v2 (`_bara_v2`) chema `evalueaza(intent, …, acum_ms=T)` fără pierderi: **279/279 de verdicte v2 judecate cu pierderi zero** (93 de bare × 3 modele), fără registru și fără stare.
- Setul de limite salvat: la v1 doar amprenta (`comp_cicluri.limite`, 93 de rânduri), la v2 nimic (`comp_candidati_cicluri` nu are coloana).
- `limite_proprietar()` întorcea `{}` dacă `setari.json` nu se putea citi, deci CRO cădea pe limitele certificate (3% / 10%), adică mai largi decât un stop mai strict al proprietarului.

**Schimbarea (P1 a, b, c):**
- `company/finance.py`: conturile virtuale independente ale politicilor v2 (`comp_registru_candidati`, append-only). Același capital (10.000 USD), tranșe de 10.000 / h, aceleași patru tipuri ca v1. `inregistreaza_candidat` (idempotent, nimic de după bară), `verifica_candidat`. `registru` / `equity` / `expunere_deschisa` primesc `model`. `comp_registru` rămâne numai al lui v1.
- `company/risk_control.py`:
  - `stare_cont(model=…, h=…)`;
  - `citeste_limite`: stopurile proprietarului + ora citirii + mtime-ul `setari.json`. Dacă fișierul nu se poate citi, reconstituie ultimul set salvat (nu cele certificate);
  - `limite_aplicate`: toate valorile, sursa fiecăreia (certificat / proprietar), ce ceruse proprietarul;
  - `scrie_verdict` → `comp_verdicte_risc` (append-only): limitele, starea contului, intrările (ponderi CIO, birouri, spreaduri), rezultatul;
  - `reconstituie_verdict`: refă verdictul numai din rând;
  - `scrie_risc` scrie amprenta limitelor efectiv aplicate.
- `company/orchestration.py` (în afara culoarului, cerut de P1):
  - `_bara` (v1) salvează fiecare verdict;
  - `ciclu_v2` ține contul fiecărei politici la zi înaintea fiecărei bare;
  - `_bara_v2` judecă din contul ei; registrul neactualizat = stare necunoscută = veto pe orice creștere, cu motivul scris.
- `contabilitate_schema.py`: `reper_zi` (rămas din rularea 18) + cele două tabele noi. `SCHEMA_DATE.md` regenerat.
- Nu schimbă nicio decizie, tranzacție, mărime sau setare a contului demo și nicio limită (3% / 10% certificate; stopurile de 100% de pe demo rămân ignorate de companie).

**Cifra:**
- Reluarea v2 de la zero pe copia reală, codul vechi → nou (aceleași 279 de bare):
  - verdicte v2 judecate din contul lor: **0 → 279/279** (stare „cunoscută”);
  - verdicte cu setul complet de limite salvat: **0 → 279/279** (plus fiecare verdict v1 de acum înainte);
  - reconstituite identic din rând: **279/279**;
  - verdicte schimbate: **0/279**, poziții v2 aprobate: 7 = 7 (nicio tranzacție de studiu tăiată);
  - conturile v2: h1 și h24 fără poziții (cash), h6: 7 poziții aprobate, 1 realizată, equity 10.006,17 USD.
- Testul (`test_cont_18`, date sintetice):
  - v2-h6 cu −4% realizat azi: **aprobat (pierderi zero) → veto** („stopul companiei e atins: ziua −4,15% (limita −2%)”), iar v2-h1, fără pierdere, rămâne aprobat;
  - registrul v2 necitit: veto, „necunoscută”;
  - repornire fără `setari.json`: stopul zilnic **3% (certificat) → 2% (ultimul set salvat)**;
  - 176/176 de verdicte reconstituite identic.
- C11 pe copia reală + tabelele noi: 86/86 de tabele, 809/809 coloane, 125 de coloane de timp (0 greșite), 16/16 interogări.

**Test:** `tests/test_cont_18.py` (19 verificări). Pe codul vechi pică: „ciclul companiei … ține conturile v2 la zi: None”. Toate cele **126 de suite** `tests\test_*.py` trec cu cp1252 (OMP_WAIT_POLICY=PASSIVE), pe codul de pe calculator de la 16:53 UTC (31c9ad8ca153) + schimbare.
- Pe codul unit cu 8d6d15a9c592 (detectat la 17:09:20: `company/positions.py`, `coordinator.py`, `radar_ceo_vedere.py`, `web.py`, `index.html`, `test_comp_05`, `test_radar_19`) trec toate cele **128 de suite**.

**Stare: GATA, NEÎNCĂRCAT (garda ocupată toată fereastra).**
- 8d6d15a9c592: „Cod nou detectat” la 17:09:20 UTC, în teste până la 17:25:28, apoi instalat și în probă până la 17:35:28.
- Am așteptat 17:10–17:25 (4 verificări). Garda era tot ocupată, deci n-am încărcat peste teste sau probă.
- Pachetul e în `cont_gata\rularea19\` (cu `CITESTE.txt`).
- Bazele de pe calculator la 17:10 UTC, neatinse de 8d6d15a9c592:
  - `orchestration.py` 1796919206168;
  - `risk_control.py` 1796919206158;
  - `finance.py` 1796908890768;
  - `contabilitate_schema.py` 1796920788198;
  - `SCHEMA_DATE.md` 1796919198249.

**Pentru rularea 20:**
1. Încarcă `cont_gata\rularea19\` prima, dacă bazele au aceleași mtime. Altfel refă cele 3 bucăți din `orchestration.py` peste versiunea nouă (`_bara`, `_bara_v2`, `ciclu_v2`) și rulează din nou toate suitele.
2. După instalare, pe stație:
   - `SELECT model, stare_risc, COUNT(*) FROM comp_verdicte_risc GROUP BY 1, 2`: fiecare bară nouă → 1 rând v1 + 3 rânduri v2, toate „cunoscută”, sursa „setari.json”;
   - `reconstituie_verdict` pe toate rândurile: identic;
   - conturile v2 (`finance.verifica_candidat`).
3. Apoi P3 (costul execuției pe fiecare ordin simulat, §4) sau A8 (fereastra `performanta` scrisă la oprire).


## Rularea 20 — 10.12, 19:47 (ora României) — P1 încărcat (pachetul rulării 19) + P2b (b): fundingul verificat

**Verificarea rulării anterioare (17:52 UTC):**
- Rularea 19 (P1): gata, neîncărcată (garda ocupată). Bazele de pe calculator aveau aceleași mtime ca la 17:10, deci pachetul `cont_gata\rularea19\` se încarcă neschimbat.
- Între timp: 8d6d15a9c592 „merge bine” la 17:35:32. 8687b11cb519 ([ȘTIRI] r27, `stiri_bing.py`) detectat la 17:45:37, instalat la 18:01:47, în probă până la 18:11:47.
- Registrul (copia de la 17:53 UTC): 10.000 + Σ `jurnal_contabil` (500 de rânduri; 493 la 16:53) = **9.707,33 USD** = numerarul din `simulare.json`, abatere **0,00**.

**Măsurătoarea pe datele de acum (copia de la 17:53, aceleași 94 de bare, reluare v2 de la zero, cod vechi → nou):**
- verdicte v2 judecate din contul lor: **0 → 282/282** (toate „cunoscută”);
- verdicte cu setul complet de limite (valori + sursa fiecăreia + ce ceruse proprietarul + ora citirii): **0 → 282/282**;
- reconstituite identic din rând (`reconstituie_verdict`): **282/282**;
- verdicte schimbate: **0/282** (282 „approved” în ambele); poziții v2 în portofoliu: **8 = 8**, deci nicio tranzacție de studiu tăiată;
- conturile v2 (`verifica_candidat`): h1 și h24 fără poziții (10.000,00), h6: 2 poziții realizate, equity **10.005,16 USD**, abatere max. 1,8e-15 USD, 0 tipuri lipsă;
- reluarea: 15,4 s (vechi) → 18,8 s (nou) pentru 282 de bare.
- Pe copie `setari.json` nu era lângă bază, deci s-a văzut ramura de rezervă: „certificate (setari.json necitit, niciun set salvat)”, cu eroarea scrisă. Pe stație sursa trebuie să fie „setari.json”.

**Teste:** `tests/test_cont_18.py` (19 verificări) pică pe codul de acum („ciclul companiei … ține conturile v2 la zi: None”). Toate cele **129 de suite** `tests\test_*.py` trec cu cp1252 pe codul de pe calculator de la 17:52 (8687b11cb519) + pachet.

**Studiu P2b (b) — fundingul: eroare de unitate sau real? (fără schimbare de cod)**
- Unitatea: în `funding`, 27.864 din 28.073 de intervale (99,3%) sunt de 1 h, iar Kraken plătește fundingul la fiecare oră (clienți din afara SUA). Pe 6 zile, BTC are în medie +0,0002%/h (≈ +2,1%/an), iar ETH −2,1%/an. O eroare de ×8 sau ×24 ar fi dat 17% sau 50%/an la BTC, deci **nu e o eroare de unitate**.
- Două surse independente: rata din fotografia barei (`inregistrari.funding`, tickerul) / rata din istoric (`funding.rate`), pe 4.767 de perechi: mediana **0,99**.
- Semnul: `positions.aplica_finantare` = −cantitate × mijloc × rată (rata pozitivă o plătește LONG-ul), ca la Kraken. Corect.
- De unde vin sumele mari: câteva piețe cu rate extreme **reale**, toate negative (LONG-ul încasează):
  - IOTX: −0,51…−0,94%/h în ultimele 8 ore (−12…−22% pe zi);
  - ZIG −0,118%/h, NATGAS −0,061%/h;
  - GBP: exact −0,100%/h tot timpul, probabil plafonul.
- „Încasabil” e altă întrebare. Pe ultimele 24 h:
  - GBP: interes deschis 822 USD, volum 221; mark 1,3019 față de ultimul preț 1,2615 (+3,2%);
  - ZIG: interes deschis 1.923 USD; CSPR: 7.068 USD.
  - O poziție de 1.000 USD ar depăși tot interesul deschis la GBP. Fundingul de acolo e real în date, dar nu se poate încasa la mărimea simulată.
  - IOTX (interes deschis 79.800 USD, volum 955k) se poate încasa la mărimi mici.
- Eticheta orei: rata din fotografia barei T este cea pe care istoricul o etichetează T + 1 h (aceeași valoare, la IOTX 8/8). Trebuie verificat ce rată aplică fiecare registru pe bara T: dacă e cea pe care istoricul o etichetează T, se poate decala cu o oră.

**Stare: ÎNCĂRCAT la 18:12 UTC** (garda liberă după „8687b11cb519 merge bine” la 18:11:53; bazele re-stage-uite la 18:12, neschimbate, commit cu expectedMtimeMs). Instalarea: vezi rezultatul de mai jos.

**Pentru rularea 21:**
1. Pe stație, după instalare:
   - `SELECT model, stare_risc, COUNT(*) FROM comp_verdicte_risc GROUP BY 1, 2`: fiecare bară nouă → 1 rând v1 + 3 v2, „cunoscută”, sursa „setari.json”;
   - `reconstituie_verdict` pe toate rândurile;
   - `verifica_candidat` pe cele 3 conturi v2.
2. P2b (b), pasul 2: capacitatea fundingului (noționalul față de interesul deschis și volumul pe 24 h) în registrul firmei. Raport: ce parte din finanțarea încasată vine de pe piețe sub prag. Fără să taie tranzacții.
3. Eticheta orei la funding: ce rată aplică pe bara T `broker`, `positions.aplica_finantare`, `finance` și `_funding_pivot` (T sau T + 1 h).


**Rezultatul încărcării (18:45 UTC): INSTALAT.**
- d0ceca6f2c91 a fost detectat la 18:13:10. Testele au durat 21:50 min, iar la 18:35:00 a fost instalat. La 18:45:06: „merge bine”, noua versiune bună.
- Aplicația merge: `memorie.db-wal`, `simulare.json` și `neuronal_1m.pkl` au fost scrise după repornire, la 18:40–18:43.
- Copia de pe stație de la 18:43:
  - registrul: 10.000 + Σ (512 rânduri) = **9.708,60** = numerarul, abatere **0,00**;
  - `comp_registru_candidati`: 8 rânduri, numai v2-h6 (2 poziții: brut −10,49, comision −0,33, spread −2,89, funding **+17,17**). Equity 10.003,46, abatere 8,9e-16, `ok`;
  - h1 și h24: 10.000,00;
  - `comp_verdicte_risc`: 0 rânduri. E corect: nu a venit încă nicio bară de decizie nouă (ultima în `lab_scenarii_decizie` e 16:00 UTC).
  - `reper_zi`: se creează la prima fotografie (11.12 00:00 UTC).
- Diferența de equity v2-h6 (stația 10.003,46, reluarea 10.005,16) vine din reluare: reluarea a refăcut deciziile v2 de la zero, stația a păstrat pozițiile deja scrise. Nu e o abatere de registru.
- Fundingul face mai mult decât brutul și la v2-h6. Asta întărește P2b (b), pasul 2: capacitatea.

## Rularea 21 — 10.12, 20:47 (ora României) — fundingul Kraken pe perioada lui, continuu (cazul de regresie „funding pe 15 minute”)

**Verificarea rulării anterioare (18:52 UTC):**
- P1 (rularea 19/20): instalat în d0ceca6f2c91 (18:35), „merge bine” 18:45:06; încă versiunea bună.
- d66ecb74533e ([LAB] r27 p4-2 + [ȘTIRI] r28) a fost **respins** la 19:03:57 de `test_radar_17` (două apeluri `pagina()` în milisecunde diferite → `as_of` diferit; testul trece singur). Revenire la d0ceca6f2c91. Testul a fost reparat (ceas fix) și 42687cf0e2fd e în teste de la 19:05:44.
- Registrul (copia de la 18:51): 10.000 + Σ `jurnal_contabil` (512 rânduri) = 9.708,60 = numerarul, abatere **0,00**. Copia de la 19:14: 522 de rânduri = **9.744,01** = numerarul, abatere **0,00** (MSTRX închis +33,79).
- `comp_verdicte_risc`: încă 0 rânduri; ciclul companiei pentru bara 18:00 nu era scris la 19:14 (ciclurile vin la 2–26 min după bară). Se verifică la pasul 6 / rularea 22.

**Studiul (P2b (b), pasul 3: eticheta orei la funding):**
- Kraken (specificația perpetuelor, clienți din afara SUA): rata perioadei [L, L + 1 h) se stabilește la L din ora precedentă; tickerul o arată în perioadă (`fundingRate`), istoricul o etichetează L; fundingul se acumulează **continuu** cât timp ții poziția și se decontează la capătul orei sau la modificarea poziției. Protocolul: „1.000 USD, +1 pb/oră, 15 minute: −0,025 LONG, +0,025 SHORT”.
- Brokerul de simulare plătea la fiecare bară nouă B **poziția întreagă × rata cu eticheta B** (a orei care abia începe) pentru ora [B − 1 h, B] încheiată; fracțiunile de oră: oră întreagă sau nimic. Reconstituirea acestei reguli dă 58,95 USD față de 58,85 în registru (aceeași regulă, deci înțeleasă corect).
- Pe cele 51 de tranzacții demo (copia de la 18:51), față de formula Kraken pe ratele din `funding`: registru 58,85, Kraken 59,26 USD; **eroare absolută 5,80 USD (9,9%)**, max **1,46 USD** pe o tranzacție (IOTX #37: 1,28 h ținută, 2 ore plătite: 4,06 față de 2,60). Pe cele 46 cu toate ratele: 5,53 USD.
- V5 (rularea 6) măsurase doar fracțiunile (0,055 USD/tranzacție) cu aceeași etichetă greșită; decalajul de o oră e nou.
- Laboratorul (`experiment_scenarii.calculeaza`: k = 1…h după decizie) și registrul firmei (`fund_pb` din `lab_scenarii`) folosesc deja eticheta corectă; numai contul demo avea eroarea.

**Schimbarea:**
- `pariuai/contabilitate_finantare.py` (nou): `segmente` (intervalul tăiat pe perioadele orare), `suma_usd` (−unități × preț × Σ rata_L × fracțiunea_L), `RateFinantare` (rata perioadei: întâi `funding` cu eticheta exactă, apoi tickerul citit în aceeași perioadă, altfel ultima rată cunoscută, numărată în `aproximari`).
- `pariuai/broker.py` (partea de înregistrare): fiecare poziție și acoperire ține `fund_ts` (până când a plătit; salvat în `simulare.json`). `acumuleaza_finantare` la bara nouă; la ieșire, la piramidare și la ajustarea acoperirii se decontează întâi fracțiunea până acum. Poziții vechi fără `fund_ts`: de la începutul perioadei de acum (fiindcă au fost plătite până la ultima bară). Fără `finantare` (banii reali, testele vechi): `apply_funding` și plata veche, neschimbate.
- `pariuai/engine.py` (în afara culoarului, cât strict trebuie): `Engine._finantare_bara` (blocul de funding mutat într-o funcție, cu ramura veche păstrată) + 5 rânduri în `__init__` (`paper.finantare`).
- `contabilitate_schema.py` + `SCHEMA_DATE.md`: capcana nr. 8 (fundingul din registru înainte / după schimbare). Fără tabele noi.
- Nu schimbă nicio decizie, mărime, stop, limită, setare sau poziție de studiu; schimbă doar suma de funding înregistrată (fiecare rând tot în registru, deci reconcilierea rămâne la cent).

**Cifra:**
- Replay pe cele 51 de tranzacții reale prin `PaperBroker` + `Engine._finantare_bara` reale, la fiecare bară (copia de la 18:51), față de formula Kraken, pe cele 46 cu toate ratele: eroare absolută **5,53 → 0,16 USD** (−97%), max **1,46 → 0,12 USD**. Restul vine din prețul folosit la ieșire (închiderea orei precedente), nu din rată. Fundingul total: 57,01 → 57,83 USD (Kraken 57,68).
- Testul: cazul din protocol LONG / SHORT **0 / 0 → −0,0250 / +0,0250 USD**; jumătate de oră în fiecare perioadă (−0,5%/h apoi −0,1%/h, 1.000 USD LONG): **+1,00 → +3,00 USD**.

**Test:** `tests/test_cont_19.py` (16 verificări: protocolul, eticheta perioadei, repornirea fără plată dublă, acoperirea BTC cu ajustare, poziția veche fără `fund_ts`, ramura veche fără `finantare`, registrul = numerarul). Pe codul vechi pică: „modulul contabilitate_finantare există”. Toate cele **133 de suite** `tests\test_*.py` trec cu cp1252 pe codul de pe calculator de la 19:06 (d0ceca6f2c91 + 42687cf0e2fd în teste) + schimbare. O primă variantă (plata până la închiderea barei, nu până acum) picase `test_ai_04` (motor cu ceas sintetic: bara mai veche decât intrarea → 0 funding); reparat: plata merge până la ora reală a barei.

**Stare: GATA, NEÎNCĂRCAT (garda ocupată toată fereastra).**
- 19:15 UTC (pachet testat): 42687cf0e2fd ([RADAR] r23) în teste de la 19:05:44. Am așteptat în pași de ≤ 5 minute până la 19:30.
- 19:20:49: 42687cf0e2fd respins (`test_lab_24`), revenire la d0ceca6f2c91 (au dispărut și fișierele [RADAR] r23, inclusiv reparația lui `test_radar_17`). 19:21:51: 01b8b27ff671 ([ȘTIRI] r28 reîncărcat) detectat, deci garda ocupată cel puțin până la 19:36:51, plus proba. N-am încărcat peste teste.
- Pachetul e în `cont_gata\rularea21\` (cu `CITESTE.txt` și bazele: `broker.py` 1796906559127, `engine.py` 1796919198049, `contabilitate_schema.py` 1796926374814, `SCHEMA_DATE.md` 1796926331582; la 19:24 erau neschimbate pe calculator).
- Lecția zilei: patru respingeri la rând au venit din teste instabile sau din încărcări peste un ciclu de teste în curs (fișierele se citesc de pe disc în timpul testelor). Încărcarea numai cu garda liberă rămâne regula.

**Verificat pe stație (copia de la 19:24 UTC):**
- Registrul: 10.000 + Σ (522 de rânduri) = **9.744,01** = numerarul, abatere **0,00**.
- `comp_verdicte_risc`: 0 rânduri, iar ultimul ciclu al companiei e tot bara 17:00 (scris la 18:02). Cauza nu e P1: ciclul companiei pornește la 3.600 s după ultimul (`last_react`, numărat de la pornirea procesului de la 18:35), deci bara 18:00 se scrie pe la 19:35. Se verifică la rularea 22.

**Pentru rularea 22:**
1. Încarcă `cont_gata\rularea21\` cu garda liberă, dacă bazele au aceleași mtime; altfel refă bucățile [CONT] r21 peste versiunea nouă și rulează din nou toate suitele.
2. După instalare, pe stație: rândurile `finantare` noi au sume proporționale cu timpul ținut (la ieșire, un rând în plus), `fund_ts` apare în `simulare.json`, registrul = numerarul; `RateFinantare.aproximari` ≈ 0.
3. P1: `SELECT model, stare_risc, COUNT(*) FROM comp_verdicte_risc GROUP BY 1, 2` după primul ciclu nou (1 v1 + 3 v2 pe bară, „cunoscută”, sursa „setari.json”), `reconstituie_verdict` pe toate.
4. Apoi P2b (b), pasul 2: capacitatea fundingului (noțional / interes deschis, volum 24 h) în raport, fără să taie tranzacții.

## Rularea 22 — 10.12, 21:47 (ora României) — P1 verificat pe stație; P2b (b) pasul 2: capacitatea fundingului și a pozițiilor

**Verificarea rulării anterioare (19:51 UTC):**
- Rularea 21 (fundingul continuu) e tot neîncărcată. Bazele (`broker.py`, `engine.py`, `contabilitate_schema.py`, `SCHEMA_DATE.md`) au aceleași mtime, deci pachetul `cont_gata\rularea21\` e valabil.
- Între timp:
  - 01b8b27ff671 ([ȘTIRI] r28) a fost instalat la 19:41:16. A fost pierdut la 19:49:57, la revenirea de după 291e82726d70 ([AI] U8, respins pe `test_ai_31`, WinError 32 la `tempfile`).
  - 42687cf0e2fd ([RADAR] r24): detectat la 19:52:31, instalat la 20:11:03, „merge bine” la 20:21:07.
  - 9e05e6ba2982 (alt culoar: `laborator.py`, `validare_n3.py`, `company/statie.py`, `urmeaza.py`, `test_comp_06/07`): detectat la 20:22:08.
- Registrul (copia de la 19:55): 10.000 + Σ `jurnal_contabil` (525 de rânduri) = **9.743,31 USD** = numerarul din `simulare.json`. Abatere **0,00**.
- **P1, verificat pe stație.** `comp_verdicte_risc` are 4 rânduri pentru bara 18:00, scrise la 19:35:21: 1 `companie-v1` și 3 `specialist-v2` (h1, h6, h24).
  - Toate sunt „cunoscută”, iar `sursa_citire` = „setari.json” (mtime 1796860802744), cu limitele certificate.
  - `reconstituie_verdict`: **4/4 identic** (verdict, versiunea limitelor 1603007b5c, brut_cro).
  - Contul v2-h6: equity 10.003,46 USD.

**Studiul P2b (b), pasul 2 — capacitatea (copia de la 19:55, fără informații din viitor):**
- Pentru fiecare poziție am luat ultima fotografie `inregistrari` dinaintea deciziei. Am calculat `p_oi` = noțional / (oi × mark) și `p_vol` = noțional / vol24 (USD). „Peste prag” înseamnă p_oi > 5% sau p_vol > 5%.
- Rezultatele pe conturi:

  | Cont | Funding | Peste 5% | Peste 1% |
  |---|---|---|---|
  | demo (236 de rânduri, 53 de tranzacții) | **60,70 USD** | **0** | 1,53 USD (13 rânduri) |
  | `companie-v1` (332 de poziții) | 9,81 USD | **0,84 USD** (31 de poziții, 9,3%) | 3,12 USD (110) |
  | `specialist-v2-h6` (IOTX, OI 81k USD) | 17,17 USD | **0** | — |

  - Contul demo intră numai pe piețe cu volum ≥ 250k, deci încape.
  - La `companie-v1`, piețele peste 5% sunt CSPR (OI 7,1k USD, volum 2,3k), CFX, BIO (volum 825 USD: p_vol 1,18), ROSE și LPT. Volumul trece pragul înaintea OI-ului.
- Constatarea mai mare e la netul firmei:
  - Cele 31 de poziții `companie-v1` peste prag au net **+6,93 USD**: brut +41,13, comision −5,10, spread −29,94, funding +0,84.
  - Celelalte 301 au net **−308,36 USD**.
  - Pozițiile pe care 166 USD nu le-ar fi putut executa sunt pe plus, iar restul pierde. Fără ele, rezultatul firmei ar fi −308,36 USD în loc de −301,43.
- Concluzie P2b (b):
  - Fundingul mare din conturile de acum e încasabil (IOTX, NATGAS, petrolul: OI de 80k–780k USD).
  - Cazul „+259 USD” din mandat (GBP, ZIG, CSPR) nu mai apare în conturi.
  - Rămâne de urmărit în raport, nu de tăiat.

**Schimbarea (r22, GATA, testată):**
- `pariuai/contabilitate_capacitate.py` (nou):
  - `randuri` (demo: `jurnal_contabil` ← `trades`, fără acoperire și fără alt mod; firmă: `comp_registru` / `comp_registru_candidati`);
  - `participare` (`merge_asof` înapoi pe piață);
  - `raport`: funding în capacitate / peste prag / necunoscută, cu Σ = total; netul și tipurile pozițiilor peste prag; top 5 piețe; pragul se dă la apel;
  - `raport_store` (sub blocajul `Store`).
- Cârlige:
  - `company/finance.situatie` → `out["capacitate"]` (CFO, `companie-v1`);
  - `contabilitate_pnl.SituatiePnL.situatie` → `"capacitate"` (contul demo).
  - Ambele sunt doar citire, în `try`. Pe copia reală durează 0,03–0,06 s.
- Nu schimbă nicio decizie, mărime, limită, setare sau sumă din registre și nu taie nicio tranzacție.
- `tests/test_cont_20.py` (15 verificări):
  - ultima fotografie dinaintea deciziei (cea de după, cu OI = 1 USD, ignorată);
  - GBP 822 × 1,30 / volum 221 → peste; necunoscută fără fotografie;
  - Σ părți = total;
  - netul pe toate tipurile; demo cu acoperire și alt mod excluse;
  - `finance.situatie` și situația P&L au blocul.
  - Pe codul vechi pică: „modulul contabilitate_capacitate există”.

**Teste:**
- Pachetul r21 pe 42687cf0e2fd: **133/133** de suite trec cu cp1252. 131 au rulat pe copia de la 19:52 (21 min în cloud, 2 nuclee), iar `test_radar_20/21` pe codul complet + r21, la 20:32.
- r21 + r22 pe 42687cf0e2fd (= 231e00c5b1ad + r22): **134/134** de suite trec cu cp1252 (24 min 45 s, terminat la 20:57).

**Stare r21: ÎNCĂRCAT la 20:32:30 UTC.**
- 20:16: am pornit garda.
- 20:21:07: garda s-a eliberat („merge bine” 42687cf0e2fd).
- 20:21:25: a intrat imediat 9e05e6ba2982 (alt culoar). L-am așteptat.
- 20:31:23: 9e05e6ba2982 a fost respins pe `test_comp_02` (WinError 32 la `tempfile`), cu revenire la 42687cf0e2fd.
- Bazele re-stage-uite (aceleași mtime), commit cu expectedMtimeMs.
- 20:32:40: „Cod nou detectat (231e00c5b1ad)”. Hash-ul calculat local, cu regula din `run.py`, pe 42687cf0e2fd + r21 este tot **231e00c5b1ad**. Deci pe stație rulează exact codul testat, fără nimic de la alt culoar.
- r22 (capacitatea): GATA în `cont_gata\rularea22\`. Se încarcă după „merge bine” al lui 231e00c5b1ad, ca să nu stric r21 dacă unul din ele pică.

**Pentru rularea 23:**
1. Rezultatul 231e00c5b1ad. Instalat → pe stație:
   - rândurile `finantare` noi sunt proporționale cu timpul ținut, iar la ieșire apare un rând în plus;
   - `fund_ts` apare în `simulare.json`;
   - registrul = numerarul;
   - `RateFinantare.aproximari` ≈ 0.
   Respins → cauza din mesaj, o reparație.
2. Încarcă `cont_gata\rularea22\` cu garda liberă, dacă bazele au aceleași mtime (`company/finance.py` 1796926330791, `contabilitate_pnl.py` 1796744437311). Suita r21 + r22 pe 42687cf0e2fd e în jurnal. Dacă codul s-a schimbat între timp, rulează din nou toate suitele.
3. După instalarea r22: `/api/pnl` și CFO au „capacitate”; demo 0 USD peste prag.
4. Apoi P2b (c): pierderea zilnică / totală a contului firmei ca stop la CRO, prin `stare_cont` + `citeste_limite`.

**Rezultatul încărcării (20:58 UTC): r21 INSTALAT, în probă.**
- 231e00c5b1ad: detectat la 20:32:40, testele Windows au durat ~19 min, instalat la 20:51:54, în probă până la 21:01:54.
- Aplicația merge: `memorie.db-wal` scris la 20:54:24, după repornire. `simulare.json` e încă de la 20:41:58, scris de codul vechi, deci `fund_ts` apare de la bara de 21:00.
- r22 e testat pe exact codul instalat (231e00c5b1ad + r22: 134/134). Rularea 23 îl încarcă direct după „merge bine”, dacă bazele (`company/finance.py` 1796926330791, `contabilitate_pnl.py` 1796744437311) și codul (hash 231e00c5b1ad) nu s-au schimbat. Altfel rulează din nou toate suitele.
- `test_cont_20` folosește `mkdtemp` fără ștergere, deci nu poate pica pe WinError 32, ca `test_comp_02` / `test_ai_31`.

## Rularea 23 — 10.12, 22:47 (ora României) — r21 verificat pe stație (golul de o oră la trecere); P2b (c): stopul zilnic / total al contului firmei

**Verificarea rulării anterioare (20:52–21:05 UTC):**
- r21 (fundingul continuu, 231e00c5b1ad): instalat la 20:51:54, „merge bine” la 21:01:58. E noua versiune bună.
- Pe stație (`simulare.json` de la 21:00:09): `fund_ts` apare pe toate cele 6 poziții și pe acoperire.
- Registrul (copia de la 21:03): 10.000 + Σ `jurnal_contabil` (541 de rânduri) = **9.743,81 USD** = numerarul. Abatere **0,00**.
- **Deficiență găsită (golul trecerii):** ora [20:00, 21:00) n-a fost plătită de niciun cod.
  - La 21:00:09 au intrat 7 rânduri `finantare` de câte 9 secunde (BRENTOIL 0,0018 USD față de 0,598 USD pe ora dinainte).
  - Cauza: pentru pozițiile fără `fund_ts`, regula era „de la începutul perioadei de acum” (`ora(t1 − 1)`). Prima plată a venit însă la bara următoare (21:00:09), nu la jumătatea orei, deci perioada [20:00, 21:00) a fost sărită. `test_cont_19` verificase regula numai la jumătatea orei.
  - Suma lipsă, după formula Kraken cu rata etichetată 20:00: **≈ 1,72 USD încasați, neînregistrați**. Pe poziții: IOTX 0,762, BRENTOIL 0,597, WTIOIL 0,161, DASH 0,083, RAY 0,082 (0,3 h), ETH 0,024, acoperirea ≈ +0,01.
  - Registrul și numerarul au ratat-o la fel, deci reconcilierea rămâne la cent. Nu corectez datele: nu scriu în `date\`.
  - Nu se repetă: acum toate pozițiile au `fund_ts`, iar versiunea bună conține r21. Ar reapărea numai după o revenire sub r21.
  - Lecția: o regulă de trecere se testează cu primul apel la bara următoare, nu doar la jumătatea orei.

**Studiul P2b (c) — stopul contului virtual al firmei (`company/positions.py`, `pm_*`):**
- Până acum, CRO-ul contului firmei avea numai plafoanele (10% pe poziție, 100% brut) și starea necunoscută. Pierderea zilei și cea totală nu opreau nimic.
- Copia de la 20:55 (97 de decizii × 2 conturi, din marcajele `pm_marcaje`):
  - `firma:regula-simpla`: 9.690,08 USD; vârf 10.004,46; cea mai rea zi 7.12, −2,37%; maximum −3,52% de la vârf;
  - `firma:candidat`: 10.787,38 USD; cea mai rea zi −0,58%; maximum −1,55%.
  - La limitele certificate (3% / 10%), stopul n-ar fi acționat niciodată.

**Schimbarea:**
- `pariuai/contabilitate_stop_firma.py` (nou):
  - `limite`: certificate sau mai stricte ale proprietarului, prin `risk_control.citeste_limite` + `limite_efective`; 100% de pe demo nu le slăbește;
  - `stare`: capitalul marcat înaintea deciziei; începutul zilei = ultimul marcaj dinaintea 00:00 UTC; vârful = numai marcajele dinaintea deciziei, fără viitor;
  - `motiv`, `sumar_cont`.
- `company/positions.py` (fișierul sesiunii principale, cât strict trebuie, 4 cârlige):
  - `decide`: starea stopului după marcajul m0. Stop atins = nicio creștere de expunere, ca la starea necunoscută; reducerile și ieșirile la termen trec. Starea intră în `pm_decizii.rezumat` (`stop_cont`);
  - `pas`: limitele citite o dată pe pas;
  - `sumar` (`/api/firma`): „stop_cont” (ultima stare + câte ținte a blocat).
- O eroare de calcul se scrie în rezumat și nu inventează un stop.
- Nu schimbă plafoanele, setările, capitalul sau vreo limită a lui Cosmin.

**Cifra (reluare pe copia de la 20:55, `pm_*` reconstruite de la zero, cod vechi → nou):**
- ținte identice (884 + 574, aceeași amprentă), execuții 328 + 274 identice, capital 9.696,32 / 10.782,44 identic → **0 tranzacții tăiate**;
- decizii cu starea stopului scrisă: **0 → 194/194**; minimele văzute de CRO: regula simplă −2,35% în zi / −3,50% total, candidatul −0,56% / −1,53%;
- durata reluării 6,7 → 7,1 s.
- Testul controlului (contrafactual, cu limitele mai stricte date la apel; setările rămân neschimbate):
  - La 2% / 3%, regula simplă intră în stop pe 7.12 și rămâne acolo: 68 din 97 de decizii, 98 de ținte blocate, execuții 328 → 108, capital 9.696,32 → 9.694,63.
  - Candidatul nu e atins.
  - Concluzia: controlul acționează pe date reale. Stopul total e „lipicios”: fără expunere nouă, contul nu-și mai revine. E la fel ca la demo și la CRO-ul companiei.

**Test:** `tests/test_cont_21.py` (20 de verificări):
- limitele;
- ziua față de ultimul marcaj dinaintea zilei; totalul față de vârf;
- marcajul necunoscut; vârful fără viitor;
- poziția nouă și creșterea blocate; propunerile „respinse” rămân scrise;
- reducerea trece cu stopul atins;
- sub limită nu taie nimic;
- stopul mai strict al proprietarului (2%) față de cel certificat;
- stopul total; decizia repetată;
- `pas` + `sumar`.
Pe codul vechi pică: „modulul contabilitate_stop_firma există”.

**Teste:** r22 + r23 pe exact codul e23338626c8c (instalat la 21:21:49, „merge bine” la 21:31:54): **143/143** de suite trec cu cp1252. Hash-ul local al lui e23338626c8c + pachet: **71bd44cf9744**. O primă rulare pe 231e00c5b1ad a fost oprită la 21:06: între timp au intrat 5 culoare (e23338626c8c, cu `engine.py`, `coordinator.py` și `test_comp_05.py` schimbate), așa că am refăcut suita peste codul nou.

**Stare: ÎNCĂRCAT la 21:32:30 UTC, r22 + r23 împreună** (un singur ciclu de teste pe stație, ~19 min, comun celor cinci culoare). r21 e deja în versiunea bună, deci o respingere nu-l mai atinge.
- Garda s-a eliberat la 21:31:54.
- Am re-stage-uit bazele la 21:32: aceleași mtime (`finance.py` 1796926330791, `contabilitate_pnl.py` 1796744437311, `positions.py` 1796922506663). Commit cu expectedMtimeMs, 0 fișiere respinse.
- Fișierele noi: `contabilitate_capacitate.py`, `contabilitate_stop_firma.py`, `test_cont_20.py`, `test_cont_21.py`.
- Copia pachetului r23: `cont_gata\rularea23\`.

**Pentru rularea 24:**
1. Rezultatul: hash așteptat 71bd44cf9744, dacă n-a intrat nimic altceva. Instalat → pe stație:
   - `/api/pnl` și CFO (`finance.situatie`) au „capacitate”; demo 0 USD peste prag;
   - deciziile noi din `pm_decizii.rezumat` au `stop_cont` (`atins` = false; regula simplă e la ~−3,1% de la vârf);
   - `/api/firma` are „stop_cont”.
   Respins → cauza din mesaj, o reparație.
2. Registrul = numerarul, cu fundingul continuu (rânduri de ~1 h pe bară).
3. Apoi P2b (e): expunerea pe familie și riscul comun BTC în `positions.sumar`, refolosind `risk_control.betas` / `stres_comun`. Sau P3: costul execuției pe ordin.

**Rezultatul încărcării (21:52 UTC): INSTALAT, în probă.**
- a72a5642f357 a fost detectat la 21:32:40. Conține e23338626c8c + [AI] r40 (`brain.py`, `tranzactii_minte.py`, `test_ai_27/30–32/34/35`), încărcat la 21:32:21–23, + [CONT] r22/r23. Hash-ul refăcut local e identic.
- Testele Windows au trecut toate. Instalat la 21:51:44, în probă până la 22:01:44.
- În cloud, pe exact a72a5642f357: 142 de suite terminate, 0 picate (`test_ai_27/30–35`, `test_audit`, `test_comp_05/06`, `test_cont_19/20/21` incluse).
- Rularea 24: „merge bine” sau „respinsă” al lui a72a5642f357, apoi verificările de la punctul 1 de mai sus.

## Rularea 24 — 11.12, 00:13 (ora României) — r22 + r23 verificate pe stație; P3: costul execuției pe fiecare ordin (întârziere + execuție)

**Verificarea rulării anterioare:**
- a72a5642f357 = e23338626c8c + [AI] r40 + [CONT] r22/r23 (hash refăcut local exact, 247 de fișiere): instalat la 21:51:44 UTC, „merge bine” la 22:01:50. E noua versiune bună.
- Pe stație (copia de la 22:02):
  - registrul: 553 de rânduri = **9.743,98 USD** = numerarul din `simulare.json`, abatere **0,00**;
  - r23: deciziile firmei de la bara 21:00 au `stop_cont` (**2/2**; cele dinainte de instalare, 0): regula simplă −0,40% în zi / −3,17% de la vârf, candidatul +3,33% / 0,00%; `atins` = false; limitele 3% / 10% certificate, citite din setari.json;
  - r22: capacitatea demo: 254 de rânduri, funding 64,25 USD, **0** peste prag (ca la r22).
- La 22:02:36 a intrat 394074aae6f3 (alt culoar).

**Studiul P3 — costul execuției (mandatul 04 §4), copia de la 22:02, 765 de execuții simulate:**
- Formulele mandatului: întârziere = sens × (mijloc la trimitere − preț la decizie) / preț la decizie; execuție = sens × (preț de execuție − mijloc la trimitere) / preț la decizie; sens −1 la vânzări, și la ieșiri. Comisionul stă separat.
- Prețul la decizie, fără viitor: intrări = închiderea barei pe care a decis motorul; ieșiri la stop = nivelul stopului; ieșirile de învățare la termen = minutul dinaintea termenului de 6 h (`candles_1m`); acoperirea = clipa execuției (0 prin construcție); firma = `pm_tinte.pret_ref`.

  | Cont | Execuții | Întârziere (mediană / p95) | Execuție (mediană / p95) | Total ponderat | USD întârziere + execuție | Comision |
  |---|---|---|---|---|---|---|
  | demo | 152 | 0,0 / 67,3 pb | 3,6 / 15,4 pb | **8,0 pb** | 44,94 + 71,43 | 72,82 |
  | firma: candidatul | 280 | 0 / 0 (construcție) | 20,5 / 62,3 pb | **20,7 pb** | 0 + 150,38 | 36,25 |
  | firma: regula simplă | 333 | 0 / 0 (construcție) | 3,4 / 20,2 pb | **6,0 pb** | 0 + 63,75 | 53,57 |

- Demo:
  - Intrările se execută la mediana **2.091 s (35 min)** după bara pe care s-a decis (p95 3.227 s): intrarea de învățare și calea rapidă la știri folosesc decizia barei încheiate. Întârzierea lor: mediană 0,0 pb, medie +11,2 pb, p95 +125 pb.
  - Din cei 44,94 USD de întârziere, **53,76 USD** sunt o singură ieșire: stopul CRCLX din pauza din 9.12 (aplicația oprită, +604,9 pb prin stop). Fără ea, întârzierea e −10,13 USD.
  - Pe sesiuni (ponderat): asia 2,6 pb, seara 3,3, europa 9,8, sua 15,9.
- Firma:
  - Execută la cotația barei deciziei, deci întârzierea e 0 prin construcție. Rezultatele `pm_*` sunt optimiste față de demo cu cel puțin întârzierea măsurată acolo (p95 67 pb).
  - Candidatul plătește **20,7 pb** față de 6,0 la regula simplă: 14,8 pb × 72.543 USD ≈ **107 USD** în plus, din piețele cu spread larg (ZIG 32 pb mediană, APE 35, IOTX 38, CSPR 34). Pe sesiuni: sua 27,9 pb, asia 13,3.
- Cantitatea rămasă: 0 (demo umple integral; firma: 0 ordine nefinalizate).

**Schimbarea (r24):**
- `pariuai/contabilitate_executie.py` (nou): `ordine_demo`, `ordine_firma`, `raport` (pe cont: mediană și p95 pentru întârziere / execuție / total, media ponderată cu noționalul, USD, comision separat, acoperirea datelor, sursele prețului de decizie, latența, pe fază, pe sesiune UTC, primele 8 instrumente după cost, cantitatea rămasă), `raport_store`, `text_scurt`. Fiecare raport scrie că e SIMULARE.
- Cârlig: `contabilitate_pnl.SituatiePnL.situatie` → `"cost_executie"` (deci `/api/pnl`), în `try`, doar citire.
- **Cifra:** execuții cu costul descompus în întârziere + execuție (pb și USD; mediană / p95 pe sesiune și instrument): **0/765 → 765/765**; acoperirea datelor 100% pe toate cele 3 conturi. Durata pe copia reală: 0,16 s.
- Nu schimbă nicio decizie, mărime, ordin, limită, setare sau sumă din registre și nu taie nicio tranzacție. Nu adaugă tabele.
- `tests/test_cont_22.py` (17 verificări): formulele pe LONG / SHORT (simetrie: +100 pb amândouă), ieșirea la stop (+105,26 pb), minutul dinaintea termenului (nu cel de după), acoperirea 0, piața fără bară (numărată, fără preț), execuțiile parțiale ale firmei ponderate (68,82 pb pe 170 USD), comisionul și cantitatea rămasă separat, sesiunile, `pana_la_ms`, blocul din situația P&L. Pe codul vechi pică: „modulul contabilitate_executie există”.

**Deficiență găsită în afara culoarului: `test_ai_04` pică la ora 22 UTC (și a respins 394074aae6f3 la 22:07:04).**
- Pică și pe codul instalat (a72a5642f357, fără nicio schimbare a mea), aici în cloud la 22:05, cu exact numerele de pe Windows: 9.999,94 → 9.998,90 USD.
- Cauza: piața sintetică e ancorată la ora de acum (`SyntheticExchange.t0` = ora curentă − bare), deci deciziile depind de ora din zi. La 22 UTC, `b.on_bar()` deschide o poziție nouă (C9 LONG), iar comisionul de intrare (1,04 USD) scade numerarul. Testul compara numerarul exact și citea scăderea ca „funding plătit a doua oară”. Fundingul nu era plătit a doua oară.
- Reparația (modificare mică, într-un fișier [AI], notată în AUDIT): testul citește fundingul din registru (rândurile `finantare` / `acoperire_finantare` nu cresc la aceeași bară) și cere ca numerarul să se schimbe exact cu comisioanele intrărilor noi. Pe codul instalat: pică → trece; o plată dublă tot ar pica (rândurile de finanțare cresc).

**Teste:** a72a5642f357 + r24, cu cp1252 și `OMP_WAIT_POLICY=PASSIVE`: **146/146** de suite trec (`test_ai_04` reparat inclus; 7 min 15 s, 3 procese).

**Stare: ÎNCĂRCAT la 22:13 UTC** (garda liberă după respingerea de la 22:07:04; bazele re-stage-uite cu aceleași mtime, commit cu expectedMtimeMs, 0 fișiere respinse).
- Fișierele: `pariuai\contabilitate_executie.py` (nou), `pariuai\contabilitate_pnl.py`, `tests\test_cont_22.py` (nou), `tests\test_ai_04.py`. Copia: `cont_gata\rularea24\`.
- Hash-ul așteptat (a72a5642f357 + r24, regula din `run.py`, 249 de fișiere): **b6affaab8d92**.

**Pentru rularea 25:**
1. Rezultatul lui b6affaab8d92 (sau al hash-ului combinat, dacă a intrat și alt culoar). Instalat → pe stație `/api/pnl` are „cost_executie” cu 3 conturi; demo ≈ 8 pb ponderat. Respins → cauza din mesaj, o reparație.
2. P3, restul: compensarea intențiilor. Contul firmei compensează deja pe cont (`positions.compenseaza`); de măsurat cât ar costa execuția fără compensare (pe birou), pe aceleași decizii: rotația economisită, costul în USD, mișcarea ratată.
3. Pentru [LAB]: o variantă a firmei cu execuția la bara următoare (întârziere reală), ca rezultatele `pm_*` să nu mai fie optimiste.

**Rezultatul încărcării (22:44 UTC): r24 e VERSIUNEA BUNĂ.**
- b6affaab8d92 (exact hash-ul calculat local, doar r24) a fost detectat la 22:13:23. Toate testele Windows au trecut, inclusiv `test_ai_04` reparat, rulat în ora 22 UTC care respinsese 394074aae6f3. Instalat la 22:33:45, „merge bine” la 22:43:50.
- Log după repornire (22:33:43): 0 avertismente, 0 erori. Pe copia de la 22:35, situația P&L are „cost_executie” fără eroare: demo 155 de execuții (8,02 pb ponderat), candidatul 280 (20,73 pb), regula simplă 333 (5,95 pb).

## Rularea 25 — 11.12, 06:35 → 07:45 (ora României) — S2: fundingul firmei verificat pe sursa oficială Kraken (06 §3 P0, 09 C); mandatul 10 înregistrat

**Evaluarea rulării precedente (A):**
- Rularea programată de la 06:35 (aceeași sesiune) n-a putut lucra. D:\AITrading nu era conectat, iar cererea de acces a fost retrasă: „Another access prompt is already open…”.
  - Sarcina 0/1. Execuția: 0 teste, 0 încărcări. Concordanța: niciun punct.
  - Cosmin a aprobat accesul la 06:51 și a trimis în sesiune mandatele 09 și 10 („Decide tu”). Rularea a continuat live.
- Ultima rulare cu cod a fost r24 (00:13, P3): b6affaab8d92 instalat la 22:33:45 UTC, „merge bine” la 22:43:50 UTC, 0 respingeri.
  - Efectul pe copia de la 04:55 UTC: costul execuției e descompus pe 825 din 825 de execuții, acoperire 100% (765 la r24).
  - Ponderat: demo 7,75 pb (r24: 8,0), candidatul 21,06 pb (20,7), regula simplă 5,80 pb (6,0).
  - Verdicte r24: sarcina făcută; execuția instalată, cu 146/146 de suite; concordanța: P3 din mandatul 04, niciun punct din 05–08.

**Alegerea (B):** S2 [CONT] (06 §3 P0), cerut explicit și de 09 C: „verifică fundingul IOTX/NATGAS/ZIG înainte de a folosi aceste sume ca dovadă de avantaj”.
- În PLAN, partea de bani din 09 e marcată „ÎN LUCRU: [CONT]”, iar din 10 §2–§4 la fel.
- Duplicarea campionului (M5) și specialistul Execuție (B.4) au fost livrate de sesiunea principală în gen-1, la 07:05. [CONT] nu le dublează; le auditează la rularea 26.

**Studiul S2 (copia de la 04:55 UTC; conturile firmei au 105 bare, 9.12 → 11.12 03:00 UTC):**
- Ce spune Kraken (support.mtf.kraken.com, articolul 360008643453):
  - rata absolută = câți USD primește o poziție SHORT de o unitate de contract ținută o oră („useful for account log purposes”);
  - rata relativă = absoluta împărțită la prețul spot de la calculul ratei.
- Fișele din `st_cheie` dau contractSize 1 pentru PF_IOTXUSD, PF_NATGASUSD și PF_ZIGUSD. Deci suma exactă a orei L este −cantitate × absoluta(L).
- Ratele peste ±0,50 %/h există și în sursa oficială, deci nu sunt o eroare a aplicației:
  - IOTX: 25 din cele 33 de ore deținute de candidat; maxim oficial 1,05 %/h, în aplicație 1,10 %/h;
  - NATGAS: maxim 0,22 %/h; ZIG: maxim 0,49 %/h;
  - `statie.PLAFON_KRAKEN` (0,50 %/h) nu e plafonul real al lui Kraken la IOTX, iar fișa are fundingRateCoefficient 8. Semnalul „peste plafon” e doar informativ.

| Cont / instrument | Ore deținute / decontate | Aplicația | Oficial exact | Abaterea | Verdict |
|---|---|---|---|---|---|
| candidat IOTX | 33 / 33 | 218,22 | 221,89 | −3,68 (−1,7%) | confirmat |
| candidat NATGAS | 74 / 67 | 62,99 | 68,86 | −5,87 (−8,5%) | corectat |
| candidat ZIG | 54 / 47 | 28,60 | 25,83 | +2,77 (+10,7%) | corectat |
| regula simplă NATGAS | 66 / 59 | 16,23 | 16,35 | −0,12 (−0,7%) | confirmat |
| total | 227 / 206 | 326,04 | 332,93 | −6,89 net, 12,44 în valoare absolută | corectat |

- Descompunerea abaterii nete: eticheta orei −13,92 USD; sursa ratei și prețul +7,03 USD.
- Cauzele:
  1. **Eticheta.** `positions.aplica_finantare` decontează la bara T ora [T − 1 h, T) cu rata etichetată T, adică rata orei care abia începe. E aceeași greșeală reparată la contul demo în r21.
  2. **Ore nedecontate.** 7 ore deținute n-au fost decontate (9.12, 09:00–15:00 UTC): aplicația era oprită, iar tabela `funding` are un gol de 8 ore. Sursa oficială are aceste ore.
  3. **Sursa ratei.** Rata tickerului diferă de relativa oficială cu ~5% la IOTX (de ex. −0,976 % față de −0,901 % la 9.12 18:00).
- Fundingul candidatului e de 333,51 USD, iar 92,9% din el vine din cele trei piețe.
  - Pentru 09 C: suma IOTX e reală (abatere ±1,7%).
  - NATGAS și ZIG se folosesc ca dovadă numai cu suma oficială (`suma_de_folosit_usd`).
- **O încercare mai slabă, cu cifra ei:** eticheta corectă, dar tot cu rata tickerului × mijlocul.
  - Abaterea absolută scade doar de la 12,44 la 8,47 USD.
  - IOTX se înrăutățește (−1,7% → +2,3%), iar NATGAS pe regula simplă la fel (−0,7% → −7,0%).
  - Lecția: eticheta singură nu ajunge; suma exactă vine din rata absolută. Varianta aleasă folosește întâi absoluta oficială.

**Schimbarea (r25):**
- `pariuai/contabilitate_finantare_oficiala.py` (nou, `fin-ofic-1`): `drum`, `ore_detinute`, `raport`, `raport_store`, `text_scurt`.
  - Pe cont și instrument dă:
    - orele deținute, din execuții, față de orele decontate;
    - suma aplicației, suma oficială exactă (absoluta) și oficiala relativă × mijlocul;
    - suma aplicației refăcută cu eticheta corectă și descompunerea abaterii;
    - orele peste plafon în ambele surse;
    - verdictul (confirmat ≤ 2% sau ≤ 0,01 USD / corectat / incomplet) și `suma_de_folosit_usd`.
  - Cârlig în `contabilitate_pnl.situatie` → blocul „finantare_oficiala” (deci `/api/pnl`), în `try`, numai citire.
- `pariuai/company/positions.py`, `aplica_finantare`:
  - ora [L, L + 1 h) se decontează la L + 1 h cu rata etichetată L;
  - se decontează toate orele de la bara procesată anterior a contului, deci și golurile (cel mult 7 zile);
  - suma = −cantitate × absoluta oficială, când există; altfel −cantitate × mijloc × rata din `funding`;
  - sursele sunt numărate. Istoricul nu se rescrie.
- `pariuai/company/statie.py`, `_id_kraken`: BTC → PF_XBTUSD. Până acum martorul BTC avea 0 ore comparate; acum se citește.
- În afara culoarului, minim (notat în AUDIT):
  - `tests/test_comp_05.py`: rata de 1 pb e scrisă și pentru eticheta T. Suma așteptată rămâne aceeași, iar testul trece pe codul vechi și pe cel nou.
  - `tests/test_comp_07.py`: sursa simulată răspunde la PF_XBTUSD, identificatorul real, în loc de PF_BTCUSD.
- **Cifra:**
  - pe cele 227 de ore deținute de firmă pe IOTX / NATGAS / ZIG, regula nouă ar fi înregistrat exact suma oficială: abaterea 6,89 USD net / 12,44 USD în valoare absolută → 0,00;
  - orele deținute nedecontate 21 → 0;
  - celelalte instrumente primesc eticheta corectă, cu rata tickerului;
  - durata raportului pe copia reală: 0,1 s.
- Ce nu schimbă: nicio decizie a motorului, nicio limită, nicio setare și niciun ordin real. Conturile firmei sunt în umbră (influență zero pe ordine). Mărimile firmei pot varia cu cenți prin numerar; numărul de tranzacții nu se taie.

**Teste:**
- `tests/test_cont_23.py` (18 verificări) pică pe codul vechi: întâi „BTC → PF_XBTUSD”, apoi eticheta orei.
- Prima trecere a fost pe 87e9993a2888 (gen-1 al sesiunii principale) + r25: 154/155. A picat `test_comp_07`, pentru că sursa simulată răspundea la PF_BTCUSD; reparat.
- 87e9993a2888 a fost respins de supraveghetor la 05:16:31, pe `test_comp_08` al sesiunii principale. Rollback-ul a readus fb06c818f422; amprenta lui a fost reprodusă exact în cloud.
- Pe fb06c818f422 + r25, cu cp1252 și 3 procese: **153/153** suite trec.

**Stare: ÎNCĂRCAT la 05:30 UTC (07:30).**
- Garda era liberă: ultimul eveniment, respingerea de la 05:16:31; nicio probă în curs.
- Bazele au fost re-stage-uite la 05:30, neschimbate; commit cu expectedMtimeMs, 0 fișiere respinse.
- Fișierele: `pariuai\contabilitate_finantare_oficiala.py` (nou), `pariuai\company\positions.py`, `pariuai\company\statie.py`, `pariuai\contabilitate_pnl.py`, `tests\test_cont_23.py` (nou), `tests\test_comp_05.py`, `tests\test_comp_07.py`. Copia e în `cont_gata\rularea25\`.
- Amprenta așteptată (regula din `run.py`, 264 de fișiere): **93d1cf8ccf73**.

**Pentru rularea 26:**
1. Rezultatul lui 93d1cf8ccf73 (sau al amprentei combinate, dacă a intrat și sesiunea principală). Dacă e instalat, se verifică pe stație:
   - `/api/pnl` → „finantare_oficiala”;
   - rândurile noi `pm_jurnal` / `finantare` de după instalare: ora decontată la L + 1 h, verdictul „confirmat” pe IOTX / NATGAS / ZIG;
   - `st_funding_oficial` are BTC/USD:USD.
2. Auditul contabil al gen-1 (M5 / M3), dacă gen-1 e instalat: aceeași expunere și același număr de tranzacții la duplicare; P&L net zilnic pereche; prima cotație executabilă și fundingul în socoteala G1-EXE.
3. 10 §3: cele două conturi virtuale (campion / candidat) — P&L net pe zi și diferența, drawdownul marcat la piață, costurile, expunerea, acoperirea, cu finanțarea nereconciliată izolată (din `finantare_oficiala`).

**Rezultatul încărcării (06:05 UTC): r25 e VERSIUNEA BUNĂ.**
- 93d1cf8ccf73, exact amprenta calculată, a fost detectat la 05:30:23. Toate testele au trecut pe Windows (inclusiv `test_comp_08`, care respinsese de două ori actualizările sesiunii principale). Instalat la 05:52:11, „merge bine” la 06:02:15.
- Pe copia de stație de la 06:02:
  - log de la instalare: 17 rânduri „info”, 0 avertismente, 0 erori;
  - `st_funding_oficial`: BTC/USD:USD **0 → 8.777 de ore** (PF_XBTUSD). Martorul BTC: 4.897 de ore comparate, abatere maximă aplicație − oficial 0,29 pb;
  - raportul `fin-ofic-1` rulează pe datele stației: 231 de ore deținute, aplicația 331,58 față de oficial 339,28 USD (−7,70), verdict „corectat”. Ora în plus e bara 04:00, decontată încă după regula veche, înainte de instalare;
  - conturile firmei aveau ultima bară la 04:00 UTC (întârzierea obișnuită a cotațiilor `spread_istoric`). Prima bară decontată cu regula nouă se verifică la rularea 26.

## Rularea 26 — 11.12, 10:35 (ora României) — M5 + M3 (partea „Execuție”) + 10 §3: conturile pereche ale politicilor

**Evaluarea rulării precedente (A) — r25 (06:35 → 08:06), S2:**
1. **Sarcina: făcută.** S2 (06 §3 P0 = 09 C): raportul `fin-ofic-1`, decontarea corectă în `pm_*`, BTC → PF_XBTUSD. Pe 227 de ore deținute, abaterea față de suma oficială 12,44 USD (absolut) → 0,00.
2. **Execuția: instalată, 0 respingeri.** 153/153 de suite în cloud (cp1252). 93d1cf8ccf73 instalat la 05:52:11, „merge bine” la 06:02:15.
   - Pe datele de acum (`/api/pnl`, citit la 08:40 UTC; conturile firmei până la bara 07:00): ore deținute 231 → **243**, abaterea totală aplicație − oficial **−7,70 → −7,70 USD**, deci **0,00 USD pe cele 12 ore noi**, decontate cu regula nouă. IOTX: 37 de ore deținute / 37 decontate.
   - Cele 21 de ore nedecontate din 9.12 rămân în istoric (nu se rescrie). `ore_fara_oficial` 0.
3. **Concordanța: S2 închis** (06 §3 P0, cerut și de 09 C). Niciun alt punct din 05–08 n-a avansat în r25.

**Alegerea (B):** primele puncte deschise [CONT] din 07–08: **M5** (08 §4, controlul multiplicării) și **M3** (08 §3 „Execuție” = U3), împreună cu partea mea din **10 §3** (două conturi virtuale la același capital și risc, finanțarea nereconciliată izolată). Le-am făcut ca un singur mecanism, pentru că au nevoie de același lucru: un cont unic, nu o sumă de pariuri.
- Nicio reparație restantă pe culoar.
- `memorie.db` are acum 676 MB, peste limita de 400 MB a punții: n-am putut lua copia bazei. Datele reale le-am citit prin API-ul local (`/api/autonomie`, `/api/pnl`, `/api/autonomie/inregistrari`) în browserul aplicației. Cifra pe datele reale vine din raportul pe care îl scrie aplicația după instalare (`cont_pereche`, în `/api/firma`).

**Ce am găsit (studiu cu cod):**
- `invatare.comparatie` (sesiunea principală) însumează rezultatul fiecărei oportunități (eveniment × țintă) ca pe un pariu separat de 250–1.000 USD, cu plafonul de 3 × capitalul:
  - un eveniment real (ALICE, 5.12) dă 93 de decizii, dintre care 19 SHORT pe 19 piețe în aceeași oră. Mai multe evenimente în aceeași oră pe aceeași țintă devin tranzacții separate, fără compensare;
  - costul se plătește pe fiecare decizie;
  - scăderea maximă se ia din sumele zilnice, nu din contul marcat la piață;
  - fundingul din `pol_rezultate` folosește `generatia._funding` cu etichetele (t_in, fin], adică rata orei care abia începe (aceeași greșeală reparată la demo în r21 și la firmă în r25).
- `positions.decide` (contul firmei) — două deficiențe latente:
  1. **Aceeași informație de la doi agenți se adună** (CIO = Σ ideilor): campionul duplicat dublează expunerea. Controlul cerut de 08 §4 ar fi picat.
  2. **Două propuneri ale aceluiași birou pe același instrument și sens, în aceeași decizie,** intrau amândouă în țintă, dar registrul (`pm_idei`, `pm_propuneri`, aceeași cheie) o păstra doar pe una. La bara următoare ținta scădea singură, deci apăreau execuții fără motiv (pe testul sintetic, 7 execuții în loc de 6).
- **Plafonul brut al CRO-ului se poate depăși** prin ordinea simbolurilor: creșterile pe simbolurile sortate primele ocupă locul pe care îl au deja pozițiile menținute ale simbolurilor de la coadă. La scară reală (sintetic: 150 de piețe, 7 zile, 69.192 de decizii, 13.795 L/S), contul a fost peste 100% în 74 din 192 de ore (maxim 1,73 × capitalul).
  - NU l-am reparat acum: reparația ar reduce poziții, iar regula e „fără să tăiem din tranzacții”. E măsurat la fiecare oră (`ore_peste_plafon_brut`) și rămâne pentru decizia lui Cosmin / a sesiunii principale.

**Schimbarea:**
- `pariuai/contabilitate_pereche.py` (nou, `pereche-1`):
  - Deciziile politicilor (`pol_decizii`) trec prin ACEEAȘI mașinărie ca toate conturile firmei (`positions.decide` / `aplica_finantare` / `marcheaza`). Asta înseamnă: o poziție pe instrument, compensarea ideilor opuse, plafon 10% / 100%, stopul contului, bid / ask, comision, funding oficial pe ora lui.
  - Totul rulează într-o bază SQLite în memorie, cu copia cotațiilor și a ratelor din fereastră; registrele `pm_*` nu se ating.
  - Pe proveniență (reluare 7 zile / prospectiv), niciodată amestecate, sunt patru conturi:
    - **campionul**;
    - **campionul duplicat** (fiecare propunere de la doi agenți), care trebuie să fie identic;
    - **martorul fără identitatea informației** (regula veche), care trebuie să pice;
    - **„fără informație”** (M3 / U3): aceleași momente, mărimi și execuție, dar sensul dat de o monedă deterministă.
  - Plus perechea **campion / candidat** pe oportunitățile comune (10 §3): diferența pe zi, cu interval pe zile întregi.
  - Pentru fiecare cont:
    - tranzacțiile economice (0 → 0, numărate o dată);
    - P&L net (realizat + nerealizat) și P&L pe zi;
    - scăderea maximă marcată la piață, orar;
    - comisionul și spreadul traversat;
    - fundingul reconciliat (oficial) / **nereconciliat (ticker), izolat**, cu net fără el;
    - expunerea (maximă, medie, ore peste plafonul brut);
    - câștigătoare: procent, câștig / pierdere medie, pe zi, la 100 de oportunități, ponderea celei mai mari.
  - **Abținerile** (CASH, cu sau fără veto): câștiguri ratate / pierderi evitate, contrafactual, la 250 USD, cu costul politicii.
  - **Puntea** față de suma pe oportunități (`pol_rezultate`): câte decizii cad în același grup (instrument, oră, sens).
  - `pas()` scrie un rând pe oră în `cont_pereche` (nou, append-only, documentat pentru C11), apelat din `coordinator.pas` după învățare (try propriu, eroarea în `acad_puls.eroare_conturi_pereche`). `ultimul()` intră în `positions.sumar`, deci în `/api/firma` → „conturi_pereche”.
- `pariuai/company/positions.py` (M5):
  - `unice`: propunerile cu `info` (identitatea informației) — aceeași (instrument, sens, info) de la mai mulți agenți sau deja vie în cont = o singură idee; restul sunt scrise „duplicat”;
  - `_contopeste`: aceeași cheie de idee în aceeași decizie = o idee cu suma lor (ținta neschimbată, registrul acum la fel ca ținta);
  - `sursa_info`: sursa scrisă poartă `#info` numai când există.
  - Fluxul de acum al firmei (fără `info`) e neschimbat: test explicit.
- În afara culoarului, minim (notat în AUDIT): `company/coordinator.py` — un apel cu try propriu, după `invatare.pas`.

**Cifra (aceleași date, vechi → nou):**
- Sintetic cu adevăr cunoscut (`test_cont_24`):
  - 6 decizii L/S → suma pe oportunități număra 6 pariuri; contul: **2 tranzacții economice**, B compensat (0 execuții);
  - duplicarea campionului: regula veche expunere 803 → **1.001 USD** (oprită doar de plafonul de 10%), deci controlul **PICĂ**; regula nouă: identic (2 tranzacții, 803,20 USD, +5,19 USD), deci **TRECE**;
  - Σ tranzacții = capitalul final − 10.000 la cent; Σ pe zile = net; funding 3 ore oficiale + 4 nereconciliate, izolate.
- La scară reală (sintetic, 150 de piețe, 7 zile): 13.795 decizii L/S → **474 de tranzacții economice**; duplicarea trece (474 / 17.338,78 USD / −1.029,41 = identic); fără identitatea informației: 346 de tranzacții / −1.006,47 → pică. Durata: **3,8 s** pentru 4 conturi.
- Pe datele stației: vine din primul rând `cont_pereche` după instalare (secțiunea „Rezultatul încărcării” de mai jos).

**Teste:**
- `tests/test_cont_24.py` (26 de verificări) pică pe codul vechi (`contabilitate_pereche` lipsește) și trece pe cel nou.
- Pe baza de pe stație (a4fcdcd019ef = d8fe48bf23c0 + web.py / index.html de la 08:41) + pachet, cu cp1252 și 3 procese: **170/170** de suite trec.
- Coordonatorul real (`test_inv_01` cu interogare suplimentară): 0 erori `eroare_conturi_pereche`.

**Stare: ÎNCĂRCAT la 09:33 UTC (11:33).**
- Garda: a4fcdcd019ef „merge bine” la 09:32:10; nicio probă în curs. Fișierele re-stage-uite la 09:32, neschimbate (aceleași mtime); commit cu expectedMtimeMs, 0 respinse.
- Fișierele: `pariuai\contabilitate_pereche.py` (nou), `pariuai\company\positions.py`, `pariuai\company\coordinator.py`, `pariuai\contabilitate_schema.py`, `tests\test_cont_24.py` (nou). Copia e în `cont_gata\rularea26\`.
- Amprenta așteptată (regula din `run.py`, 298 de fișiere): **28610e735f13**.

**Rezultatul încărcării (12:06 RO):**
- **28610e735f13**, exact amprenta calculată, a fost detectat la 11:32:56. Toate testele Windows au trecut, iar codul s-a instalat la **11:55:41**.
- La 11:56:12, în timpul probei, a intrat la teste **d4b4b81c123c** (alt culoar). Supraveghetorul rulează testele sincron, deci „merge bine” pentru 28610e735f13 se scrie abia după acel ciclu. Dacă d4b4b81c123c e respins, revenirea merge la a4fcdcd019ef și ia și pachetul meu: atunci îl reîncarc din `cont_gata\rularea26` la rularea 27.
- **Pe stație** (`/api/firma` → „conturi_pereche”, primul rând `cont_pereche` la 12:01:07 RO; durata **49 s**, față de 3,8 s pe sinteticul de scară; de redus la rularea 27):
  - **reluarea, 4.12 11:00 → 11.12 11:00 RO:** 62.999 de decizii ale campionului pol-0, dintre care 2.288 LONG / SHORT.
    - **Controlul multiplicării TRECE:** campionul 275 de tranzacții economice, expunere maximă 19.234,47 USD, +100,35 USD; duplicatul e identic. Martorul fără identitatea informației (regula veche): 246 / 19.795,94 / +236,95, deci **pică**.
    - **Contul unic față de suma pe oportunități:** 2.288 de decizii L/S cad în 663 de grupuri (instrument, oră, sens), iar 2.020 de decizii sunt în grupuri multiple. Rezultă **275 de tranzacții economice** (268 închise). `pol_rezultate` aduna **+1.033,45 USD** pe 1.862 de decizii mature (cost 1.798,26); contul dă **+100,35 USD**: **−933,10**.
    - Contul campionului:
      - net +100,35 USD (+109,95 fără finanțarea nereconciliată);
      - scăderea maximă marcată la piață −1.095,45;
      - comision 161,36 + spread traversat 316,64 USD;
      - funding −11,35 = oficial −1,75 (48 de ore) + **nereconciliat −9,60 (2.131 de ore: `st_funding_oficial` are numai câteva instrumente)**;
      - 42,9% câștigătoare, câștig mediu +15,01 / pierdere medie −10,70; cea mai mare +232,03 (13,4% din câștiguri);
      - pe zile: +761,15, −351,72, +113,25, −89,76, −42,22, −105,24, −195,70, +10,60;
      - propunerile: 378 acceptate, 92 compensate, 509 reduse, 1.309 respinse (plafoanele 10% / 100%).
    - **Plafonul brut ocolit și pe datele reale:** 17 ore din 169 peste 100%, maxim **1,92 × capitalul**.
    - **„Fără informație”** (aceleași momente și mărimi, sensul din monedă): −224,69 USD, 373 de tranzacții. Valoarea informației de direcție: **+325,04 USD** pe 7 zile, în medie +40,63 / zi, cu interval [−128,46, +266,39] și p 0,35, deci **neconcludent**. Reluarea NU e dovadă.
    - **Perechea campion / candidat** (pol-20798), pe 882 de oportunități comune, are 139 de dezacorduri: candidatul −311,48 față de campion +10,50, adică −321,98 USD azi (o singură zi activă; reluare, nu dovadă).
    - **Abținerile:** 60.711 CASH (24.918 cu veto). Contrafactual, la 250 USD: 27.653 de câștiguri ratate (+193.575 USD) și 33.058 de pierderi evitate (177.604 USD). Cohortele se suprapun puternic (aceeași țintă din mai multe evenimente în aceeași oră), deci **sumele NU se adună** și nu sunt un P&L. Rămâne de raportat pe grupuri (instrument, oră), la rularea 27.
  - **Emisia prospectivă:** 452 de decizii ale campionului, toate CASH. Candidatul are 68 de dezacorduri (a intrat unde campionul s-a abținut).
- **Verdicte r26** (în EVALUARE_SARCINI.md):
  - **sarcina:** făcută — M5 + partea „Execuție” din M3 + 10 §3 în cod, pe stație;
  - **execuția:** 170/170 în cloud, instalat la 11:55:41 cu toate testele Windows trecute, „merge bine” în așteptarea ciclului d4b4b81c123c;
  - **concordanța:** M5 (08 §4) avansat (controlul trece pe datele reale), M3 / U3 (07 §1, 08 §3) avansat, 10 §3 făcut în cod.
- **Pentru rularea 27:**
  1. „Merge bine” al lui 28610e735f13 (sau reîncărcarea, dacă d4b4b81c123c e respins).
  2. Durata de 49 s: cache pe fereastră; martorul „fără identitate” o dată pe zi.
  3. Abținerile pe grupuri (instrument, oră), nu pe decizii.
  4. Plafonul brut în `positions.decide`: măsoară și pe conturile `pm_*` ale firmei.
  5. 10 §4: proba controlată a repornirii.

## Rularea 27 — 11.12, 14:35 (ora României) — U3 / M3: cât din avantajul brut rămâne după cost și întârziere; M5: abținerile pe un singur capital

**Evaluarea rulării precedente (A) — r26 (10:35 → 12:09), M5 + M3 „Execuție” + 10 §3:**
1. **Sarcina: făcută.** `contabilitate_pereche` (`pereche-1`), identitatea informației în `positions.decide`, 10 §3 în cod.
2. **Execuția: instalată, 0 respingeri.** 28610e735f13 instalat la 11:55:41 RO; „merge bine” a venit prin ciclul următor, care îl conține: d4b4b81c123c la 12:27:49, apoi 93e27d2bae37, 9e3750dcfc07 și 0d60680b85f9 (15:41:23). Pe datele de acum (`/api/firma`, rândul de la 15:01 RO, cotații până la 14:00 RO):
   - reluarea pe 7 zile: 61.786 de decizii, 2.282 L/S; campionul **290** de tranzacții economice, **+119,10 USD** (r26: 275 / +100,35, fereastra s-a mutat);
   - duplicarea **trece** (290 / 19.266,55 / +119,10, identic); fără identitatea informației 247 / +266,47 → pică, cum trebuie;
   - „fără informație” −218,91 → valoarea informației +338,01 USD / 8 zile (p 0,34, neconcludent);
   - durata **49 → 21,0 s** (primul rând avea baza rece); un rând pe oră, fără întrerupere;
   - prospectiv: 786 de decizii ale campionului, **0 L/S**; candidatul pol-20798 +77,59 USD azi (o zi).
3. **Concordanța:** M5 (08 §4) și M3 / U3 (07 §1, 08 §3) avansate; 10 §3 făcut.

**Alegerea (B):** primul punct [CONT] deschis din 07–08 rămâne **M3 = U3**. Partea cerută explicit în 05 §3 nu fusese măsurată niciodată: „cât din avantajul brut rămâne după cost și întârziere (intrare la T + o bară)”. În reluare intrarea era la T prin construcție. Împreună cu ea, ce lipsea din **M5**: „rezultatele pe cohorte suprapuse nu se adună” (abținerile se adunau pe 59.504 de decizii suprapuse), „câte zile noi lipsesc”, tranzacțiile primare / acoperiri / exerciții. Plus durata raportului. Nicio reparație restantă.

**Studiu (cod, sintetic la scara stației — `memorie.db` are 860 MB, peste limita punții):** 150 de piețe, 8 zile, 68.760 de decizii (2.510 L/S).
- Profil: 306.664 de interogări SQL pe raport; în baza din memorie `spread_istoric` era citit pe `ts` fără index (scanare completă la fiecare bară × cont).
- `positions.decide` avea o buclă pătratică: pentru fiecare propunere nouă trecea prin toate ideile (vii + noi) ca să afle dacă e „compensată”. Pe contul abținerilor (~350 de propuneri pe bară) asta înseamnă **5,7 milioane de comparații**.

**Schimbarea (`pereche-2`):**
- **Cascada U3** (`cascada`, în fiecare proveniență), pentru „cu informația” și „fără informație”:
  - **brut** = P&L-ul acelorași tranzacții la mijloc, fără comision, spread și funding (net − funding + comision + spread traversat);
  - **după cost** = contul (bid / ask, comision, funding);
  - **după întârziere** = același cont cu intrarea la **T + o bară** (ieșirea tot după h ore);
  - costul întârzierii, „rămâne din brut %”, verdictul; valoarea informației la fiecare treaptă, cu diferența pe zi (interval pe zile întregi).
- **Abținerile (M5):**
  - pe decizii (marcat: suprapuse, NU se adună);
  - pe **tranzacții distincte** (instrument, oră de intrare, orizont, sens);
  - pe **un singur capital** (`cont_unic`: toate abținerile la 250 USD, în sensul estimat, prin regulile `positions.py`).
- `tranzactii` primește `primare` / `acoperiri` / `exercitii`; `zile` = zilele provenienței și câte lipsesc până la examenul de 14 zile (numai prospectiv).
- Propunerile fără nicio cotație executabilă înaintea termenului (veto „decizia a sosit după orizont”) nu se mai deschid.
- **Durata:** 3 indexuri în baza din memorie; controlul duplicării (2 conturi) se recalculează la cel mult 6 ore (și la versiune / campion nou), între timp e reluat cu ora lui (`reluat`, `calculat_la_cotatia`).
- `positions.decide`: numărătorile pe instrument (semne, sume) se fac o singură dată pe decizie. Aceeași regulă: pe 60 de bare aleatoare (807 propuneri, 770 de execuții), registrele vechi și noi au aceeași amprentă (sha256 dc145708fbb43b89); pe sinteticul de scară, cele 6 conturi dau exact aceleași cifre.
- `contabilitate_schema.py`: descrierea `cont_pereche` (pereche-1 / pereche-2).

**Cifra (aceleași date, vechi → nou):**
- Adevăr cunoscut (`test_cont_25`): piața J sare +10% în prima oră după T. LONG de 400 USD: **brut +40,00 → după cost +39,16 → la T + 1 bară −0,80 USD** (−2% din brut), verdict „avantajul brut NU rămâne după cost și întârziere”. Costul întârzierii −40,00 USD.
- Sintetic de scară: campionul brut −219,95 → după cost −1.364,08 → la T + 1 bară −1.229,94 USD (fără avantaj brut, cum trebuie pe date aleatoare); abținerile: 56.184 de decizii → 47.384 de tranzacții distincte → **1.430 de tranzacții economice** pe contul unic.
- Durata pe același sintetic: 6 conturi **6,69 s** → 9 conturi **8,66 s** cu controlul / **5,83 s** fără; media pe 6 ore **6,30 s (−6%) cu 3 conturi în plus**.
- Pe stație: cascada pe datele reale **0 → în primul rând `pereche-2`** (secțiunea „Rezultatul încărcării” de mai jos).

**Teste:**
- `tests/test_cont_25.py` (24 de verificări) pică pe codul vechi (`pereche-1`, `cascada` lipsește).
- Pe 9e3750dcfc07 + pachet, cp1252, 3 procese: **172/172**. Pe 0d60680b85f9 (+ [RADAR] r28) + pachet: `test_radar_24`, `test_radar_25`, `test_cont_24`, `test_cont_25`, `test_nav_01` trec.
- 2 încercări picate, cu cifra lor:
  1. suita cu 6 procese pe 2 nuclee: 39/172 în 10 minute, oprită; cu 3 procese, 172/172 în 36 de minute;
  2. verificarea lotului din `test_cont_25` cu toleranța 1e-9: lotul minim (1e-6) lasă 8e-7; toleranța 1e-5.

**Stare: ÎNCĂRCAT la 15:42 RO.**
- Garda: 0d60680b85f9 „merge bine” la 15:41:23; nicio probă. Fișierele mele, re-stage-uite la 15:41, neschimbate; commit cu expectedMtimeMs, 0 respinse.
- Fișierele: `pariuai\contabilitate_pereche.py`, `pariuai\contabilitate_schema.py`, `pariuai\company\positions.py`, `tests\test_cont_25.py` (nou). Copia e în `cont_gata\rularea27\`.
- Amprenta așteptată (regula din `run.py`, 303 fișiere): **ed8b8fa25c87**. Amprenta de bază 0d60680b85f9 reprodusă exact.

**Rezultatul încărcării (16:16 RO): r27 e în VERSIUNEA BUNĂ.**
- La 15:41:55, la 5 secunde după pachetul meu, a încărcat și sesiunea principală (`examen_zilnic.py`, `generatia.py`, `receptie.py` și testele lor). Supraveghetorul a luat amândouă într-un singur ciclu: **793e07fd0589**, detectat la 15:42:24 (în loc de ed8b8fa25c87, amprenta numai cu pachetul meu).
- Toate testele Windows au trecut, inclusiv `test_cont_25`; instalat la **16:05:03**, **„merge bine” la 16:15:07**. 0 respingeri.
- Durata `pereche-1` pe stație, pe rânduri: 21,4 s (14:02), 21,0 s (15:01), **71,9 s (16:01, în timpul testelor supraveghetorului, cu procesorul ocupat)**. Raportul e sensibil la sarcina stației. `pereche-2` reduce munca medie (−6% cu 3 conturi în plus) și reia controlul duplicării între recalculări.
- Primul rând `pereche-2` (cascada, abținerile pe un capital, zilele lipsă) vine la cotația de 15:00 RO, adică ~17:01 RO, după fereastra mea de verificare. Rândul de 14:00 RO fusese scris de codul vechi la 16:01:45, înainte de instalare. **Cifrele reale se citesc la rularea 28.**

**Verdicte r27** (în EVALUARE_SARCINI.md):
- **sarcina:** făcută — cascada U3 (brut → după cost → la T + o bară), abținerile pe un singur capital (M5), zilele lipsă, durata;
- **execuția:** 172/172 în cloud, instalat în 793e07fd0589 cu toate testele Windows, „merge bine”, 0 respingeri;
- **concordanța:** M3 / U3 avansat (partea „cât rămâne după cost și întârziere” livrată), M5 complet pe partea [CONT] (se bifează după cifra de pe stație).

**Pentru rularea 28:**
1. Primul rând `pereche-2` din `/api/firma` → „conturi_pereche”: cascada pe reluarea reală (campionul și „fără informație”: brut / după cost / la T + 1 bară, ce rămâne din brut), contul unic al abținerilor, durata. Bifez M5 dacă cifrele sunt coerente (identitățile la cent).
2. Durata pe stație (rândurile cu și fără control): ținta e sub 21 s în medie.
3. Plafonul brut ocolit (17/169 h, maxim 1,92×): de măsurat și pe conturile `pm_*` ale firmei; decizia rămâne a lui Cosmin.
4. 10 §4: proba controlată a repornirii pe registrele `pm_*`; apoi S1 (tabelul „înainte” din `st_masuratori`) și S7.

## Rularea 28 — 11.12, 18:35 (ora României) — U3 / M3: cascada fără amestecul cu stopul contului; costul întârzierii pe tranzacții distincte; M5 bifat

**Evaluarea rulării precedente (A) — r27 (14:35 → 16:16), U3 / M3 cascada + M5 abținerile pe un capital:**
1. **Sarcina: făcută (1/1).** `pereche-2`: cascada brut → după cost → la T + o bară, cu / fără informație; abținerile pe decizii / distincte / un singur capital; zilele prospective lipsă; `positions.decide` fără bucla pătratică.
2. **Execuția: instalată, 0 respingeri.** 793e07fd0589 instalat 16:05:03, „merge bine” 16:15:07; de atunci încă 4 versiuni bune peste el (65330fd7ff35, ae46c71805e4, c4926d9854ee, e04d590e7da3 la 18:38:44). Pe stație, rândul `pereche-2` scris la 18:01 (cotații până la 17:00), citit prin `/api/firma`:
   - controlul duplicării **trece**: 295 de tranzacții / 19.171,74 USD expunere maximă / +69,83 USD, identic la duplicat; regula veche (fără identitatea informației) 224 / 19.762,45 / +224,44 → **pică**, cum trebuie;
   - cascada „cu informația”: brut **+527,16** → după cost **+56,75** → la T + 1 bară **−289,27 USD**; „fără informație”: +484,14 → −157,90 → −218,79; valoarea informației +43,02 / +214,65 / −70,48 USD (p 0,54);
   - abținerile: 57.610 decizii (suprapuse) → **16.197** tranzacții distincte → **110** tranzacții economice pe un capital (+174,51 USD);
   - prospectiv: 1.810 decizii ale campionului, 103 L/S (toate cu intrarea după T), 13 zile lipsă până la examen; candidatul +180,21 USD într-o zi (27 de tranzacții);
   - identitățile la cent: campion Σ pe zile +56,76 = net +56,75 (rotunjire), brut − comision − spread + funding = net;
   - durata **40,8 s** (rândul a căzut în proba lui c4926d9854ee, după repornire; `pereche-1` cald: 21 s).
   - **Defect găsit în cifra mea:** contul întârziat avea **144** de tranzacții față de **285** la T și pe zile **0,00** din 8.12 încolo (scăderea maximă −1.197 USD → stopul total al contului, 10% din vârf, l-a înghețat 4 zile din 8). La fel contul unic al abținerilor: −1.550 USD în 3 zile, apoi 0. Deci „costul întârzierii” −507,44 USD amesteca întârzierea cu stopul — nu era aceeași comparație.
3. **Concordanța:** M3 / U3 avansat (cascada pe datele reale, cu defectul de mai sus); M5 complet pe partea [CONT] → **bifat acum** (cifrele de mai sus).

**Alegerea (B):** reparația propriei măsurători (regula: întâi reparațiile), pe M3 = U3, primul punct [CONT] deschis din 07–08. M5 se bifează.

**Studiu (cod + stație):**
- Deciziile prospective de pe stație (`/api/autonomie/inregistrari`): bara 15:00 UTC, emisă la 16:01:07, `ts_intrare` 17:00 UTC = **T + o bară**. Cu cotațiile orare din `spread_istoric`, în timp real prima cotație executabilă înregistrată vine o bară după T: scenariul „întârziat” e cel realist, reluarea la T e optimistă cu o bară.
- `contabilitate_stop_firma.stare` scrie pierderea zilei și cea totală în rezumatul fiecărei decizii, chiar și cu limitele ridicate: pe un cont fără stop se poate afla exact când l-ar fi oprit stopul (drumurile sunt identice până la prima atingere).

**Schimbarea (`pereche-3`, numai raport, în umbră):**
- **Cascada fără stopul contului:** la T (`campion_fara_stop`, `fara_informatie_fara_stop`) și la T + o bară (`*_intarziat`), aceleași propuneri, aceleași plafoane 10% / 100%. Conturile campionului și „fără informație” rămân cu stopul (regulile contului firmei); măsurătoarea fără stop se rulează numai dacă stopul a blocat ceva, altfel e același cont (`identic_cu`).
- **Stopul pe fiecare cont** (`stop`): pe cel cu stop — prima atingere, câte creșteri a blocat, în câte bare; pe cel fără stop — când AR fi fost atins; `cascada.efectul_stopului` = net cu stop − net fără stop.
- **Costul întârzierii pe tranzacții distincte** (`cascada.distincte`): (instrument, oră de intrare, orizont, sens), fiecare o dată, la prețul lumânării, intrarea la T și la T + 1 bară, aceeași durată; brut / net în pb, costul întârzierii cu intervalul pe zile întregi, verdictul. Nu depinde de plafoane, compensări sau stop.
- **Contul unic al abținerilor fără stop**, cu `stop` = când l-ar fi oprit.
- `contabilitate_schema.py`: descrierea `cont_pereche` (pereche-3). `tests/test_cont_25.py`: acceptă `pereche-3` (o condiție).

**Cifra (aceleași date, vechi → nou):**
- Adevăr cunoscut (`test_cont_26`): 4 piețe +10% în prima oră după T, apoi −1%; J +10% mai târziu, aceeași zi.
  - vechi: contul întârziat CU stop atinge stopul zilnic (−4,1%), blochează 9 creșteri și nu mai deschide J → **5 tranzacții la T față de 4 la T + 1**;
  - nou: **5 = 5**; stopul „ar fi fost atins” la aceeași bară (30.11 12:00 UTC); brut la T +59,52 → la T + 1 bară −400,00 USD, „NU rămâne”;
  - pe tranzacții distincte: brut **+120 pb → −800 pb**, costul întârzierii **−920 pb** (exact cel construit);
  - cu stop strâmt (0,3%): campionul blocat, contul fără stop rulat separat (5 față de 4 tranzacții), efectul stopului −47,96 − 49,47 = **−97,43 USD**.
- Sintetic la scara stației (150 de piețe, 8 zile, 66.030 de decizii, 2.361 L/S; pe c80138e2d96b, cu plafonul brut reparat de M13):
  - tranzacții la T / la T + 1 bară: „cu informația” **1.126 / 1.082 → 1.122 / 1.120**; „fără informație” **1.124 / 1.098 → 1.124 / 1.124**;
  - contul unic al abținerilor: **481 de tranzacții, 0 după ziua 4 → 1.201 pe toate cele 9 zile**;
  - durata raportului: **3,70 → 4,53 s (+22%)**: o măsurătoare fără stop în plus (a doua a fost „același cont”).
- Pe stație: primul rând `pereche-3` (secțiunea „Rezultatul încărcării”).

**Teste:**
- `tests/test_cont_26.py` (20 de verificări) pică pe codul vechi (`pereche-2`: `stop_info` lipsește) și trece pe cel nou.
- Suita completă pe c80138e2d96b + pachet, cp1252, pe rând: **187/187** (694 s).
- 2 încercări picate, cu cifra lor:
  1. indexuri pe `pm_jurnal` în baza din memorie, ca să grăbesc numerarul: **5,59 → 9,0 s** (mai lent), scoase;
  2. primul scenariu al testului (J de 400 USD): brutul la T −0,19 USD (4 × −10 + 40), deci „fără avantaj brut”; J la 1.000 USD.
- Rebază: la 18:40 a intrat c80138e2d96b (sesiunea principală, M13: `positions.py` — rezerva pozițiilor păstrate sub plafonul brut, 20 de fișiere). Pachetul meu nu atinge `positions.py`; am refăcut baza (amprenta c80138e2d96b reprodusă exact) și am rulat din nou suita.

**Stare: ÎNCĂRCAT la 19:14 (ora României).**
- Garda: c80138e2d96b „merge bine” la 19:13:51; nicio probă. Fișierele mele, re-stage-uite la 19:14, neschimbate (aceleași mtime); commit cu expectedMtimeMs, 0 respinse.
- Fișierele: `pariuai\contabilitate_pereche.py`, `pariuai\contabilitate_schema.py`, `tests\test_cont_25.py`, `tests\test_cont_26.py` (nou). Copia e în `cont_gata\rularea28\`.
- Amprenta așteptată (regula din `run.py`, 325 de fișiere): **d5b4596985c3**; amprenta de bază c80138e2d96b reprodusă exact.
