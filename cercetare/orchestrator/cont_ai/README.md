# Contul AI: `pariuai/cont_ai/`
**Gata de instalat. În perioada închisă 2025–2026, deschisă o singură dată, contul ar fi făcut +15,9% pe an net, cu scădere maximă de 5,9%.**

## Versiunea 2 (25.12.2026): numai adaugă
Mărimile, pragurile și sursele sunt cele din versiunea 1. Aceeași lume simulată, 45 de zile, trecută prin amândouă: aceleași 4.069 de rânduri în registru, la cent.

- **Actualizare fără blocaj.** Supraveghetorul (`run.py`) salvează și dă înapoi numai `.py` și `static/`. De aceea un `.json` livrat în `pariuai/` nu se mai schimbă niciodată: regula stă în `protocol.py`, fișele surselor în `fise.py`, amprenta în `inghetat.py`. O versiune cu altă amprentă scrie în registru numai după proba de 10 minute, altfel codul vechi, pus înapoi, nu l-ar mai recunoaște. Înainte de primul rând face o copie: `date/cont_ai/cont_ai_inainte_<8 semne din amprenta veche>.db`.
- **Oprirea contului întreg.** La 26 de săptămâni sub −5% față de pornire sau la 52 sub zero, contul închide tot și se rejudecă. Fiecare dată se socotește o singură dată și cere două citiri la rând. Repornește numai Cosmin.
- **Verificările se scriu în registru** la 4, 13, 26 și 52 de săptămâni (rândul `verificare`): valoarea, câștigul total, costul execuției, cât a adus așteptarea ordinelor. Dacă la 4 săptămâni așteptarea pierde bani, pagina propune ca ordinele să intre imediat; nu schimbă singură nimic.
- **Pornirea la jumătate, reparată.** Contul pornit la 25.12.2026 a luat jumătate din mărimea din protocol: istoricul înghețat se termină miercuri 23.12, joi 24.12 nu avea date, iar primul calcul punea multiplicatorii la zero într-o zi fără date și făcea apoi numai jumătate din drum. Acum o zi fără date nu schimbă nimic. Contul care merge nu e atins: crește singur, joia, spre ținta zilei: 50% la pornire, 75% din 31.12, 87% din 07.01, unde rămâne cât timp diferența e sub banda de 20%. În registru stă o notă. Riscul lui adevărat e de 5,5% pe an la pornire, circa 8% din 31.12 și circa 9,6% din 07.01, față de 10,1% la mărime întreagă.
- **Pagina:** dovada modelului 2 e cea „ca în aplicație”, măsurată de judecător (+6,9% pe an pe DEV, +16,6% în seif); lângă fiecare dată de verificare stă șansa de a fi pe minus.

## Versiunea 2, al doilea pachet: perechea neutră, numai în exercițiu
- **Ce face:** LONG pe acțiunea tokenizată (spot Kraken) și SHORT pe perpetuul ei, la fel de mari. Regula e modulul agentului FINANȚARE, neschimbat (`perechi/neutru_actiuni.py`). Verdictul judecătorului: trece numai pentru exercițiu, cel mult 35% din capital, circa +3,3% pe an pe cont. Peste modul stau două opriri hotărâte după cifre și notate așa: finanțarea medie pe 30 de zile a perechilor deschise sub 10% pe an, și niciun dividend de peste 1% din preț.
- **Nu atinge contul.** Are procesul ei (`alaturi.py`), pornit după ce alegerea contului e scrisă și ordinele s-au terminat, și rândurile ei în registru (`alaturi`). Aceeași lume simulată, 45 de zile: niciun rând al contului nu se schimbă. Trecerea în cont e blocată în cod.
- **Fișa instrumentului** (`instrumente.py`): felul și bursa se citesc din nume: `PF_` perpetuu Kraken, `XS_` spot Kraken, `OX_` perpetuu OKX. Registrul vechi se citește neschimbat.
- **Împărțiri de acțiuni:** cantitatea se înmulțește, prețul se împarte, câștig zero. Un preț care sare de peste 1,5 ori stă înghețat, cu perechea lui cu tot, până confirmă lista publică (Yahoo) sau un rând scris de mână în `date/cont_ai/evenimente_de_mana.json`. Dacă lista citită după 24 de ore nu are nicio împărțire, mișcarea e adevărată. La monede nu se îngheață nimic.
- **Dividende:** SHORT-ul plătește brutul, spotul primește 70% în jetoane.
- **Proba vie**, pe calculatorul lui, numai citire: `python cercetare/orchestrator/cont_ai/proba_perechi.py`.

