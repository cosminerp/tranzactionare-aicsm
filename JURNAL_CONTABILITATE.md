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
- Efectul V4 pe execuțiile noi se măsoară la rularea 9: rândurile `executii` de după 06:03 trebuie să aibă `cost_usd = cost_model_usd`, adică 0 execuții mai bune decât mijlocul.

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
- `SCHEMA_DATE.md` în folderul aplicației, generat din modul (998 de rânduri).
- Teste: `test_cont_03` și `test_cont_05` actualizate (11 → 12 controale).

**Cifra (copia reală):**
- tabele documentate: 0/44 → 44/44; coloane: 0/365 → 365/365;
- coloane de timp verificate: 0 → 52, cu 0 greșite;
- interogări standard: 0 → 16/16;
- C11 durează 2,5 ms pe bară; toate cele 12 controale, 0,04 s;
- pe copie, C11 e eficient (populație 112), iar C0–C10 rămân neschimbate (C2 1, C9 4, C10 1).

**Test:** `tests/test_cont_09.py` (5 verificări; pică pe codul vechi: modulul lipsește). Ce acoperă:
- 24 de tabele create cu instrucțiunile CREATE ale aplicației, toate documentate;
- 8 abateri prinse: tabel și coloană nedocumentate, coloană redenumită împreună cu interogarea ei, secunde ↔ ms, zi greșită;
- C11 eficient, apoi deficiență, cu o singură intrare în log;
- toate cele 16 interogări rulează pe date sintetice: netul = −13,195 față de `trades.pnl` −10,00;
- MD complet.

**Stare (06:36 UTC):** codul e gata. Pe codul unit cu actualizările din 10.12 (V4 `broker.py`, [ȘTIRI] GDELT, [RADAR] `radar_laborator.py`, [LAB] `laborator.py` + `test_lab_09/13`):
- au trecut 57 de suite cu cp1252, 0 picate;
- mai rulează suitele lente `test_ai_01/03/04/06/11/12/15`, `test_audit`, `test_v16…19`, `test_simulare`, `test_radar_01` (pe 2 nuclee, câte 5–10 min fiecare);
- `test_stiri_01/02` au picat numai la rularea cu 12 în paralel (limite de timp: 3,2 s față de 3,0), se reiau singure.

Încărcarea vine după ele și după gardă. **Pentru instanța [CONT] de la 08:47:** P0.6 e luat de rularea 8. Nu-l reface. Urmează V6 (`update_stop` fără costul ieșirii în `risk_usd`) și verificarea V4 (`executii` de după 06:03:37).