## Versiunea 2, al treilea pachet: două burse și plasa adâncă, numai în exercițiu
- **Două burse** (`burse.py`, regula în `perechi/doua_burse_modul.py`, neschimbată): aceeași monedă sau acțiune LONG la o bursă și SHORT la cealaltă, Kraken și OKX Europe, pentru diferența de finanțare. 25% din cartea ei stă în două conturi de marjă. La fiecare oră: sub 20% banii se egalează, sub 5% exercițiul închide tot și iese definitiv. Judecătorul nu a judecat-o încă; protocolul e scris înainte de orice cifră (`protocol_doua_burse.json`). OKX nu plătește dividende pe aceste contracte, deci o pereche SHORT Kraken / LONG OKX pe o acțiune pierde tot dividendul; exercițiul îl scade.
- **Ieșirea exercițiilor alăturate:** netul pe 8 săptămâni sub zero închide tot, până la o versiune nouă.
- **Plasa adâncă** lucrează în procesul ei; contul numai citește `date/plasa/stare.json` și notează o valoare pe zi. Apare în locul „Formatorului de piață”, cu același id (`formator`).
- **Date:** ratele Kraken se notează din oră în oră în `date/cont_ai/alaturi.db`, din cotațiile pe care contul le citește oricum. Prima zi cere istorice întregi (zeci de MB, o singură dată); dacă nu încap în ora aceea, continuă a doua zi, iar perechea neutră nu așteaptă după ele.

## Ce ține contul
Două familii la risc egal: **trendul** (Bitcoin și Ethereum, plus cele mai tranzacționate 40 de piețe Kraken) și **modelul zilnic 2**, acesta din urmă la jumătate din mărime, după verdictul judecătorului („real, dar fragil”). Riscul rămas nu se dă altcuiva: contul stă mai puțin investit. În exercițiu, cu bani separați și jurnal propriu: modelul zilnic A, finanțarea F7, formatorul de piață. Configurația a fost hotărâtă de coordonator înainte de seif și e scrisă în `protocol.py`.

| Net pe an, țintă 15%, cu frână | DEV, Kraken 07.2022–2024 | Seif, Kraken 2025–2026 | Tot |
|---|---|---|---|
| **Contul de acum** | **+6,8%** | **+15,9%** | **+10,9%** |
| Sharpe / t | 0,70 / 1,12 | 1,49 / 2,59 | 1,06 / 2,49 |
| Scădere maximă | 10,5% | 5,9% | 10,5% |
| Luni de urcare / coborâre / laterale | +19 / −7 / +2 | +2 / +36 / +10 | +14 / +20 / +6 |
| Luni pe plus | 50% | 75% | 61% |

Pe ani: 2022 (din iulie) −7,0; 2023 +6,9; 2024 +17,1; 2025 +16,6; 2026 +14,8. În seif, trendurile au adus 8,9 puncte pe an, modelul 2 șapte; frâna nu s-a atins.

| Alte variante, numai DEV (nu s-au măsurat în seif) | Net | Sharpe | Scădere |
|---|---|---|---|
| Numai trendurile | +2,9% | 0,34 | 10,1% |
| Modelul 2 la mărime întreagă | +11,9% | 0,99 | 11,9% |
| Întreg, plus modelul A cu regula înghețată | +11,4% | 0,92 | 10,2% |
| Întreg, plus ½ finanțare | +5,5% | 0,51 | 16,3% |

**Câte ordine:** circa 28 pe zi la 10.000 USD (34 în 2024; joia 44), ordin mediu 29 USD, rulaj circa 820 USD pe zi, circa 118 poziții deschise. Cu modelul 2 întreg ar fi 36. Toate ies din banda de cost a modelului; niciunul nu e adăugat pentru activitate.

## Instalare
1. `git apply modificari.patch` (peste 87b3407).
2. `/home/claude/orch/s_model2/livrare/istoric_model2.npz` (43 MB, SHA-256 `015051146579595f4196a2457f3393c22c297036058b365183ed507cdcbb0c42`) se copiază ca `date/cont_ai/model2/istoric.npz`. Nu intră în GitHub. Amprenta se verifică la fiecare calcul; fără fișier sau cu altul, modelul 2 stă pe loc, iar contul merge numai cu trendurile. Proba: `python cercetare/orchestrator/cont_ai/proba_model2.py`.
3. Fișierul `CONT_AI`, cu conținutul `1`, în rădăcina aplicației (nu e în patch), apoi repornire.

Prima alegere vine în circa 10 minute de la primul minut 16 al unei ore. **Oprire:** `0` în `CONT_AI` și repornire; registrul rămâne.

| Ce vrei | Cum |
|---|---|
| Schimbi o sursă fără instalare | `date/cont_ai/surse.json`: `{"model": "in_cont", "model2": {"stare": "in_cont", "reducere": 0.5}}`; se aplică la alegerea următoare |
| Repornești după o oprire a contului | pui fișierul gol `date/cont_ai/reporneste` |
| Schimbi o regulă | `python cercetare/orchestrator/cont_ai/ingheata.py --continua`; apoi `proba_continua.py <copia registrului> <dosarul cu codul care rulează>`, înainte de instalare |
| Te întorci de mână la versiunea dinainte | oprești aplicația, pui codul vechi și redenumești `cont_ai_inainte_….db` în `cont_ai.db` |

`reducere` = cât din mărimea socotită ia sursa; restul rămâne neinvestit.

**Câmpuri în plus față de contract:** `jurnal` (ultimele 120 de tranzacții din cont și 120 din exerciții, cu motiv); `cont`: `siguranta_pct`, `scadere_acum_pct`, `marime_dupa_frana_pct`, `risc_tinta_acum_pct`; `decizia` (până când sunt datele, când s-a ales, cu ce întârziere); `surse[]`: `reguli` (când iese și când crește, în cuvinte; aceleași și în registru), `exercitiu` (curbă, poziții, închise), `exercitiu_usd`, `zile_exercitiu`, `dovada.siguranta_pct`; `executie.ore_finantare_lipsa`. Cele ale versiunii 2 sunt în `contract_cont_ai.md`: `judecator[]` (`saptamani`, `sansa_minus_pct`, `interval_pct`, `prag_pct`, `total_pct`, `trece`), `cont.asteptat_an_pct`, `cont.regula_oprire`, `executie.asteptare`.

**Regulile modelului 2** (verdictul judecătorului, scrise în `protocol.py`, în registru și în pagină): iese definitiv din cont dacă exercițiul lui scade cu 12% din vârf, dacă la 26 de săptămâni e sub −3% sau la 52 sub zero. Mărimea devine întreagă după 26 de săptămâni, numai dacă netul e pe plus și execuția de la 13 săptămâni e bună. Oprirea se aplică singură; creșterea o hotărăște coordonatorul, din `date/cont_ai/surse.json`.

## Ce am verificat
- **Cinci teste noi** (`tests/test_cont_ai_*.py`): banii la cent, serviciul pe 30 de zile, sursele și procesul separat, modelul 2, ordinele. Fără rețea, fără steaguri, fără ora curentă.
- **Codul din aplicație pe 120 de zile Kraken din 2024** dă același rezultat ca studiul: corelație 1,00 la trenduri, 0,96 la finanțare; sumele surselor dau contul la cent. Modelul 2 dă ponderile autorului pe toate cele 100 de piețe din 23.12.2026, cu diferența cea mai mare 0,00001.
- **Frâna** (×0,75 la −8%, ×0,5 la −13%, oprire la −20%): șansa de oprire într-un an e 0,1% cu avantajul din trecut, 0,2% cu jumătate din el și 0,5% fără niciun avantaj (simulare din zilele Kraken DEV).
- **Finanțarea reală Kraken**, în locul celei presupuse, schimbă puțin: trend săptămânal 25,7 → 26,4% pe an, trend BTC/ETH 43,2 → 44,7%, modelul A 29,9 → 32,3%.

## Îndoieli
- **Nu +15,9% e de așteptat.** Seiful nu a fost complet orb: autorii surselor le deschiseseră deja pe ale lor, iar trendurile fuseseră văzute. Pe DEV contul are numai +6,8% și t 1,12, iar judecătorul așteaptă de la modelul 2 +4…+7% pe an la mărime întreagă, nu +15%. Rândul „Tot” (+10,9%, t 2,49) e încă sub pragul de 3.
- **Pragul de siguranță** (volum 50.000 USD, spread 60 pb) scoate piețe pe care modelul 2 le folosea în studiu. La aceste praguri judecătorul îi măsoară +1,7% pe DEV și +20,0% în seif, la mărime întreagă. Seiful contului s-a deschis cu fluxul publicat, cel din protocolul sigilat; fluxul realist (`flux_realist_model2.csv`), venit după, dă mărimea în aplicație și cifrele din pagină.
- **Modelul A are două fluxuri.** Cifra veche (Sharpe 1,06) e a studiului, cu alt univers de piețe. Regula înghețată care rulează are pe DEV +9,0% pe an, Sharpe 0,46, t 0,70. De aceea stă în exercițiu.
- **Trendul BTC/ETH** a fost cel mai bun din opt stiluri, deci cifra lui e umflată. Trendul săptămânal folosește în aplicație numai bare Kraken (corelație 0,98 cu cel din studiu).
- **Riscul real e mai mic decât ținta afișată:** o familie poartă cel mult 60% din țintă, iar modelul 2 e la jumătate, deci contul caută circa 10% pe an, nu 15%.
- **Neîncercat pe viu:** citirea Binance (circa 1.600 de cereri pe zi, 5–6 minute) și antrenarea pe calculatorul lui (aici: 1,6 GB memorie, câteva minute). Prima antrenare vine în noaptea de 1 ianuarie; dacă nu iese, lucrează modelul din decembrie.

## Studiul contului comun (faza 1, cifre refăcute cu finanțarea reală)
Opt feluri de ponderare dau Sharpe 1,37–1,44, fără diferențe dovedite; 90% din 1.000 de împărțiri la întâmplare dau 0,99–1,34. Rămâne regula simplă: risc egal pe familii. Compensarea între surse scade expunerea cu 11–16%.

| Flux (DEV, net pe an) | Net | t | Scădere | Urcare / coborâre / lateral |
|---|---|---|---|---|
| trend_btc_eth | +44,7% | 2,44 | 56% | +93 / +49 / 0 |
| trend_saptamanal (Binance) | +26,4% | 1,90 | 33% | +20 / +50 / +21 |
| trend_saptamanal_kraken (din 04.2022) | +33,3% | 1,54 | 41% | +67 / +59 / −3 |
| model2 (Kraken, din 07.2022) | +9,7% | 1,53 | 11% | −8 / +22 / +19 |
| model A, regula din aplicație (din 02.2023) | +9,0% | 0,70 | 22% | −8 / +60 / +13 |
| model A, universul din studiu (din 04.2022) | +24,3% | 1,80 | 21% | −31 / +73 / +44 |
| finanțarea F7 (din 04.2022) | −6,1% | −0,64 | 53% | |

**Fișiere:** `modificari.patch`, `istoric_model2.npz`, `arhitectura.md`, `protocol.json`, `cont_final.py` și `cont_final.json` (contul), `combina.py` și `rezultat.json` (motorul), `fluxuri_baza.py`, `exporta_istoric.py`, `verifica_replay.py`, teste.
