# Jurnal — culoarul ȘTIRI (:23)

Scopul: aplicația să-și găsească singură știrile, mai multe, mai repede, legate corect de fiecare piață, și să le înțeleagă.
Fișierele culoarului: `pariuai/news.py`, `pariuai/stiri_*.py`, `tests/test_stiri_NN.py`.

## Măsurătoarea de bază (se repetă la fiecare rulare, aceeași definiție)

Unealta: `pariuai/stiri_masura.py` → `masura(store, now_ms, ore=24)`, rulată pe copia `memorie.db` + `-wal`.
Plus, separat: legarea pe eșantioane brute de titluri etichetate manual și verificarea manuală a 30 de legături.

| Rularea | Știri/oră (live, 24 h) | Piețe cu ≥1 știre în 24 h | Întârziere publicare→citire (min) med / p90 | Duplicate J≥0,85 în 24 h | 30 de legături verificate manual | Eșantion nevăzut (49 de titluri): recall / precizie |
|---|---|---|---|---|---|---|
| 01 (8.12, 08:23) — înainte | 7,21 | 19 din 178 (18 active + AMD, piață veche) | 6,3 / 13,6 | 5,1% | 26/30 corecte | 0,667 / 1,000 |
| 01 — după (pe titluri) | — | 26 pe aceleași știri stocate (limită inferioară) | — | — | 30/30 corecte | 1,000 / 1,000 |
| 02 (8.12, 09:23) — înainte | 7,17 | 23 din 178 | 6,2 / 13,6 | 5,0% | 26/30 (cele 4 greșite, legate înainte de 09:12 cu regulile vechi; regulile de acum nu le mai leagă) | — |
| 02 — după (copie + titlurile surselor noi din 7–8.12) | — | 37 | — | 3,3% | 91/93 de titluri noi legate corect | titluri văzute 148, legate 62,8% |
| 03 (8.12, 10:23) — înainte (live, după instalarea rulării 02) | 7,38 | 44 din 178 | 6,1 / 13,5 | 2,9% | 26/30 (4 legate doar din rezumat, neverificabile din titlu) | titluri văzute 383, legate 66,6% |
| 03 — după (aceleași 1.539 de titluri, reguli noi) | — | 44 (24 h, pe titluri) | — | — | 52/52 de schimbări corecte (44 adăugate, 8 scoase) | legături în 24 h 391 → 409 |
| 04 (8.12, 11:23) — înainte (live, după instalarea rulării 03) | 7,42 | 45 din 178 | 6,0 / 13,5 | 2,8% | 20/30 din titlu (9 legate numai din rezumat, 1 „(NASDAQ: OPHI)” din 7.12, regulile vechi) | titluri văzute 436, legate 62,2%; 22,9% din cele 385 de legături nu se refac din titlu |
| 04 — după (copie + titlurile celor 7 surse noi din 24 h) | — | 55 (61 cu titlurile din partea rezumată a fluxurilor lungi) | — | — | 45/48 de titluri noi legate corect | titluri noi 63, legate 76% |
| 05 (8.12, 12:23) — înainte (live, după instalarea rulării 04) | 8,00 | 64 din 195 | 6,3 / 14,8 | 2,6% | 22/30 (toate cele 8 greșite, legate numai din rezumat) | titluri văzute 640, legate 67,0% |
| 05 — după (aceeași copie, legare numai din titlu) | — | 59 (cele 5 scoase: 4 greșite, 1 neverificabilă) | — | — | 28/30 | pe 202 titluri cu rezumat: legături 250 → 200 |
| 06 (8.12, 13:23) — înainte (live, după instalarea rulării 05) | 9,29 | 64 din 195 | 6,3 / 17,6 | 2,4% (pe povești: 24,0%; 458 de articole = 362 de povești) | 27/30 (după instalare; 3 slabe, menționări în titlu) | titluri văzute 736, legate 64,7% |
| 06 — după (aceeași copie; vocea știri, o contribuție pe poveste) | — | 64 | — | — | povești: 28/30 de comasări corecte | |scor știri| mediu 0,53 → 0,36 pe momentele cu știri |
| 07 (8.12, 14:23) — înainte (live, după instalarea rulării 06) | 10,33 | 62 din 195 | 6,3 / 20,1 | 2,9% (pe povești: 23,5%; 485 de articole = 383 de povești) | 28/30 (după instalare; cele 2 greșite: „Nasdaq London investor conference” → QQQX, US100) | titluri văzute 841, legate 62,4% |
| 07 — după (tonul titlului, în umbră) | — | — | — | — | tonul pe 150 de titluri orb: macro-F1 0,546 → 0,706 | IC scor pe 3.872 de momente: 0,056 → 0,028 (nesemnificativ) |
| 08 (8.12, 15:23) — înainte (live, după instalarea rulării 07) | 11,62 | 62 din 195 | 6,0 / 22,4 | 2,8% (pe povești: 22,3%; 528 de articole = 422 de povești) | 23/30 (după instalare; 7 greșite: „Gold Runner … private placement” → aur ×4, „Like Apple”, „Apple App Store”, „euro stablecoin” → EUR) | titluri văzute 972, legate 60,5%; eșantion orb 100 de legături (cod vechi): 93/100 |
| 08 — după (legarea, runda 4) | — | 62 | — | — | 23/23 (cele 7 greșite scoase) | azi: 748 → 727 de legături, 21 scoase, toate greșite, 0 corecte pierdute; precizia estimată ~93% → ~96% |
| 09 (8.12, 16:23) — înainte (live, după instalarea rulării 08) | 13,12 | 63 din 207 | 6,4 / 23,2 | 2,4% (pe povești: 20,6%) | 20/25 (după instalare; 5 greșite: „wet AMD drug”, comunicate „… with NVIDIA”, „Forget NVIDIA.”) | titluri văzute 1.127, legate 57,4% |
| 09 — după (acțiunile fără „X”, comunicatele partenerilor) | — | 68 pe aceleași titluri (64 înainte) | — | — | 20/20 | +45 de legături (43 corecte), −28 (27 greșite) |
| 10 (8.12, 17:23) — înainte (live, după instalarea rulării 09, copia de la 17:44) | 15,54 | 67 | 6,3 / 24,5 | 2,4% (pe povești: 22,0%) | 29/30 (după instalare; greșit: „Copper Reach” → XCU) | titluri văzute 1.404, legate 55,3%; Yahoo nou 3/3 cereri reușite |
| 10 — după (U6: ce a mișcat piața; gata, neîncărcat din cauza pauzei) | — | — | — | — | 33/37 de explicații corecte | 175 de mișcări > 2σ în 72 h: 48% piața comună, 37% fără știre, 10% știre, 5% comentarii; cu știre 14,3% vs 19,1% în orele liniștite |

Din rularea 02, măsurătoarea dă și: titluri văzute, % legate (pe sursă) și starea fiecărei surse (`surse_stiri`).

Pe sursă (24 h, live, rularea 01): Investing.com 97 (8,0 min), CNBC 24 (3,3), Cointelegraph 17 (8,3), MarketWatch 13 (2,9), The Block 11 (1,5), Decrypt 11 (1,8). CoinDesk 0 și Yahoo Finance 0 în 36 h.

## Rularea 01 — 8.12.2026, 08:23 (pornită la 08:23, folderul conectat abia după ce Cosmin a aprobat accesul)

**Măsurătoarea de bază (copia de la 08:42):**
- 1.277 de știri în memorie: 201 citite live (din 6.12, 21:53), 1.076 din arhiva GDELT (o singură dată, la prima pornire).
- Doar știrile legate de cel puțin o piață se salvează; restul se aruncă (deci procentul de știri legate nu se vede în bază, se măsoară pe titluri brute).
- 46 din 176 de știri din ultimele 24 h sunt MACRO și se adaugă pe TOATE piețele (×0,3) → vocea știri dă aceeași valoare peste tot (observația [AI] 08:24). Neschimbat azi.
- Fluxul CoinDesk (`/arc/outboundfeeds/rss/`) răspunde cu eroare (client_error); Yahoo Finance `rssindex` servește o copie veche (septembrie). De înlocuit.

**Schimbarea: legarea prin alias-uri** (`pariuai/stiri_alias.py`, nou; `news.tag_symbols` îl folosește):
- alias-uri pentru toate cele 178 de piețe: nume de proiect (Bittensor→TAO, Ondo, Worldcoin, Uniswap, Arbitrum, Hyperliquid…), companii (SpaceX→SPCXX, OpenAI/ChatGPT→OPENAIX, Saylor/„Strategy buys”→MSTRX), mărfuri (gold→XAU/XAUT/PAXG/GLDX, oil/crude/OPEC→BRENTOIL/WTIOIL, silver, copper, natural gas), valute (ECB/euro→EUR, sterling/BoE→GBP, Swiss franc/SNB→CHF), indici (Nasdaq→QQQX/US100);
- cuvinte întregi, cea mai lungă formă câștigă („Bitcoin Cash”→BCH fără BTC, „Tether Gold”→XAUT fără USDT);
- numele-cuvinte obișnuite doar cu majuscula lor („=Jupiter”, „=NEAR”) sau în context crypto („~OP”); tickerele care sunt și acțiuni (CAKE, PUMP, STX, CVX, OPEN, BIO…) cer context crypto sau „$”; „$TICKER” funcționează și pentru tickerele-cuvinte ($TRUMP, $GOAT);
- omonime excluse: „delisting from Nasdaq”, „(NASDAQ: OPHI)”, „S&P/ASX 200”, „S&P downgrades”, „CHF 500 million”, firme miniere („Gold Fields”, „TRX Gold”, „Banyan Gold Announces”, „gold project”, „g/t gold”), „silver lining”.

**Cifrele (același set, înainte → după):**
- titluri brute din fluxurile aplicației + CoinGecko, 115 reale (etichetate în timp ce scriam alias-urile, deci optimist): titluri legate 94 → 99, precizie 0,905 → 1,000, recall 0,687 → 0,994, piețe atinse 33 → 46;
- **49 de titluri noi, etichetate ÎNAINTE de rulare (testul cinstit):** legate 32 → 44, recall 0,667 → 1,000, precizie 1,000 → 1,000 (57 de legături, 0 greșite), piețe 15 → 18;
- știrile stocate re-legate pe titlu: 98 de legături scoase (83 „(NASDAQ: XXX)” → QQQX, 9 GLDX pe firme miniere, 2 MOG pe Moog, 2 CHF pe sume, 2 SPYX pe S&P/ASX; 97 corecte la verificare, 1 greșită — reparată), 357 adăugate; piețe cu știre în 24 h 18 → 26;
- 30 de legături aleatoare din ultimele 24 h, verificate manual: vechi 26/30 (greșite: Nasdaq ca bursă ×2, „CHF 2”, „TRX Gold”), nou 30/30;
- viteză: 2.100 de titluri în 0,14 s.
- Nu se rescrie nimic din memorie; știrile vechi rămân cu legăturile lor, doar cele noi se leagă după regulile noi.

**Încercări / ce am învățat:**
- „with the Nasdaq outperforming” era exclus greșit (am luat „with” din lista „on/from/to … Nasdaq”); scos.
- Excluderea „<Nume> Gold Hits …” prindea și „Spot Gold Hits Record” → am scos verbele de preț (Hits, Reaches, Raises, Prices…) din regulă; „Southern Cross Gold Hits 196 g/t” rămâne legat (cost acceptat).
- Rețeaua din cloud nu ajunge la GDELT, SEC, Kraken sau RSS (curl 000); sursele se verifică prin citirea paginilor, iar efectul se măsoară pe calculatorul lui Cosmin la rularea următoare.

**Test:** `tests/test_stiri_01.py` (5 verificări; pică pe codul vechi la „Bittensor…” → []). Toate cele 19 suite trec cu cp1252 (inclusiv `test_cont_01.py` de la [CONT], încărcat între timp). Verificat și pe Python 3.12 + pandas 2.

**Pentru rularea următoare (în ordinea valorii):**
1. Verific instalarea și efectul live: piețe cu știre în 24 h (ținta > 26), știri/oră.
2. Surse: înlocuiesc CoinDesk (eroare) și Yahoo (vechi); adaug fluxuri crypto cu altcoins (din eșantionul CoinGecko: crypto.news, The Defiant, Crypto Briefing, U.Today, BSC News, CoinTurk, PANews, Lookonchain) — fiecare verificat că răspunde; anunțurile Kraken (listări/delistări); GDELT live; first_seen separat de publicare.
3. MACRO: știrile macro pe toate piețele fac vocea identică peste tot; de legat macro pe clasa de active (crypto / acțiuni / valute / mărfuri) și de curățat cuvintele cheie („gdp” Japonia/Indonezia, „inflation” la restaurante). Se evaluează numai pe momentele cu știri, față de aceeași bază.
4. Deduplicare Jaccard ≥ 0,85 în 24 h (azi 5,1%) la intrare.

## Rularea 02 — 8.12.2026, 09:23

**Rularea 01 verificată:** instalată (versiunea 3f9ea146b765, 09:12; „merge bine” la 09:22). În primele 10 minute live: 9 știri, 6 legate numai prin alias-uri (OpenAI ×3 → OPENAIX, Meta ×2, petrol → BRENTOIL/WTIOIL); piețe cu știre în 24 h 19 → 23. Intrarea [ȘTIRI] a rulării 01 din AUDIT.md lipsește (pierdută la o scriere concurentă, 09:09); o reiau pe scurt în intrarea de azi.

**Studiul surselor (fluxurile citite pe 8.12):**
- CoinDesk `/arc/outboundfeeds/rss/` (și cu `?outputType=xml`) = eroare; `feeds.feedburner.com/CoinDesk` = 200, 25 de știri 7–8.12, ttl 5 min.
- Yahoo `finance.yahoo.com/news/rssindex` = 404 din 6.10.2026 (Feeder). Fluxul pe simbol `feeds.finance.yahoo.com/rss/2.0/headline?s=AAPL,NVDA…` e documentat ca funcțional (Feeder, verificat 28.09.2026); din cloud robots.txt nu permite citirea, deci îl urmăresc în `surse_stiri`.
- Merg: CryptoSlate (10 știri), Bitcoin Magazine, NewsBTC, CryptoPotato (≥ 18), Bitcoinist, Crypto Briefing (30 în 2,5 h), BeInCrypto (12), Kraken Blog (20; listări „X is available for trading!”, dar și concursuri), Kraken Status (25; întârzieri la depuneri/retrageri, oprirea rețelei ATOM; are și date din viitor = mentenanțe programate).
- Respinse azi: The Defiant (robots.txt), SEC EDGAR (cere User-Agent „Nume e-mail de contact”; aplicația nu are încă un e-mail de contact și nu inventez unul; 10 cereri/s), GDELT live (fără limită documentată; poate răspunde cu 429).
- Pe 165 de titluri citite din cele 10 surse noi: 95 legate (58%), 31 de piețe, dintre care 15 fără nicio știre în ultimele 24 h.

**Schimbarea: 16 surse + Yahoo pe simbol, citite în paralel cu limită de timp** (`pariuai/stiri_surse.py` nou; `news.py`, `stiri_masura.py`):
- CoinDesk prin FeedBurner; noi: CryptoSlate, Bitcoin Magazine, NewsBTC, CryptoPotato, Bitcoinist, Crypto Briefing, BeInCrypto, Kraken Blog (filtrat: doar listări, delistări, contracte), Kraken Status (la 10 min); Yahoo `rssindex` scos; Yahoo pe simbol pentru cele 13 xStocks cotate (3 cereri × 5 simboluri, la 10 min; fără SpaceX/OpenAI, care nu sunt la bursă).
- Câte un fir (daemon) pe sursă, cerere cu limită (5 s conectare, 10 s citire); bucla principală așteaptă cel mult 12 s; ce vine mai târziu se preia la ciclul următor; o sursă nu pornește a doua cerere peste prima. Înainte: secvențial, `feedparser.parse(url)` fără limită de timp, în bucla care ia și decizia barei.
- Ora publicării nu mai poate fi în viitor: min(publicare, acum).
- `surse_stiri`: starea fiecărei surse (cereri, reușite, HTTP, eroare, ultima publicare, ms). `stiri_vazute`: fiecare titlu citit, legat sau nu, cu first_seen separat de publicare → procentul legat se poate măsura, iar regulile de legare se pot reverifica pe toate titlurile.

**Cifrele (aceeași copie a memoriei, aceleași 24 h, plus o citire a surselor noi cu titlurile din 7–8.12):**
- piețe cu știre în 24 h: 23 → 37 (noi: XRP, HYPE, DOGE, ALGO, ATOM, DOT, FET, APE, JUP, NEAR, POL, SPCXX, US100, USDT);
- știri legate în 24 h: 179 → 272 (+93; macro 46 → 49); duplicate J ≥ 0,85: 5,0% → 3,3%;
- titluri văzute 148, legate 62,8%; Kraken Blog: 7 din 20 trec filtrul, 0 legate (listările sunt pe spot, nu pe futures); promoțiile („every euro you deposit” → EUR, „$100 in BTC bonus” → BTC) nu mai ajung la legare;
- verificare manuală pe cele 93 de titluri noi legate: 91 corecte, 2 greșite (Nasdaq ca firmă: „Nasdaq, Morgan Stanley Back…”; Nasdaq ca bursă: „Nasdaq’s 49-hour weekend closure” → QQQX, US100);
- bucla principală: cel mult 12 s pe ciclul de știri (înainte fără limită); în test, o sursă blocată 60 s → ciclul se încheie în 1,0 s;
- 30 de legături aleatoare din ultimele 24 h (memoria de acum): 26/30; toate cele 4 greșite (2 × GLDX pe firme miniere, 2 × QQQX pe Nasdaq-bursă) au fost legate înainte de 09:12, cu regulile vechi.

**Încercări / ce am învățat:**
- Testul meu a picat întâi pe propria verificare: căutam „coindesk” în adresa FeedBurner, care e scrisă „CoinDesk”. Reparat în test (litere mici).
- `test_v16.py` (testul orei RSS) înlocuia doar `feedparser.parse`; cu descărcarea separată ar fi cerut internet. Atins în afara culoarului: 3 rânduri care înlocuiesc și descărcarea.
- Fluxurile crypto repetă aceeași știre cu titluri diferite (Tesla–SpaceX în 5 surse); Jaccard ≥ 0,85 nu le prinde. Vocea știri le adună: de urmărit.

**Test:** `tests/test_stiri_02.py` (5 verificări; pică pe codul vechi: modulul lipsește). Toate cele 24 de suite trec cu cp1252; testele Știri trec și pe Python 3.12 + pandas 2.3.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculatorul lui Cosmin: `surse_stiri` (care surse merg, Yahoo pe simbol), piețe cu știre în 24 h (ținta > 37), știri/oră, % legate, durata ciclului.
2. Legare: Nasdaq ca firmă/bursă; „Strategy Buys the Dip” → MSTRX; tickere în surse crypto și în Kraken Status („(STX) Withdrawal Delays”).
3. Deduplicare la intrare (aceeași știre din mai multe surse) și MACRO pe clasa de active.
4. SEC EDGAR 8-K (are nevoie de un e-mail de contact în User-Agent), GDELT live.

## Rularea 03 — 8.12.2026, 10:23

**Rularea 02 verificată:** instalată (versiunea 8b6b82749186, 09:59; „merge bine” la 10:09). Pe calculator merg toate cele 20 de surse (16 + 4 cereri Yahoo pe simbol), 0 erori, 2–3,3 s pe cerere. La prima citire (backfill, ora = publicare + 15 min) au intrat 169 de știri noi legate. În 24 h: piețe cu știre 23 → 44, știri legate 179 → 314, duplicate J ≥ 0,85 5,0% → 2,9%, titluri văzute 383 (66,6% legate; Yahoo 68 de titluri, 53 legate). Știri/oră live: 7,38 (în cele 24 de minute de după instalare: 5 live față de 3 în cele 24 de minute dinainte; prea scurt pentru o cifră).

**Studiul (copia de la 10:23, 1.539 de titluri din `news` + `stiri_vazute`):**
- Anthropic e listată (ANT) din 2026, piața Kraken ANTX; 16 titluri cu „Anthropic” în 72 h, doar 1 legat (prin „(ANT)”); niciun alias.
- Firma Strategy: „Strategy Buys the Dip”, „Strategy Buys $24M” (verbul cu majusculă), „BlackRock, Coinbase and Strategy back …”, „Strategy’s STRC” — nelegate de MSTRX.
- Nasdaq ca bursă/firmă încă legat de indice: „( NVDA : NASDAQ )” (GDELT, ordinea inversă), „Nasdaq, Morgan Stanley Back Blockchain Plan”.
- AVAX, DYDX, IOTX erau tratate ca xStocks (terminate în X): tickerul căutat era „AVA”, „DYD”, „IOT”, iar „AVAX” scris în titlu nu se lega; Yahoo cerea știrile Avista (AVA), DYD și Samsara (IOT).
- 71 din 363 de legături din 24 h (20%) vin numai din rezumat (Yahoo 27, Investing 16); în eșantionul de 30, cele 4 neverificabile din titlu sunt toate din rezumat (Google pe „dearCC”, Amazon pe CoreWeave, ETH pe Coinbase, Tesla pe Nvidia). Rezumatul nu se păstra, deci nu se pot verifica.

**Schimbarea: legarea, runda 3** (`stiri_alias.py`, `news.py`, `stiri_surse.py`):
- ANTX: „anthropic”, „dario amodei”; OURAX: „oura ring”, „Oura”;
- Strategy: verbul și cu majusculă („Buys”); „Strategy” cu majusculă într-un titlu despre bitcoin (bitcoin/BTC/Saylor/MSTR/STRC/treasury), dacă nu e precedat de un cuvânt generic („trading”, „a”, „the”, „bitcoin”, „on”…);
- Nasdaq: „( NVDA : NASDAQ )” și „Nasdaq and NYSE (Arca)” excluse; „Nasdaq” singur nu se leagă de indice dacă titlul are vocabular de firmă/bursă (back, blockchain, settlement, launch, overnight…) și niciun cuvânt de piață (falls, futures, lower, stocks, down…);
- `e_xstock()`: AVAX/DYDX/IOTX (și alte monede terminate în X) nu mai sunt tratate ca acțiuni: tickerul se caută întreg, iar Yahoo nu mai cere AVA/DYD/IOT (4 → 3 cereri la 10 min);
- `stiri_vazute.rezumat`: rezumatul fiecărui titlu (coloană adăugată la pornire; dacă nu se poate, titlurile se scriu ca înainte).

**Cifrele (aceleași 1.539 de titluri, reguli vechi → noi):**
- legături 1.894 → 1.930: 44 adăugate (34 ANTX, 10 MSTRX), 8 scoase (4 titluri × QQQX/US100); toate 52 de schimbări verificate manual: corecte;
- în 24 h: ANTX 1 → 15 titluri, MSTRX 5 → 11, QQQX 7 → 6; legături 391 → 409; piețe atinse 44 → 44 (ANTX avea deja una);
- încercare picată (prima formă a regulii Nasdaq, „numai cu verb de piață”): ar fi scos 11 titluri, dintre care 7 corecte („Nasdaq and S&P 500 retreated”, „Where Will the Nasdaq Be in 2036?”); întoarsă: excludere numai la vocabular de firmă fără cuvânt de piață. A doua formă scotea „Growth Investors” (din „invest\w*”); scos cuvântul. Forma finală: 8/8 eliminări corecte.

**Test:** `tests/test_stiri_03.py` (5 verificări; pică pe codul vechi la Anthropic → doar OPENAIX). Toate cele 26 de suite trec cu cp1252; testele Știri trec și pe Python 3.12 + pandas 2.2.

**Pentru rularea următoare (în ordinea valorii):**
1. Legăturile din rezumat (20%): cu `rezumat` salvat, verificare manuală pe 30; dacă precizia e sub 90% (pragul B14), rezumatul leagă doar ce nu e în titlu cu pondere mică sau deloc.
2. Deduplicare pe poveste (B14: o contribuție pe poveste și sursă): „Tesla–SpaceX” ≈ 25 de știri TSLAX în 24 h din 9 surse, „Binance mută 15 mld. în bitcoin” în 6 surse; J ≥ 0,85 prinde doar 2,9%. Întâi id de poveste în date (fără să schimb producția; producția se schimbă prin laborator, D8).
3. MACRO pe clasa de active; SEC EDGAR 8-K (are nevoie de un e-mail de contact în User-Agent); GDELT live.

## Rularea 04 — 8.12.2026, 11:23

**Rularea 03 verificată:** instalată (versiunea f14f506e5908, 10:43; „merge bine” la 10:53). Yahoo cere acum fără AVA/DYD/IOT (cheile noi „AAPL,AMZN,ANT,COIN,CRCL”…; 0 erori). Pe copia de la 11:25: știri/oră 7,42 (7,38 la rularea 03), piețe cu știre în 24 h 45 (44), duplicate 2,8% (2,9%), întârziere mediană 6,0 min. Toate cele 23 de cereri merg, 0 erori. Știri „live” cu publicarea mai veche de 2 h: 0 din 217 (întârzierea maximă 35 min).

**Studiul:**
- În 24 h, 136 din 178 de piețe nu au nicio știre, inclusiv monede mari: ADA, AVAX, BNB, SUI, LTC, BCH, DOT, SHIB, PEPE, XLM, TAO (în 7 zile: aceleași, minus câteva). În cele 436 de titluri văzute: 0 cu „Cardano”, „Avalanche”, „Sui”, „Polkadot”, „Pepe”, „Bittensor”. Nu legarea e problema, ci sursele: cele 23 de fluxuri scriu despre BTC, ETH, XRP și acțiuni.
- Legăturile numai din rezumat: doar 22 de titluri au rezumat salvat de la 10:43 (INSERT OR IGNORE: titlurile deja văzute nu se rescriu), prea puține pentru verificarea pe 30. Rămâne pentru rularea următoare.
- 30 de legături aleatoare din 24 h: 20/30 corecte din titlu; 9 vin numai din rezumat (Yahoo „Asian stocks…” → WTIOIL, „Review & Preview: Tech Turbulence” → NVDAX/TSLAX, CryptoPotato „3 Altcoins to Watch” → ALGO…), 1 e „(NASDAQ: OPHI)” → QQQX, legată pe 7.12 cu regulile de dinainte de rularea 01. Pe toate cele 385 de legături din 24 h, 88 (22,9%) nu se refac din titlu.
- GDELT DOC 2.0 live: documentația GDELT (blog, 2017) dă TIMESPAN minim 15 min, OR între paranteze, maximum 250 de rezultate; limita de o cerere la 5 s apare doar în surse secundare. Din cloud nu se poate interoga (cererile de probă au picat la proxy). Amânat: nu încarc o sursă pe care n-o pot verifica, când există fluxuri verificabile.
- 16 fluxuri cu altcoins citite pe 8.12 (titluri 5–8.12) + robots.txt: bune crypto.news (50 de știri, ultima 8.12 09:30), CoinGape (20), Coinpedia (10, ultima 8.12 07:32), ZyCrypto, CoinJournal, CryptoDaily (~1,4 MB), Crypto News Flash. Respinse: AMBCrypto (robots.txt interzice /feed/), U.Today („Content-signal: ai-input=no”, deși are cele mai multe altcoins), The Crypto Basic (/feed/ dă pagina HTML), Cryptonews.com (flux oprit în 2021), Daily Hodl Altcoins (ultima știre 16.11), DailyCoin și CoinCentral (nu răspund), Coinspeaker (comunicate de presă), TheNewsCrypto (rar).
- Riscul unei surse noi: dacă o sursă răspunde după cele 12 s ale primului ciclu de la pornire, prima ei citire ajunge în ciclul următor ca „live”: știri vechi de zile primesc ora de acum și pornesc calea rapidă pentru știri importante (`check_important_news`). Verificat pe codul vechi: o știre de acum 3 zile primește avail = acum.

**Schimbarea: 7 surse noi cu altcoins + prima citire a unei surse intră ca arhivă** (`stiri_surse.py`, `news.py`):
- crypto.news (la 2 min), CoinGape și Coinpedia (5 min), ZyCrypto, CoinJournal, Crypto News Flash (10 min), CryptoDaily (15 min, flux mare); 16 → 23 de surse RSS (+ Yahoo pe simbol).
- `Cititor`: prima citire reușită a unei surse după pornire își marchează știrile `prima_citire`; `ingest` le dă ora publicare + 15 min (ca la pornire), nu ora de acum. first_seen rămâne ora reală. Citirile următoare sunt live, ca înainte.

**Cifrele (copia de la 11:25, aceleași 24 h, plus titlurile din cele 7 fluxuri publicate în 24 h):**
- piețe cu știre în 24 h: 45 → 55 (noi: ADA, AVAX, BNB, CAKE, CRO, ENA, MORPHO, SHIB, XLM, ZEC); cu titlurile din partea rezumată a fluxurilor lungi (CryptoDaily, crypto.news, Crypto News Flash): 61 (+ ARB, ATOM, KAS, PEPE, SUI, XMR);
- titluri noi în 24 h: 63, legate 48 (76%; crypto.news 23/33, CoinGape 13/14, Coinpedia 6/8);
- verificare manuală pe cele 48 de titluri noi legate: 45 corecte, 3 slabe (Uniswap ca loc de listare pentru $CON → UNI, „$300K USDT Incident” la IOTA → USDT, GoMining cu GPU Nvidia → NVDAX); „ZETA … ahead of Solana migration” → SOL acceptat;
- știrea veche de 3 zile la prima citire a sursei: avail = acum (cod vechi) → publicare + 15 min (cod nou); a doua citire, știre nouă: live, ca înainte.

**Încercări / ce am învățat:**
- Testul pentru `prima_citire` pica pe codul vechi doar pentru că sursa crypto.news lipsea (nu dovedea nimic); verificat separat cu o sursă existentă (Cointelegraph): cod vechi avail = acum, cod nou avail = publicare + 15 min.
- În timpul rulării au fost instalate alte 2 actualizări ([LAB] D5, [AI] spread); am rulat toate testele peste fiecare versiune nouă înainte de încărcare (30 de suite).

**Test:** `tests/test_stiri_04.py` (3 verificări; pică pe codul vechi: sursele lipsesc). Toate cele 30 de suite trec cu cp1252; testele Știri trec și pe Python 3.12 + pandas 2.3.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator: cele 7 surse noi în `surse_stiri` (erori? CryptoDaily: ms), piețe cu știre în 24 h (ținta ≥ 55), titluri văzute, % legate, că 0 știri „live” au publicarea mai veche de 2 h.
2. Legăturile numai din rezumat (22,9% din 24 h; 9 din 30 neverificabile din titlu): verificare pe rezumatele salvate; dacă precizia e sub 90% (B14), rezumatul leagă doar cu cuvânt întreg + nume complet sau deloc.
3. Deduplicare pe poveste (B14); MACRO pe clasa de active; GDELT live pe nume de proiect, după ce se poate verifica.

## Rularea 05 — 8.12.2026, 12:23

**Rularea 04 verificată:** instalată (versiunea 0dcb8b2c1125, 12:08; „merge bine” la 12:18). Pe copia de la 12:21: toate cele 30 de cereri merg, 0 erori (Investing 7/8). Cele 7 surse noi au adus 85 de știri legate: 84 la prima citire, toate cu ora = publicare + 15 min (`prima_citire` merge; 0 cu ora de acum), și 1 live (Coinpedia, la a doua citire). Știri „live” cu publicarea mai veche de 2 h: 0 din 192 (maximum 76 min, o știre Coinpedia). În 24 h: știri/oră 7,42 → 8,00, piețe cu știre 45 → 64 (ținta ≥ 55), titluri văzute 436 → 640, legate 62,2% → 67,0%, duplicate 2,8% → 2,6%. Lista de piețe a aplicației are 195 de perechi perpetue (178 cu lumânări + 17 fără lumânări în memorie: ANTX, OURAX, AMD, NBIS…); măsor pe 195.

**Studiul: legăturile numai din rezumat** (202 titluri cu rezumat salvat, din 10:43):
- 50 de legături veneau numai din rezumat; verificate una câte una: 12 corecte (24%). Greșelile tipice: prețurile BTC/ETH/XRP/SOL din recapitulările despre altă monedă (16), perechea „BTC/USDT”, „MST/USDT” din grafice (5), aur în „Bitcoin bottomed against gold” (4), „răscumpărare în Bitcoin sau Monero”, „cashback în AVAX”, „Coinbase CEO Armstrong”, Litecoin într-o reclamă de minerit, MACRO din „valuation inflation” și „past the Fed”.
- 30 de legături aleatoare din 24 h (memoria de acum): 22/30; toate cele 22 refăcute din titlu sunt corecte, toate cele 8 numai din rezumat sunt greșite.
- Variante încercate pe aceleași 50: rezumatul leagă doar titlurile fără nicio piață → 9/13 corecte (69%); doar prima propoziție a rezumatului → 9/12 (75%). Ambele sub pragul B14 (precizie pe entitate ≥ 90%) → rezumatul nu mai leagă deloc.
- Fals pozitiv în titlu: „White Circle confirms $11M seed round” → CRCLX (firma de guvernanță AI White Circle nu e Circle).

**Schimbarea: piețele se leagă numai din titlu; rezumatul doar confirmă contextul** (`news.py`, `stiri_alias.py`):
- `tag_symbols(titlu, …, context=titlu + rezumat)`: piețele și MACRO se caută numai în titlu; contextul (crypto pentru tickerele ambigue CAKE/STX/OP…, bitcoin pentru firma Strategy) se poate confirma din rezumat. Astfel „Strategy and BitMine buy as crypto paper losses near $36B” rămâne legat de MSTRX (rezumatul spune „Bitcoin treasury”).
- „white circle” adăugat la omonime.
- Tonul și categoria se calculează în continuare pe titlu + rezumat. Nu se rescrie nimic din memorie: știrile vechi rămân cu legăturile lor (se sting în 12 h din vocea știri).

**Cifrele (aceeași copie, aceleași 24 h):**
- precizie pe 30 de legături aleatoare: 22/30 → 28/30 (cele 2 slabe, din titlu: „IOTA … $300K USDT Incident” → USDT, „Sells 805 BTC to Repay Coinbase Loan” → COINX);
- pe cele 202 titluri cu rezumat: legături 250 → 200; 39 greșite scoase, 11 corecte pierdute (NVDAX, SPCXX, TSLAX, GOOGLX, OPENAIX, ANTX, BNB, MACRO pe aur, 3 × BTC), 0 adăugate;
- în 24 h: legături (fără MACRO) 547 → 488, MACRO 58 → 48, piețe cu știre 64 → 59; cele 5 piețe scoase: CHF („CHF 60 mln”, reguli vechi), JUP (Jupiter Lend amintit), LTC (reclamă de minerit), TRX („TRX Gold”, reguli vechi), NBIS (fără rezumat salvat, neverificabilă).

**Încercări / ce am învățat:**
- Primul meu calcul folosea 178 de piețe (din lumânări), deci ANTX lipsea; lista reală a știrilor are 195 de piețe (din `spread_istoric`). Refăcut pe 195.
- Testul negativ pentru CAKE („The bakery chain beat estimates”) a picat: „chain” e cuvânt de context crypto. Schimbat exemplul; lista de context rămâne neschimbată (de urmărit: „chain” în „supply chain”, „bakery chain”).
- `test_stiri_03.py` (al meu, rularea 03) cerea legătura GOOGLX din rezumat; schimbat la noua regulă, cu motivul în comentariu.

**Test:** `tests/test_stiri_05.py` (3 verificări; pică pe codul vechi: `context` nu există, iar `ingest` lega XRP + BTC + ETH). Toate cele 32 de suite trec cu cp1252.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator: precizia pe 30 de legături noi (după instalare), piețe cu știre în 24 h (ținta ≥ 59 cu legături corecte), % titluri legate.
2. Deduplicare pe poveste (B14: o contribuție pe poveste și sursă): „Tesla–SpaceX” și „quantum Bitcoin” vin din 10+ surse; J ≥ 0,85 prinde doar 2,6%.
3. MACRO pe clasa de active; cuvântul „chain” în contextul crypto; GDELT live pe nume de proiect.


## Rularea 06 — 8.12.2026, 13:23

**Rularea 05 verificată:** instalată (versiunea 30e75c27fcc7, 12:49; „merge bine” la 12:59). Pe copia de la 13:22: 30/30 de cereri fără erori; știri/oră 8,00 → 9,29; piețe cu știre în 24 h 64 (ținta ≥ 59 cu legături corecte: atinsă); titluri legate 67,0% → 64,7% (rezumatul nu mai leagă, scădere așteptată); duplicate J ≥ 0,85 2,6% → 2,4%; întârziere mediană 6,3 min. Pe legăturile făcute după instalare (32 de știri, 43 de legături), 30 alese la întâmplare: 27/30 corecte; cele 3 slabe sunt menționări în titlu („QuSecure … Match Anthropic/OpenAI Timeline”, „ApeChain … OpenAI security checks”, „Hyperliquid … amid bitcoin volatility”). Niciuna din rezumat.

**Studiul: aceeași poveste din mai multe surse** (copia de la 13:22, toate cele 1.680 de știri):
- În 24 h, „Tesla și SpaceX renunță la fuziune” = 26 de articole (9 surse), „BlackRock/Coinbase/Strategy susțin planul cuantic pentru Bitcoin” = 14, „Strategy cumpără 500 BTC” = 5. Vocea știri le aduna pe toate: BTC avea la ultima bară scorul 3,68, NVDAX −4,73.
- Calibrarea: 70 de perechi (aceeași piață, ≤ 24 h), stratificate pe asemănare, etichetate manual. Jaccard pe cuvintele de conținut (fără cuvinte de legătură): AUC 0,847; cosinus TF-IDF 0,839. Ales Jaccard: nu cere frecvențe din tot corpusul, deci dă aceleași povești la antrenare și în timp real. Prag Jaccard ≥ 0,30 și ≥ 3 cuvinte comune: 24/27 corecte în eșantionul etichetat (greșite: 2 firme la „Nasdaq London Investor Conference”, două știri despre aur la 20 h distanță).
- 30 de comasări alese la întâmplare din toate știrile: 28/30 aceeași poveste (93%; greșite: două „Monero Price Prediction” diferite și cele două firme de la conferința Nasdaq). Cuvintele de șablon („price prediction”, „stock”, „conference”, „annual”, „investor”…) scot cazul Monero.
- În 24 h: 458 de articole = 362 de povești; 24,0% din articole repetă o poveste (deduplicarea veche, J ≥ 0,85 pe titlul întreg: 2,4%).

**Schimbarea: vocea știri ia o singură contribuție pe poveste și piață** (`pariuai/stiri_poveste.py` nou; `news.features`, `stiri_masura.py`):
- un articol continuă povestea unui articol ANTERIOR din ultimele 24 h, cu o piață comună (sau amândouă numai MACRO), ≥ 3 cuvinte de conținut comune și Jaccard ≥ 0,30; altfel e o poveste nouă;
- în `features()`, pe fiecare piață (și pe MACRO) contează doar primul articol al poveștii; restul nu mai adaugă la scor, la reacția așteptată sau la număr. Se citesc încă 24 h de știri înainte, doar ca istoric pentru povești;
- fără informații din viitor: un articol de mai târziu nu schimbă barele de dinainte (verificat în test);
- `masura()` dă acum și `povesti`, `repetari_pct`, `cea_mai_mare_poveste`.
- Neschimbate: legarea, `news`, `reactions`, tonul, categoria, importanța, calea rapidă. Memoria nu se rescrie.

**Cifrele (aceeași copie, aceleași momente):**
- momentele cu știri pe entitate (piața are o știre în ultimele 6 h): 4.061 de perechi piață × bară, 58 de zile, 66 de piețe. IC (Spearman) scor știri ↔ randamentul pe 6 h față de mediana barei: 0,048 → 0,049 (Δ +0,000; interval 90% pe zile −0,020…+0,016). Față de randamentul brut pe 6 h: −0,035 → −0,015 (Δ +0,019; −0,002…+0,045). Numai perioada live (693 de momente): 0,062 → 0,082. Concluzie: nu strică ordinea, scoate dublarea; câștigul de predicție nu e dovedit;
- |scor știri| mediu pe momentele cu știri 0,53 → 0,36, maximum 8,6 → 5,0; 39% din momente își schimbă scorul; la ultima bară BTC 3,68 → 0,87, TSLAX −2,10 → −0,57;
- expertul „știri” la ultima bară (modelul v3, antrenat pe scorurile vechi): semnal între −0,008 și +0,032 în ambele variante, |Δ| mediu 0,012, față de pragul de 0,35 → fără efect pe decizii până la reantrenarea de mâine (24 h), după care învață pe scorurile noi;
- timpul `features()` live (178 de piețe × 60 de bare): 64 → 82 ms.

**Încercări / ce am învățat:**
- Cosinusul TF-IDF cumulativ depinde de ce știri sunt deja încărcate (o fereastră de 60 de bare live vs 90 de zile la antrenare), deci aceeași știre putea primi altă poveste în cele două locuri. Respins pentru Jaccard fix.
- Primul meu script de evaluare a picat pe `M.xs` (în pandas, `.xs` e o metodă, nu coloana mea); refăcut cu `M["xs"]`.
- Legare greșită găsită în studiu: „X at Nasdaq London Investor Conference” → QQQX/US100 (firma prezintă la conferință, nu e indicele). De reparat la rularea următoare.

**Test:** `tests/test_stiri_06.py` (3 verificări; pică pe codul vechi: modulul lipsește; cu modulul copiat, 4 articole dau 4 × scorul unuia). Toate cele 35 de suite trec cu cp1252 (inclusiv lab_06, instalată între timp).

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator: `repetari_pct` și `povesti` în 24 h; că știrile intră (știri/oră ≥ 9); precizia pe 30 de legături.
2. Legare: „Nasdaq London Investor Conference” și alte conferințe Nasdaq nu sunt indicele; „chain” în contextul crypto.
3. Reacția istorică așteptată (`reactions`, B15): o reacție pe poveste, nu pe articol (azi povestea Tesla intră de 26 de ori în media categoriei); MACRO pe clasa de active.


## Rularea 07 — 8.12.2026, 14:23

**Rularea 06 verificată:** instalată (35ad98964aef, 13:50; „merge bine” la 14:00). Pe copia de la 14:20: știri/oră 9,29 → 10,33; piețe cu știre în 24 h 62; povești 383 din 485 de articole, repetări 23,5% (24,0% la rularea 06), cea mai mare poveste 25 de articole; titluri văzute 841, legate 62,4%; întârziere mediană 6,3 min (p90 20,1). 0 avertismente în log de la instalare. Pe 30 de legături făcute după instalare (26 de știri, 39 de legături): 28/30 corecte; cele 2 greșite sunt aceeași știre („Cadence … at 55th annual Nasdaq London investor conference” → QQQX și US100), cunoscută de la rularea 06.

**Studiul: ce înțelege aplicația din ton** (copia de la 14:20; 1.396 de evenimente = prima contribuție a fiecărei povești pe piață, 58 de zile):
- tonul salvat (lexiconul vechi, pe titlu + rezumat) nu se potrivește cu prețul: Spearman cu mișcarea brută [−6 h, +1 h] 0,017, cu bara știrii −0,002, cu randamentul relativ pe 6 h 0,026. Tonul pozitiv/negativ nu desparte nici reacția din bara știrii (−5,3 / +8,1 pb);
- reversul e mai puternic decât tonul: mișcarea din cele 6 h dinainte ↔ următoarele 6 h −0,125; reacția din prima oră ↔ orele 1–7 −0,097;
- etichetare orb (B14), polaritatea pentru piața legată (+1 / 0 / −1): setul A, 150 de titluri stratificate pe sursă (folosit apoi la dezvoltare), și setul B, alte 150, etichetate înainte de a rula tonul nou pe ele (test). Lexiconul vechi pe B: macro-F1 0,546, acuratețe 0,613, din 76 de titluri cu ton doar 28 prinse;
- greșelile tipice (setul A): frazele citite pe cuvinte („exchange inflows” = vânzare citit ca „inflow”, „rate-hike bets” ca „boost”, „worst … on record” ca „record”), negația („Whales Fail to Buy the Dip”), propoziția secundară cât cea principală („Gold price eases as strong jobs data boosts …”), verbe lipsă (slides, dips, bounces, withdrew, halves, jitters), „upgrade” de rețea ca recomandare.

**Schimbarea: tonul titlului, în umbră** (`pariuai/stiri_ton.py` nou; `news.py`):
- `stiri_ton.ton(titlu)`: normalizare (cratime, spațiile GDELT „$1 . 93”), 30 de fraze cu sens propriu înaintea cuvintelor, negație pe următorul cuvânt cu ton (≤ 3 cuvinte), greutate 0,5 după „as / after / amid / while / despite / ;”, lexicon extins, „upgrade” numai ca recomandare;
- `news.features()` dă o coloană nouă, `news_score_ton` = același scor (aceeași descreștere, aceeași poveste, același MACRO × 0,3) cu tonul nou; nu intră în niciun model (`FEATURES` neschimbat). `recent()` arată și `ton_titlu`;
- `TON_DIN_TITLU = False`: vocea știri, tonul salvat la intrare și antrenarea rămân pe tonul vechi. Cu True, tonul nou ar înlocui tonul vechi la intrare și la citire, cu aceeași scară pentru știrile vechi și noi (memoria nu se rescrie).

**Cifrele:**
- setul B (orb, 150): macro-F1 0,546 → 0,706, acuratețe 0,613 → 0,713, titluri cu ton prinse 28/76 → 53/76, semn opus 5 → 6; setul A (dezvoltare): 0,510 → 0,706;
- cu prețul (toate cele 1.396 de evenimente): Spearman cu mișcarea relativă [−6 h, +1 h] 0,020 → 0,052, cu cea brută 0,017 → 0,034 (interval 90% pe zile al diferenței −0,040…+0,067); titluri cu ton 34% → 46%;
- vocea știri pe momentele cu știri (3.872 de perechi piață × bară, 58 de zile, aceeași bază): IC scor ↔ randamentul relativ pe 6 h 0,056 → 0,028 (Δ, interval 90% pe zile −0,084…+0,021); IC așteptare 0,055 → 0,064; 28,9% din momente își schimbă semnul scorului → **nu trec în producție**: tonul mai corect nu dă un scor mai bun pe 6 h (titlurile descriu des o mișcare deja produsă, iar prețul revine);
- producția neschimbată: `news_score`, `news_expected`, `news_count` identice pe toată grila de 92 de zile (abatere maximă 0,0); `news_score_ton` = scorul cu tonul nou din studiu (abatere 0,0); `features()` live 72 → 68 ms.

**Încercări / ce am învățat:**
- Prima variantă trecea tonul nou direct în vocea știri (la intrare și la citire). Pe momentele cu știri IC-ul scădea 0,056 → 0,028; am întors-o în umbră. Acuratețea tonului nu e aceeași cu valoarea lui de predicție pe 6 h.
- Am afișat greșelile pe setul A înainte de a scrie regulile, deci A nu mai e orb; de aceea am etichetat setul B și raportez cifra pe B.
- Hugging Face nu se poate citi din cloud (proxy 403): un model local (CryptoBERT, MIT) nu se poate verifica de aici.
- În timpul rulării s-a instalat [AI] 955121ae713f (brain.py, test_ai_16.py); toate cele 38 de suite trec cu cp1252 pe versiunea nouă.

**Test:** `tests/test_stiri_07.py` (3 verificări: 12 titluri cu fraze/negație/propoziție; setul B de 150 de titluri cu macro-F1 ≥ 0,70 și ≥ vechi + 0,12; coloana în umbră, vocea neschimbată). Pică pe codul vechi: `stiri_ton` lipsește. Toate cele 38 de suite trec cu cp1252.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator: `news_score_ton` live (că apare, timpul `features()`), știri/oră ≥ 9, piețe cu știre, precizia pe 30 de legături.
2. Legare: conferințele Nasdaq („at … Nasdaq … investor conference”) nu sunt indicele; „chain” în contextul crypto.
3. Tonul × reacția (B15): reversul după titlurile-recapitulare („X plunges 10%”) față de știrile-eveniment; o categorie „recapitulare de preț” ar despărți cele două. Reacția istorică pe poveste, nu pe articol; r6 (orizontul de 6 bare) lângă r24.


## Rularea 08 — 8.12.2026, 15:23

**Rularea 07 verificată:** instalată (1dfd6bc274e4, 14:55; „merge bine” la 15:05). Pe copia de la 15:21: știri/oră 10,33 → 11,62; piețe cu știre în 24 h 62; povești 422 din 528 de articole, repetări 22,3% (23,5% la rularea 07); titluri văzute 972, legate 60,5%; întârziere mediană 6,0 min (p90 22,4); 0 avertismente în log de la instalare. `news_score_ton` apare în `features()` pe copie (178 de piețe × 60 de bare), vocea știri neschimbată. Pe 30 de legături făcute după instalare: **23/30** corecte. Greșite: „Gold Runner launches $1M private placement at $0.35 per unit” → XAU, XAUT, PAXG, GLDX; „Micron Looks ‘Eerily’ Like Apple” → AAPLX; „Card Battle to the Apple App Store” → AAPLX; „Qivalis … euro stablecoin on Ethereum” → EUR.

**Studiul: unde greșește legarea acum** (reguli înghețate pe setul de dezvoltare, apoi măsurate pe setul de test):
- dezvoltare: cele 30 de legături de mai sus + cele 1.290 de titluri din `news` de dinainte de 10:00 (GDELT, Investing, Yahoo); căutate țintit clasele de greșeli: firme cu numele unei mărfi („TriStar Gold ( CVE : TSG )”, „Tourmaline Oil ( OTCMKTS : TRMLF )”), producția unei mine („delivers 70,131 ounces of gold”), „Copper - Gold Development Projects”, „copper stocks”, comparații („the Next Nvidia”, „behave more like gold”);
- test: toate cele 979 de titluri din `stiri_vazute` de azi (10:00–15:21), cu rezumatul ca context; plus un eșantion orb de 100 de legături aleatoare (cod vechi, titlurile până la 14:20), etichetat înainte de a rula regulile noi pe el: **93/100** corecte. Greșelile rămase sunt alte clase: Coinbase ca creditor ×2 („Sells 805 BTC to Repay Coinbase Loan”), moneda de plată („$80 Million in Bitcoin or Monero”), produsul unui partener („support for Google's Find Hub”), aur tokenizat → XAU, aplicație promoțională („mine Bitcoin and Dogecoin for free”) → DOGE, comunicat care amintește Anthropic → ANTX.

**Schimbarea: legarea, runda 4** (`pariuai/stiri_alias.py`):
- Nasdaq ca gazdă de conferință („at 55th annual Nasdaq London investor conference”) nu e indicele; „Coinbase at Goldman Sachs conference” rămâne legat de COINX;
- titlurile cu vocabular de finanțare/explorare (private placement, flow-through, (non-)brokered, per unit, warrants, drill program, assays, NI 43-101…) nu leagă mărfurile (aur, argint, cupru, petrol, gaz); celelalte piețe din titlu, da (un miner de bitcoin cu plasament privat rămâne BTC);
- firmele „<Nume> Gold/Oil ( BURSĂ : SIMBOL )”, „Gold <Nume> launches/announces…”, „ounces of gold” livrate/produse, „Copper - Gold Development Projects”, „gold/copper stocks, juniors, explorers”;
- „to/on the Apple App Store”, „on Google Play” (loc de distribuție); „Apple's App Store faces EU fine” rămâne AAPLX;
- comparațiile „Looks/Eerily/more like Apple/gold…”, „the Next Nvidia”; „Stocks like Nvidia and AMD fell” rămâne legat;
- stablecoin-urile în euro („euro stablecoin”, „euro-backed”, „digital euro”) nu sunt EUR/USD;
- „chain” nu mai e context crypto în „supply chain”, „bakery/restaurant/hotel chain”, „chain stores”.
- Memoria nu se rescrie: se schimbă doar legarea știrilor noi.

**Cifrele (același set, cod vechi → nou):**
- test, cele 979 de titluri de azi: legături 748 → 727; **21 scoase, toate greșite** la verificarea una câte una (12 × conferința Nasdaq London → QQQX/US100, 4 × Gold Runner, 3 × stablecoin în euro → EUR, 2 × Apple), **0 corecte pierdute**, 0 adăugate; titluri legate 558 → 549;
- cele 30 de legături noi: 23/30 → 23/23;
- eșantionul orb de 100: 93/100 → 93/100 (nicio legătură schimbată: clasele reparate sunt rare, ~3% din legături); precizia estimată pe toate legăturile de azi ≈ 93% → 95,7% (52 → 31 de greșite din 727, dacă eșantionul e reprezentativ);
- dezvoltare, 1.290 de titluri: 1.535 → 1.513; 22 scoase (8 titluri), toate greșite sau slabe; 0 adăugate.

**Încercări / ce am învățat:**
- Primul eșantion orb l-am tras din legăturile salvate în `stiri_vazute.simboluri`; acolo sunt legături făcute cu regulile de dinainte de rularea 05 (din rezumat), deci măsura reguli vechi amestecate. L-am aruncat și am tras altul din legăturile refăcute cu codul de acum.
- Un test pentru finanțare „Gold Royalty closes private placement; gold price hits record” ar fi fixat o limită discutabilă (prețul aurului din același titlu se pierde); l-am înlocuit cu un caz curat. Limita rămâne: un titlu care amestecă un comunicat minier și prețul aurului nu mai leagă aurul (0 cazuri în cele 2.269 de titluri).
- Primul meu script de măsură a stat 2 minute: un `cat > fișier` fără intrare aștepta la stdin. Refăcut.
- În timpul rulării s-a instalat [RADAR]/[AI] ec6d2e100609 (engine.py, radar_probabilitate.py, web.py, index.html, test_ai_17, test_radar_02); am rulat toate cele 42 de suite peste ea înainte de încărcare.

**Test:** `tests/test_stiri_08.py` (3 verificări: 17 titluri legate greșit înainte, 14 titluri care trebuie să rămână legate, finanțarea oprește numai marfa). Pică pe codul vechi („Cadence … Nasdaq London investor conference” → QQQX, US100). Toate cele 42 de suite trec cu cp1252.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator: 0 legături noi de conferință Nasdaq / stablecoin în euro după instalare; precizia pe 30 de legături noi; știri/oră, piețe cu știre.
2. Clasele din eșantionul orb: Coinbase ca creditor („Repay Coinbase Loan/Debt”), moneda de plată („in Bitcoin or Monero”, „mine Bitcoin and Dogecoin for free”), produsul unui partener („support for Google's …”), comunicatele de parteneriat „X Collaborates with NVIDIA” (multe în NVDAX).
3. MACRO pe clasa de active; reacția istorică pe poveste (B15); „S & P 500” scris cu spații în titlurile GDELT nu se leagă de SPYX (recall la arhivă).


## Rularea 09 — 8.12.2026, 16:23

**Rularea 08 verificată:** instalată împreună cu [LAB] (baf35e80eeca, 15:53; „merge bine” la 16:03). Intrarea ei din AUDIT.md lipsea (s-a pierdut la o scriere concurentă); am adăugat-o acum, scurt. Pe copia de la 16:24: știri/oră 11,62 → 13,12; piețe cu știre în 24 h 62 → 63; povești 468, repetări 20,6% (22,3% la rularea 08); titluri văzute 1.127, legate 57,4%; întârziere mediană 6,4 min (p90 23,2); duplicate 2,4%. După instalare: 0 legături noi de conferință Nasdaq sau stablecoin în euro. Pe toate legăturile făcute după instalare (22 de știri, 25 de legături, 15:53–16:22): **20/25** corecte; greșite: „fast track to wet AMD drug” → AMD, „Reco … Integration for NVIDIA OpenShell”, „QuEra … Collaboration with NVIDIA”, „Data Center Networking Market Forecast … Profiling … NVIDIA”, „Forget NVIDIA. 3 Reasons This Storage Giant…” → NVDAX.

**Studiul: unde nu ajung știrile** (copia de la 16:24; 207 piețe cotate, 1.850 de știri în `news` + 1.134 de titluri în `stiri_vazute`):
- piețele cu volum mare fără nicio știre în 24 h: SUI 5,3 mil. USD/24 h, TAO 3,1, SNDK 3,0, RIVER 2,3, INJ 2,3, XAG 2,1, SOXL 1,5, QNT 1,4, CRV 1,2, TRUMP 1,1, SKHY 1,0, SOXS 0,8, SAMSUNG 0,7, NBIS 0,4, MRVL 0,4, INTC 0,35, MU 0,35;
- cauza 1, acțiunile listate pe Kraken fără „X” (SNDK, SKHY, SAMSUNG, MRVL, NBIS, INTC, MU, PLTR, EWY, EWZ, SOXL, SOXS; AMD avea alias): niciun alias și niciun flux Yahoo, deci titlurile despre ele rămâneau nelegate (în memorie: 26 cu „Micron”, 7 „Intel”, 5 „Palantir”, 3 „Marvell”, 3 „Nebius”, 3 „KOSPI”, 1 „SK Hynix”);
- cauza 2, monedele (SUI, TAO, INJ, QNT, BCH, ONDO, HBAR…): au alias-uri, dar fluxurile actuale nu scriu despre ele (0–1 titluri în 6,5 h) → e o problemă de surse, nu de legare;
- clasa NVIDIA: din 480 de știri legate de NVDAX, ~21 sunt comunicate ale partenerilor („X Collaborates with NVIDIA”, „Built on NVIDIA cuDF”, „Powered by NVIDIA Physical AI”, „at NVIDIA GTC”) sau rapoarte de piață; plus „Forget NVIDIA.” și „Not Nvidia. Not Micron.” (titlul e despre altă acțiune);
- `exchange.asset_class` clasează SNDK, SKHY, SAMSUNG, MRVL, NBIS, SOXL, SOXS, EWY, EWZ drept „crypto” (nu sunt în ECHITATI), deci reacția așteptată la știrile lor vine din statistica crypto. Nu e culoarul meu: propunere în AUDIT.

**Schimbarea: acțiunile fără „X” primesc știri; comunicatele partenerilor nu se mai leagă** (`pariuai/stiri_alias.py`, `pariuai/stiri_surse.py`):
- alias-uri: SNDK „sandisk”; SKHY „sk hynix”, „hynix”; SAMSUNG „samsung electronics”, „Samsung” (cu majusculă; firmele-soră Electro-Mechanics, SDI, Biologics… excluse); MRVL „marvell”; INTC „Intel” (cu majusculă), „intel corp”; MU „Micron” (cu majusculă), „micron technology”; PLTR „palantir”; NBIS „nebius”; EWY „kospi”, „msci korea”; EWZ „bovespa”, „ibovespa”; AMD numai „AMD” cu majuscule, „advanced micro devices”, „lisa su”;
- SOXL/SOXS fără alias de sector: SOXS e invers (×−3), o știre bună despre cipuri l-ar lega cu semnul greșit;
- excluderi: „wet/dry AMD”, „AMD drug/therapy” (degenerescența maculară); „Forget X”; „Not X.” (numele urmat de punct); comunicatele partenerilor („collaborates/partnership/teams/integrates … with/for/into NVIDIA, Microsoft, Google Cloud, AWS, OpenAI, Anthropic…”, „built/runs on NVIDIA/AWS”, „powered by NVIDIA”, „NVIDIA-powered”, „support/integration/access for/to NVIDIA/Google's”, „at NVIDIA GTC / AWS re:Invent”, „NVIDIA Inception”); rapoartele de piață (de la „Profiling / Key Players / Companies Profiled” până la capătul titlului). Titlurile în care firma mare e subiectul rămân legate („Nvidia partners with Nokia”);
- Yahoo pe simbol pentru acțiunile fără „X”: AMD, EWY, EWZ, INTC, MRVL / MU, NBIS, PLTR, SNDK (2 cereri la 10 min) și Seulul separat (005930.KS, 000660.KS: 1 cerere, ca o eventuală respingere să nu oprească restul). Grupurile xStocks rămân primele și neschimbate (aceleași chei în `surse_stiri`).
- Memoria nu se rescrie: se schimbă legarea știrilor noi și sursele citite.

**Cifrele (același set: cele 2.984 de titluri din memorie; cod vechi → nou):**
- legături 2.992 → 3.006: **+45 noi, 43 corecte** la verificarea una câte una (greșite: „Sereact, NVIDIA, Nebius … Close the Training Loop” → NBIS, comunicat; Kospi într-o listă de piețe din prognoza bursei indiene → EWY); **−28 scoase, 27 greșite** (21 comunicate/rapoarte NVIDIA, „Forget NVIDIA/AMD”, „Not Nvidia/Bitcoin/Ethereum.”, „wet AMD drug”, „support for Google's Find Hub”); 1 discutabilă pierdută („Germany signs AI partnership with Nvidia”);
- legăturile de după instalare: 20/25 → **20/20** (toate cele 5 greșite scoase, nicio corectă pierdută);
- piețe cu știre în 24 h, pe aceleași titluri: **64 → 68** (INTC, MRVL, MU, NBIS); pe toată memoria 73 → 81 (+EWY, PLTR, SAMSUNG, SKHY). Fluxurile Yahoo noi (SNDK, MU, INTC, MRVL, PLTR, NBIS, AMD, EWY, EWZ, SKHY, SAMSUNG) se măsoară pe calculator la rularea următoare;

**Încercări / ce am învățat:**
- La primul diff, 4 din cele 47 de legături adăugate erau greșite („Not Nvidia. Not Micron.” → MU, „Samsung Electro-Mechanics” → SAMSUNG, Sereact, Kospi). Am adăugat „Not X.” și firmele-soră Samsung: 47 → 45 adăugate, 4 → 2 greșite; „Not X.” a scos încă 4 legături, toate greșite.
- Am scris în regex o alternativă greșită („backed by the by”); am văzut-o la citire și am refăcut-o înainte de măsurătoare.
- Ordinea simbolurilor Seul în cerere urmează baza Kraken (SAMSUNG < SKHY), nu simbolul Yahoo; testul meu presupusese invers, l-am corectat.
- Primul `cat > fișier` fără intrare a stat iar 2 minute la stdin (aceeași greșeală ca la rularea 08); scriu fișierele numai cu heredoc.
- Rularea tuturor suitelor pe 2 nuclee ia peste 10 minute; le rulez în fundal și verific la final.

**Test:** `tests/test_stiri_09.py` (4 verificări: 10 titluri despre acțiunile fără „X” se leagă; 15 comunicate/omonime nu se leagă; 9 titluri corecte rămân legate; Yahoo: cererile noi după cele vechi, neschimbate, Seulul separat, fără SOXL/SOXS). Pică pe codul vechi („Stifel cuts Micron price target…” → nimic). Toate cele 49 de suite trec cu cp1252 (inclusiv test_ai_18 și test_radar_03, instalate între timp: [AI]/[RADAR] 66c5e9e9f505, 16:49). Încărcat la 17:20.

**Pentru rularea următoare (în ordinea valorii):**
1. **U6 (P-URGENT, PLAN_CERCETARE): ce a mișcat piața** — pentru fiecare mișcare mare (|randament 6 h| > 2σ), știrile din jurul ei (înainte/după, pe poveste), cu ponderea mișcărilor explicate de o știre; acoperirea de azi (acțiunile fără „X”) ajută direct.
2. Pe calculator: cele 3 cereri Yahoo noi (`surse_stiri`: reușite, itemi; mai ales .KS), piețe cu știre în 24 h (63 → ≥ 70?), precizia pe 30 de legături noi.
3. Surse pentru monedele fără știri (SUI, TAO, INJ, QNT, BCH, ONDO, HBAR) și pentru XAG (argint, 2,1 mil. USD/24 h, 0 știri): fluxuri pe etichetă/monedă și de mărfuri, verificate de pe internet.


## Rularea 10 — 8.12.2026, 17:23

**Rularea 09 verificată:** instalată (a56660e6724b, 17:27; „merge bine” la 17:37). Pe copia de la 17:44: știri/oră 14,88 (17:21, înainte de instalare) → 15,54; piețe cu știre în 24 h 62 → **67**; povești 543, repetări 22,0%; titluri văzute 1.404, legate 55,3%; întârziere mediană 6,3 min (p90 24,5); duplicate 2,4%. Cererile Yahoo noi: **3/3 reușite** (HTTP 200, câte 19 itemi, inclusiv Seulul 005930.KS, 000660.KS). După instalare, 95 de titluri noi, 49 legate, dintre care 28 de acțiunile fără „X” (Micron 10, Samsung 5, AMD 4, SK Hynix 3, Sandisk 3, Marvell 2, Nebius 2). Precizia: primele 30 de titluri legate după instalare **29/30** (greșit: „Marvell … Cable … to Extend Copper Reach” → XCU); pe toate 49: 46/49 (plus „TeraWulf … Backstopped by Google” → GOOGLX, „3,639 Bitcoin moved to Coinbase Institutional” → COINX).

**U6 (P-URGENT): ce a mișcat piața.** Până acum aplicația nu spunea, pentru nicio mișcare mare, ce a cauzat-o: 0 din 175 de mișcări explicate.

Studiul (copia de la 17:21, ultimele 72 h, 85 de piețe cu volum ≥ 100k USD, 93 excluse fără volum):
- mișcare mare = |randament pe 6 h| > 2σ, σ din randamentele orare din cele 30 de zile DINAINTEA ferestrei × √6; ferestrele suprapuse pe aceeași piață și în același sens = o singură mișcare (vârful |z|);
- partea comună = β (14 zile dinainte) × mișcarea liderului (BTC pentru crypto, SPYX pentru acțiuni), ca la engine.leaders();
- știrile pieței pe poveste (stiri_poveste), după ora la care aplicația le avea: înainte (până la 6 h), în timpul, după (6 h);
- controlul potrivit: aceleași piețe, ferestrele liniștite (|z| < 1) la cel mult ±12 h de mișcare (aceeași acoperire a surselor).

Cifrele (72 h): **175 de mișcări** (105 sus, 70 jos): **48,0% piața comună**, **37,1% fără nicio știre**, 9,7% știre-eveniment, 5,1% doar comentarii. Cu o știre a pieței înainte sau în timpul mișcării: 14,3%, față de **19,1%** în orele liniștite ale acelorași piețe; numai înainte de start: 7,4%. Tonul știrilor a avut semnul mișcării în 72% din 18 cazuri (numai știrile de dinainte: 64% din 11). Pe perioada cu surse live (33 h): 37 de mișcări, 43% fără știre, 32% știre, 19% doar comentarii, 5% piața comună; cu știre 37,8% față de 52,6% în control.

Concluzia: știrile legate de o piață **nu anunță** mișcările mari (nu sunt mai dese înainte de ele decât în orele liniștite); mișcările mari vin din piața comună (BTC) sau din monede fără nicio știre în fluxurile noastre. Cele fără știre (72 h): ALGO ×4, ARC ×4, MUBARAK ×4, APE ×3, MSTRX ×3, STRK ×3, XPL ×3, ZK ×3, ARB, BCH, HBAR, INJ ×2; plus MOVR −23,7% (8.12, 11:00–17:00), RIVER +21,7%, ZK, KAS.

**Schimbarea (gata și testată, NEÎNCĂRCATĂ: sarcinile au fost oprite la 15:40 UTC, vezi STARE_LA_PAUZA.md; fișierele în `stiri_gata\rularea10\`, cu `aplica.py`): `pariuai/stiri_miscari.py` + `/api/miscari` + secțiunea „Ce a mișcat piața” în panou.**
- pentru fiecare mișcare din ultimele 72 h: mișcarea și σ, partea din lider × β și partea proprie, explicația („piața comună” > „știre” > „doar comentarii” > „fără știre”), primele știri (înainte · în timpul · după, eveniment sau comentariu, cu legătura), știrile liderului la mișcările comune;
- rezumatul: procentul pe explicație, cu știre față de control, acordul tonului, piețele cu mișcări fără nicio știre (unde lipsesc sursele);
- „comentariu” = titlul nu anunță un eveniment: analiză, predicție, întrebare, listă („3 Altcoins to Watch”), rezumatul zilei, opinia („CZ Says Bitcoin Bottom Is Close”). Pe cele 765 de știri din 6–8.12: ~21% comentarii; eșantion 40 clasate comentariu: 37 corecte; 60 clasate eveniment: 52 corecte;
- calcul 0,7 s pe copie, cache 5 min; numai citire, fără informații din viitor (σ și β numai din trecut; testat: raportul cerut mai devreme dă aceleași σ).
- Fișiere de atins din alt culoar (de notat în AUDIT la încărcare): `web.py` (+7 rânduri, ruta `/api/miscari`), `static/index.html` (secțiunea nouă după cardul de știri, `loadMv` la 5 min). Verificat în browser fără ecran la 1366 și 390 px: 0 erori JS; derularea orizontală la 390 px există și fără secțiune (449 px).

**Verificarea manuală (37 de explicații, perioada cu surse live): 33/37 corecte.** Verdictul „știre”: 8/12 (greșite: COINX ← „Smarter Web … Repay Coinbase Loan”, legare greșită cunoscută; ZEC ← „Zcash sets a 48-hour target for its post-quantum testnet”; HYPE ← „Hyperliquid TSLA perp drops 9%”; BTC ← o opinie Saylor). Fără clasa „comentariu” (prima variantă): „știre” 14, corecte 8 (57%); cu ea: 12, corecte 8 (67%); cele 2 „STRK” („3 Altcoins to Watch”, „Could an AI Take Satoshi’s Bitcoin?”) trec la „doar comentarii”.

**Încercări / ce am învățat:**
- Primul control (ferestre liniștite din toată perioada) dădea 24,7%: compara mișcările din 5–6.12 (surse rare) cu ore din 7–8.12 (surse dese). Controlul potrivit (aceeași piață, ±12 h) dă 19,1%; și așa, controlul e umflat de comentariile de după mișcare care cad în orele liniștite următoare.
- Prima ordine a explicațiilor punea „știre” înaintea pieței comune: ETH −7,4% (BTC × β = −4,2%) era „explicat” de „BTC, ETH, or XRP: We Asked AI…”. Acum piața comună e prima (cel puțin jumătate din mișcare), știrea pe locul doi.
- „outlook” scos din comentarii: „Taiwan stocks slide as Nvidia reviews shipments, AI outlook weakens” e un eveniment.
- `DataFrame.stack` diferă între pandas 2 și 3; am construit tabelul ferestrelor direct din matrice (aceeași ordine în ambele versiuni).
- În timpul rulării: [CONT] 882a290b8f61 s-a instalat (17:48; schimbase și `index.html`, pe care nu-l re-citisem: test_cont_04 a picat la mine peste `index.html` vechi → am refăcut schimbarea peste versiunea nouă); apoi [RADAR]/[AI] df3a8cf8fcb6 (web.py, index.html, engine.py, risk.py) a fost detectată la 18:00 și **respinsă** la 18:07 (test_radar_05 cere pachetul httpx, care lipsește pe calculator), deci fișierele au revenit. Am refăcut schimbarea a treia oară, peste versiunea de atunci (882a290b8f61), și am rulat din nou toate suitele. Între timp [RADAR] a revenit (a3135e76956c instalată la 18:18, c5234ed8b843 detectată la 18:18). Lecție: înainte de încărcare, listez și `static\` și `tests\`, nu doar `pariuai\`.

**Test:** `tests/test_stiri_10.py` (5 verificări: explicațiile pe o piață sintetică — eveniment, piața comună cu β ≈ 1, știre în timpul, doar comentarii, fără știre; suprapunerile = o mișcare; fără informații din viitor; comentariu/eveniment pe 13 titluri reale; ruta și secțiunea din panou). Pică pe codul vechi (nu există `stiri_miscari`). Toate cele 51 de suite trec cu cp1252, peste versiunea 882a290b8f61 (inclusiv test_cont_04), cu fișierele din `stiri_gata`.

**De ce nu am încărcat:** la 16:21 UTC, cu testele aproape gata, am găsit STARE_LA_PAUZA.md: Cosmin a oprit cele 5 sarcini la 15:40 UTC (lipsă de credite, ~2 zile), „nimic nu mai modifică codul”; sarcina [ȘTIRI] apare dezactivată. Rularea pornise la 15:23 UTC, înainte de pauză. Nu am încărcat cod; am salvat pachetul gata în `stiri_gata\rularea10\` (ca `lab_gata\`), verificat: `aplica.py` dă exact fișierele testate peste 882a290b8f61 și se aplică și peste versiunea [RADAR] c5234ed8b843 aflată atunci în probă. U6 rămâne nebifat în PLAN_CERCETARE.md până la instalare.

**Pentru rularea următoare (în ordinea valorii):**
1. La reluare: `python stiri_gata\rularea10\aplica.py` (sau încărcarea obișnuită a acelorași fișiere), toate testele; apoi pe calculator `/api/miscari` (timpul de calcul, fără erori), secțiunea în panou; cifrele U6 pe 72 h (fără știre 37,1% → ?); bifez U6.
2. Surse pentru monedele cu mișcări fără nicio știre (ALGO, ARC, MUBARAK, APE, STRK, XPL, ZK, MOVR, RIVER): anunțurile de listare ale burselor (Binance, Upbit, Bithumb). Căutat azi: pe forumul Binance, `bapi/composite/v1/public/cms/article/list/query` e descris ca „not public”, deci nu-l folosim; de găsit fluxuri oficiale (RSS, API documentat). Ținta: procentul „fără știre” din U6.
3. Legări greșite noi: produsul „Copper Reach” → XCU, „Backstopped by Google”, „moved to Coinbase Institutional”, Coinbase ca creditor.


## Rularea 11 — 9.12.2026, 18:23

**Rularea 10 verificată:** neîncărcată (pauza din 8.12). Pachetul U6 din `stiri_gata\rularea10\` se aplică fără conflict peste versiunea de acum (310ba80e1eca; `web.py` și `index.html` sunt neschimbate din 8.12). Pe el trec toate cele 56 de suite cu cp1252, inclusiv cu R1 21e4d04b61c0 (sesiunea principală). Pe codul de după revenirea de la 18:30 trec 55/55.

**Măsurătoarea de bază** (copia de la 18:24; între paranteze, rularea 10):
- știri citite live în 24 h: 562, adică 23,4/oră (15,5). Cifra include ~177 de știri citite la repornire (17:59–18:00), publicate în timpul opririi;
- piețe cu știre în 24 h: 67 (67);
- titluri văzute: 1.626, legate 47,0% (55,3%). Investing.com aduce 520 de titluri, din care doar 16% legate (macro și general);
- întârzierea mediană: 12,2 min (6,3), p90 39,6 (24,5); urcată de citirile de la repornire;
- duplicate 2,1% (2,4%); povești 584, repetări 29,4% (22,0%);
- surse: 33/33 de cereri reușite la ultima trecere, inclusiv Yahoo pe acțiunile fără „X” și Seul.
- **Oprire:** aplicația nu a citit nimic 9.12 între ~10:00 și 17:59 (0 știri între 11:00 și 17:00, `inregistrari` fără rânduri între 09:00 și 17:00). Supraveghetorul a pornit din nou la 17:59.

**U6 pe datele de acum** (72 h până la 9.12 18:00; 86 de piețe cu volum ≥ 100k USD). Nu e același set ca la rularea 10, deci nu compar cifrele ca îmbunătățire:
- 70 de mișcări peste 2σ (46 sus, 24 jos);
- explicația: fără știre 47,1%, știre 28,6%, piața comună 14,3%, doar comentarii 10,0%;
- cu o știre înainte sau în timpul mișcării: 34,3%, față de 42,3% în orele liniștite ale acelorași piețe (−8,0 pp). Concluzia de ieri rămâne: știrile legate de piață nu anunță mișcările mari;
- tonul a avut semnul mișcării în 73,7% din 19 cazuri; numai știrile de dinainte: 64,3% din 14;
- pe 24 h: 22 de mișcări, 50% fără știre (afectat de oprire);
- cea mai mare: **IOTX +136% (9.12 13:00→17:00, z = 33), fără nicio știre**. În `stiri_vazute`, pe toată memoria: 0 titluri cu „IoTeX”, „Moonriver”, „Mubarak”; câte 1 cu „Kaspa” și „ApeCoin”. Alias-urile există (IOTX „iotex”), deci e o problemă de surse, nu de legare.

**Corectura (în pachet):** partea din lider și partea proprie trec în % simplu, ca mișcarea: (1 + mișcare) = (1 + comună) × (1 + proprie). Clasarea rămâne pe log, deci explicațiile nu se schimbă. Înainte, părțile erau în log și la mișcările mari nu dădeau totalul. IOTX: +2,5% / +83,4% față de +136,2% → acum +2,5% / +130,3% (1,025 × 2,303 = 2,362). Verificarea nouă din `test_stiri_10` pică pe pachetul rulării 10 (CCC: −0,03% / +13,02% față de +13,86%) și trece pe cel nou.
- Panoul, în browser fără ecran, cu raportul real: 70 de rânduri, 0 erori JS; fără derulare orizontală la 1366 px; la 390 px, 449 px ca înainte (exista și fără secțiune).

**Studiu pentru R7 (știrile ca intrare a rețelei):** pentru fiecare piață și oră cu o poveste în (T−6 h, T]: tonul primului articol din fiecare poveste, însumat, față de randamentul pe următoarele 6 h. Fără număr de știri ca intrare. Date 29.11–9.12: 1.485 de piețe×ore cu ton ≠ 0, pe 71 de piețe.
- direcția nimerită 47,7%, față de 47,1% cât a urcat piața în aceleași momente;
- IC Spearman +0,019; rezidual față de BTC +0,023;
- numai evenimentele (fără comentarii): IC +0,035, rezidual +0,001;
- pe semn, +19 pb brut. Asta înainte de costuri (~20–30 pb dus-întors), cu ferestre suprapuse;
- IC pe zile: între −0,31 și +0,14 (instabil).
- Concluzia: tonul singur nu e semnal. Pentru rețea dau tonul, categoria, „evenimentul” față de comentariu și orele de la ultima poveste (cu first_seen), iar rețeaua le testează pe date nevăzute. R7 rămâne nebifat.

**Incidentul: două supraveghetoare** (găsit la 18:25; găsit și de [LAB] la 18:37):
- „Pornit” la 17:59:38 și la 18:01:41. Al doilea pornea aplicația din 30 în 30 de secunde, iar ea ieșea cu codul 3;
- am verificat în cloud: uvicorn 0.54 iese cu codul 3 când portul e ocupat;
- la 18:30:04, al doilea a respins R1 (21e4d04b61c0, instalat de primul la 18:24:47) și a revenit la 310ba80e1eca, ștergând `test_ai_21.py`;
- Cosmin a fost anunțat pe telefon la 18:29 și 18:31. La 18:37:44 au reapărut `engine.py`, `neuronal.py`, `test_ai_21.py` și un `run.py` care nu mai pornește a doua oară (`_deja_pornita`). Al doilea supraveghetor nu a mai scris nimic la 18:46:22, când i se termina pauza de 15 minute. Probabil fereastra lui a fost închisă (de confirmat la rularea următoare: fără „cod 3”).

**Încercări / ce am învățat:**
- În studiul R7, coloana `T` a tabelului s-a ciocnit cu `DataFrame.T` (transpusa), deci „ore distincte” a ieșit greșit. Cifrele de IC și nimerire nu sunt afectate; data viitoare nu dau unei coloane numele `T`.
- GDELT DOC 2.0 prin WebFetch: „client_error”, deci n-am putut verifica de aici dacă GDELT avea știri IoTeX. Pe calculator, aplicația ajunge deja la api.gdeltproject.org (arhiva din `backfill_gdelt`).
- Anunțurile Binance și Upbit nu au un flux public documentat (căutat azi), deci nu le folosim.

**De ce nu am încărcat:** după garda de 15 minute (18:33–18:48) era tot ocupat: R1 reîncărcat (2dd3be5668c4) era detectat la 18:38:55, iar 310ba80e1eca era în probă până la 18:48. La 18:30, al doilea supraveghetor ar fi anulat orice cod nou. Pachetul e în `stiri_gata\rularea11\` (`aplica.py`, verificat: dă exact fișierele testate).

**Pentru rularea următoare (în ordinea valorii):**
1. Dacă în `supraveghetor.json` nu apare „cod 3” timp de 15 minute (un singur supraveghetor): încarc `stiri_gata\rularea11\`, rulez toate testele, apoi pe calculator `/api/miscari` (timpul, fără erori) și secțiunea din panou. Bifez U6.
2. Surse pentru mișcările fără știre (IOTX, MOVR, MUBARAK, APE, KAS, ALGO, STRK): la o mișcare > 2σ fără știre, o căutare GDELT DOC 2.0 după numele monedei (gratuit, fără cheie). first_seen = ora citirii. Ținta: procentul „fără știre” din U6 (47,1%).
3. R7: `stiri_intrari.py`, cu intrările pe piață și oră (ton, categorie, eveniment sau comentariu, ore de la ultima poveste, first_seen), fără număr de știri. Rețeaua le citește când R1 e bifat.
4. Legările greșite rămase: „Copper Reach” → XCU, „Backstopped by Google”, „moved to Coinbase Institutional”, Coinbase ca creditor.


## Rularea 12 — 9.12.2026, 19:23 (ÎN CURS la 20:10: testele din cloud rulează încă)

Gata, netrimis încă: pachetul U6 din `stiri_gata\rularea11\` + legarea, runda 5 (13 legături greșite scoase din 4.386 de titluri, 0 corecte pierdute; test `tests/test_stiri_11.py`). Se încarcă după ce trec toate suitele în cloud (pe 2 nuclee, test_ai_03 singur a luat 18 minute). Rularea 13: dacă la pornire `pariuai\stiri_miscari.py` nu există pe calculator și această notă nu a fost înlocuită de intrarea completă a rulării 12, verifică întâi `date\supraveghetor.json` (o încărcare [ȘTIRI] poate fi în probă) și nu încărca același pachet a doua oară.


## Rularea 13 — 9.12.2026, 20:23 (ÎN CURS la 21:05: testele din cloud rulează încă)

Rularea 12 n-a încărcat nimic: la 21:05 nu există `stiri_miscari.py` și nu apare nicio actualizare [ȘTIRI] în `supraveghetor.json`. Rularea 13 are gata o schimbare separată, care nu atinge fișierele pachetului U6: `pariuai/stiri_disponibil.py` (nou), `pariuai/news.py` și `tests/test_stiri_12.py`. Arhiva de știri intră la antrenare la ora reală a sursei, nu la publicare + 15 min. Se încarcă după ce trec toate suitele. Rularea 14: dacă această notă nu a fost înlocuită de intrarea completă a rulării 13, verifică întâi `date\supraveghetor.json` și dacă `stiri_disponibil.py` există pe calculator. Pachetul U6 (`stiri_gata\rularea11\`) poate fi încărcat de rularea 14, peste `news.py` nou (nu se suprapun).


## Rularea 14 — 10.12.2026, 06:23

**Rulările 12 și 13 verificate:** n-au încărcat nimic. Pe calculator nu există `stiri_miscari.py`, `stiri_disponibil.py`, `test_stiri_10/11/12.py`, iar în `supraveghetor.json` nu apare nicio actualizare [ȘTIRI]. Ultimul eveniment e „6b2003b27f6d merge bine” (9.12, 21:18). Cauza: în cloud, suitele au mers mai încet decât durata sarcinii (test_ai_03 și test_ai_04 iau 15+ minute fiecare pe 2 nuclee), iar sesiunile s-au terminat înainte de încărcare. Pachetele lor (legarea runda 5, `stiri_disponibil`) au rămas numai în cloud, deci s-au pierdut; le refac pe rând. Din 9.12, 21:12 până la 10.12, 06:23 niciun culoar n-a mai scris nimic, dar aplicația a mers (jurnalul ei are intrări la 06:24).
Lecția: pornesc toate testele în fundal imediat după aplicarea schimbării (cauza lentorii, mai jos).

**Măsurătoarea de bază** (copia de la 06:24; între paranteze, rularea 11):
- știri citite live în 24 h: 588, adică 24,5/oră (23,4);
- piețe cu știre în 24 h: **69** (67);
- titluri văzute 1.647, legate 49,6% (47,0%); Investing.com 473 de titluri, 18% legate; Yahoo 514, 69% legate;
- întârzierea mediană 9,7 min (12,2), p90 39,0 (39,6);
- duplicate 2,0% (2,1%); povești 619, repetări 30,5% (29,4%);
- surse: toate cererile reușesc (24 de fluxuri + Yahoo pe simbol);
- 30 de legături aleatoare din 24 h, verificate manual: **26/30**. Greșite: „Nokia and SK Telecom collaborate … using NVIDIA technology” → NVDAX (comunicat, „using NVIDIA technology” lipsește din excluderi), „Nvidia News Has Investors Looking At 3 Taiwan AI Infrastructure Stocks” → NVDAX; discutabile: „Crypto stocks rally as Google report eases quantum computing fears” și „Google Study: 13 Quantum Computers Can Crack Bitcoin” → GOOGLX (Google e doar sursa studiului).

**Schimbarea: U6 „Ce a mișcat piața” (pachetul din `stiri_gata\rularea11\`, gata din 8–9.12, neîncărcat până acum).** `pariuai/stiri_miscari.py` (nou), ruta `/api/miscari` în `web.py` (+8 rânduri), secțiunea „Ce a mișcat piața” în `static/index.html` (după cardul de știri, `loadMv` la 5 min), `tests/test_stiri_10.py`. Aplicat cu `aplica.py` peste versiunea de acum (6b2003b27f6d); ancorele din `web.py` și `index.html` există o singură dată. JS-ul panoului trece `node --check`.

**Cifrele U6 pe datele de acum** (72 h până la 10.12, 05:00; 89 de piețe cu volum ≥ 100k USD, 89 excluse fără volum; calcul 0,76 s):
- 66 de mișcări peste 2σ pe 6 h (38 sus, 28 jos). Înainte de schimbare aplicația nu explica niciuna (0/66); acum fiecare are explicația ei;
- fără știre 39,4% (47,1% la rularea 11, alt set), știre 37,9%, doar comentarii 13,6%, piața comună 9,1%;
- cu o știre a pieței înainte sau în timpul mișcării: 45,5%, față de 52,5% în orele liniștite ale acelorași piețe (−7,0 pp). Pe 24 h: 53,8% față de 51,5% (+2,3 pp; 26 de mișcări, prea puține);
- tonul a avut semnul mișcării în 78,3% din 23 de cazuri; numai știrile de dinainte: 68,4% din 19;
- cea mai mare rămâne IOTX +136% (z = 33), fără știre. Piețele cu mișcări fără nicio știre: MOVR ×5, APE ×4, MUBARAK ×3, IOTX ×2, KAS ×2, NATGAS, FET, MON, PORTAL, RIVER, BRENTOIL, MSTRX.

**Studiu: sursă sau legare?** În toate cele 4.294 de titluri văzute de la pornire: „IoTeX” 0, „Moonriver” 0, „Mubarak” 0, „Monad” 0, „natural gas” 0; „ApeCoin” 1, „Kaspa” 1, „Fetch.ai” 1. Deci aceste mișcări nu au știre pentru că fluxurile noastre nu scriu despre ele. Nu e o problemă de legare. Gazul natural (NATGAS) nu are nicio sursă.

**Încărcarea:** garda liberă (nicio actualizare în probă; ultimul eveniment 9.12, 21:18). La 06:53, `stiri_miscari.py`, `test_stiri_10.py` și `web.py` au intrat, dar `index.html` a fost respins pentru mtime: [RADAR] îl scrisese cu 20 de secunde înainte (generațiile în timp, `radar_generatii.py`, `test_radar_08.py`). Am reaplicat secțiunea peste versiunea lui (ancorele există o dată; JS trece `node --check`) și l-am scris la 06:53:53. Supraveghetorul a detectat codul comun la 06:54:29 (51d0caf18334). Pe codul comun ([RADAR] + [ȘTIRI]) trec toate cele **66 de suite** cu cp1252.

**Testele lente din cloud: cauza găsită.** LightGBM pornește câte un fir OpenMP pe fiecare nucleu. Cu 2 teste în paralel pe 2 nuclee sunt 4 fire care se așteaptă activ (spin), deci test_ai_06 a mers peste 15 minute. Cu `OMP_WAIT_POLICY=PASSIVE GOMP_SPINCOUNT=0` (numai variabile de mediu, codul rămâne neschimbat):
- test_ai_03: 470 s → **18 s**;
- test_ai_04: 458 s → **11 s**;
- test_ai_06: peste 900 s → **13 s**;
- toate cele 66 de suite: ~3,5 minute, față de 30+.
Asta explică de ce rulările 12 și 13 n-au apucat să încarce. Scriptul: `ls tests/test_*.py | xargs -P 2 …` cu `OMP_WAIT_POLICY=PASSIVE GOMP_SPINCOUNT=0 PYTHONIOENCODING=cp1252`. Notat și în AUDIT, pentru toate culoarele.

**Test:** `tests/test_stiri_10.py` (5 verificări: explicațiile pe o piață sintetică, suprapunerile, fără informații din viitor, comentariu/eveniment pe 13 titluri reale, ruta și secțiunea din panou, unitățile în % simplu). Pică pe codul vechi (`ImportError: stiri_miscari`), trece pe cel nou.

**Pentru rularea următoare (în ordinea valorii):**
1. Verific instalarea U6 pe calculator (51d0caf18334). Dacă a mers, bifez U6 în PLAN_CERCETARE.md cu cifra: 66 de mișcări explicate în 72 h; fără știre 39,4%.
2. Surse pentru mișcările fără știre. Pe NATGAS, XAG și mărfuri: Yahoo pe simbolurile futures (NG=F, SI=F, HG=F, CL=F). Din cloud nu se poate verifica (robots), deci se verifică pe calculator, prin `surse_stiri`. Pe monede (IOTX, MOVR, APE, MUBARAK, KAS): o căutare GDELT DOC 2.0 după nume, la o mișcare > 2σ fără știre. Ținta: procentul „fără știre” din U6 (39,4%).
3. Legarea, runda 5 (refăcută, pierdută la rularea 12): „using NVIDIA technology”, „Nvidia News Has Investors Looking At …”, Google ca sursă a unui studiu, „Copper Reach” → XCU, „Backstopped by Google”, „moved to Coinbase Institutional”.
4. `stiri_disponibil` (refăcut, pierdut la rularea 13): arhiva intră la antrenare la ora reală a sursei.

**Verificarea (pasul 6):** 51d0caf18334 ([RADAR] + [ȘTIRI]) instalată la 07:02:51, „merge bine” la 07:12:54. Jurnalul aplicației, după repornire: 195 de piețe, știri noi citite (07:02, 07:07, 07:13), 0 erori. U6 bifat în PLAN_CERCETARE.md.


## Rularea 15 — 10.12.2026, 07:23

**Rularea 14 verificată:** 51d0caf18334 ([RADAR] + [ȘTIRI], U6) „merge bine” la 07:12:54. După ea: [LAB] 492d296ec112 (bună la 07:33:41) și [AI] b304543abb26 (detectat la 07:34:27). U6 rămâne instalat.

**Măsurătoarea de bază** (copia de la 07:23; între paranteze, rularea 14):
- știri citite live în 24 h: 593, adică 24,7/oră (24,5);
- piețe cu știre în 24 h: **69** (69);
- titluri văzute 1.655, legate 49,7% (49,6%);
- întârzierea mediană 9,7 min (9,7), p90 38,7 (39,0);
- duplicate 1,9% (2,0%); povești 620, repetări 30,5% (30,5%);
- surse: toate cererile reușesc.

**Studiu: unde lipsesc știrile** (ultima înregistrare din `inregistrari`; 195 de piețe fără contractele cu scadență):
- 97 de piețe cu volum ≥ 100k USD în 24 h. Fără nicio știre în 24 h: **27**; în 72 h: 22;
- cele mai mari: **TAO 959 mil. USD/24 h, 0 știri în 72 h**; QNT 152 mil.; BCH 116 mil.; SOXL/SOXS (necitite intenționat); YFI, EWY, DASH (fără alias), INJ, DOT, RIVER, ETC, COMP, ICP, RENDER, NATGAS, RAY, TRUMP, ZRO, FIL, ATOM, ZEN, ALGO, CRV, VIRTUAL, FET, TIA;
- în toate cele 4.331 de titluri văzute din 8.12: „Bittensor” 0, „Bitcoin Cash” 0, „IoTeX” 0, „Moonriver” 0, „Celestia” 0, „Filecoin” 0, „LayerZero” 0, „Raydium” 0, „Internet Computer” 0, „Ethereum Classic” 0; „Injective” 1, „Polkadot” 1, „Fetch.ai” 1. Fluxurile RSS dau ultimele ~40 de titluri ale fiecărei publicații, aproape numai despre BTC/ETH/SOL/XRP. Deci lipsesc sursele, nu legarea.
- Google News RSS respins: robots.txt nu permite citirea automată (verificat azi). GDELT DOC 2.0 e făcut pentru citire automată, gratuit, fără cheie; aplicația l-a folosit deja pe 6.12 pentru arhiva de 90 de zile (1.321 de știri legate, din 220 de domenii), deci merge de pe calculator.

**Schimbarea: căutarea GDELT după numele monedelor** (`pariuai/stiri_gdelt.py` nou; `stiri_surse.py`: cheia și parsarea GDELT, `Cititor.in_curs`; `news.py`: un rând în `fetch_rss` și `Rotatie` în constructor):
- 116 monede, în 20 de grupuri de cel mult 8 nume, de ex. `(superverse OR sushiswap OR "synapse protocol" OR "maple finance" OR bittensor OR celestia OR "alien worlds" OR tellor) sourcelang:english`;
- câte o cerere la cel mult ~2 minute (la fiecare colectare, la 120 s), niciodată două cereri GDELT deodată. Un grup revine la ~40 de minute, iar fereastra e de 2 h, deci nu se pierde nimic între treceri. Se cer cele mai noi 75 de articole;
- nu se caută: BTC/ETH/SOL/XRP/USDT/USDC (acoperite de fluxuri), acțiuni, indici, mărfuri, valute. Se scot numele care sunt cuvinte obișnuite: avalanche, centrifuge, wormhole, yearn, ripple, ether, socios, virtuals, cronos, polygon, matic, tether, vitalik, saylor, kaito, elrond. Se scot și cuvintele de 4 litere sau cele cu punct (aave, tron, fetch.ai…), ca grupul să nu fie respins;
- se sar articolele din cele 25 de publicații pe care le citim deja direct (CoinDesk, Cointelegraph, Yahoo…), ca știrile să nu intre de două ori;
- ora articolului = `seendate` (când l-a văzut GDELT, tăiată la „acum”); first_seen = ora citirii. Prima citire a fiecărui grup după pornire intră ca arhivă (+15 min), ca la toate sursele. Legarea e aceeași ca la RSS (numai din titlu);
- sursa știrii: „GDELT <domeniu>”. Fiecare grup are rândul lui în `surse_stiri` (cheia „GDELT (…)”), deci se vede pe calculator ce grup merge și ce eroare dă (de ex. mesajul GDELT de pauză între cereri);
- titlurile GDELT se curăță de spațiile din jurul semnelor („( NASDAQ : CVLT )”, „$1 . 44”, „U . S .”): 737 din cele 1.321 de titluri GDELT din memorie se schimbă. Legăturile pe aceleași titluri: 0 schimbate (excluderea „(NASDAQ: X)” accepta deja spațiile), deci curățarea e numai pentru citire.

**Ce n-am putut verifica din cloud:** api.gdeltproject.org e blocat de proxy (403), iar WebFetch dă „client_error”. Răspunsul real și precizia legării pe titlurile GDELT se măsoară pe calculator. „Înainte” = 0 știri GDELT live, 69 de piețe cu știre în 24 h, 27/97 de piețe cu volum fără știre.

**Test:** `tests/test_stiri_11.py` (5 verificări: grupurile, rotația, răspunsul JSON cu ora tăiată și publicațiile sărite, NewsBrain cu un grup pe ciclu și TAO legat, curățarea titlurilor). Pică pe codul vechi (`ImportError: stiri_gdelt`), trece pe cel nou. Toate cele 69 de suite trec cu cp1252 (~4 min în cloud). `test_ai_24` ([AI], venit între timp) trece și el peste codul meu.

**Încărcarea:** garda: [AI] b304543abb26 detectat la 07:34:27, în probă până la 07:53:15; „merge bine” la 07:53:18. Am reverificat `news.py` și `stiri_surse.py` (neschimbate de alte culoare) și am încărcat la 07:54 cele 4 fișiere: `stiri_gdelt.py`, `test_stiri_11.py`, `stiri_surse.py`, `news.py`.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator: în `surse_stiri`, rândurile „GDELT (…)” (cereri, reușite, eroare). În `news` și `stiri_vazute`, sursele „GDELT %”: titluri pe oră, procentul legat, întârzierea și piețele noi cu știre în 24 h (față de 69 și 27/97 de acum). Verificare manuală pe 30 de legături GDELT. Dacă GDELT răspunde cu mesajul de pauză între cereri, PAS_S trece de la 110 la 240 s. Dacă un grup e respins pentru un cuvânt, scot cuvântul.
2. Dacă legarea pe titlurile GDELT e sub 90% corectă, adaug excluderi numai pentru sursele GDELT.
3. Mărfurile (NATGAS, XAG, BRENTOIL): Yahoo pe simbolurile futures (NG=F, SI=F, BZ=F), verificate pe calculator prin `surse_stiri`.
4. Legarea, runda 5 („using NVIDIA technology”, „Nvidia News Has Investors Looking At …”, Google ca sursă a unui studiu, „Copper Reach” → XCU).
5. DASH, MUBARAK, GRASS, ORDI, TURBO n-au alias-uri; AAVE, PEPE, ONDO, JUP, SUI au doar nume scurte sau cu majusculă și nu se caută încă în GDELT.

**Verificarea (pasul 6):** codul meu a fost instalat la 08:03:37 în 51558f6712a4 (împreună cu `broker.py` de la [CONT]). La 08:13:39 a intrat peste el [RADAR] 2e80c04daef9, care conține și codul meu și e în probă până la 08:23:39. Aplicația merge: jurnalul ei are știri noi, tranzacții de învățare și prețurile la minut după repornire. **GDELT însă nu a adus nimic:** toate cele 6 cereri (08:03–08:13, câte un grup la 2 minute, cum trebuia) au căzut cu `ReadTimeout … read timeout=5` după 6–7 s. Deci 0 titluri GDELT în `stiri_vazute`. Cauza: cererea GDELT folosea limita fluxurilor RSS, (5, 10) s, iar mesajul arată că a căzut încă la conectarea TLS. Arhiva GDELT a mers pe 6.12 cu 30 s.
**Reparația (gata, neîncărcată):** GDELT primește limita lui, (20, 45) s; celelalte surse rămân la (5, 10). O cerere durează astfel cel mult 65 s, sub cele 120 s dintre colectări, iar bucla principală nu așteaptă. Test nou `test_stiri_12.py`: pică pe codul de la 07:54 și trece pe cel nou; toate cele 71 de suite trec cu cp1252. N-am încărcat-o, pentru că garda era ocupată (2e80c04daef9 în probă până la 08:23:39, adică până la începutul rulării 16). Pachetul e în `stiri_gata\rularea15\` (CITESTE.txt).
**Rularea 16, primul pas:** dacă `pariuai\stiri_gdelt.py` de pe calculator nu are `TIMEOUT`, copiez `stiri_gata\rularea15\` (stiri_surse.py, stiri_gdelt.py, tests\test_stiri_12.py) după gardă, apoi măsor pe `surse_stiri` (rândurile „GDELT (…)”).
Lecția: o sursă nouă care nu se poate încerca din cloud primește de la început limita de timp a celui mai lent drum care a mers deja pe calculator (aici, arhiva: 30 s).


## Rularea 16 — 10.12.2026, 08:23

**Rularea 15 verificată:** codul GDELT a fost instalat (51558f6712a4, apoi 2e80c04daef9, „merge bine” la 08:23:42), dar GDELT a adus **0 titluri**. În `surse_stiri` sunt 6 grupuri GDELT, fiecare cu 1 cerere și 0 reușite: `ReadTimeout … (read timeout=5)` după 6,0–6,8 s. Reparația din `stiri_gata\rularea15\` nu era încă pe calculator (`stiri_gdelt.py` fără `TIMEOUT`), deci am încărcat-o acum.

**Măsurătoarea de bază** (copia de la 08:24; între paranteze, rularea 15):
- știri citite live în 24 h: 591, adică 24,6/oră (24,7);
- piețe cu știre în 24 h: **69** (69);
- titluri văzute 1.651, legate 49,8% (49,7%);
- întârzierea mediană 9,3 min (9,7), p90 35,7 (38,7);
- duplicate 1,9% (1,9%); povești 618, repetări 30,7% (30,5%);
- surse: GDELT 0/6 (limita de timp). **Decrypt: 0/6 cereri de la repornire** (`ReadTimeout` la 10 s), cu ultimul titlu la 9.12, 23:38. Celelalte surse reușesc;
- 30 de legături aleatoare din 24 h, verificate manual: **25/30**.
  - Greșite: „Boreal Gold to acquire Cameco’s NPI on Manitoba gold claim” → PAXG; „Credo at Barclays tech conference: broadening beyond copper” → XCU; „Nasdaq Takes Stock of a Blockbuster Year for IPOs” → QQQX (bursa, nu indicele).
  - Discutabile: „Google Says 13 Quantum Computers Could Crack a Bitcoin Key” → GOOGLX (Google e doar sursa studiului); „Only half of euro zone workers find AI useful, ECB poll shows” → EUR.

**Schimbarea 1 (reparația, pachetul rulării 15):** cererile GDELT au limita lor de timp, (20, 45) s; celelalte surse rămân la (5, 10) s. Fișiere: `stiri_surse.py`, `stiri_gdelt.py`, `tests/test_stiri_12.py`.

**Schimbarea 2: legarea, runda 5** (`stiri_alias.py`, 6 excluderi noi):
- cuprul din cablurile centrelor de date („Copper Reach”, „beyond copper”, „stretch copper”, „copper cables/interconnects”) nu se mai leagă de XCU;
- firmele miniere nu se mai leagă de aur: „<Nume> Gold to acquire/buy/sell…” și rezultatele de foraj „<Nume> Gold Hits 196 g/t”. La fel „Gold tier/sponsor/level”;
- comunicatele care folosesc tehnologia NVIDIA nu se mai leagă de NVDAX: „using NVIDIA technology”, „Adopts NVIDIA Alpamayo”, „deploys NVIDIA Nemotron”, „collaborate … with NVIDIA”;
- „Nasdaq London” (bursa) nu se mai leagă de indice.

Cifra, pe aceleași 5.442 de titluri (news + stiri_vazute):
- titluri cu piață: 2.825 → 2.817;
- **21 de legături scoase (11 titluri), toate greșite**; 0 adăugate; 0 corecte pierdute;
- pe eșantionul de 30, 2 din cele 3 greșite dispar: 25 corecte din 30 de legături → 25 din 28 (precizia 83% → 89%).

Neschimbate: „Nasdaq Takes Stock … IPOs” („Stock” se potrivește cu vocabularul indicelui) și Google ca sursă a unui studiu (discutabil).

**Test:** `tests/test_stiri_13.py` verifică două lucruri:
- 11 titluri greșite nu mai sunt legate;
- 13 titluri corecte rămân legate la fel („copper smelter”, „Gold prices…”, „Nvidia says…”, „NDI, NVIDIA Collaborate”, „Nasdaq falls…”, „Oil falls…”).

Pică pe codul vechi (4 titluri NVIDIA/Nasdaq rămân legate) și trece pe cel nou. Pe codul de la 08:24 ([LAB] 100bf560c1e9) trec toate cele 74 de suite cu cp1252.

**Încărcarea:**
- garda: [LAB] 100bf560c1e9 a fost detectat la 08:24:28 și a stat în probă până la 08:44:09; „merge bine” la 08:44:12;
- am reverificat mtime-urile (`stiri_alias.py`, `stiri_surse.py`, `stiri_gdelt.py`, neschimbate) și am încărcat cele 5 fișiere la 08:44:40;
- [AI] a încărcat cu 9 s înainte (`brain.py`, `features.py`, `test_ai_26.py`), deci supraveghetorul le ia împreună. Pe codul comun ([AI] + [LAB] `test_lab_13` + [ȘTIRI]): toate cele **76 de suite** trec cu cp1252. Supraveghetorul a detectat 4007f65949b5 la 08:44:58.

**Pentru rularea următoare (în ordinea valorii):**
1. Pe calculator, în `surse_stiri`, rândurile „GDELT (…)”: au reușit cererile? Dacă da: titluri GDELT pe oră, procentul legat, piețele noi cu știre în 24 h (față de 69 și 27/97) și o verificare manuală pe 30 de legături GDELT. Dacă tot dau `ReadTimeout` la 20 s: încerc o cerere mai mică (maxrecords 75 → 50, timespan 2 h → 1 h) sau http://.
2. Decrypt: niciun titlu din 9.12, 23:38 (`ReadTimeout` la 10 s). Dacă persistă, primește limita surselor lente sau alt URL de flux.
3. „Nasdaq Takes Stock … IPOs” → QQQX; mărfurile (NATGAS, XAG, BRENTOIL) prin Yahoo, pe simbolurile futures.

**Verificarea (pasul 6):** 4007f65949b5 ([AI] + [ȘTIRI]) instalată la 08:55:03, în probă până la 09:05:03. După repornire aplicația merge: 195 de piețe, prețurile la minut (60 de piețe, 0 erori), știri noi, rețeaua în umbră.
- **GDELT răspunde acum** (limita de 20 s ajunge), dar cu **HTTP 429** (prea multe cereri): 2 cereri din 2 (08:55:05 după 14,9 s, 08:57:36 după 10,5 s). Ultimele 8 cereri de dinainte (08:38–08:52, codul vechi) dăduseră `ReadTimeout` la 5 s. Încă 0 titluri GDELT.
- Cauza, căutată pe internet: GDELT limitează la o cerere la 5 secunde, dar limita e comună pentru toți utilizatorii și imprevizibilă. Prima cerere „la rece” primește des 429, iar aceeași cerere repetată după câteva secunde primește 200 (măsurat de alții, apify.com/glitchbound/gdelt-scraper). Noi cerem o dată la 2 minute, deci nu frecvența noastră e problema.
- Decrypt și-a revenit: 2/2 cereri reușite la 08:57.
- **Rularea 17, primul pas:** la 429, cererea GDELT se repetă o singură dată, după 6 s, în aceeași limită de timp (cel mult ~65 s, sub cele 120 s dintre colectări). Apoi măsor în `surse_stiri` procentul de 429 înainte și după.


## Rularea 17 — 10.12.2026, 09:23 (încheiată la 10:52)

**Rularea 16 verificată:** 4007f65949b5 ([AI] + [ȘTIRI]) „merge bine” la 09:05:06; după ea [RADAR] 5bd91e88aef3 „merge bine” la 09:26:43. Codul meu e instalat. **GDELT tot nu aduce nimic:** în `surse_stiri`, toate cele 10 grupuri încercate între 09:03 și 09:23 au primit **HTTP 429**, după 11,7–14,5 s (plus cele 2 de la 08:55 și 08:57). Deci 12 din 12 cereri respinse, 0 titluri GDELT, deși cerem o dată la 2 minute.

**De ce (căutat pe internet):** nu e frecvența noastră. Din octombrie–noiembrie 2026, căutarea GDELT DOC răspunde 429 aproape tuturor, și de pe rețele de acasă:
- 27.07: la 6 s distanță a trecut 1 cerere din 7, la 60 s 3 din 8, la 150 s 0 din 3 (apitube/gdelt-apitube-migration-kit);
- 28.10: „search service still broken”, 429 la cereri la 10 s distanță (krybaby7/gods-eye-view #7);
- 13.11: 4 din 4 cereri la 30 s distanță, toate 429 (gdeltcloud.com);
- 23.11: „every request fails” de pe două rețele (jakeperc/conflict-monitor #24).
Reîncercarea după 6 s, plănuită la rularea 16, nu ar ajuta: la 150 s trece 0%. Am lăsat GDELT cum e (o cerere la 2 minute, nu încurcă nimic) ca să vedem în `surse_stiri` dacă își revine, și am schimbat direcția.

**Măsurătoarea de bază** (copia de la 09:23; între paranteze, rularea 16):
- știri citite live în 24 h: 584, adică 24,3/oră (24,6);
- piețe cu știre în 24 h: **71** (69);
- titluri văzute 1.652, legate 49,5% (49,8%);
- întârzierea mediană 9,5 min (9,3), p90 38,1 (35,7);
- duplicate 2,0% (1,9%); povești 613, repetări 30,6% (30,7%);
- surse: GDELT 0/12 (429). Decrypt 2 reușite din 4 de la repornirea de la 09:16 (`ReadTimeout` la 10 s). Celelalte reușesc;
- piețe cu volum ≥ 100k USD (fără contractele cu scadență): 85. **Fără nicio știre în 24 h: 27** (72 h: 22): TAO 991 mil. USD, QNT, BCH, SOXL/SOXS, LTC, EWY, YFI, DASH, INJ, DOT, RIVER, ETC, TRUMP, COMP, NATGAS, RENDER, RAY, ZRO, FIL, ALGO, ZEN, CRV, VIRTUAL, FET, TIA, PONS.

**Alte surse verificate azi:**
- Cryptopolitan, Finbold, Bitcoin.com News, CoinEdition: ultimele 10–11 titluri, aproape numai BTC/XRP/macro. N-ar acoperi piețele de mai sus;
- Coincu: robots.txt interzice citirea; Blockworks: redirecționare spre alt domeniu, neverificat;
- anunțurile Binance (`/bapi/…`): robots.txt le interzice;
- **Bing News, flux RSS al unei căutări** (`bing.com/news/search?q=…&qft=sortbydate="1"&format=rss`): robots.txt al bing.com nu oprește /news (verificat azi). Răspunde cu RSS 2.0, ~12 articole ordonate după dată, cu `pubDate` și legătura reală în parametrul `url=`.

**Studiu pe 5 căutări Bing de câte 4 nume (20 din cele 27 de piețe fără știre), 10.12 ~07:40 UTC:** 58 de titluri unice, trecute prin legarea aplicației (`tag_symbols`, cu piețele de acum). Fără filtre, 30 s-ar fi legat:
- 11 pagini de cotație („Bittensor Price (TAO - USD)”, „Euro - Bitcoin Cash (EUR - BCH)”, „DOT Price”);
- 11 din publicații pe care le citim deja direct (CoinDesk, Crypto Briefing, Cointelegraph…), deci ar fi intrat de două ori;
- 1 greșită: germana „Deutsche Bank … Ziel 12 Euro” → EUR;
- 7 noi: TRUMP („$1,000 in the TRUMP Meme Coin…”, 24/7 Wall St, acum 21 h), FET („FET falls 28% in 7 days: ASI Alliance…”, ainvest, 19 h), ALGO („ALGO slides around 13.5%…”, tradersunion, 31 h), TIA (Blockchain News, 32 h), INJ (blockweeks, 2 zile), SOL și BTC (nu sunt în grupuri).
Multe titluri nu conțin deloc numele căutat, fiindcă Bing caută și în text (politica Trump, casinouri, Deutsche Bank). După filtrele de mai jos rămân exact cele 5 știri despre TRUMP, FET, ALGO, TIA și INJ, toate legate corect: **precizia 5/5**, față de 18/30 fără filtre.
Estimarea: din aceste 20 de piețe, 2 (TRUMP, FET) ar fi avut o știre în ultimele 24 h, iar 5 în 48 h. Cifra reală se măsoară pe calculator.

**Schimbarea: căutarea Bing News după numele monedelor** (`pariuai/stiri_bing.py` nou; `stiri_surse.py`: parsarea și cheia Bing; `news.py`: `RotatieBing` în constructor și un rând în `fetch_rss`):
- aceleași nume ca la GDELT (`stiri_gdelt.termeni`): 116 monede în **27 de grupuri** de cel mult 6 nume, de ex. `cardano OR algorand OR "my neighbor alice" OR apecoin OR "ape coin" OR aptos`;
- câte o cerere la ~2 minute, niciodată două deodată. Un grup revine la ~54 de minute;
- intră numai titlurile care conțin un nume (orice majuscule) sau tickerul cu majuscule al unei monede din grupul căutat. Merge și în chineză („Visa重磅收录Injective”), dar nu la „Tao of investing” sau „algorithmic”;
- se sar paginile de cotație, publicațiile citite direct (aceeași listă ca la GDELT) și articolele mai vechi de 12 h (Bing le poate arăta abia acum);
- ora articolului = `pubDate` (tăiată la „acum”); first_seen = ora citirii. Prima citire a fiecărui grup după pornire intră ca arhivă (+15 min). Sursa știrii: „Bing <domeniu>”;
- dacă Bing răspunde cu o pagină de verificare în loc de RSS, eroarea apare în `surse_stiri` („Bing: nu e RSS: …”), pe rândul grupului „Bing (…)”.
Nu schimbă nicio decizie, limită sau număr de tranzacții. Știrile noi intră pe drumul obișnuit (ton, categorie, povești, vocea știri).

**Test:** `tests/test_stiri_14.py` (4 verificări: grupurile și filtrul numelor, rotația, răspunsul RSS cu cotații, publicații citite, titluri din afara grupului, articole vechi și ora din viitor, NewsBrain cu un grup pe ciclu, ALGO legat, pagina de verificare ca eroare în `surse_stiri`, a doua citire ca știre proaspătă). Pică pe codul vechi (`ImportError: stiri_bing`) și trece pe cel nou. Toate suitele trec cu cp1252: 81/81 pe codul de la 09:39 (aa3f9a47f541), apoi **82/82** pe codul [CONT] 2ba50574dcbc (`contabilitate_controale.py`, `contabilitate_schema.py`, `test_cont_09`), în 41 de minute (test_v17 15 min, test_v18 10 min). Pe codul [LAB]+[RADAR] a0092f29c8ef (10:23) am rulat suitele atinse și toate ale știrilor/radarului: 29/29 (test_lab_15 a picat întâi pentru că nu copiasem `company/orchestration.py` nou; cu el trece).

**Încărcarea:** n-am încărcat eu. Garda a fost ocupată aproape continuu (69e4f2d2bead 09:27, aa3f9a47f541 09:39–10:00, 2ba50574dcbc 10:01–10:21, a0092f29c8ef 10:23–10:44), iar testele din cloud au luat de două ori câte ~35–41 de minute. La 10:09 am pus pachetul în `stiri_gata\rularea17\` și o notă „ÎN CURS” aici. Rularea 18 l-a preluat, i-a adăugat filtrul omonimelor (Aptos, Celestia…) și l-a încărcat la 10:45 (dd2f7f3d5c99, detectat la 10:45:27). Fișierele `news.py` și `stiri_surse.py` de pe calculator sunt identice cu ale mele, deci n-am încărcat a doua oară.

**Lecția:** pachetul salvat pe calculator înainte de încărcare a mers: munca rulării nu s-a pierdut, deși sesiunea a depășit ora. Data viitoare îl salvez din prima jumătate de oră, iar testele lungi (test_v16–v19, test_simulare, test_ai_03/04/06/11) le pornesc primele.

**Urmarea:** vezi rularea 18 (verificarea pe calculator a sursei Bing, GDELT rărit, mărfurile).


## Rularea 18 — 10.12.2026, 10:23

**Rularea 17 verificată:** n-a încărcat nimic (pe calculator nu există `stiri_bing.py`, iar în `supraveghetor.json` nu apare nicio actualizare [ȘTIRI] după 08:44). Pachetul ei (`stiri_gata\rularea17\`) era gata și `news.py` / `stiri_surse.py` de pe calculator aveau încă mtime-urile pe care le aștepta. Între timp au intrat [CONT] 2ba50574dcbc (bun la 10:21:52) și [LAB]+[RADAR] a0092f29c8ef (`radar_companie.py`, `test_radar_11.py`, 10:23:53).
GDELT, de la 09:35 la 10:11: 1 cerere reușită (HTTP 200, 0 articole în 2 h) din 10; celelalte 9: HTTP 429.

**Măsurătoarea de bază** (copia de la 10:24, ultima știre 10:12; între paranteze, rularea 16):
- știri citite live în 24 h: 588, adică 24,5/oră (24,6);
- piețe cu știre în 24 h: **71** (69);
- titluri văzute 1.661, legate 49,6% (49,8%);
- întârzierea mediană 9,4 min (9,3), p90 39,0 (35,7);
- duplicate 1,8% (1,9%); povești 615, repetări 30,9% (30,7%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **27 din 85** (TAO 985 mil. USD, QNT, BCH, LTC, YFI, DASH, INJ, DOT, RIVER, ETC, TRUMP, COMP, NATGAS, RENDER, RAY, ZRO, FIL, ZEN, ALGO, CRV, VIRTUAL, PONS, FET, TIA; SOXL/SOXS/EWY necitite intenționat); în 72 h: 22;
- 30 de legături aleatoare din 24 h, verificate manual: **28/30**. Discutabile (ca înainte): „Google's 21-second Bitcoin hack warning…” și „Crypto stocks rally as Google report eases quantum computing fears” → GOOGLX (Google e doar sursa studiului). Nicio legătură clar greșită.

**Studiu: Bing aduce și presă generală, deci omonime.** Am citit 11 grupuri Bing reale (WebFetch, 10.12 ~08:30 UTC; din shell bing.com e blocat de proxy, robots.txt nu oprește /news): 84 de titluri, 53 după paginile de cotație și publicațiile citite direct. Filtrul rulării 17 lasă să intre 28; 3 sunt greșite: „Car crashes into Aptos music store” ×2 (orașul Aptos, California → APT, cu ton de scădere) și „'Celestia 2026' University Week” (→ TIA). Cauza: în fluxurile crypto aceste nume sunt mereu monedele, așa că `stiri_alias` le leagă fără condiții; Bing caută în toată presa.

**Schimbarea: sursa Bing News (pachetul rulării 17) + filtrul numelor cu omonime.**
- `stiri_bing.py` (nou): câte un grup de cel mult 6 nume la ~2 minute, 27 de grupuri pentru cele 195 de piețe (un grup revine la ~54 min), RSS sortat după dată, fără cotații, fără publicațiile citite direct, fără articole mai vechi de 12 h; ora = pubDate (niciodată în viitor), first_seen = ora citirii; prima citire a grupului = arhivă (+15 min);
- nou în rularea 18: `NUME_OMONIME` (aptos, celestia, alien worlds, chill guy, hedera, internet computer, chainlink, monad, moo deng, moonriver, pendle, shiba inu, floki, neiro, conflux, official trump, superchain, world liberty). Un titlu care numește o monedă numai printr-un astfel de nume intră doar cu context crypto (`are_context_crypto`: crypto, coin, token, price, blockchain…) sau cu tickerul cu majuscule;
- `stiri_surse.py`: parsarea și cheia Bing în `surse_stiri` (câte un rând pe grup); `news.py`: rotația Bing în `fetch_rss`.

Cifra, pe cele 84 de titluri Bing reale: intră 28 → **24**; scoase 3 legături greșite (Aptos ×2, Celestia) și 1 corectă („Aptos Tests Post-Quantum Signatures Ahead of Governance Vote”, fără niciun cuvânt crypto); precizia pe titlurile care intră ~89% → ~100% (1 discutabilă: „Hashgraph Group tests verifiable caller ID” → HBAR). Din cele 27 de piețe fără știre, 5 au titluri în eșantion (TAO, BCH, INJ, TIA, FIL); la ora citirii (08:30 UTC, noapte în SUA) aproape toate erau mai vechi de 12 h, deci câștigul real se măsoară pe calculator în 24 h.

**Test:** `tests/test_stiri_14.py` (5 verificări; a 5-a e nouă: 6 titluri cu omonime nu intră, 8 titluri reale cu context sau nume fără omonime intră, drumul RSS complet). Pică pe codul vechi (`ImportError: stiri_bing`) și pe filtrul rulării 17 („Car crashes into Aptos…” intra); trece pe cel nou. Toate cele **84 de suite** trec cu cp1252 pe codul de la 10:23 (a0092f29c8ef). Pachetul e și în `stiri_gata\rularea18\`.

**Încărcarea:** garda: [LAB]+[RADAR] a0092f29c8ef în probă până la 10:44:23, „merge bine” la 10:44:26. Am reverificat `news.py` și `stiri_surse.py` (mtime-urile neschimbate, 1796882027359 și 1796885080014) și am încărcat la 10:45 (08:45 UTC) cele 4 fișiere: `stiri_bing.py`, `tests/test_stiri_14.py`, `stiri_surse.py`, `news.py`.

**Pentru rularea următoare (în ordinea valorii):**
1. În `surse_stiri`, rândurile „Bing (…)”: cereri, reușite, eroarea (dacă Bing dă o pagină HTML în loc de RSS, ex. consimțământ UE, apare „Bing: nu e RSS: …”). În `stiri_vazute`/`news`, sursele „Bing %”: titluri pe oră, procentul legat, piețele noi cu știre în 24 h (față de **71** și **27/85** fără știre). Verificare manuală pe 30 de legături Bing.
2. Dacă apar omonime noi în titlurile Bing (sport, locuri, persoane), le adaug în `NUME_OMONIME`.
3. GDELT: 1/10 cereri reușite într-o oră. Dacă Bing merge, GDELT se poate opri sau rări (o cerere la 10 min), ca să nu mai umple `surse_stiri` cu 429.
4. Mărfurile (NATGAS, XAG, BRENTOIL) prin Yahoo, pe simbolurile futures; „Nasdaq Takes Stock … IPOs” → QQQX.

**Verificarea (pasul 6):** codul meu a intrat împreună cu [AI] (`test_ai_28`, `company/*`, `contabilitate_schema.py`) în dd2f7f3d5c99: detectat la 10:45:27, instalat la 10:56:24, **„merge bine” la 11:06:27**. Pe codul comun trec toate cele 85 de suite cu cp1252 și în cloud. După repornire aplicația merge: 195 de piețe, știri noi (10:59, 11:01), prețurile la minut (60 de piețe, 0 erori), rețeaua în umbră.
- **Bing răspunde de pe calculator:** 3/3 cereri HTTP 200, RSS valid, ~1,5 s fiecare (grupurile ADA/ALGO…, ARB/ATOM…, BCH/BNB… la 10:56, 10:58, 11:00). 0 titluri noi: la ora asta (noapte în SUA) articolele grupurilor sunt mai vechi de 12 h, ca în eșantionul din cloud. Prima cifră reală: la rularea 19 (titluri Bing pe oră, piețe noi cu știre, față de 71 și 27/85).


## Rularea 19 — 10.12.2026, 11:23 (încărcată la 12:52)

**Rularea 18 verificată:** dd2f7f3d5c99 ([AI] + [ȘTIRI], sursa Bing) „merge bine” la 11:06:27; după ea [RADAR] ede3289d4448, bun la 11:28:40. Pe calculator, de la 11:03 la 11:19, Bing a răspuns la **11 cereri din 11** (HTTP 200, RSS valid, 1,4–3,3 s), dar a adus doar **2 știri**: „CHILLGUY movers news: Surges 11%…” (ainvest) și „Cardano’s Intersect Discloses Member Portal Breach” (The Defiant). GDELT: 2 reușite din 10, 0 articole.

**Măsurătoarea de bază** (copia de la 11:19; între paranteze, rularea 18):
- știri citite live în 24 h: 592, adică 24,7/oră (24,5);
- piețe cu știre în 24 h: **70** (71);
- titluri văzute 1.684, legate 49,4% (49,6%);
- întârzierea mediană 9,5 min (9,4), p90 38,7 (39,0);
- duplicate 1,8% (1,8%); povești 618, repetări 30,6% (30,9%);
- 30 de legături aleatoare din 24 h, verificate manual: **27/30**. Greșite: un raport de piață „Generative AI in Education … Featuring Profiles of Micros[oft, Google…]” → GOOGLX; „Magnite at Wells Fargo TMT Summit: CTV gains and Google upside” → GOOGLX. Discutabilă (ca înainte): „Google says 13 quantum computers could break a bitcoin key…” → GOOGLX.

**Ce am găsit: ora Bing e greșită cu 8 h, și asta dă informații din viitor.** Bing scrie în `pubDate` ora Pacificului (SUA), cu eticheta „GMT”. Am verificat pe 10 perechi în care adresa articolului conține ora reală în UTC: Yahoo „…-173000987.html” = 17:30:00, pubDate 09:30 „GMT”; FXStreet „…-202612100749” = 07:49, pubDate 23:49 din ziua dinainte; The Defiant, văzut de un agregator la 06:38:19 UTC, pe calculator cu 22:37 „GMT”. Toate cele 10 au diferența exactă: 8 h în decembrie (PST), 7 h în septembrie (PDT). O a 11-a pereche are ora Bing mai târzie decât cea reală, nu mai devreme.
- **Informații din viitor:** prima citire a unui grup după pornire intră ca arhivă (ora publicării + 15 min). Cu ora greșită, ambele știri Bing de pe calculator au fost „disponibile” cu **7 h 45 min înainte să fie publicate** (Cardano: 22:52 din 9.12, publicată la 06:37 UTC pe 10.12). Pe ele se calculează și reacțiile (r1).
- **Știri pierdute:** filtrul „mai vechi de 12 h” tăia de fapt tot ce avea peste ~4 h. Pe 5 fluxuri Bing reale citite azi (59 de titluri): intrau **0**; cu ora corectă intră **4**, toate legate corect: DOGE („Bitcoin, Ethereum, XRP, Dogecoin rally…”, MSN; „Has Shiba Inu Ever Outperformed Dogecoin…”, 24/7 Wall St), ENA („ENA at $0.1 Moves Opposite Bitcoin…”, CoinMarketCap), LINK („Chainlink Expands S&P Partnership…”, The Crypto Times).

**Schimbarea: ora Bing citită ca oră a Pacificului** (`stiri_bing.py`, `news.py`):
- `decalaj_pacific_h`: 7 h între a doua duminică din martie, 02:00, și prima duminică din noiembrie, 02:00 (ora de vară în SUA), altfel 8 h. Fără baza de fusuri orare a Windows; `ora_bing_ms` trece pubDate în UTC. O oră care iese în viitor rămâne „acum”. Dacă Bing ar da vreodată ora reală, greșeala merge doar spre „mai târziu”, deci tot fără informații din viitor;
- `news.py`, `_repara_ora_bing`, o singură dată la pornire (`migrari`: `bing_pacific`): știrile Bing deja salvate primesc ora reală. Disponibilitatea celor din arhivă devine ora corectă + 15 min; cele citite live rămân disponibile la ora citirii. Id-ul se refac pe ziua corectă, iar reacția urmează știrea (r168 necalculat, deci se recalculează singură). Aceeași corectură se aplică în `stiri_vazute`. Celelalte surse nu se ating;
- nu schimbă nicio decizie, limită sau număr de tranzacții.

**Test:** `tests/test_stiri_15.py`, 4 verificări:
- cele 10 perechi reale și trecerile de oră;
- fluxul real DOGE (3 din 10 intră, cu ora exactă; codul vechi: 0);
- știrea Cardano nu mai e disponibilă înainte de publicare;
- reparația: o singură dată, numai pe Bing.

Pică pe codul vechi (`ImportError: decalaj_pacific_h`) și trece pe cel nou. `tests/test_stiri_14.py` scrie acum pubDate ca Bing (ora Pacificului); altfel pica pe codul nou, pentru că presupunea UTC. Pachetul e și în `stiri_gata\rularea19\` (salvat la 11:33).


**Încărcarea:**
- garda: întâi c80cccfd5758 (bun la 11:51), apoi 8f883f87b230 (bun la 12:28), apoi 3f5d218640fa: detectat la 12:29, „merge bine” la 12:51:39;
- testele: pe codul unit cu 3f5d218640fa (`engine.py`, `laborator.py`, `web.py`, `orchestration.py`, `contabilitate_*`, `radar_academie.py`, `test_cont_13`, `test_lab_16/17`, `test_radar_13`…) trec toate cele **92 de suite** cu cp1252;
- am reverificat mtime-urile (`news.py` 1796892297693, `stiri_bing.py` 1796892297322, `test_stiri_14.py` 1796892297663, neschimbate) și am încărcat cele 4 fișiere la 12:52.

**Lecția (testele din cloud, pentru toate culoarele):** cu 2 suite deodată pe cele 2 nuclee, LightGBM stă în așteptare activă (OpenMP) și o antrenare din `test_v17` a durat peste 20 de minute. Un model de probă: 80 s, față de 0,5 s cu `OMP_WAIT_POLICY=PASSIVE`. Cu această variabilă, toate cele 92 de suite, două câte două, s-au terminat în **~4 minute**, față de 41 de minute la rularea 17. `OMP_NUM_THREADS=1` singur nu ajută. Am pierdut ~50 de minute până am găsit cauza.

**Verificarea (pasul 6):** codul meu a intrat în 5fc31708e900, detectat la 12:52:24 și instalat la 13:04:30, cu toate testele trecute (în probă până la 13:14:30). La 13:05:01 a venit b86773164765, de la altă sarcină.
- Pe copia de la 13:08: `migrari` conține `bing_pacific` (13:04:27). Cele 4 știri Bing salvate au acum ora reală:
  - CHILLGUY 10:29, disponibilă la 10:44;
  - Cardano / The Defiant 08:37 → 08:52;
  - FET („ASI Alliance (FET) Price Rebounds 8%…”, coincentral) 11:13 → 11:28;
  - LINK (msn) 11:17.
- **0 știri Bing au `avail_ts` < `ts`.** Recitirea grupului Cardano după repornire n-a creat un duplicat.
- Aplicația merge: 195 de piețe, 4 știri noi la 13:04:44, prețurile la minut (60 de piețe, 0 erori), rețelele în umbră. Bing: 2 din 2 cereri reușite după repornire.

**Pentru rularea următoare (în ordinea valorii):**
1. Verificarea pe calculator, după instalare:
   - `migrari` conține `bing_pacific`, iar știrile Bing vechi au ora mutată cu +8 h;
   - în 24 h, titluri Bing pe oră și piețe noi cu știre (față de 70 de piețe și 2 știri Bing în 16 min);
   - nicio știre Bing cu `avail_ts` < `ts`.
2. Omonime noi în titlurile Bing, care acum intră mai multe: le adaug în `NUME_OMONIME`.
3. Valutele legate din sume („CHF 500 million”, „1.9 billion euro”), semnalate de rularea 20.
4. GDELT: 1–2 reușite din 10–17 cereri, de rărit.

## Rularea 20 — 10.12.2026, 12:23 (pachet gata și testat, NEÎNCĂRCAT: garda ocupată 12:52–13:29; îl încarcă rularea 21 din `stiri_gata\rularea20\`)

**Rularea 19 verificată:** pachetul ei (ora Bing = ora Pacificului) n-a intrat încă: la 12:45 `news.py` de pe calculator are tot mtime-ul 1796892297693 (fără `_repara_ora_bing`). Rularea 19 trăiește și și-a schimbat nota la 12:43: îl încarcă singură după „merge bine” 3f5d218640fa (~12:52). Deci n-am încărcat pachetul ei. L-am inclus în copia mea de test: toate cele **93 de suite** trec cu cp1252 pe codul 3f5d218640fa + pachetul rulării 19 + schimbarea mea (rulate pe rând; două suite deodată blochează LightGBM pe 2 nuclee: test_ai_04 8 s singur, >3,5 min în paralel).
Până la reparație, Bing aduce foarte puțin: în 24 h, 4 titluri Bing în `stiri_vazute` (ainvest, coincentral, msn, thedefiant), toate legate. Restul se taie ca „mai vechi de 12 h” din cauza orei greșite.

**Măsurătoarea de bază** (copia de la 12:18; între paranteze, rularea 19):
- știri citite live în 24 h: 615, adică **25,6/oră** (24,7);
- piețe cu știre în 24 h: **72** (70);
- titluri văzute 1.743, legate 49,5% (49,4%);
- întârzierea mediană 9,3 min (9,5), p90 38,5 (38,7);
- duplicate 1,8% (1,8%); povești 629, repetări 30,7% (30,6%);
- surse: GDELT 1 reușită din 17 grupuri (HTTP 429), Bing 18/18 cereri reușite de la repornirea de la 12:17;
- piețe cu volum ≥ 100k USD în 24 h (Σ v·c din lumânări): 89; **fără nicio știre în 24 h: 43** (72 h: 33). Cele mai mari: ZEC 40 mil. USD, NEAR 12, TAO 6,4, PEPE 3,0, ALGO, RIVER, INJ, HBAR, TRUMP, IOTX, QNT, CRV, LTC. (Nu e aceeași definiție ca „27 din 85” de la rularea 17–18, deci nu compar.)
- 30 de legături aleatoare din 24 h, verificate manual: **27/30**. Greșită: „M6 jump as TF1, Bouygues agree to buy RTL’s stake in 1.9 billion euro deal” → EUR (suma în euro, nu moneda). Discutabile (ca înainte): „Google researchers model 21-second quantum-computer attack on Bitcoin keys” și „Google's new quantum research looks very bad for bitcoin” → GOOGLX.
- Același tip de greșeală, în tot istoricul: CHF ← „Lonza launches CHF 500 million share buyback”, „EvoNext … at CHF 2”, „Swiss Prime Site … CHF 60 mln”; EUR ← „Coinbase … Luxembourg EMI License … European Services”. Mic (5 din 27 de legături valutare), pentru o rulare viitoare.

**Schimbarea: B15, reacția anormală după știre, față de controale fără știre** (`pariuai/stiri_eveniment.py` nou; `web.py`: `/api/evenimente`):
- eveniment = prima știre a fiecărei povești, pe fiecare piață legată (fără MACRO), la ora la care aplicația o avea (first_seen; arhiva = publicare + 15 min); b0 = prima limită de bară ≥ acea oră (momentul în care decizia o poate folosi);
- randament anormal pe oră = r − β·r_lider (BTC pentru crypto, SPYX pentru acțiuni și tradiționale); β (14 zile) și σ (30 de zile) numai din orele care se termină înainte de b0 − 7 h;
- ferestre față de b0: înainte (−7, −1], sosire (−1, 0], h1 (0, 1], h1_7 (1, 7] (ținta disjunctă B15), h0_6 (0, 6] (orizontul aplicației); z = CAR / (σ·√ore);
- control: aceeași piață, aceeași oră din zi, ±1–7 zile (cele de după numai încheiate), fără nicio știre a pieței în (b − 12 h, b + 7 h]. Simetric în timp, ca scăderea volatilității din ultimele zile să nu treacă drept efect;
- tonul primului titlu (stiri_ton): procentul în care are semnul reacției și câștigul pe sensul lui, în pb.
Numai citire; nu schimbă nicio decizie, tranzacție, mărime sau poziție de studiu; nu adaugă tabele. Calcul 1,2 s pe copia reală, cache 10 min.

**Cifrele** (14 zile până la 12:18; 1.720 de evenimente = 1.361 de povești pe 57 de piețe cu volum; 6.160 de controale). Înainte: 0 (aplicația avea doar r1/r24/r168 față de lider, fără β, fără controale, fără 6 h). Procentul cu |z| > 2, eveniment / control:
- înainte de știre: 6,2% / 6,3%. Bara în care sosește: **11,0% / 7,3%**. Prima oră folosibilă (h1): **10,2% / 6,5%**. Orele 1–7: 5,0% / 5,8%. h0_6: 4,7% / 5,8%;
- numai cu orele dinainte și bara sosirii liniștite (|z| < 1): h1 **6,6% / 3,5%** (905 / 3.697). Bootstrap pe zile (controale de dinainte): +4,4 pp, interval 95% [1,4; 12,3]. Deci știrea anunță **volatilitate în prima oră**, peste gruparea volatilității;
- citite pe loc (997): h1 8,4% / 6,4%; arhiva (723): h1 12,7% / 6,7%;
- **tonul nu prezice sensul**: 48,5–50,7% pe toate ferestrele (873 cu ton ≠ 0). Pe h0_6, pe sensul tonului: +9,1 ± 7,2 pb (sub costul de ~31 pb). Pe fereastra de dinainte: +18,7 ± 7,2 pb: titlul descrie mișcarea care a avut loc deja;
- după o primă oră mare (|z_h1| > 2, 176 de evenimente), orele 1–7 continuă în același sens doar în 37,5% din cazuri (+0,6 ± 21,5 pb); controalele: 43,2%;
- pe categorie (≥ 30 de cazuri): hack |z| sosire 1,28, lansare h1_7 0,99, etf 0,94, reglementare 0,93; „rezultate” cele mai liniștite (0,67 / 0,52).

**Pentru [AI]/[LAB]:** știrile dau **mărimea** mișcării din prima oră, nu sensul ei. Dacă se folosesc, e pentru risc (stop, mărime) în ora de după știre, nu pentru direcție; vocea știri trebuie judecată pe aceleași ore față de aceeași bază. **Pentru [RADAR]:** `/api/evenimente?zile=14` dă rezumatul și ultimele 40 de evenimente cu reacția lor în pb și z, pentru detaliul pieței.

**Test:** `tests/test_stiri_16.py`, 4 verificări:
- ferestrele pe b0, β și σ numai din trecut (alt salt după știre nu le schimbă), povestea cu 2 articole = un eveniment;
- controalele cu știre excluse, evenimentele nematurizate și MACRO nu intră;
- rezumatul, tonul, categoria descriptivă sub 30, memoria goală;
- `/api/evenimente`.
Pică pe codul vechi (`ImportError: stiri_eveniment`), trece pe cel nou, cu pandas 3.0.5 și 2.2.3. Pachetul e și în `stiri_gata\rularea20\`.

**Încărcarea:** n-am încărcat.
- La 12:51:39 garda era liberă, dar rularea 19 anunțase că încarcă la ~12:52 reparația orei Bing (informații din viitor), mai importantă decât B15. Am lăsat-o prima: a intrat la 12:52:03 (5fc31708e900).
- La 12:52:33 au intrat fișiere [AI]/[RADAR]: `web.py` cu `/api/academie/decizie`, `company/academy*.py`, `coordinator.py`, `index.html`, `test_comp_02/03`, `test_radar_13`. Mi-am refăcut endpoint-ul peste noul `web.py` și am rulat din nou toate cele **94 de suite**: trec cu cp1252 (gata la 13:06).
- Garda: b86773164765 detectat la 13:05:01, instalat la 13:18:49, în probă până la 13:28:49. Am așteptat 15 minute (13:06–13:21, pași de 5 minute); tot ocupat, deci nu încarc.
- Pachetul refăcut e în `stiri_gata\rularea20\`: `web.py` pe baza mtime 1796899953898, `stiri_eveniment.py`, `test_stiri_16.py`, plus CITESTE.txt cu pașii.

**Lecția:**
- Când două pachete [ȘTIRI] sunt gata și testate împreună, intră împreună, în prima fereastră liberă. Cu cinci culoare care încarcă la ~10–15 minute după oră, fereastra liberă ține uneori sub un minut.
- Testele pe rând: ~13 minute pentru 94 de suite. Cu `OMP_WAIT_POLICY=PASSIVE` (rularea 19), două câte două: ~4 minute.

**Pentru rularea 21 (în ordinea valorii):**
1. Încarcă pachetul din `stiri_gata\rularea20\` (pașii în CITESTE.txt), după „merge bine” b86773164765. Apoi `/api/evenimente` pe calculator: calculul sub 5 s și cifrele, față de cele de aici.
2. Efectul reparației Bing (rularea 19) pe 24 h: titluri Bing pe oră și piețe noi cu știre (față de 72 de piețe și 43 din 89 cu volum fără știre). Plus legăturile Bing, verificate manual.
3. Valutele legate din sume sau adjective: „CHF 500 million”, „1.9 billion euro deal”, „European Services”, „euro stablecoin” → EUR.
4. Pentru [RADAR]: detaliul pieței poate arăta reacția B15 (pb și z pe ferestre).

## Rularea 21 — 10.12.2026, 13:23 (încărcată la 13:53)

**Rularea 20 (și 19) verificate:** reparația orei Bing (rularea 19) a intrat în 5fc31708e900 și e acum în versiunea bună (b86773164765 „merge bine” la 13:28:53, apoi a5e654042c9f la 13:52:58). Pe copia de la 13:24: `migrari` conține `bing_pacific`; cele 6 știri Bing din 24 h au ora reală, **0 cu `avail_ts` < `ts`**. Pachetul rulării 20 (B15) n-a intrat la ora lui; îl încarc acum, împreună cu schimbarea de mai jos.

**Măsurătoarea de bază** (copia de la 13:24, ultima știre 13:21; între paranteze, rularea 20):
- știri citite live în 24 h: 659, adică **27,5/oră** (25,6);
- piețe cu știre în 24 h: **70** (72);
- titluri văzute 1.872, legate 49,1% (49,5%);
- întârzierea mediană 9,0 min (9,3), p90 40,8 (38,5);
- duplicate 1,9% (1,8%); povești 655, repetări 31,1% (30,7%);
- piețe cu volum ≥ 100k USD în 24 h: 89; **fără nicio știre în 24 h: 45** (43; 72 h: 33). Cele mai mari: ZEC 40,1 mil. USD, NEAR 12,5, TAO 6,7, PEPE 2,9, XMR 1,9, ALGO, RIVER, INJ, TRUMP, HBAR, QNT, LTC;
- surse: Bing 18/18 cereri reușite de la repornirea de la 13:04, dar **13 din 18 grupuri cu 0 titluri**; în 24 h, Bing a adus 6 știri (CHILLGUY, ADA, FET, LINK, DOGE, ENA). GDELT: 2 reușite din 18 (HTTP 429, un timeout);
- 30 de legături aleatoare din 24 h, verificate manual: **26/30 clare, 3 discutabile, 1 greșită**. Greșită: „Eldorado Gold … Inaugural Inferred Mineral Resource at Tesla” → TSLAX (Tesla e numele zăcământului). Discutabile: „Google Says 13 Quantum Computers Could Crack a Bitcoin Key…” → GOOGLX; „Rivian details new Anthropic Claude AI integration…” → ANTX; „Coinbase One card adds … rewards alongside Bitcoin” → BTC.
- B15 pe copia de acum (`stiri_eveniment.raport`, 14 zile): 1.731 de evenimente (1.720), |z| > 2 în prima oră **10,2% / 6,5%** față de controale (neschimbat), calculul 3,2 s în cloud.

**Studiu: de ce Bing aduce atât de puțin.** Un flux Bing are doar ~12 articole: grupul DOGE/DOT/EGLD/EIGEN/ENA dă 12, iar cu `count=50` dă 14 (WebFetch, 10.12), deci parametrul nu ajută. Cele 12 articole acoperă ~16 h și le iau numele populare (dogecoin). Am citit 4 fluxuri pe un singur nume, pentru piețe cu volum fără nicio știre în 24 h (10.12, ~11:45 UTC). După filtrele de acum (cotații, 12 h, ora Pacificului):
- bittensor: 1 titlu din ultimele 12 h („Bittensor (TAO) Price Prediction: $152.90 tests resistance…”);
- „near protocol”: 1 („NEAR Protocol (NEAR) Price Prediction: $2.80…”);
- litecoin: 2 (diariobitcoin, estrategiasdeinversion, în spaniolă);
- zcash: 0 (o singură cotație în 12 h).
În aceleași 24 h, grupurile lor obișnuite au adus 0 știri pentru toate patru. Plus 3 forme de pagini de cotație care treceau drept știri: „Litecoin Price (LTC) in US Dollars and Euros”, „Bitcoin Price (BTC) in US Dollars and Euros”, „Litecoin to USD price Chart”.

**Schimbarea (două părți, încărcate împreună):**
1. Pachetul rulării 20 (B15, `stiri_eveniment.py` și `/api/evenimente`), neschimbat.
2. **Bing caută și pe o singură monedă, pentru piețele fără știre** (`stiri_bing.py`, `news.py`):
   - `NewsBrain.piete_fara_stiri`: piețele cu volum ≥ 100k USD în 24 h (Σ v·c), fără nicio știre disponibilă în 24 h, în ordinea volumului. Numai citire, recalculată cel mult o dată la 10 minute, 0,02 s pe copia reală. Acum: 45 de piețe, din care 37 se pot căuta după nume (PEPE, POL, DASH, RIVER… sunt și cuvinte obișnuite);
   - `Rotatie`: apelurile alternează: o monedă din listă (cea căutată cel mai demult, cel mult o dată pe oră), apoi un grup obișnuit. Ritmul rămâne o cerere Bing la ~110 s, niciodată două deodată. Grupurile obișnuite trec printr-un ciclu la ~99 min în loc de ~54. Cu 12 h de fereastră, nu se pierde nimic, doar întârzierea crește;
   - `COTATIE2_RE`: încă 3 forme de pagini de cotație se sar;
   - `stiri_alias.py`: excluderea „Mineral Resource / deposit / project … at Tesla” (zăcământ, nu acțiunea).
   Nu schimbă nicio decizie, limită, tranzacție sau poziție de studiu; nu adaugă tabele.

**Cifra (cloud, aceleași date reale):**
- pe cele 4 piețe căutate singure: piețe cu titlu nou din 12 h **0 → 3** (TAO, NEAR, LTC), 4 titluri, toate legate corect;
- dintre ele, pe fluxul LTC, o cotație („…in US Dollars and Euros”) intra și acum se sare;
- legarea pe toate cele **4.631 de titluri** din `stiri_vazute`: 1 diferență, legătura greșită Eldorado → TSLAX scoasă; 0 legături corecte pierdute.
Pe calculator se măsoară la rularea 22: piețe cu volum fără știre în 24 h (acum **45 din 89**) și titluri Bing pe oră.

**Test:** `tests/test_stiri_17.py`, 4 verificări:
- cele 4 fluxuri reale pe o singură monedă: TAO 1, NEAR 1, LTC 2, ZEC 0;
- cotațiile noi se sar, iar știrile cu „price” rămân; zăcământul Tesla nu se leagă de TSLAX;
- rotația monedă / grup, cea căutată cel mai demult, fără repetare sub o oră, nimic când e ocupat;
- lista piețelor fără știre (volum, 24 h, ordinea, cache) și `fetch_rss` care o trimite la Bing.
Pică pe codul vechi (`ImportError: grup_moneda`) și trece pe cel nou. Pe codul de pe calculator de la 13:29 (a5e654042c9f, cu `experiment_e1`, `validare_examen`, `test_ai_29/30`, `test_lab_18`) + pachetul rulării 20 + această schimbare, toate cele **98 de suite** trec cu cp1252 (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~7 min).

**Încărcarea:**
- garda: a5e654042c9f detectat la 13:29:39, instalat la 13:42:54, „merge bine” la 13:52:58. Am așteptat 13:43–13:53;
- la 13:53 am reverificat mtime-urile: `web.py` 1796899953898, `news.py` 1796899923338, `stiri_bing.py` 1796899923018, `stiri_alias.py` 1796885079635, toate neschimbate;
- am încărcat 7 fișiere: `stiri_eveniment.py`, `stiri_bing.py`, `stiri_alias.py`, `news.py`, `web.py`, `test_stiri_16.py`, `test_stiri_17.py`. Copia lor e în `stiri_gata\rularea21\`.

**Lecția:** am pierdut ~10 minute pentru că am listat doar `pariuai\`, nu și `pariuai\company\`. `test_ai_29/30` picau la mine pe `desks.py` vechi. Înainte de testele finale listez recursiv `pariuai\` și `tests\`.

**Pentru rularea 22 (în ordinea valorii):**
1. Pe calculator, după instalare:
   - în `surse_stiri`, rândurile „Bing (zcash)”, „Bing (bittensor)”… (căutări pe o singură monedă);
   - titluri Bing pe oră;
   - piețe cu volum fără știre în 24 h, față de **45 din 89**;
   - 30 de legături Bing verificate manual (titlurile în spaniolă și cele „Price Prediction” sunt legate corect, dar cer o etichetă de tip).
2. `/api/evenimente` pe calculator: timpul de calcul și cifrele, față de 1.731 de evenimente și h1 10,2% / 6,5%.
3. Știrile „Price Prediction” generate automat (blockchain.news, CMC): categorie „comentariu”, ca B15 să le judece separat.
4. GDELT: 2 reușite din 18. De rărit la o cerere la 10 min sau de oprit.

**Verificarea (pasul 6):** codul meu a intrat în d245e1eb33d3:
- detectat la 13:53:58, instalat la 14:07:05 cu toate testele trecute, **„merge bine” la 14:17:08**;
- după repornire, prima căutare Bing a fost cea nouă, pe o singură monedă: „Bing (zcash)” la 14:07:07, HTTP 200, 0 titluri (ca în cloud: în 12 h, numai o cotație). Apoi grupul cardano/algorand… la 14:09:44, cum era prevăzut;
- aplicația merge: 195 de piețe, știri noi (14:07:20, 14:09:56), prețurile la minut (60 de piețe, 0 erori), rețelele în umbră;
- „Academia (umbră): database is locked” apare și înainte de instalare (de 2 ori de la 12:53). Nu vine de la schimbarea mea; o semnalez culoarului [AI].

## Rularea 22 — 10.12.2026, 14:23 (încărcată la 14:42)

**Rularea 21 verificată:** instalată în d245e1eb33d3 („merge bine” la 14:17:08); după ea a intrat 9d0e66dff345 (altă sarcină, bun la 14:42:10). Bing caută acum și pe o singură monedă: de la 14:07, rândurile „Bing (zcash)”, „Bing (near protocol)”, „Bing (bittensor)”, „Bing (monero)”, „Bing (algorand)” au răspuns 5/5; bittensor și algorand au găsit articole din 12 h (ultima publicare 4,7 h și 1,8 h). TAO, NEAR și ALGO au acum știre în 24 h.

**Măsurătoarea de bază** (copia de la 14:24; între paranteze, rularea 21):
- știri citite live în 24 h: 681, adică **28,4/oră** (27,5);
- piețe cu știre în 24 h: **75** (70);
- titluri văzute 1.960, legate 48,8% (49,1%);
- întârzierea mediană 9,0 min (9,0), p90 41,0 (40,8);
- duplicate 1,9% (1,9%); povești 672, repetări 30,9% (31,1%);
- piețe cu volum ≥ 100k USD în 24 h: 89; **fără nicio știre în 24 h: 40** (45). Cele mai mari: ZEC 38,5 mil. USD, PEPE 3,0, XMR 1,9, INJ 1,7, TRUMP 1,6, RIVER 1,6, HBAR, QNT, LTC, CRV;
- surse: Bing 23 de rânduri, toate reușite, dar în 24 h doar 13 titluri Bing; GDELT 1 reușită din 17 (HTTP 429, un timeout).
- Pe clase: acțiuni 13/13 piețe cu știre, tradiționale 6/7 (NATGAS 0; XAG 3,2 mil. USD cu 1 știre), crypto 45/158.

**Studiu: de unde ar veni știrile celor 40 de piețe.** În cele 1.960 de titluri văzute în 24 h nu e niciunul despre ZEC, PEPE, INJ, LTC, HBAR, TRUMP… (căutare după nume și ticker). Presa nu scrie despre ele; evenimentele lor reale apar întâi în **anunțurile burselor**. Am găsit (WebSearch, documentațiile oficiale) API-uri publice, fără cheie, pentru anunțuri: KuCoin `GET /api/v3/announcements`, Bitget `GET /api/v2/public/annoucements`, Bybit `GET /v5/announcements/index`. Binance și OKX cer cheie API (nu se folosesc). Le-am citit pe 10.12 (~12:40 UTC): KuCoin și Bitget răspund; Bybit dă eroare din cloud (probabil blocarea SUA), deci intră „în probă”, cu starea în `surse_stiri`.
- Exemplul care contează: KuCoin a anunțat delistarea MOVRUSDT pe 9.12 la 12:34 UTC, Bitget pe 10.12 la 09:48 UTC. În aplicație MOVR are **0 știri în 7 zile**. Prima oră după anunțul KuCoin (de la 13:00): **−8,3% față de BTC, z −5,5**; 0–6 h: −10,7%. Al doilea anunț (Bitget, a doua zi): +0,6%, deja în preț.

**Schimbarea: anunțurile oficiale ale burselor ca sursă de știri** (`pariuai/stiri_burse.py` nou; `stiri_surse.py`: parsarea surselor „Anunț …”; `news.py`: `SURSE_BURSE` în `fetch_rss` și `_piete_anunt` la intrare):
- KuCoin (20 de anunțuri, la 2 min), Bitget (10, la 2 min), Bybit (20, la 5 min, în probă); ora = ora bursei (`cTime` / `publishTime`), niciodată în viitor; first_seen = ora citirii; prima citire după pornire = arhivă (+15 min), ca la toate sursele;
- se sar promoțiile: Earn, concursuri, campanii, VIP, copy trading, tick size, plăți fiat (21 din 50 KuCoin, 3 din 10 Bitget);
- legarea: titlul, ca peste tot, plus tickerele scrise ca la burse: „Monero (XMR)”, „MOVRUSDT”, „ACE/USDT”, „UNI - Ethereum”, „for NODE and for KAVA”. Din anunțuri nu se leagă stablecoin-urile, valutele, BTC/ETH și MACRO. O acțiune se leagă numai după tickerul ei („MORI COIN (MORI)” nu e COINX);
- categoria: listare (listare/delistare), hack (incident, emisiune neautorizată), lansare (migrare, schimb de token), mentenanta (depuneri/retrageri), marja (levier, marjă).
- Nu schimbă nicio decizie, limită, tranzacție sau poziție de studiu; nu adaugă tabele (știrile intră în `news` și `stiri_vazute`, ca la orice sursă).

**Cifra (cloud, anunțuri reale):**
- **legarea, 14/14 corecte** pe 60 de anunțuri din 10.12 (50 KuCoin, 10 Bitget) și 50 KuCoin din 12.10: MOVR ×2, TLM, APE ×2, GOOGLX ×2, NVDAX, QQQX+SPYX, UNI, DOT, XMR, ZRO, NEAR, ZIG. Numai cu legarea de până acum ar fi fost 7 legături în decembrie, din care 2 greșite („ACE/USDT” → USDT, „UNI - Ethereum” → ETH), plus „MORI COIN” → COINX în octombrie;
- pe copia de la 14:24, cu cele 60 de anunțuri intrate (arhivă): piețe cu știre în 24 h **75 → 76** (MOVR), piețe cu volum fără știre **40 → 39**, piețe cu știre în 7 zile 91 → 93 (MOVR, TLM);
- reacția, descriptiv (12 perechi anunț–piață, sub pragul de 30 al B16, deci fără concluzie): |z| > 2 în prima oră la 2 din 12 (MOVR −5,5; GOOGLX +2,2).

**Test:** `tests/test_stiri_18.py`, 4 verificări pe anunțurile reale:
- tickerele și categoriile;
- parsarea KuCoin / Bitget / Bybit: promoții sărite, ora niciodată în viitor, erorile vizibile;
- legarea 14/14;
- intrarea în memorie (arhivă / live, fără USDT/ETH/MACRO) și `fetch_rss`.
Pică pe codul vechi (`ImportError: stiri_burse`), trece pe cel nou. Toate cele **102 suite** trec cu cp1252 pe codul de pe calculator de la 14:24 (9d0e66dff345) + această schimbare (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~5 min).

**Încărcarea:** garda: 9d0e66dff345 în probă până la 14:42:06, „merge bine” la 14:42:10. Am reverificat mtime-urile (`news.py` 1796903596625, `stiri_surse.py` 1796892297673, neschimbate) și am încărcat la 14:42 cele 4 fișiere: `stiri_burse.py`, `test_stiri_18.py`, `stiri_surse.py`, `news.py`.

**Pentru rularea 23 (în ordinea valorii):**
1. Pe calculator: rândurile „Anunț KuCoin / Bitget / Bybit” din `surse_stiri` (cereri, reușite, eroarea Bybit dacă e blocat), câte anunțuri pe oră intră și câte se leagă; piețe cu volum fără știre (față de **39–40 din 89**).
2. Bybit răspunde de pe calculator (200, 14 anunțuri): urmăresc câte se leagă pe zi.
3. Anunțurile „Multiple Tokens” (KuCoin) au lista în `annDesc`: de legat din descriere numai pentru delistări, cu verificare manuală.
4. B16: strâng evenimentele de delistare/listare din anunțuri; la 30 de cazuri independente, reacția față de controale (ca B15).
5. GDELT: 1 reușită din 17. De rărit sau de oprit.

**Verificarea (pasul 6):** codul meu a intrat în d9506c55316f: detectat la 14:42:56, **instalat la 14:56:24 cu toate testele trecute**. La 14:56:54 a venit 543440719ae9 (altă sarcină, cu `academy.py` de la [AI] peste codul meu), aflat în teste la 15:06; „merge bine” pentru d9506c55316f nu era scris încă. Pe copia de la 14:59:
- toate cele 3 surse răspund: **Bybit 200** (14 anunțuri după promoții; formatul real are `publishTime`, deci nu mai e „în probă”), Bitget 200 (7), KuCoin 200 (11), ~1,3–1,6 s fiecare;
- au intrat 6 știri (arhivă, prima citire), toate legate corect: MOVR ×2 (KuCoin, Bitget), DOT, UNI, plus două noi de la Bybit: **STX** („Bybit to Support Stacks (STX) v4.1.0 Network Upgrade”) și **LUNA2** („Terra (LUNA) v2.22.1 Network Upgrade”), categoria „lansare”;
- 0 știri cu `avail_ts` < `ts`; în `stiri_vazute`: 32 de titluri, 6 legate;
- aplicația merge: 195 de piețe, știri noi la 14:56:38, prețurile la minut (60 de piețe, 0 erori), rețeaua în umbră. „Academia (umbră): database is locked” apare și înainte (14:42, 14:47, 14:52); reparația [AI] e în 543440719ae9.

## Rularea 23 — 10.12.2026, 15:23 (încărcată la 15:47)

**Rularea 22 verificată:** anunțurile burselor au intrat în d9506c55316f (instalat la 14:56:24), apoi în 543440719ae9 („merge bine” la 15:21:07) și 88eec1902b23 („merge bine” la 15:46:51). Pe copia de la 15:24: KuCoin 7/7 cereri reușite, Bitget 7/7, Bybit 3/3, toate HTTP 200, 0 erori. În `news`: 6 anunțuri legate (MOVR ×2, DOT, UNI, STX, LUNA2), toate din prima citire (arhivă); în 30 de minute niciun anunț nou legat. În `stiri_vazute`: 32 de anunțuri, 6 legate. Bybit „Delisting of 5 Perpetual Contracts” nu are tickerele în titlu (rămâne punctul 3 de mai jos).

**Măsurătoarea de bază** (copia de la 15:24, ultima știre 15:24; între paranteze, rularea 22):
- știri citite live în 24 h: 716, adică **29,8/oră** (28,4);
- piețe cu știre în 24 h: **80** (75); în 7 zile: 96 (93);
- titluri văzute 2.129, legate 47,8% (48,8%);
- întârzierea mediană 8,8 min (9,0), p90 40,5 (41,0);
- duplicate 1,9% (1,9%); povești 712, repetări 30,1% (30,9%);
- piețe cu volum ≥ 100k USD în 24 h: 89; **fără nicio știre în 24 h: 37** (40). Cele mai mari: ZEC 38,1 mil. USD, PEPE 3,1, TRUMP 1,7, INJ 1,6, RIVER 1,6, QNT, LTC, CRV, POL, PORTAL;
- surse: GDELT **0 reușite din 17** (HTTP 429, un timeout; 12–21 s pe cerere); Bing 28 de grupuri, toate 200;
- 30 de legături aleatoare din 24 h, verificate manual: **29/30 clare, 1 discutabilă** („Nvidia News Has Investors Looking At 3 Taiwan AI Infrastructure Stocks” → NVDAX), 0 greșite.

**Studiu: o repornire tratată ca pornire la rece.** Aplicația repornește la fiecare actualizare: 34 de reporniri în 24 h. Prima citire a fiecărei surse după repornire intra ca arhivă (ora = publicare + 15 min), deși instanța de dinainte citise aceeași sursă cu 1–3 minute înainte (golul dintre ultimul titlu nou văzut înainte și citirea de după: 1,0–10,1 min la toate cele 35 de momente cu arhivă din 24 h, în afară de pornirea la rece). În 24 h: 301 știri arhivă din 1.017; 177 la pornirea la rece din 9.12, 17:59 (după 7 h 18 min de oprire, corect arhivă), **124 la reporniri** (și la primele citiri Bing de după ele). Efectele:
- știri cu ora de disponibilitate **dinaintea** citirii: 248 (mediana 64 min). La acea oră sursa fusese citită și știrea nu era în flux, deci trăsăturile de antrenare o văd la bare la care decizia live n-o avea (informație din viitor). Exemplu: CoinDesk „Live updates: Bitcoin slips under $48,000…”, citită la 10:41:50 UTC, în date de la 10:07:39;
- știri cu ora **din viitor**: 53 (mediana +7,1 min). Exemplu: Crypto Briefing „Bitcoin and Ether spot ETFs log inflows…”, citită la 12:07:19, disponibilă abia la 12:20:09;
- calea rapidă: `engine.check_important_news` ține minte cea mai mare oră văzută. O știre importantă cu ora din viitor muta acest prag în viitor, iar știrile importante live din acel interval nu mai porneau calea rapidă: **18 sărite în 24 h** (32 în 3 zile).

**Schimbarea: o repornire nu mai e pornire la rece** (`pariuai/stiri_surse.py`, `pariuai/news.py`):
- la pornire, `NewsBrain` citește din `surse_stiri` ultima citire reușită a fiecărei surse, cum a lăsat-o instanța de dinainte (`Cititor.inainte`);
- prima citire a unei surse e **continuare** dacă instanța de dinainte a citit-o cu succes cu cel mult 3 h în urmă (`CONTINUARE_MS`: rotația Bing e ~99 min pe grup, plus repornirea). Un titlu care nu e în `stiri_vazute` pentru acea sursă a apărut în flux după ultima citire, deci e **live** (ora = acum), ca în mersul obișnuit;
- un titlu văzut înainte de repornire (de exemplu nelegat atunci) rămâne arhivă, ca până acum. Pornirea la rece (fără citire în 3 h, sursă nouă) rămâne arhivă, ca până acum;
- arhiva nu mai primește o oră din viitor: `min(publicare + 15 min, acum)`;
- numai citire din `surse_stiri` și `stiri_vazute`; nu adaugă tabele; nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu. `engine.py` neatins.

**Cifra (aceeași regulă reluată pe știrile reale; „înainte” → „după”):**
| | 24 h | 3 zile |
|---|---|---|
| știri live (ora = citirea) | 716 → **849** (70,4% → 83,5%) | 1.699 → 2.125 (68,8% → 86,1%) |
| știri cu ora din viitor | 53 → **0** | 116 → 0 |
| știri importante live sărite de calea rapidă | 18 → **0** | 32 → 0 |
| știri numărate în trăsături la o bară la care aplicația nu le avea | 142 → 107 | 485 → 274 |
Cele 107 rămase vin toate din pornirea la rece din 9.12 (convenția arhivei pentru știrile apărute cât aplicația era oprită). Cele de la reporniri: **35 → 0**.
**Corecție după verificarea de pe calculator (pasul 6, mai jos):** la repornire, prima citire se face prin `engine.bootstrap` → `collect(backfill=True)`, adică `live=False`, iar continuarea am pus-o numai pe ramura `live`. Acum funcționează doar limita „fără oră din viitor”: în 24 h știri live 716 → 769 (75,6%), cu ora din viitor 53 → 0, sărite de calea rapidă 18 → 0 (3 zile: 116 → 0, 32 → 0). Continuarea (849 live, 35 → 0 numărate înainte de citire) intră după reparația din rularea 24.
Măsura „știri live” din măsurătoarea de bază se schimbă odată cu regula (știrile de la reporniri devin live). De la rularea 24 o compar și cu „live + arhivă”, ca cifra să rămână comparabilă.

**Test:** `tests/test_stiri_19.py`, 4 verificări pe știri reale:
- repornirea de la 10:41:50 UTC: CoinDesk și Decrypt live, nu 10:07:39 / 10:54:26;
- repornirea de la 12:07:19: ETF (importanță 0,8) și Kobeissi live; titlul văzut înainte de repornire rămâne arhivă; pragul căii rapide nu trece de ora citirii, iar o știre importantă live la 12:12 nu e sărită;
- pornirea la rece (7 h 18 min, sursă nouă): arhivă ca înainte; știrea de acum 2 min e disponibilă acum, nu peste 13 min;
- pragul: 100 min (rotația Bing) = continuare; 4 h, sursă nouă sau oră din viitor = pornire la rece.
Pică pe codul vechi (`AttributeError: Cititor … inainte`) și trece pe cel nou. Toate cele **109 suite** trec cu cp1252 pe codul de pe calculator de la 15:24 (88eec1902b23) + schimbarea (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: 7 min 50 s).

**Încărcarea:**
- garda: 88eec1902b23 a fost în probă până la 15:46:46 și „merge bine” la 15:46:51;
- la 15:47 am reverificat mtime-urile (`news.py` 1796906553351, `stiri_surse.py` 1796906553341, neschimbate) și am încărcat 3 fișiere: `stiri_surse.py`, `news.py`, `test_stiri_19.py`. Copia lor e în `stiri_gata\rularea23\`.

**Lecția:** cu cinci culoare care încarcă la fiecare oră, aplicația repornește de ~34 de ori pe zi, deci „prima citire după pornire” nu mai e un caz rar. Orice regulă scrisă pentru pornire trebuie verificată pe reporniri. Datele vechi rămân cum sunt; regula nouă se aplică știrilor citite de acum înainte.

**Pentru rularea 24 (în ordinea valorii):**
1. Pe calculator, după instalare: știrile din prima citire de după repornire (live / arhivă), știrile cu ora din viitor (ținta 0), știrile cu ora dinaintea citirii la reporniri (ținta 0).
2. **CoinDesk prin FeedBurner întârzie**: în 7 zile, 28 de știri live, mediana **86 min**, 90% peste 30 min (la 15:24, fluxul era cu 2,5 h în urmă). Pe 14 zile, 38 din 56 de povești CoinDesk ar fi venit mai devreme din fluxul oficial, cu mediana de 14 min (p75 53 min); 27 dintre ele sunt BTC sau MACRO, de exemplu „Fed raises interest rates by 25 basis points…”, văzută cu 60 de minute întârziere. Fluxul oficial `https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml` nu se poate citi din cloud (client_error). robots.txt permite citirea pentru cititorii obișnuiți și interzice doar roboții AI numiți. De adăugat ca sursă separată, cu FeedBurner păstrat ca rezervă (același id pe titlu și zi, deci fără dubluri), și de urmărit în `surse_stiri`.
3. Anunțurile „Delisting of 5 Perpetual Contracts” (Bybit) și „Multiple Tokens” (KuCoin): tickerele sunt în descriere; de legat din descriere numai pentru delistări.
4. GDELT: 0 reușite din 17, 12–21 s pe cerere. De oprit căutarea live (arhiva de 90 de zile rămâne).
5. B16: strâng evenimentele de delistare/listare din anunțuri.

**Verificarea (pasul 6):** codul meu a intrat în e65dea0a78a3: detectat la 15:47:36, **instalat la 16:02:34 cu toate testele trecute**, în probă până la 16:12:34. Pe copia de la 16:06:
- aplicația merge: 195 de piețe, știri noi (16:02:51, 16:05:21), calea rapidă (16:05:22, 365 ms), prețurile la minut (60 de piețe, 0 erori), rețelele în umbră;
- **0 știri cu ora din viitor** după instalare. Două știri Yahoo din prima citire au primit ora citirii (16:02:51), nu 16:05:02 și 16:03:17: Alphabet, publicată 15:50:02, și Dario Amodei, publicată 15:48:17;
- **continuarea nu s-a aplicat**: prima citire după pornire e `engine.bootstrap` → `self.news.collect(backfill=True)` (`live=False`). Știrea Yahoo NBIS („BlackRock Just Added $300 Million of Nebius…”, publicată 15:45:55, nevăzută înainte, cu sursa citită de instanța de dinainte) a primit tot arhiva (16:00:55), cu 1,9 min înainte de citire. Testul meu a folosit `collect()`, nu `collect(backfill=True)`, deci n-a prins asta.

**Pentru rularea 24, punctul 1 (înaintea celorlalte):** în `NewsBrain.ingest`, ramura de continuare fără condiția `live` (`elif it.get("continuare") and not self._vazut_inainte(...)`). Steagul `continuare` îl pun numai `Cititor`, pe fluxurile citite acum, deci arhiva AlphaVantage, GDELT și CSV rămâne neatinsă. Plus un test în `test_stiri_19` cu `collect(backfill=True)` după repornire. Apoi, pe calculator, la prima repornire după instalare: știrile din bootstrap, live sau arhivă.

## Rularea 24 — 10.12.2026, 16:23 (încărcată la 16:40)

**Rularea 23 verificată:** e65dea0a78a3 „merge bine” la 16:12:38, apoi 29bd4db047c0 ([CONT], citirea știrilor în firul ei; „merge bine” la 16:38:47). Pe copia de la 16:24: după instalarea de la 16:02:34, **0 știri cu ora din viitor**; limita funcționează. Continuarea însă nu: la repornire, prima citire e `engine.bootstrap` → `collect(backfill=True)` (`live=False`), iar regula era numai pe ramura `live`. Singurul caz din prima citire de la 16:02: Yahoo „BlackRock Just Added $300 Million of Nebius…” (NBIS, importanță 0,8, nevăzută înainte) a intrat ca arhivă, disponibilă la 16:00:55, cu **1,9 min înainte** de citire (16:02:51). Fiind sub pragul căii rapide (ora pornirii), nici calea rapidă n-a văzut-o.

**Măsurătoarea de bază** (copia de la 16:24, ultima știre 16:23; între paranteze, rularea 23):
- știri citite live în 24 h: 782, adică **32,6/oră** (29,8). Măsura se mișcă odată cu regula de la 15:47, deci o compar și cu live + arhivă: **1.010, adică 42,1/oră** (~1.017, 42,4);
- piețe cu știre în 24 h: **84** (80); în 7 zile: 99 (96);
- titluri văzute 2.283, legate 47,9% (47,8%);
- întârzierea mediană 9,0 min (8,8), p90 45,2 (40,5);
- duplicate 2,3% (1,9%); povești 749, repetări 30,5% (30,1%);
- piețe cu volum ≥ 100k USD în 24 h: 89; **fără nicio știre în 24 h: 32** (37). Cele mai mari: ZEC 38,4 mil. USD, PEPE 3,2, RIVER 1,7, TRUMP 1,6, INJ 1,6, QNT, CRV, POL, PORTAL, RENDER, BCH, SEI;
- surse: anunțurile burselor KuCoin 11/11, Bitget 11/11, Bybit 4/4; GDELT 2 reușite din 17 (HTTP 429, un timeout, 10–21 s pe cerere);
- 30 de legături aleatoare din 24 h, verificate manual: **26/30 clare, 3 discutabile, 1 greșită**. Greșită: „Broadridge tokenizes its own shares, claiming S&P 500 first” → SPYX (S&P 500 e calificativul companiei, nu indicele). Discutabile: „Citi raises Airbus stock price target on euro decline…” → EUR; „Coinbase One card adds … rewards alongside Bitcoin” → BTC (aceeași ca la rularea 21); „Solana Recruits Coinbase, Mastercard and Stripe…” → COINX (SOL e corect).

**Studiu: cât contează continuarea la pornire** (regula reluată pe știrile reale din 24 h, 35 de reporniri, fără pornirea la rece de pe 9.12):
- în prima citire de după reporniri au intrat 112 știri ca arhivă (fără Bing și anunțuri, a căror cheie e pe grup); **109** erau din surse citite de instanța de dinainte în ultimele 3 h și nevăzute înainte, deci continuare;
- cu ora de disponibilitate dinaintea citirii: **66 → 1**;
- numărate în trăsături la o bară la care aplicația nu le avea: **17 → 0**;
- importante (≥ 0,8) sub pragul căii rapide (ora pornirii), deci sărite: **25 → 0** (aproape toate Yahoo, de exemplu 18:24, 18:38, 18:48 ×2, 19:07);
- știri live în 24 h: 782 → 891 (71,5% → 81,4% din toate).

**Schimbarea: continuarea se aplică și la citirea din pornire** (`pariuai/news.py`, `NewsBrain.ingest`, o condiție): ramura `elif it.get("continuare") and not self._vazut_inainte(...)` nu mai cere `live`. Steagul `continuare` îl pune numai `Cititor`, pe fluxurile citite acum, deci arhiva AlphaVantage, GDELT și CSV și pornirea la rece rămân neatinse. Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele. `engine.py` neatins (după [CONT] 16:13, `collect(backfill=True)` din `bootstrap` rămâne în firul buclei).

**Test:** `tests/test_stiri_20.py`, 3 verificări, exact pe calea pornirii (`collect(backfill=True)`):
- repornirea reală de la 16:02:34: NBIS disponibilă la citire (14:02:51 UTC, nu 14:00:55) și găsită de interogarea căii rapide; Alphabet live; un titlu văzut înainte de repornire rămâne arhivă;
- pornirea la rece (7 h 18 min fără citire): arhivă, nicio oră din viitor;
- arhivele fără steag (AlphaVantage, GDELT, prima citire la rece) rămân arhivă; `Engine.bootstrap` citește prin `collect(backfill=True)`.
Pică pe codul vechi (NBIS cu 1,93 min înainte de citire), trece pe cel nou. Toate cele **112 suite** trec cu cp1252 pe codul de pe calculator de la 16:24 (cu [CONT] 16:13) + schimbarea (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~6 min).

**Încărcarea:** garda: 29bd4db047c0 în probă până la 16:38:43, „merge bine” la 16:38:47. Am reverificat `news.py` (mtime 1796910432160, neschimbat) și am încărcat la 16:40 `news.py` și `test_stiri_20.py`. Copia lor e în `stiri_gata\rularea24\`.

**Lecția:** un test trebuie să meargă pe calea reală, nu pe una apropiată. Testul rulării 23 a folosit `collect()`, nu `collect(backfill=True)`; testul de acum verifică și că `bootstrap` citește pe această cale.

**Pentru rularea 25 (în ordinea valorii):**
1. Pe calculator, la prima repornire după instalare: știrile din citirea de pornire (live / arhivă; ținta: cele nevăzute înainte, din surse citite în ultimele 3 h, live), ora din viitor (0), calea rapidă la pornire.
2. **CoinDesk oficial** (`https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml`), ca sursă separată („CoinDesk (oficial)”, altă cheie decât FeedBurner, același id pe titlu și zi): FeedBurner întârzie cu mediana 86 min. Din cloud fluxul tot nu se poate citi (WebFetch: client_error, 10.12, 16:31), deci intră „în probă”, cu starea în `surse_stiri`.
3. Legarea: „S&P 500” ca descriere a unei companii („claiming S&P 500 first”, „S&P 500 company”) nu e SPYX.
4. Anunțurile „Delisting of N Perpetual Contracts” (Bybit) și „Multiple Tokens” (KuCoin): tickerele din descriere, numai pentru delistări.
5. GDELT: 2 reușite din 17, 10–21 s pe cerere. De oprit căutarea live (arhiva de 90 de zile rămâne).

**Verificarea (pasul 6):**
- Încărcarea a nimerit o cursă: la 16:39:05 garda era liberă („merge bine” 29bd4db047c0 la 16:38:47), dar [RADAR] a încărcat între verificare și încărcarea mea, iar 106d048e8b03 a fost detectat la 16:39:19, fără `news.py` al meu în amprentă.
- Aplicația rulează din folder, deci la instalarea 106d048e8b03 (16:54:27) a pornit deja cu `news.py` nou. Codul meu a intrat apoi în amprenta 2e0a3d606c3e: detectat la 16:54:57, **instalat la 17:10:03 cu toate testele trecute** (inclusiv `test_stiri_20`), în probă până la 17:20:03.
- **Citirea din pornire, pe calculator** (16:54:41 și 17:10:17): 15 știri, **toate live** (ora = citirea), 0 arhivă înainte de citire, 0 cu ora din viitor. Cu regula veche, 7 ar fi fost arhivă dinaintea citirii, între 3,7 și 64,7 min:
  - Yahoo „Will Nebius Partnership Help Cloudflare…” (publicată 15:35);
  - Yahoo „Meta suffers a fresh setback…” (importanță 0,8);
  - Yahoo „Prediction: Palantir Stock Could Have Another Breakout Year…” (importanță 0,9).
  Cele două importante rămân acum peste pragul căii rapide; calea rapidă le preia la următorul „N știri noi” din firul [CONT].
- De la 16:54 au intrat 27 de știri: 0 arhivă dinaintea citirii, 0 cu ora din viitor.
- Aplicația merge: 195 de piețe, știri noi (17:05–17:10), calea rapidă (17:05:18, 17:09:21), prețurile la minut (60 de piețe, 0 erori), rețeaua în umbră, Academia.

## Rularea 25 — 10.12.2026, 17:23 (pachet gata și testat, NEÎNCĂRCAT: garda ocupată 17:47–18:12; îl încarcă rularea 26 din `stiri_gata\rularea25\`)

**Rularea 24 verificată:** 2e0a3d606c3e (cu continuarea la citirea din pornire) „merge bine” la 17:20:07; apoi 8fb35083d90a ([CONT]), instalat la 17:36:18. Pe copia de la 17:24, de la instalarea de la 16:54: **44 de știri, 0 arhivă, 0 cu ora dinaintea citirii, 0 cu ora din viitor**. Știrile live în 24 h: 870 din 1.056 (82,4%; la rularea 24: 77,4%).

**Măsurătoarea de bază** (copia de la 17:24, ultima știre 17:21; între paranteze, rularea 24):
- știri citite live în 24 h: 870, adică **36,3/oră** (32,6); live + arhivă: 1.056, adică **44,0/oră** (42,1);
- piețe cu știre în 24 h: **86** (84); în 7 zile: 101 (99);
- titluri văzute 2.420, legate 48,9% (47,9%);
- întârzierea mediană 9,2 min (9,0), p90 44,4 (45,2). Pe sursă: Yahoo 348 de știri live (40%), mediana 19,5 min, p90 67,6; CoinDesk (FeedBurner) 21, mediana 113 min; Coinpedia 7, mediana 105 min. Coada de peste 44 min: Yahoo 57, CoinDesk 19, Coinpedia 5;
- duplicate 2,2% (2,3%); povești 778, repetări 30,6% (30,5%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **30** (32): PEPE, RIVER, TRUMP, INJ, CRV, POL, PORTAL, RENDER, BCH, VIRTUAL, SEI, FARTCOIN…;
- surse: anunțurile burselor KuCoin 7/7, Bitget 7/7, Bybit 3/3; GDELT 1 reușită din 17 (HTTP 429, un timeout, 12–30 s pe cerere);
- 30 de legături aleatoare din 24 h, verificate manual: **25/30 clare, 4 discutabile, 1 greșită**. Greșită: „ChatGPT Sees XRP at $1.05 by June 2027…” → OPENAIX (ChatGPT ca autor al unei prognoze, nu știre OpenAI). Discutabile: „Another $24M of Irish Drug Dealer's 'Lost' Bitcoin Moves to Coinbase” → COINX (×2, Decrypt și Crypto Briefing); „Apple Could Be Synopsys' Unnamed AI Customer…” → AAPLX; „$1,000 in Amazon 10 Years Ago… $1,000 in the S&P 500?” → SPYX (S&P 500 ca termen de comparație).

**Studiu: căutările Bing și GDELT nu treceau de primele grupuri.** Rotațiile Bing (27 de grupuri de nume) și GDELT (20) porneau de la primul grup la fiecare pornire a aplicației. În 24 h au fost **41 de porniri**, cu mediana de 22 min între ele, iar Bing face o cerere la ~2 min, alternând cu căutarea pe o singură monedă. Pe `surse_stiri` (copia de la 17:24):
- **9 din 27 de grupuri Bing n-au fost căutate niciodată** de la introducerea Bing (10.12, ~11:05): RSR/RUNE/SEI/SHIB/SNX, SOON/SPK/SPX/STRK, STX/SUPER/SUSHI/SYN/SYRUP, TAO/TIA/TLM/TRB, TRUMP/TRX/UNI/VIRTUAL, WIF/WLD/WLFI, XLM/XMR/XPL, XTZ/YFI/ZEC/ZEN/ZIG/ZK, ZRO. Alte 6 grupuri (MANA…ROSE) au fost căutate ultima dată la 12:06–12:16, iar de la 14:07 (alternarea cu monedele fără știre) numai grupurile 0–5;
- 12 din cele 30 de piețe cu volum fără știre sunt în grupurile necăutate (TRUMP, VIRTUAL, SEI, TIA, WLD, ZRO, WIF, TRX, WLFI, XTZ, SUSHI, RUNE);
- căutarea pe o singură monedă o lua de la capăt după fiecare pornire: TRUMP, INJ, CRV și RENDER erau căutate după fiecare repornire;
- GDELT: 3 din 20 de grupuri niciodată, iar fereastra căutării GDELT e de 2 h.

**Schimbarea: rotațiile continuă după repornire** (`pariuai/stiri_bing.py`, `pariuai/stiri_gdelt.py`, `pariuai/news.py`):
- la pornire, `NewsBrain` citește din `surse_stiri` ultima încercare a fiecărui grup Bing și GDELT (`ultima_incercare`, scrisă la fiecare cerere, și cele cu 429);
- la prima cerere de grup după pornire, rotația începe de la grupul căutat cel mai demult (necăutat niciodată = primul), apoi merge pe rând, ca până acum. Fără istoric (prima pornire, teste) ordinea rămâne exact cea veche;
- căutarea pe o singură monedă socotește și căutările de dinainte de repornire: o monedă căutată acum 10 min nu se mai reia; regula de o oră rămâne;
- același ritm: o cerere Bing și una GDELT la ~2 min, niciodată două deodată. Doar citire din `surse_stiri`; nu adaugă tabele; nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu.

**Cifra** (simulare cu codul real, pe pornirile reale din `log` și lista reală a piețelor fără știre la fiecare 10 min; aceleași cereri; cod vechi → nou):
| | ziua de 10.12, 11:05–17:24 (17 porniri) | 24 h (41 de porniri) |
|---|---|---|
| grupuri Bing căutate | **9/27 → 27/27** | 27/27 → 27/27 |
| cel mai vechi grup Bing, la final | 5,2 h → **1,9 h** | 12,0 h → 1,8 h |
| întârzierea căutării (publicare → căutarea grupului), mediana / p90 | — | 62,9 / 177 min → **54,2 / 98 min** |
| GDELT: publicări prinse în fereastra de 2 h | 72,6% → **100%** | 85,6% → 100% |
| căutări pe o singură monedă: monede diferite / cel mult pe o monedă | 13 / 17 → **33 / 4** | 39 / 39 → 44 / 12 |
Numărul de cereri e același (Bing 195 în zi, 717 în 24 h). Pe memoria de pe calculator, codul vechi reproduce exact starea măsurată (grupurile 18–26 necăutate).

**Test:** `tests/test_stiri_21.py`, 4 verificări:
- cele 17 porniri reale din 10.12, prin `NewsBrain` → `fetch_rss` → `surse_stiri` → pornirea următoare: grupuri Bing căutate 27/27 (cod vechi 18/27, ca pe calculator), cel mai vechi la 0,9 h, GDELT 20/20, același număr de cereri;
- fără istoric: ordinea veche, iar poziția `i` pusă din afară (`test_stiri_14`) e respectată;
- după repornire: întâi grupurile necăutate, apoi cel mai vechi; moneda căutată acum 10 min nu se reia; GDELT la fel;
- `NewsBrain` citește încercările numai pe cheile Bing/GDELT, în secunde.
Pică pe codul vechi (`AttributeError: 'Rotatie' … 'inainte'` și 18/27) și trece pe cel nou. Prima variantă (grupul cel mai vechi la fiecare cerere) a picat `test_stiri_14`, care fixează poziția rotației din afară; varianta finală alege grupul cel mai vechi numai la prima cerere după pornire.
Toate cele **116 suite** trec cu cp1252 pe 00ac8daa543e (codul de pe calculator de la 17:47, cu `istoric.py`, `academy.py`, `test_ai_32`, `test_nav_01`) + schimbare (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~8 min).

**Încărcarea: NU.** Garda: 8fb35083d90a „merge bine” la 17:46:22, dar la 17:47:23 a venit 00ac8daa543e (cod nou, altă sarcină), în teste până la 18:02:40, apoi în probă până la 18:12:40. Am așteptat 15 minute (17:48–18:03), în pași de cel mult 5 minute. Pachetul e în `stiri_gata\rularea25\`: `stiri_bing.py`, `stiri_gdelt.py`, `news.py`, `test_stiri_21.py` și `CITESTE.txt` (unde merge fiecare fișier și mtime-urile de bază: `news.py` 1796913561952, `stiri_bing.py` 1796903596605, `stiri_gdelt.py` 1796885080024).

**Verificare pe calculator** (copia de la 18:04): aplicația merge; 195 de piețe; știri noi la 18:02:53; o avertizare [CONT] (C3, TRX). De la instalarea rulării 24 (16:54): **98 de știri, 0 arhivă, 0 cu ora dinaintea citirii, 0 cu ora din viitor**. Citirile din pornire de la 17:36:18 (12 știri) și 18:02:40 (2 știri) sunt toate live. Exemplul problemei de azi, pe viu: la 18:02:41, după repornire, Bing a căutat din nou „injective”, deși instanța de dinainte o căutase la 17:14:56.

**Lecția:** o rotație ținută numai în memorie nu supraviețuiește repornirilor. Cu ~40 de porniri pe zi, orice „pe rând” trebuie să continue de unde a rămas instanța de dinainte, altfel coada nu ajunge niciodată la rând.

**Pentru rularea 26 (în ordinea valorii):**
1. Încărcarea pachetului din `stiri_gata\rularea25\`, după gardă, cu verificarea mtime-urilor de bază. Pe calculator, după instalare: grupurile Bing căutate (din `surse_stiri`, ținta: toate cele 27 într-o oră și ceva), piețele din grupurile 18–26 cu știre nouă, căutările pe o singură monedă care nu se repetă sub o oră după repornire.
2. Legarea: „ChatGPT sees/predicts …” → OPENAIX (ChatGPT ca autor al prognozei); „S&P 500” ca termen de comparație sau calificativ („claiming S&P 500 first”, „$1,000 in the S&P 500”) → SPYX.
3. CoinDesk oficial (FeedBurner întârzie: mediana 113 min în 24 h; 19 din cele 21 de știri CoinDesk live au venit cu peste 44 min întârziere).
4. Anunțurile „Delisting of N Perpetual Contracts” (Bybit) și „Multiple Tokens” (KuCoin): tickerele din descriere, numai la delistări.
5. GDELT: 1 reușită din 17 (12–30 s pe cerere). Cu rotația nouă, toate cele 20 de grupuri sunt încercate; dacă tot 429, se oprește căutarea live (arhiva de 90 de zile rămâne).

## Rularea 26 — 10.12.2026, 18:23 (încărcată la 18:40)

**Rularea 25 verificată:** pachetul (rotațiile Bing/GDELT continuă după repornire) n-a intrat la ora lui: garda a fost ocupată 17:47–18:12, apoi [RADAR] a încărcat 521fac42ad40 (detectat la 18:13:45, instalat la 18:29:27, „merge bine” la 18:39:32). Pe copia de la 18:25 se vede încă starea veche: grupurile Bing 18–26 (RSR…ZRO) n-au nicio cerere în `surse_stiri`, iar cel mai vechi grup căutat (decentraland/melania…) e de acum 379 min. GDELT: 3 reușite din 17. Mtime-urile de bază erau neschimbate (`news.py` 1796913561952, `stiri_bing.py` 1796903596605, `stiri_gdelt.py` 1796885080024), deci l-am încărcat neschimbat, împreună cu schimbarea de mai jos.
Rularea 24 pe calculator: de la instalarea de la 16:54, 123 de știri, 0 arhivă, 0 cu ora dinaintea citirii, 0 cu ora din viitor.

**Măsurătoarea de bază** (copia de la 18:25, ultima știre 18:25; între paranteze, rularea 25):
- știri citite live în 24 h: 934, adică **38,9/oră** (36,3); live + arhivă: 1.064, adică 44,3/oră (44,0);
- piețe cu știre în 24 h: **86** (86); în 7 zile: 102 (101);
- titluri văzute 2.253, legate 47,4% (48,9%);
- întârzierea mediană 9,3 min (9,2), p90 45,4 (44,4);
- duplicate 2,4% (2,2%); povești 775, repetări 31,4% (30,6%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **33 din 92** (30 din 89; acum numărate direct pe lumânări, toate simbolurile): PEPE, RIVER, INJ, TRUMP, CRV, PORTAL, FARTCOIN, POL, RENDER, BCH, SEI, VIRTUAL, DASH, APE…;
- surse: anunțurile burselor KuCoin 12/12, Bitget 12/12, Bybit 4/4; GDELT 3 reușite din 17;
- 30 de legături aleatoare din 24 h (cu regula nouă), verificate manual: **26/30 clare, 4 discutabile, 0 greșite**. Discutabile: „Broadcom Could Benefit From Google ‘Asking For More…’” → GOOGLX; „TSMC Sales Jump … as Nvidia and Apple Supplier…” → AAPLX; „Coinbase One card adds … alongside Bitcoin” → BTC și „Solana Recruits Coinbase…” → COINX (ultimele două, la fel ca în rulările 21–25).

**Studiu: am citit toate legăturile SPYX (51) și OPENAIX (81) din `stiri_vazute`.** Verificările manuale din rulările 24–25 prinseseră 2 greșeli de acest fel; citirea completă a scos 17:
- „S&P” ca firmă, nu indicele: „Kalshi and S&P Dow Jones Indices launch…”, „S&P DJI and Kalshi…”, „…, S&P economist says” (×2), „… After S&P Deal on Canton”;
- „S&P 500” ca descriere a unei companii: „…claiming S&P 500 first” (×2), „Charter’s stock is leading S&P 500 gainers”, „Micron’s stock leads S&P 500 gainers”, „Second-Best Performing S&P 500 Stock”, „Nvidia took Enron’s place on the S&P 500”;
- „S&P 500” ca termen de comparație al unei acțiuni: „$1,000 in the S&P 500? Just $3,324” (×2), „5.7x What the S&P 500 Did”, „While the S&P 500 Turned It Into About $21,500”;
- ChatGPT ca autor al unei prognoze de preț: „ChatGPT Sees XRP at $1.05…”, „We Asked ChatGPT if Ethereum Can Reach $3,000…”, „We Asked ChatGPT AI Which Could Double First…”.

**Schimbarea: legarea scoate aceste omonime** (`pariuai/stiri_alias.py`, `EXCLUDERI`, 9 forme noi):
- S&P ca firmă: S&P Dow Jones Indices, S&P DJI, economist / analist / strateg S&P, „S&P deal”, Platts, Kensho…;
- „S&P 500” urmat de first / company / member / constituent / stock / gainers / losers… La singular: „S&P 500 stocks” rămâne indicele. Plus „place / spot / added / joins … the S&P 500”;
- comparațiile: „$1,000 in the S&P 500”, „what the S&P 500 did”, „while the S&P 500 turned / grew…”;
- ChatGPT: „(we) asked ChatGPT”, „according to ChatGPT”, „ChatGPT predicts / forecasts / price prediction”, „ChatGPT sees / expects … $ / price”. Zona exclusă e numai cuvântul „ChatGPT”, deci moneda prognozată rămâne legată (XRP, ETH…). Prima variantă scotea și XRP din „ChatGPT Sees XRP at $1.05”, pentru că zona acoperea tot textul până la preț; varianta finală folosește o privire înainte (lookahead).
Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele.

**Cifra** (legarea reluată cu codul real pe toate titlurile din memorie, 178 de piețe; vechi → nou):
- titluri distincte cu legătura schimbată: **17 din 6.484**, toate legături greșite scoase (SPYX 14, OPENAIX 3). **0 legături corecte pierdute**, 0 adăugate;
- știrile legate de SPYX în 7 zile: 53 → **38** (15 greșite scoase, 28%); în 24 h: 18 → 14. OPENAIX în 7 zile: 78 → 77;
- titlurile de control rămân legate la fel: indicele („S&P 500 futures hold flat…”, „Dow, S&P 500, Nasdaq Futures Slip…”, „59% of Stocks Now Beat the S&P 500”) și OpenAI ca firmă („ChatGPT ad business hits $1B run rate…”, „OpenAI says ChatGPT error rates…”).

**Test:** `tests/test_stiri_22.py`, 3 verificări:
- cele 17 titluri reale, fără piața greșită și cu moneda prognozată păstrată;
- 13 titluri de control, legate la fel;
- zona ChatGPT nu cuprinde moneda.
Pică pe codul vechi (OPENAIX pe „ChatGPT Sees XRP…”, SPYX pe „claiming S&P 500 first”) și trece pe cel nou. Toate cele **123 de suite** trec cu cp1252 pe 521fac42ad40 (codul de pe calculator de la 18:25, cu [RADAR] 18:13) + pachetul rulării 25 + schimbare (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~6 min). Pachetul singur: 122/122.

**Încărcarea:** garda: 521fac42ad40 în probă până la 18:39:27, „merge bine” la 18:39:32. Am reverificat la 18:39:45 mtime-urile (`news.py` 1796913561952, `stiri_bing.py` 1796903596605, `stiri_gdelt.py` 1796885080024, `stiri_alias.py` 1796903596615, neschimbate) și am încărcat la 18:40 șase fișiere: `stiri_bing.py`, `stiri_gdelt.py`, `news.py`, `stiri_alias.py`, `test_stiri_21.py`, `test_stiri_22.py`. Copia lor e în `stiri_gata\rularea26\`.
În aceeași jumătate de minut au încărcat și [AI] (18:39:47: `experiment_c01.py`, `academy.py`, `test_ai_33`, `test_comp_03`) și [LAB] (18:39:48: `laborator.py`, `validare*.py`, `contabilitate_schema.py`, `test_lab_23`). Supraveghetorul a detectat amprenta 31c9ad8ca153 la 18:40:18. Am recalculat amprenta (aceeași funcție ca `run.code_hash`, ordinea și căile ca pe Windows; verificată pe 521fac42ad40): 31c9ad8ca153 = codul de la 18:25 + toate cele trei încărcări. Deci fișierele mele sunt în ea, iar testele le rulează împreună.

**Lecția:** o greșeală găsită în verificarea manuală a 30 de legături arată un tip de greșeală, nu un singur caz. Citind toate cele 51 de titluri SPYX au ieșit 14 greșite, nu 2. Când eșantionul prinde o legătură greșită, citesc toate legăturile acelei piețe.

**Pentru rularea 27 (în ordinea valorii):**
1. Pe calculator, după instalare:
   - grupurile Bing căutate (ținta: toate cele 27 într-o oră și ceva, iar grupurile 18–26 cu cereri);
   - piețele din grupurile 18–26 cu știre nouă;
   - căutările pe o singură monedă, fără repetare sub o oră după repornire;
   - legăturile SPYX/OPENAIX noi.
2. CoinDesk oficial: FeedBurner întârzie.
3. Anunțurile „Delisting of N Perpetual Contracts” (Bybit) și „Multiple Tokens” (KuCoin): tickerele din descriere, numai la delistări.
4. GDELT: 3 din 17. Dacă tot dă 429 cu rotația nouă, se oprește căutarea live.
5. Aceeași citire completă pentru alte piețe cu multe legături (COINX, AAPLX, GOOGLX, QQQX/US100): discutabilele care se repetă (Coinbase ca loc de tranzacționare sau partener, „Apple supplier”).

**Verificarea (pasul 6):** 31c9ad8ca153 (cu [AI] și [LAB]) a trecut testele pe Windows. A fost **instalat la 18:57:45** și a primit **„merge bine” la 19:07:49**. În cloud, aceeași amprentă: 125/125 de suite trec cu cp1252. Pe copia de la 19:05:
- aplicația merge: 195 de piețe, știri noi (19:00, 19:02, 19:04), calea rapidă (19:04:22, 280 ms), prețurile la minut (60 de piețe, 0 erori), Academia, rețeaua în umbră. Seriile Fed n-au putut fi descărcate (RemoteDisconnected); nu vine de la știri;
- **rotația continuă după repornire:** prima căutare de grup Bing a fost grupul 18 (RSR/RUNE/SEI/SHIB/SNX, 19:00:05), necăutat niciodată până acum, apoi grupul 19 (SOON/SPK/SPX/STRK, 19:04:07). Pe codul vechi, căutarea ar fi pornit de la grupul 0 (cardano…);
- căutările pe o singură monedă au mers pe monede noi: apecoin (18:57:47, 3 articole), celestia (19:02:06, 1 articol). APE era pe lista piețelor cu volum fără știre, iar TIA era într-un grup necăutat; acum amândouă au știre în 24 h, la fel ca SHIB (din grupul 18);
- GDELT a pornit tot de la grupurile necăutate (worldcoin/world liberty/stellar, plasma/tezos/yearn/zcash, layerzero), dar 3 cereri din 3 au primit 429. Punctul 4 pentru rularea 27 rămâne;
- 15 știri de la instalare, 0 cu ora din viitor. 5 au intrat ca arhivă: cele 5 titluri Bing din prima citire a unor chei citite acum pentru prima dată (APE ×3, SHIB, TIA, publicate între 08:04 și 14:57). Asta e convenția pornirii la rece („sursă nouă = arhivă”, rularea 23), deci e corect: aplicația nu căutase niciodată acele nume;
- nicio știre nouă legată de SPYX / OPENAIX de la instalare.

## Rularea 27 — 10.12.2026, 19:23 (încărcată la 19:45)

**Rularea 26 verificată:** 31c9ad8ca153 (rotațiile continuă + legarea SPYX/OPENAIX) „merge bine” la 19:07:49; apoi 8d6d15a9c592 (altă sarcină), instalat la 19:25:28, „merge bine” la 19:35:32. Pe copia de la 19:24:
- **rotația Bing continuă**: după instalarea de la 18:57, grupurile 18–24 (RSR…SNX, SOON…STRK, STX…SYRUP, TAO/TIA…, TRUMP…, WIF/WLD/WLFI, XLM…) au fost căutate pe rând, la 19:00–19:24, pentru prima dată de la introducerea Bing;
- căutările pe o singură monedă au mers fiecare pe altă monedă (apecoin, celestia, worldcoin, dogwifhat, justin sun, raydium, layerzero), fără repetare;
- piețe noi cu știre: APE, TIA, SHIB, WLD, SUSHI, WIF. Piețele cu volum fără știre: **33 → 27 din 92**;
- 43 de știri de la instalare, 0 cu ora din viitor. 8 au intrat ca arhivă: toate sunt primele citiri ale unor căutări Bing făcute acum pentru prima dată (APE ×3, SHIB, TIA, WLD, SUSHI, WIF), adică pornire la rece, ca la orice sursă nouă;
- o singură știre nouă legată de OPENAIX („Nvidia Is Now Guaranteeing Up to $105 Billion of OpenAI’s Da…”, corectă). Niciuna de SPYX;
- GDELT: 2 reușite din 19 grupuri (429 la celelalte). Rotația nouă le încearcă pe toate, deci 429 nu vine de la ordinea căutărilor.

**Măsurătoarea de bază** (copia de la 19:24, ultima știre 19:24; între paranteze, rularea 26):
- știri citite live în 24 h: 956, adică **39,8/oră** (38,9); live + arhivă: 1.072, adică 44,7/oră (44,3);
- piețe cu știre în 24 h: **91** (86); în 7 zile: 106 (102);
- titluri văzute 2.272, legate 47,5% (47,4%);
- întârzierea mediană 9,7 min (9,3), p90 41,9 (45,4);
- duplicate 2,6% (2,4%); povești 785, repetări 31,2% (31,4%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **27 din 92** (33 din 92);
- surse: anunțurile burselor KuCoin 14/14, Bitget 14/14, Bybit 5/5; GDELT 2/19;
- 30 de legături aleatoare din 24 h, verificate manual: **27/30 clare, 3 discutabile, 0 greșite**. Discutabile: „Nvidia-backed Nscale halts work on Anthropic data center…” → NVDAX (Nvidia ca investitor); „Lagarde calls digital euro ‘much better’ than stablecoins…” → EUR (prin „Lagarde”); „Magnite at Wells Fargo TMT Summit: CTV gains and Google upside” → GOOGLX.

**Studiu: 9 din cele 27 de piețe cu volum fără știre nu puteau fi căutate deloc.** Căutarea Bing pe o singură monedă (rularea 21) folosește numai numele fără echivoc (`stiri_gdelt.termeni`). Pentru monedele ale căror nume sunt cuvinte obișnuite, `grup_moneda` dă None și moneda se sare mereu:
- PEPE **3,41 mil. USD** în 24 h (cea mai mare piață fără știre), RIVER 2,03, PORTAL 0,67, POL 0,59, DASH 0,45, MUBARAK 0,30, LDO 0,23, JTO 0,13, JUP 0,11;
- adică **7,9 din cele 17,2 mil. USD** fără știre (46%);
- în toată memoria (6.625 de titluri distincte, 8–10.12) au împreună 6 titluri legate: PEPE 2, POL 3, JUP 1. În ultimele 48 h, niciun titlu citit (fluxuri directe și Bing) nu numea PEPE, deși presa crypto scrie zilnic despre el (căutare pe web, 10.12: „PEPE Falls 7% as Trading Volumes Surge…”, prognoze FXStreet, CoinTurk).
Am citit în același timp toate legăturile COINX (83), AAPLX (71) și GOOGLX (117), plus 90 de legături NVDAX alese la întâmplare (punctul 5 din plan). Greșeli de același fel, puține pe fiecare tip: Coinbase ca loc al unui transfer („… Bitcoin moves to Coinbase”, „… to Coinbase Prime”) sau ca creditor („to Repay Coinbase Loan”) ×10, „Coinbase Discount” ×2, rapoartele de piață („Market 2026-2031 Featuring Profiles of …”) ×4, „Former Google/Apple executive” ×5, „Apple Hospitality” ×1. Le-am lăsat pentru o rulare viitoare (cele mai multe pe o singură piață, COINX: ~13 din 83).

**Schimbarea: căutarea pe o singură monedă și pentru monedele cu nume obișnuite** (`pariuai/stiri_bing.py`):
- `CALIFICATE`: pentru cele 9 monede, o interogare cu cuvinte crypto lângă nume: „"pepe coin" OR "pepe memecoin" OR "pepe price" OR "PEPE token"”, „"Polygon POL" OR "POL token"…”, „"Lido DAO" OR "Lido Finance"…”, „"Jupiter Exchange" OR "JUP token"…”;
- `FiltruCalificat`: un titlu intră numai dacă `news.tag_symbols` l-ar lega de moneda căutată. Condițiile:
  - „$TICKER” sau un nume fără echivoc („Polygon Labs”, „Lido DAO”, „Jito Labs”, „Jupiter Exchange”), oricând;
  - tickerul cu majuscule, oricând, dacă nu e pe lista tickerelor care cer context (RIVER, PORTAL, DASH le cer);
  - numele obișnuit („pepe”, „polygon”, „lido”, „jito”, „Jupiter”) numai cu context crypto;
  - „DoorDash” (acțiunea DASH) se exclude;
- `Rotatie._urmatoarea_lipsa` folosește `grup_moneda(b) or grup_calificat(b)`. Rotația grupurilor, GDELT, legarea și ritmul (o cerere Bing la ~2 min) rămân aceleași. Prima citire a fiecărei căutări noi intră ca arhivă, ca la orice sursă nouă.
Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele.

**Cifra** (simulare cu codul real, lista reală de la 19:24: 27 de piețe, după volum; o cerere la 120 s, 3 h; vechi → nou):
- piețe cu volum fără știre care pot fi căutate: **18 → 27 din 27**; volumul lor: **9,2 → 17,2 mil. USD** (54% → 100%);
- căutate în 3 h: 18 → **27**. Primele două căutări sunt acum PEPE (0 min) și RIVER (4 min), cele mai mari piețe fără știre;
- aceleași 90 de cereri; 44 sunt tot căutări de grup.
Câte știri aduce fiecare căutare nu se poate măsura din cloud: Bing nu dă RSS aici (WebFetch: pagină fără articole, 10.12). Se măsoară pe calculator la rularea 28.

**Test:** `tests/test_stiri_23.py`, 4 verificări:
- lista reală de la 19:24: codul vechi putea căuta 18 piețe, cel nou pe toate 27; grupurile obișnuite rămân neschimbate;
- 29 de titluri (reale și construite pentru omonime): 16 intră și toate se leagă de moneda căutată; 13 nu intră („Pepe’s Pizzeria”, „Pepecoin”, „DoorDash (DASH)”, „Amazon River”, „Member Portal Breach”, „Lido beach”, „Jupiter's moons”, „Polygon postpones … hard fork” fără context);
- rotația pe lista reală, 3 h: 27/27 de monede căutate, PEPE și RIVER primele, o cerere la cel mult 110 s;
- un flux Bing „pepe coin” cu 5 titluri: intră o singură știre, legată de PEPE și disponibilă la citire. Se sar cotația, titlul fără context, cel citit direct și cel mai vechi de 12 h.
Pică pe codul vechi (`AttributeError: … 'grup_calificat'`) și trece pe cel nou. `test_stiri_17` folosea PEPE ca exemplu de monedă care nu se caută; acum folosește BTC, cu aceeași verificare. Toate cele **128 de suite** trec cu cp1252 pe 8d6d15a9c592 (codul de pe calculator de la 19:24) + schimbare (`OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~8 min).

**Încărcarea:** garda: 8d6d15a9c592 „merge bine” la 19:35:32, nicio actualizare nouă până la 19:45:02. Am reverificat mtime-urile (`stiri_bing.py` 1796920799546, `test_stiri_17.py` 1796903596966, neschimbate) și am încărcat la 19:45 `stiri_bing.py`, `test_stiri_17.py` și `test_stiri_23.py`. Copia lor e în `stiri_gata\rularea27\`.

**Lecția:** o piață poate rămâne fără știri din cauza unei reguli de precizie, nu din lipsă de știri. Regula „nu căuta cuvinte obișnuite” era corectă pentru grupuri, dar excludea tocmai cea mai mare piață fără știre. Acum, pentru fiecare piață care rămâne fără știre, verific întâi dacă aplicația o poate căuta.

**Pentru rularea 28 (în ordinea valorii):**
1. Pe calculator, după instalare: căutările calificate din `surse_stiri` (cheile `Bing ("pepe coin" …)`, `Bing ("RIVER token" …)`…), cu titluri și erori, și știrile noi legate de PEPE, RIVER, PORTAL, POL, DASH, MUBARAK, LDO, JTO, JUP. Ținta: piețele cu volum fără știre sub 27 din 92. Legăturile lor verificate manual, toate.
2. Legarea COINX (~13 din 83 greșite): Coinbase ca loc al transferului, ca creditor sau ca indicator („Coinbase Discount/Premium”). Plus rapoartele de piață „Featuring Profiles of …” și „former/ex-<firmă> executive”.
3. CoinDesk oficial: FeedBurner întârzie (mediana 84 min).
4. GDELT: 2/19 și cu rotația nouă, deci 429 nu vine de la ordine. De oprit căutarea live; arhiva de 90 de zile rămâne.

**Verificarea (pasul 6):** amprenta 8687b11cb519 (detectată la 19:45:37) e exact codul testat aici. Am recalculat-o ca `run.code_hash`: codul de la 19:24 + cele 3 fișiere ale mele, nimic altceva. A fost **instalată la 20:01:47 cu toate testele trecute** și a primit **„merge bine” la 20:11:53**. Pe copia de la 20:12:
- aplicația merge: 195 de piețe, știri noi, calea rapidă (20:04:21), prețurile la minut (60 de piețe, 0 erori), rețeaua în umbră;
- **căutările calificate merg pe calculator**:
  - 20:01:49 PEPE („"pepe coin" OR …”): HTTP 200, 1 titlu, „Pepe Price Prediction: 48.93 RSI, weak volume and a rebound attempt after a 3.74% daily drop” (blockchain.news), legat de PEPE;
  - 20:06:06 RIVER: HTTP 200, 0 titluri;
  - 20:10:11 PORTAL: HTTP 200, 1 titlu, „What Is Portal? The Web3 Gaming Hub Behind the PORTAL Token” (coingabbar.com), legat de PORTAL.
  Prima citire a fiecărei căutări noi intră ca arhivă (ora = publicare + 15 min, înainte de citire);
- piețele cu volum fără știre în 24 h: **27 → 21 din 92**. PEPE, cea mai mare, și PORTAL au acum știre prin căutarea nouă; restul au primit știri pe alte căi;
- 7 știri de la instalare, 0 cu ora din viitor.

## Rularea 28 — 10.12.2026, 20:23 (încărcată la 20:45)

**Rularea 27 verificată:** 8687b11cb519 (căutarea Bing pe o singură monedă și pentru monedele cu nume obișnuite) „merge bine” la 20:11:53; apoi d0ceca6f2c91 (altă sarcină), detectat la 20:13:10, instalat la 20:35:00. Pe copia de la 20:24, de la instalarea de la 20:01:47:
- căutările calificate merg: PEPE („"pepe coin" OR …”, 1 titlu, legat de PEPE), PORTAL (1 titlu, legat de PORTAL), RIVER, POL, DASH, MUBARAK (HTTP 200, 0 titluri care trec filtrul în 12 h). LDO, JTO, JUP nu ajunseseră încă la rând;
- piețele cu volum fără știre în 24 h: **27 → 21 din 92** (PEPE și PORTAL prin căutarea nouă; restul pe alte căi). Rămase: RIVER 2,06 mil. USD, INJ 1,64, TRUMP 1,64, CRV, FARTCOIN, POL, RENDER, SEI, DASH, VIRTUAL, MUBARAK, TRX, RAY, ZRO, PENGU, LDO, NIGHT, SYN, WLFI, JTO, JUP (11,6 mil. USD împreună);
- 30 de știri de la instalare, 0 cu ora din viitor; 2 arhivă (primele citiri ale căutărilor PEPE și PORTAL, pornire la rece).
Lecție: o căutare care răspunde 200 cu 0 titluri nu e o eroare, dar nici o sursă. Pentru INJ, TRUMP, FARTCOIN, RENDER, SEI, VIRTUAL, RAY, ZRO, PENGU, NIGHT, SYN, WLFI, căutarea Bing pe nume a dat 0 titluri în 12 h la fiecare încercare.

**Măsurătoarea de bază** (copia de la 20:24, ultima știre 20:24; între paranteze, rularea 27):
- știri citite live în 24 h: 992, adică **41,3/oră** (39,8); live + arhivă: 1.099, adică 45,8/oră (44,7);
- piețe cu știre în 24 h: **97** (91); în 7 zile: 111 (106);
- titluri văzute 2.268, legate 48,5% (47,5%);
- întârzierea mediană 9,9 min (9,7), p90 41,9 (41,9);
- duplicate 2,6% (2,6%); povești 802, repetări 31,3% (31,2%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **21 din 92** (27 din 92);
- surse: anunțurile burselor KuCoin 11/11, Bitget 11/11, Bybit 4/4; GDELT 2 reușite din 20 de grupuri (ultima încercare a fiecăruia; 429 la celelalte, 11–16 s pe cerere);
- 30 de legături aleatoare din 24 h, verificate manual: **27/30 clare, 3 discutabile, 0 greșite**. Discutabile: „Nvidia-backed CoreWeave prepares for an AI winter” → NVDAX (Nvidia ca investitor); „Strategy, Coinbase stocks rally on Google's new research” → GOOGLX (Google ca autor al studiului); „Aker shares slide after Nscale pauses $45bn Anthropic data centre project” → ANTX (Anthropic ca client).

**Studiu: întârzierea pe sursă, 24 h.** Coada de peste 30 min vine din trei surse: Yahoo 101 din 417 (mediana 19,7 min), CoinDesk 17 din 20 (mediana **84,5 min**, p90 391), Coinpedia 7 din 7. Celelalte fluxuri directe: mediana 1–7 min (The Block 1,4, CryptoSlate 1,6, Crypto Briefing 2,7, MarketWatch 3,1). CoinDesk se citește numai prin copia FeedBurner, care rămâne în urmă. Fără „Live updates” (titlul unui blog live se schimbă după publicare, deci întârzierea lui e umflată):
- 24 h: 15 știri CoinDesk live, mediana **65 min**, 12 peste 30 min. Exemple: „Fed raises interest rates by 25 basis points, expects at least two more hikes next year” citită după **60 min**, „U.S. CPI fell in November, but core inflation pressures remained…” după **150 min**, „Bitcoin falls back to $49,000 ahead of U.S. CPI inflation report” după 65 min;
- 7 zile: 29 de știri, mediana 79 min, 24 peste 30 min;
- pe poveștile din memorie (`stiri_poveste`, aceeași poveste de la orice sursă): dacă CoinDesk ar fi venit cu ~3 min după publicare (ca fluxurile directe de mai sus), **9 din 15** povești din 24 h ar fi intrat mai devreme, cu mediana **41 min** (p75 56); 6 dintre ele sunt BTC/MACRO. În 7 zile: 20 din 29, mediana 54 min.
Fluxul oficial (`https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml`) e adresa butonului RSS de pe coindesk.com (25 de știri; verificat de Feeder în octombrie 2026). robots.txt nu oprește `/arc/outboundfeeds` pentru niciun cititor (citit azi). Din cloud tot nu se poate citi (WebFetch: client_error, 20:28). Pe 6–8.12, codul vechi (feedparser cu antetul lui) nu adusese nicio știre din el în 36 h, fără să se știe eroarea. Acum, cu `Cititor`, eroarea exactă se vede în `surse_stiri`.

**Schimbarea: CoinDesk direct, pe lângă FeedBurner** (`pariuai/stiri_surse.py`):
- sursă nouă „CoinDesk (oficial)”, la 2 min, cu cheie proprie în `surse_stiri`; FeedBurner rămâne rezervă;
- aceeași știre are același id în ambele fluxuri (titlu + zi, `news._id`), deci intră o singură dată, de la fluxul care o aduce primul. Copia târzie nu schimbă nici sursa, nici ora de disponibilitate. Jurnalul `stiri_vazute` le vede pe amândouă;
- prima citire după instalare e pornire la rece (arhivă, ca la orice sursă nouă); după repornirile următoare, continuare (live).
Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele.

**Cifra:** pe datele de acum, 24 h: întârzierea CoinDesk mediana 65 min (fără blogurile live), 12/15 peste 30 min, iar cu fluxul direct ar intra mai devreme 9 povești din 15 (mediana 41 min). Cifra reală (întârzierea „CoinDesk (oficial)” și câte povești aduce primul) se măsoară pe calculator la rularea 29. Dacă fluxul dă eroare (403/404), sursa rămâne în `surse_stiri` cu eroarea ei și nu oprește nimic.

**Test:** `tests/test_stiri_24.py`, 4 verificări:
- fluxul oficial e în `SURSE`, cu cheie proprie, la ≤ 2 min, cerut în același ciclu cu FeedBurner;
- `NewsBrain` cu cele două fluxuri: pornirea la rece = arhivă; știrile noi din fluxul oficial intră live, cu sursa „CoinDesk (oficial)”; când FeedBurner le aduce mai târziu (și cu apostrof drept în loc de cel tipografic), nu intră a doua oară și ora lor nu se schimbă; `surse_stiri` 3/3 pentru fiecare;
- titluri CoinDesk reale (10.12): forma tipografică și cea dreaptă dau același id în aceeași zi;
- măsurătoarea arată sursa oficială separat.
Pică pe codul vechi („fluxul oficial CoinDesk lipsește din SURSE”) și trece pe cel nou. `test_stiri_02` interzicea orice adresă `/arc/outboundfeeds` (sursa moartă din 8.12). Acum o acceptă numai ca sursă separată, cu FeedBurner păstrat. Toate cele **131 de suite** trec cu cp1252 pe d0ceca6f2c91 (codul de pe calculator de la 20:13) + schimbare (amprenta 01b8b27ff671; `OMP_WAIT_POLICY=PASSIVE`, trei deodată: ~6 min).

**Încărcarea:** garda: d0ceca6f2c91 în teste de la 20:13:10, instalat la 20:35:00, în probă până la 20:45:00, „merge bine” la 20:45:06. Am reverificat la 20:45:35 mtime-urile (`stiri_surse.py` 1796910431452, `test_stiri_02.py` 1796716482229, neschimbate; amprenta de pe calculator = d0ceca6f2c91, baza testată) și am încărcat la 20:45:44 `stiri_surse.py`, `test_stiri_02.py` și `test_stiri_24.py`. Copia lor e în `stiri_gata\rularea28\`.

**Lecția:** o sursă „moartă” poate fi moartă doar pentru cititorul care a încercat-o. Fluxul oficial CoinDesk a fost scos pe 8.12 după o eroare văzută din cloud și 0 știri pe calculator, fără codul erorii. De atunci, întârzierea copiei FeedBurner a costat ~1 oră la fiecare știre CoinDesk, inclusiv la Fed și CPI. O sursă scoasă trebuie reîncercată cu starea ei măsurată (`surse_stiri`), nu ștearsă pe o presupunere.

**Pentru rularea 29 (în ordinea valorii):**
1. Pe calculator: `surse_stiri` „CoinDesk (oficial)” (cereri, reușite, HTTP, eroare, ms) și știrile cu sursa „CoinDesk (oficial)”: întârzierea (mediana; ținta: sub 10 min față de 65) și câte povești aduce înaintea FeedBurner. Dacă dă 403/404: notez codul și scot sursa (fără ocoliri ale blocării).
2. Piețele cu volum fără știre (21 din 92): Bing pe nume dă 0 titluri pentru INJ, TRUMP, FARTCOIN, RENDER, SEI, VIRTUAL, RAY, ZRO, PENGU, NIGHT, SYN, WLFI. De căutat surse cu acoperire pe monede (anunțurile proiectelor, calendare de deblocări B16).
3. Legarea COINX (~13 din 83 greșite): Coinbase ca loc al transferului, ca creditor sau ca indicator („Coinbase Discount/Premium”), plus rapoartele „Featuring Profiles of …” și „former/ex-<firmă> executive”.
4. GDELT: 2 din 20 de grupuri și 11–16 s pe cerere. De oprit căutarea live; arhiva de 90 de zile rămâne.

**Verificarea (pasul 6):** prima încărcare a fost respinsă, din altă cauză decât schimbarea mea:
- supraveghetorul a detectat d66ecb74533e la 20:45:36, cu 8 s înainte de fișierele mele. Erau [LAB] r27 de la 20:45:15, apoi [RADAR] r23 la 20:45:38 și eu la 20:45:43;
- la 21:03:57, **respinsă**: `test_radar_17.py` (`radar_control.pagina(lipsa) == {"exista": False, "as_of": …}`, culoarul [RADAR]). La revenirea la d0ceca6f2c91 au dispărut și fișierele mele (`test_stiri_24.py` șters, `stiri_surse.py` și `test_stiri_02.py` vechi);
- în cloud, același set combinat (d0ceca6f2c91 + [LAB] + [RADAR] + eu, amprenta c9c0735f5ec3) trecea **133/133** cu cp1252, inclusiv `test_radar_17`. Deci pe Windows a picat o verificare a [RADAR], nu una a știrilor;
- [RADAR] a reîncărcat la 21:05 (42687cf0e2fd, fără fișierele mele). La 21:20:49, **respinsă**: `test_lab_24.py`, culoarul [LAB].
**Reparația (o încercare):** la 21:20:49 garda era liberă (nicio probă, ultimul eveniment „respinsă”). Codul de pe calculator era din nou d0ceca6f2c91, exact baza pe care am testat. Am reîncărcat neschimbate cele 3 fișiere la **21:21:34**, după ce am reverificat mtime-urile (1796910431452, 1796716482229). Supraveghetorul a detectat **01b8b27ff671** la 21:21:51. E amprenta testată aici (131/131), fără fișierele altor culoare. Instalarea și „merge bine” se verifică la rularea 29.
**Lecția:** când trei culoare încarcă în același minut, supraveghetorul pornește testele pe primul fișier nou și le respinge pe toate dacă pică unul. Revenirea șterge și fișierele noi ale celorlalți. O încărcare singură, pe o amprentă cunoscută, intră curat.

## Rularea 29 — 10.12.2026, 21:23 (pachet gata și testat, NEÎNCĂRCAT: garda ocupată 21:43–21:58; îl încarcă rularea 30 din `stiri_gata\rularea29\`)

**Rularea 28 verificată:** 01b8b27ff671 (CoinDesk direct, pe lângă FeedBurner) a fost **instalat la 21:41:16**, cu toate testele trecute. Pe copia de la 21:47:
- **„CoinDesk (oficial)”: HTTP 429 la 3 cereri din 3** (21:41–21:45, 1,4 s fiecare). FeedBurner, în același timp: 3/3, 25 de titluri. Deci fluxul oficial refuză cititorul aplicației chiar de la prima cerere, la 2 min distanță, nu din cauza frecvenței. Regula din rularea 28 rămâne: fără ocoliri ale blocării (alt antet, alt cititor);
- apoi 291e82726d70 (01b8b27ff671 + [AI] de la 21:37: `brain.py`, `tranzactii_minte.py`, `test_ai_34`) a fost **respins la 21:49:57** pe `test_ai_31.py` (`PermissionError: [WinError 32]` la ștergerea unui fișier temporar, deci un test instabil pe Windows, nu o eroare de cod). Supraveghetorul a revenit la d0ceca6f2c91, așa că fișierele CoinDesk au dispărut din nou;
- la 21:52:31 a fost detectat 42687cf0e2fd: d0ceca6f2c91 + pachetul [RADAR], aceeași amprentă respinsă la 21:20:49 pe `test_lab_24`.
Lecție: un flux care răspunde 429 de la prima cerere nu e o sursă, ci un refuz. Schimbarea CoinDesk **nu se reîncarcă așa cum e**. Rularea 30 decide: o scoate sau o lasă cu pauză după 429 (Retry-After), măsurată în `surse_stiri`.

**Măsurătoarea de bază** (copia de la 21:26, ultima știre 21:26; între paranteze, rularea 28):
- știri citite live în 24 h: 1.019, adică **42,5/oră** (41,3); live + arhivă: 1.121, adică 46,7/oră (45,8);
- piețe cu știre în 24 h: **100** (97); în 7 zile: 113 (111);
- titluri văzute 2.276, legate 49,3% (48,5%);
- întârzierea mediană 10,2 min (9,9), p90 41,1 (41,9);
- duplicate 2,4% (2,6%); povești 824, repetări 31,0% (31,3%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **19 din 92** (21): RIVER 2,13 mil. USD, INJ 1,68, CRV, FARTCOIN, POL, RENDER, SEI, DASH, VIRTUAL, MUBARAK, TRX, RAY, ZRO, PENGU, LDO, NIGHT, SYN, JTO, JUP (10,0 mil. USD împreună). TRUMP și WLFI au acum știre;
- surse: anunțurile burselor KuCoin 26/26, Bitget 26/26, Bybit 9/9; GDELT 1 reușită din 20 de grupuri (429 la celelalte, 9–23 s pe cerere);
- 30 de legături aleatoare din 24 h (cu regula nouă), verificate manual: **28/30 clare, 2 discutabile, 0 greșite**. Discutabile: „Palantir Expands 'Sovereign AI' Strategy As Anthropic, OpenAI Competition Grows” → OPENAIX (OpenAI ca concurent); „Vitalik Buterin proposes simpler Bitcoin quantum upgrade…” → ETH (prin „Vitalik Buterin”, știrea e despre Bitcoin).

**Studiu: am citit toate cele 90 de titluri legate acum de COINX** (legarea reluată cu codul de acum pe toate cele 6.923 de titluri distincte din memorie, 8–10.12; 6 legături COINX vechi veneau din rezumat și nu mai există). **11 greșite**, de trei feluri:
- Coinbase ca loc al unui transfer (×5): „3,639 Bitcoin worth $170M moved to Coinbase Institutional”, „4,836 Bitcoin worth $230M moves from Coinbase to unknown wallet”, „Ireland reportedly moves 500 Bitcoin from seized drug stash to Coinbase Prime”, „Another $24M of Irish Drug Dealer's 'Lost' Bitcoin Moves to Coinbase” (×2);
- Coinbase ca creditor (×4): „… Sells 28% of Its BTC to Escape Coinbase Debt”, „… to clear Coinbase debt”, „… to Repay Coinbase Loan” (×2);
- „Coinbase Discount” (×2), indicatorul de preț al bitcoinului, nu acțiunea.
Rămân legate, corect: „Coinbase moves 100 million USDC from institutional wallet…” (Coinbase e subiectul), „From Coinbase to Bitcoin Devs, Crypto Gears Up…”. Discutabile lăsate: „Crypto.com leads … rankings …, ahead of Coinbase and Kraken”, „Bronx man charged … in Coinbase impersonation fraud”.
În toată memoria, aceleași feluri de greșeli la alte acțiuni: fostul angajat („Intellicheck adds ex-Google, Meta executive to its board”, „… Former Google Privacy … Executive …”, „… Former Tesla Korea Sales Executive as Co-CEO”, „Former Apple Executive … Elected to Cineverse Board”), rapoartele de piață cu lista firmelor („… Market Report 2027-2037 Profiles Cloudflare, Google, IBM & 59 Other Key Players”, „… Featuring Profiles of Microsoft, Google, …”, „… Featuring Google, Clarifai, …, NVIDIA & Other Key Players”; regula veche prindea numai „Profiling”) și REIT-ul „Apple Hospitality”.

**Schimbarea: legarea scoate bursa când e doar loc, fostul angajat și lista din rapoarte** (`pariuai/stiri_alias.py`, `EXCLUDERI`, 6 reguli):
- `zone_excluse`: dacă regula are grupul numit `z`, zona exclusă e numai grupul (de ex. „Coinbase Prime”), nu toată potrivirea. Așa moneda mutată (BTC) rămâne legată;
- transferul: verb (move / send / transfer / deposit / withdraw / flow) + un activ mutat (sumă, BTC, ETH, USDC, tokenuri…) + „to / from / into … Coinbase|Robinhood (Prime, Institutional, custody, wallet…)”. Fără activ nu se aplică, ca „SEC sends Wells notice to Coinbase” și „SEC withdraws from Coinbase case” să rămână legate;
- creditorul: „repay / clear / escape / pay off … Coinbase debt / loan”;
- indicatorul: „Coinbase Premium / Discount (Index / Gap)”;
- fostul angajat: „former / ex-<firmă cu piață pe Kraken>” urmat, în cel mult 5 cuvinte, de o funcție (executive, CEO, director, engineer, researcher…). „Nvidia … investigates ex-sales chief” rămâne legat;
- rapoartele: „Profiles / Profiling / Featuring (Profiles of) … Key Players”, până la sfârșitul titlului; plus „Apple Hospitality”.
Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele.

**Cifra** (legarea reluată cu codul real pe toate cele 6.923 de titluri, 178 de piețe; vechi → nou):
- titluri cu legătura schimbată: **19**, adică **21 de legături greșite scoase** (COINX 11, GOOGLX 5, AAPLX 2, METAX 1, TSLAX 1, NVDAX 1). **0 legături corecte pierdute, 0 adăugate**. BTC rămâne legat în toate cele 11 titluri COINX;
- titlurile legate de COINX: 90 → **79** (12% erau greșite); știrile COINX în 7 zile: 83 → **73**, în 24 h: 32 → 29. GOOGLX în 7 zile: 105 → 100.

**Test:** `tests/test_stiri_25.py`, 3 verificări:
- cele 19 titluri reale, fără piața greșită și cu BTC păstrat;
- 20 de titluri de control (reale și construite pentru marginile regulilor), legate la fel: Coinbase subiect („Coinbase moves 100 million USDC…”, „SEC sends Wells notice to Coinbase”, „Luxembourg grants EMI license to Coinbase”, „Coinbase launches bitcoin-backed loans…”), „ex-sales chief”, „Profiling …”;
- zona exclusă e numai numele bursei sau al firmei, nu și moneda mutată.
Pică pe codul vechi (toate cele 19 titluri rămân legate greșit) și trece pe cel nou. Toate cele **132 de suite** trec cu cp1252 pe 01b8b27ff671 (codul de pe calculator de la 21:24) + schimbare (amprenta c4521d36c07e; `OMP_WAIT_POLICY=PASSIVE`, trei deodată: 6 min 47 s).

**Încărcarea: NEÎNCĂRCAT.** Garda a fost ocupată tot timpul, de la 21:43 la 21:58 (4 verificări):
- 01b8b27ff671 în probă până la 21:51:16;
- 291e82726d70 în teste de la 21:41:47, respins la 21:49:57;
- 42687cf0e2fd ([RADAR]) în teste de la 21:52:31.
Testele de pe calculator durează ~20 min, deci peste fereastra de 15 min. Pachetul e în `stiri_gata\rularea29\` (`stiri_alias.py`, `test_stiri_25.py`). Baza: `stiri_alias.py` cu mtime 1796920799196 (neschimbat în d0ceca6f2c91). Depinde numai de `stiri_alias.py`, nu și de fișierele CoinDesk.

**Lecția:** o eroare de același fel pe mai multe piețe se repară mai bine ca formă decât ca listă de titluri. „Bursa ca loc” are o formă clară (verb de transfer + activ + „to/from Coinbase”), iar zona exclusă trebuie să fie numai numele bursei. Altfel aceeași regulă ar fi scos și BTC din 11 titluri corecte.

**Pentru rularea 30 (în ordinea valorii):**
1. Încărcarea pachetului din `stiri_gata\rularea29\`: reverific mtime-ul `stiri_alias.py` (1796920799196), rulez testele pe codul de atunci și încarc singur, cu garda liberă.
2. CoinDesk oficial: 429 la 3/3. Variantele: scoasă, sau păstrată cu pauză după 429 (Retry-After) pentru toate sursele. Aceeași pauză ar opri și cererile GDELT inutile (1 reușită din 20, 9–23 s fiecare).
3. Piețele cu volum fără știre (19 din 92): RIVER, INJ, CRV au cel mai mare volum. Bing pe nume dă 0 titluri care trec filtrul în 12 h.
4. Discutabilele care se repetă: persoana ca alias („Vitalik Buterin” → ETH pe o știre Bitcoin), firma ca concurent („… OpenAI Competition Grows”).

## Rularea 30 — 10.12.2026, 22:23 (încărcată la 23:02)

**Rularea 29 verificată:** pachetul (legarea fără bursa-loc, creditor, „Coinbase Discount”, fost angajat, rapoarte) nu fusese încărcat. Pe calculator: 42687cf0e2fd ([RADAR]) „merge bine” la 22:21:07; 9e05e6ba2982 (alte culoare) respins la 22:31:23 pe `test_comp_02` (WinError 32, fișier temporar încă deschis pe Windows); 231e00c5b1ad ([CONT]) detectat la 22:32:40, instalat la 22:51:54, „merge bine” la 23:01:58. `stiri_alias.py` a rămas neschimbat (mtime 1796920799196). Reluat pe datele de acum (7.021 de titluri distincte, 178 de piețe): aceleași **19 titluri, 21 de legături greșite scoase** (COINX 11, GOOGLX 5, AAPLX 2, METAX, TSLAX, NVDAX), **0 corecte pierdute, 0 adăugate**.
**Decizia CoinDesk oficial (punctul 2 din rularea 29):** rămâne scos. Răspunde 429 de la prima cerere, iar regula e fără ocoliri ale blocării. După revenirea de la 21:49:57 nu mai e în cod, deci nu reîncarc pachetul r28.

**Măsurătoarea de bază** (copia de la 22:26, ultima știre 22:25; între paranteze, rularea 29):
- știri citite live în 24 h: 1.006, adică **41,9/oră** (42,5); live + arhivă: 1.108, adică 46,2/oră (46,7);
- piețe cu știre în 24 h: **101** (100); în 7 zile: 114 (113);
- titluri văzute 2.270, legate 48,9% (49,3%);
- întârzierea mediană 10,2 min (10,2), p75 21,9, p90 40,3 (41,1);
- duplicate 2,1% (2,4%); povești 819, repetări 30,3% (31,0%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h (Σ v·c din lumânări): **17 din 90** (19 din 92): RIVER 2,09 mil. USD, INJ 1,44, FARTCOIN, SEI, RENDER, POL, DASH, VIRTUAL, TRX, MUBARAK, RAY, ZRO, NIGHT, LDO, PENGU, SYN, JTO (8,2 mil. USD împreună);
- surse: anunțurile burselor KuCoin 8/8, Bitget 8/8, Bybit 3/3 (de la repornirea din 22:11);
- 30 de legături aleatoare din 24 h, verificate manual: **27/30 clare, 3 discutabile, 0 greșite**. Discutabile: „Nasdaq's tokenized stock market gets 2027 launch target…” → QQQX (Nasdaq, firma bursei, nu indicele); „Tesla Supercharging veterans raise $20M…” → TSLAX și „Palantir alums hit $1.35B valuation…” → PLTR (foști angajați, ca „former executive”: „veterans” și „alums” nu sunt încă în regulă).
În 72 h, din 5.998 de titluri văzute (toate sursele), niciunul nu numește Tron/TRX, Render, Sei, Fartcoin, Raydium, LayerZero, Jito, Lido, Pudgy Penguins sau Mubarak; Injective 1, Polygon 2. Legarea nu pierde nimic aici: lipsesc sursele.

**Studiu: întârzierea pe sursă, 24 h (știri live).** Yahoo aduce **429 din 1.006** (43%), cu mediana **20,3 min** și **105 din cele 155** de știri citite după mai mult de 30 min (8.868 din ~16.000 de minute peste 30). Urmează CoinDesk (FeedBurner) 14, Coinpedia 7, BeInCrypto 7. Citirile Yahoo: 115 în 24 h, pauza mediană 10,1 min (p90 20,9), deci un grup se citește la ~10 min (`YAHOO_INTERVAL = 600`, colectarea la 120 s). Numai 61 din 429 de știri Yahoo au fost publicate după citirea de dinainte; restul întârzierii e a fluxului Yahoo.
Simulare (ora apariției în flux uniformă între citirea de dinainte și cea care a adus știrea; 300 de repetări): 600 s → mediana 18,3 min, 95 peste 30 min; 360 s → 17,3 / 91; **240 s → 16,6 / 89**.

**Schimbarea: Yahoo la 240 s, cu pauză după HTTP 429 pentru orice sursă** (`pariuai/stiri_surse.py`):
- `YAHOO_INTERVAL` 600 → 240: o cerere la fiecare al doilea ciclu de colectare. 6 grupuri, deci ~90 de cereri pe oră în loc de ~36;
- `PAUZA_429_S = 900`: o cheie care răspunde 429 nu mai e cerută 15 min, apoi e reîncercată. O citire reușită șterge pauza. 404, 500 și excepțiile nu pun pauză. Dacă Yahoo refuză ritmul nou, cererile lui se răresc singure. La fel pentru GDELT (429 la ~19 din 20 de grupuri) și orice altă sursă;
- împreună cu pachetul r29 (`stiri_alias.py`, `test_stiri_25.py`).
Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele.

**Cifra:** simularea pe citirile reale din 24 h: Yahoo mediana **18,3 → 16,6 min**, peste 30 min **95 → 89**. Cifra reală (mediana Yahoo și câte peste 30 min, pe aceeași definiție) se măsoară la rularea 31. Dacă `surse_stiri` arată „HTTP 429” la Yahoo, ritmul se întoarce la 600 s.

**Test:** `tests/test_stiri_26.py`, 3 verificări (ceasul modulului mutat de test, fără internet):
- 10 cicluri de 120 s (20 min): Yahoo e cerut de 5 ori pe grup (înainte: de 2 ori), Cointelegraph de 10 ori, Kraken Blog (600 s) de 2 ori;
- o sursă cu 429: o singură cerere în 12 min (înainte: 7, toate 429), cealaltă sursă 7/7; după 15 min se reîncearcă, iar la 200 pauza se șterge (4 cereri, 3 reușite);
- 404, 500 și ConnectionError: 4/4 cereri, fără pauză.
Pică pe codul vechi (`AssertionError: 600`) și trece pe cel nou. Toate cele **135 de suite** trec cu cp1252 pe 231e00c5b1ad (codul de pe calculator de la 22:33) + pachet (amprenta 3763892853a1, calculată ca `run.code_hash`, cu căi Windows; `OMP_WAIT_POLICY=PASSIVE`, patru deodată: ~7 min).

**Încărcarea:** testele erau gata la 22:44. Garda era ocupată: 231e00c5b1ad în teste de la 22:32:40, apoi în probă până la 23:01:54. Am verificat la 22:41, 22:48, 22:53, 22:58 și 23:02. Prima verificare a gărzii după teste a fost la 22:48:36, deci fereastra de 15 minute mergea până la 23:03:36. La 23:01:58 a venit „merge bine”, iar codul de pe calculator era 231e00c5b1ad, exact baza testată. Am reverificat mtime-urile (`stiri_alias.py` 1796920799196, `stiri_surse.py` 1796910431452, neschimbate) și am încărcat la **23:02:20** `stiri_alias.py`, `stiri_surse.py`, `test_stiri_25.py` și `test_stiri_26.py`. Copia lor e în `stiri_gata\rularea30\`.

**Lecția:** o rejectare a altui culoar schimbă și baza mea: codul testat la 22:26 (9e05e6ba2982) a dispărut de pe calculator la 22:31. Am refăcut baza din fișierele de pe calculator și am verificat-o cu `run.code_hash` (cu căi Windows: 231e00c5b1ad) înainte de teste. Amprenta e cea care spune pe ce cod am testat, nu ora la care am copiat fișierele.

**Pentru rularea 31 (în ordinea valorii):**
1. Verificarea instalării: amprenta 3763892853a1 (sau una care o conține), `surse_stiri` Yahoo (cereri, reușite, HTTP) și întârzierea Yahoo pe aceeași definiție: ținta e mediana sub 18,3 min și cel mult 89 de știri peste 30 min în 24 h. Dacă apare 429 la Yahoo: înapoi la 600 s.
2. Legarea: „veterans/alums/alumni” ca foști angajați (TSLAX, PLTR) și „Nasdaq” ca firmă a bursei („Nasdaq's tokenized stock market”, „Nasdaq-listed”) față de indice (QQQX/US100).
3. Piețele cu volum fără știre (17 din 90): presa din fluxurile noastre nu le numește în 72 h. Surse cu acoperire pe monedă, fără cheie: de căutat (anunțurile proiectelor, calendare de deblocări B16).
4. Categoria: 635 din 1.108 știri din 24 h (57%) sunt „altele”, deși multe sunt mișcări de preț, analize, schimbări în conducere sau procese. O categorie mai fină se poate calcula întâi în umbră, ca să nu schimbe `news_expected` (vocea AI).

**Verificarea (pasul 6):** între 23:02:19 și 23:03:03 au încărcat trei culoare: eu, [RADAR] (`radar_dominanta.py`, `test_radar_22`) și [LAB]/companie (`validare_n3.py`, `validare_atributie.py`, `laborator.py`, `engine.py`, `web.py`, `company/statie.py`, `company/urmeaza.py`, `coordinator.py`, `index.html`, `test_lab_11…27`, `test_comp_02…07`, `test_nav_01`). Supraveghetorul a detectat **e23338626c8c** la 23:03:30, adică 231e00c5b1ad + toate trei. Fișierele mele sunt neschimbate în el. Am refăcut setul în cloud din fișierele de pe calculator (amprenta recalculată: e23338626c8c) și am rulat toate cele **141 de suite** cu cp1252: 140 trec, iar `test_cont_16` a picat o dată, la patru teste deodată (`('lumanari', [])`, o măsurătoare de timp). Rulat singur, trece. La 23:19, ciclul era încă în teste pe calculator (~20 min, deci rezultatul vine pe la 23:23). Instalarea și „merge bine” le verifică rularea 31. Dacă e respins pe un test instabil al altui culoar, pachetul meu se reîncarcă singur din `stiri_gata\rularea30\`, după reparația [LAB].

## Rularea 31 — 10.12.2026, 23:23 (pachet gata și testat, NEÎNCĂRCAT: garda ocupată 23:47–00:02, apoi rândul anunțat de [LAB]; îl încarcă rularea 32 din `stiri_gata\rularea31\`)

**Rularea 30 verificată:** e23338626c8c (231e00c5b1ad + pachetul meu r29/r30 + [RADAR] r25 + [LAB]/companie) a fost **instalat la 23:21:49** cu toate testele Windows trecute și a primit **„merge bine” la 23:31:54**. Amprenta e cea refăcută aici din fișierele de pe calculator (e23338626c8c). Deci sunt acum pe stație:
- legarea fără bursa-loc, creditor, „Coinbase Discount”, fost angajat și rapoarte (r29): 21 de legături greșite scoase pe memoria 8–10.12;
- Yahoo la 240 s și pauza de 15 min după HTTP 429 (r30).
Pe copia de la 23:23 (la 1 min după instalare): Yahoo 1/1 cereri reușite pe fiecare grup, fără 429. Cifra Yahoo, pe copia de la 23:47 (25 min după instalare): **Yahoo cerut de 7 ori pe fiecare grup, 7/7 reușite, HTTP 200, fără 429** (înainte: ~2,5 cereri în 25 min). Pauza mediană dintre citirile Yahoo care au adus știri noi: **10,1 → 4,1 min**. Știrile Yahoo primite după instalare: 14, mediana **17,1 min** (24 h dinainte: 20,5 min; aceleași 25 min dinainte de instalare: 26,2 min, 10 știri), 4 peste 30 min. Eșantion mic; cifra pe 24 h la rularea 32.

**Măsurătoarea de bază** (copia de la 23:23, ultima știre 23:22; între paranteze, rularea 30):
- știri citite live în 24 h: 1.019, adică **42,5/oră** (41,9); live + arhivă: 1.121, adică 46,7/oră (46,2);
- piețe cu știre în 24 h: **100** (101); în 7 zile: 114 (114);
- titluri văzute 2.271, legate 49,4% (48,9%);
- întârzierea mediană 10,6 min (10,2), p75 22,6, p90 41,1 (40,3);
- duplicate 2,1% (2,1%); povești 827 (819), repetări 30,5% (30,3%);
- piețe cu volum ≥ 100k USD fără nicio știre în 24 h: **17 din 91** (17 din 90): RIVER 2,15 mil. USD, INJ 1,50, FARTCOIN, SEI, RENDER, POL, DASH, VIRTUAL, TRX, RAY, MUBARAK, ZRO, NIGHT, LDO, SYN, PENGU, JTO (8,5 mil. USD împreună);
- Yahoo, 24 h (încă aproape în întregime pe ritmul vechi): 439 de știri live, mediana 20,5 min, 110 peste 30 min (164 la toate sursele);
- 30 de legături aleatoare din 24 h, verificate manual: **28/30 clare, 2 discutabile, 0 greșite**. Discutabile: „RUNE v3.22 goes live to reopen ETH, Base swaps…” → ETH (ETH ca activ schimbat; RUNE e corect); „Will Nebius Partnership Help Cloudflare Capture Enterprise AI Demand?” → NBIS (Nebius ca partener).

**Studiu 1: am citit toate cele 99 de titluri legate acum de QQQX / US100** (legarea reluată cu codul de acum pe toate cele 7.118 titluri distincte din memorie, 8–10.12, 190 de piețe). Greșite, de trei feluri:
- **Nasdaq ca bursă / operator (firma Nasdaq Inc.), nu indicele** (×11): „Nasdaq's tokenized stock market gets 2027 launch target with BNY, Kraken parent on board”, „Nasdaq Tokenized Stocks Plan Puts Listed Companies in Control”, „Nasdaq Sets 2027 Date for Tokenized Stocks”, „Nasdaq steps up tokenization push…”, „Nasdaq and Cboe unveil new plans…”, „Nasdaq, Cboe accelerate…”, „NYSE picks Clear Street … in race with Nasdaq”, „Nasdaq Leads Investment in Seturion…”, „Nasdaq Takes Stock of a Blockbuster Year for IPOs”, „Five US states urge Nasdaq, FTSE Russell to delay Anthropic index addition” (×2). Regula veche `NASDAQ_FIRMA` nu le prindea: „stock”, „stocks” și „launch target” sunt și în lista cuvintelor de indice;
- **„$US100” = 100 de dolari**: „Wall St dips as oil hovers near $US100 on Iran tensions” → US100 (prin „$TICKER”, care nu verifica zonele excluse);
- foștii angajați fără „former”: „Palantir alums hit $1.35B valuation…”, „Palantir alums’ startup Conduct raises $100M…” → PLTR, „Tesla Supercharging veterans raise $20M…” → TSLAX (punctul 2 din planul rulării 30).
Povestea tokenizării Nasdaq e azi peste tot: în 24 h, **7 din cele 16 știri QQQX** (44%) și 7 din 15 US100 erau despre bursa Nasdaq, nu despre indice.

**Studiu 2 (U2 [ȘTIRI] din plan, „știrea ca declanșator”), pe etichetele „Cine urmează?”** (`company/urmeaza.Piata`, universul-pilot de 151 de piețe crypto C01–C04, 75 de zile de lumânări): pentru fiecare poveste nouă (`stiri_poveste`, prima recepție) legată de o piață-pilot, clasa pieței la 1 / 3 / 6 h după închiderea barei în care a sosit (atinge ±θ = volatilitatea reziduală × √h, minimum 30 pb), față de aceeași piață în barele fără știre din ±24 h (același regim). 852 de evenimente (piață, bară) pe 77 de piețe:
- h = 1: se mișcă **65,9%** după știre față de 62,6% în control (**+3,2 pp**, t ≈ 1,8);
- h = 3: 75,5% față de 75,0% (+0,5 pp, t ≈ 0,3);
- h = 6: 82,9% față de 79,8% (**+3,1 pp**, t ≈ 2,3);
t fără corecție pentru povești comune (BTC are multe), deci mai mic în realitate. Știrea singură aproape nu schimbă probabilitatea unei mișcări în orizontul aplicației. Reperul „numai știri” din U2 pornește de la aceste cifre; evenimentele în `uf_evenimente` (cu sursa „știre”) rămân pentru o rulare în care pot fi scrise fără să schimbe examenul relațiilor de șoc (`_examen` numără toate evenimentele, deci ar trebui separat după sursă).

**Schimbarea: legarea scoate Nasdaq-bursa, „$US100” și foștii angajați fără „former”** (`pariuai/stiri_alias.py`, `pariuai/news.py`):
- 6 reguli noi în `EXCLUDERI`, toate cu zona numai pe „Nasdaq” (grupul `z`), ca celelalte piețe din titlu să rămână legate:
  - „Nasdaq('s) … tokeniz*” (cel mult 5 cuvinte între ele), dar nu „Nasdaq 100 / Composite / index / futures”;
  - „Nasdaq and / , / & Cboe, CME, ICE, LSEG, Deutsche Börse, Morgan Stanley, FTSE Russell, DTCC”;
  - „race / rivalry / competition with Nasdaq”;
  - „urge(s) / ask(s) / petition(s) Nasdaq”;
  - „Nasdaq (Ventures) leads / led / joins … investment / funding / round / financing / series X”;
  - „Nasdaq takes stock of”, „Nasdaq IPO market / pipeline / calendar / year”;
- „$US100”, „US$100” (sumă în dolari) e zonă exclusă;
- „<firmă> (cel mult 2 cuvinte) alums / alumni / veterans” (firmele din `_FIRME_RE`): zona e numele firmei. „Bitcoin Veterans Selling…” rămâne BTC, „Veteran Bank Names Amazon…” rămâne AMZNX;
- `cashtaguri(text, keys, zone)`: un „$TICKER” dintr-o zonă exclusă nu se mai leagă (`news.tag_symbols` îi dă zonele).
Nu schimbă nicio decizie, limită, tranzacție, mărime sau poziție de studiu; nu adaugă tabele.

**Cifra** (legarea reluată cu codul real pe toate cele 7.118 titluri, 190 de piețe; vechi → nou):
- titluri cu legătura schimbată: **15**, adică **26 de legături greșite scoase** (US100 12, QQQX 11, PLTR 2, TSLAX 1). **0 legături corecte pierdute, 0 adăugate**. ANTX, SPCXX și petrolul rămân legate acolo unde erau;
- în 24 h, știrile legate: QQQX **16 → 9**, US100 **15 → 8**, PLTR 12 → 10, TSLAX 34 → 33. 10 din cele 15 titluri sunt din ultimele 24 h.

**Test:** `tests/test_stiri_27.py`, 3 verificări:
- cele 15 titluri reale, fără piața greșită și cu celelalte păstrate;
- 15 titluri de control legate la fel: indicele („Nasdaq falls 1.5%…”, „Nasdaq Futures Rise…”, „Nasdaq 100 and S&P 500 tokens lead tokenized ETF…”, „Anthropic Joins the Nasdaq-100…”, „Nasdaq Leads Charge…”, „Nasdaq leads losses”), „Bitcoin Veterans”, „Veteran Bank”, „Palantir hires former Google engineers”, „US100 hits record”, „$SOL rallies”;
- zona exclusă e numai numele: BTC, ETH, SOL, NVDAX din același titlu rămân legate.
Pică pe codul vechi (toate cele 15 titluri legate greșit) și trece pe cel nou. Toate cele **146 de suite** trec cu cp1252 pe a72a5642f357 (codul de pe calculator de la 23:32: e23338626c8c + [AI] r40 + [CONT] r22/r23) + schimbare (amprenta 7e15d4ff2ccc; `OMP_WAIT_POLICY=PASSIVE`, trei deodată: 6 min 19 s).

**Încărcarea:** **NEÎNCĂRCAT.** Testele erau gata la 23:40. Garda: a72a5642f357 ([AI] r40 + [CONT] r22/r23) în teste de la 23:32:40, instalat la 23:51:44, în probă până la 00:01:44, „merge bine” la 00:01:50. Am verificat la 23:47, 23:51, 23:55 și 00:02; fereastra mea de 15 minute se încheia la 00:02. La 00:02, în AUDIT.md, [LAB] și [AI] anunțaseră ordinea după „merge bine” al lui a72a5642f357: întâi [LAB] N3c (rularea 31 [LAB]), apoi [RADAR] r25b (00:35). N-am intrat peste rândul lor: la r28 și r30, încărcările din același minut au ajuns în același ciclu de teste, iar o singură picare le-ar fi întors pe toate. Pachetul e în `stiri_gata\rularea31\` (`stiri_alias.py`, `news.py`, `test_stiri_27.py`, `CITESTE.txt`). Baza: `stiri_alias.py` mtime 1796936539439 și `news.py` mtime 1796920799616, neschimbate în a72a5642f357 (reverificate la 00:02).

**Lecția:** o regulă de excludere care cere „fără niciun cuvânt de piață” cedează exact la știrile despre piață ale firmei-bursă: „tokenized stock market” conține „stock”. Excluderea trebuie să recunoască forma faptei bursei (tokenizare, parteneri-burse, investiții, IPO-uri), nu lipsa cuvintelor de indice. Și orice cale de legare (alias, ticker, „$TICKER”) trebuie să respecte aceleași zone.

**Pentru rularea 32 (în ordinea valorii):**
1. Încărcarea pachetului din `stiri_gata\rularea31\`, după [LAB] N3c și [RADAR] r25b dacă sunt în rând: reverific mtime-urile (`stiri_alias.py` 1796936539439, `news.py` 1796920799616), refac baza din fișierele de pe calculator și rulez toate suitele. Apoi cifra Yahoo pe 240 s: mediana Yahoo și câte peste 30 min, pe știrile primite după 23:21:49 față de aceleași ore din ziua de dinainte; ținta: mediana sub 18,3 min. Dacă `surse_stiri` arată 429 la Yahoo: înapoi la 600 s.
2. U2 [ȘTIRI]: evenimente „știre” în „Cine urmează?” cu examen separat pe sursă (fără să schimbe `_examen` pentru șocuri). De vorbit întâi cu sesiunea principală prin AUDIT (fișierul e al ei).
3. Piețele cu volum fără știre (17 din 91): blogurile oficiale ale proiectelor (RSS, robots.txt verificat) pentru INJ, SEI, RENDER, POL, LDO, ZRO, JTO, RAY, NIGHT.
4. Categoria: 57% „altele”; o categorie mai fină în umbră.

**După decizie:** la 00:02:36 supraveghetorul a detectat 394074aae6f3 (a72a5642f357 + încărcarea de după „merge bine”, cel mai probabil [LAB] N3c, în rândul anunțat). Dacă intram și eu, ajungeam în același ciclu de teste. Pachetul r31 rămâne pentru rularea 32; baza lui se reface atunci din fișierele de pe calculator.

## Rularea 32 — 11.12.2026, 04:59 (ora României; prima rulare pe noul ritm de 4 ore, pe `D:\AITrading`)

**Evaluarea rulării 31 (00:03):**
1. Sarcina — legarea fără Nasdaq-bursa, „$US100” și foștii angajați fără „former”: **dusă la capăt în cloud** (146/146 de suite), dar **neîncărcată** (garda ocupată 23:47–00:02, apoi rândul [LAB] / [RADAR]). Verdict: parțial.
2. Execuția — 0 încărcări, 0 respingeri. Pe stație nu s-a putut măsura nimic. Pe memoria de acum (4.332 de titluri distincte, 178 de piețe), pachetul scoate **24 de legături greșite din 13 titluri** (QQQX 11, US100 12, TSLAX 1), **0 corecte pierdute, 0 adăugate**. Verdict: gata, neinstalat.
3. Concordanța cu direcția nouă — U2 (M2) numai studiat: după o poveste nouă, piața-pilot atinge ±θ cu +3,2 / +0,5 / +3,1 pp mai des (1 / 3 / 6 h), fără cod. Verdict: slab, M2 n-a avansat în cod.

**Ce s-a întâmplat între rulări (supraveghetorul):** c1b676913ec8 ([AI] r41 + [LAB] N3c/U1) „merge bine” la 01:14. Mutarea pe D: b6b8574bb71f respins la 04:23 (`test_v18`, RecursionError în `os.path.normcase`), 5 căderi cu codul 3 la 04:36–04:38 (două supraveghetoare pornite la 6 s una de alta), apoi pornire curată la 04:40. 7def5a108db9 (sigla EWT, `index.html`) instalat la 04:59:25, **„merge bine” la 05:09:29**. Nicio încărcare [ȘTIRI] de la 23:02.

**Alegerea:** primul punct deschis al culoarului în secțiunile de sus: **M2 [ȘTIRI]** (07 §1 + §2.1 + §5): testul critic al negației pe gruparea existentă și lotul de cel puțin 200 de perechi etichetate independent. Plus pachetul r31, care aștepta.

**Testul critic, pe gruparea de acum (`stiri_poveste.povesti`):** „SEC approves spot Solana ETF”, „SEC does not approve …”, „SEC rejects …”, „SEC delays decision on …” ajung **toate în aceeași poveste**. „not / no / never” sunt cuvinte de legătură, iar Jaccard e 0,6–0,8. Vocea știri păstrează numai primul titlu al poveștii, așa că o respingere venită după aprobare se pierdea.

**Prima încercare a picat (cu cifra ei):** o cheie pe titlu (negativ / amânat / corecție), cu uniri numai la aceeași cheie. Pe 4.402 titluri a despărțit **156 de articole, aproape toate greșit**. „Tesla ends talks with SpaceX” (negativ prin „ends talks”) și „merger talks collapse / fall apart / fail” sunt aceeași poveste. „Update:” (MT Newswires) e actualizare, nu corecție. A doua (negare pe o fereastră de 4 cuvinte): 24 de articole, tot greșit: „Analysts Say No” / „not another Nvidia”, „did not raise red flags” / „raised no red flags”. **Lecția:** contradicția e între DOUĂ titluri despre același fapt, nu o etichetă „veste proastă” pe un titlu.

**Schimbarea (numai în umbră; vocea știri rămâne pe gruparea veche):**
- `pariuai/stiri_stare.py` (nou): `stare(titlu)` dă decizia (aprobă / respinge / amână; aprobarea negată e respingere), cuvintele negate, faptele opuse, dezmințirea, corecția și previziunea. `contrazic(a, b)` întoarce motivul, cu 5 reguli pe perechi:
  1. decizie opusă;
  2. negare de o singură parte, pe aceeași rădăcină („not approved” / „approves”; dacă amândouă neagă, nu se contrazic);
  3. fapte opuse pe același obiect (listează / delistează, cumpără / vinde, reia / oprește, ridică / taie / păstrează dobânda, câștigă / pierde), numai dacă fără cuvintele opuse titlurile au Jaccard ≥ 0,5, deci fără direcția prețului;
  4. dezmințire față de zvon sau față de relatarea numită („denies report …”);
  5. corecție.
- `pariuai/stiri_poveste.py`: `povesti(..., polaritate=False)` (implicit neschimbat) și `grupare(...)`, care dă `pov`, `legata` (povestea cu care s-ar fi unit), `motiv` și `jac`. Cu `polaritate=True`, cele două versiuni rămân povești separate, legate între ele (07 §2.1: „în caz ambiguu menține ambele versiuni”).
- `pariuai/stiri_lot.py` (nou): lotul etichetat și `examen(metode)`, la care se va conecta MiniLM.

**Lotul (07 §5), statut PROVIZORIU, cu un singur etichetator:**
- **REAL, 205 perechi**, din memoria aplicației (27.11–11.12, 4.402 titluri): aceeași piață, la cel mult 24 h una de alta, eșantion stratificat (sămânța 20261211). Straturi: 45 cu stare diferită, 70 din aceeași poveste după gruparea actuală (cel mult 3 pe poveste), 60 cu ≥ 2 cuvinte comune în povești diferite, 30 cu un singur cuvânt comun.
- **Etichetat de Claude**, numai din titluri, surse și ore, fără să vadă stratul sau decizia vreunei metode: D 9, C 55, A 135, I 6, **K 0** (în 4 zile reale nu există nicio pereche aprobat / neaprobat).
- **SINTETIC, 24 de perechi** (coloană separată), făcute din titluri reale cu faptul inversat: 18 contradicții și 6 controale.

**Cifra (aceleași perechi; vechi → nou):**
- **Contradicții sintetice unite: 17/18 → 2/18.** Rămân două: „Fed raises rates” / „Fed holds rates steady” (Jaccard rest 0,43) și „call off” / „resume merger talks”, cu „call off” care nu e un singur cuvânt.
- **Controale unite: 6/6 → 6/6.**
- Perechi reale, pe pereche (199 fără I): precizie **0,861 → 0,861**, acoperire **0,484 → 0,484**, uniri greșite 5 → 5. **Nicio pereche reală schimbată.**
- Pe pereche, metoda de acum ratează **33 din 64** de perechi D/C. Exemple: „GameStop exits $500 million Bitcoin bet” / „GameStop … Dumps Entire BTC Treasury”, „DOJ Says Chinese CEO Diverted Nvidia Chips” / „US accuses Megaspeed of diverting Nvidia technology”. **Acesta e reperul pentru MiniLM.**
- Gruparea în lanț pe toată memoria (cum lucrează aplicația): precizie 0,718, acoperire 0,797 (20 de uniri greșite din 71), identic cu și fără `polaritate`.
- Pe toată memoria (4.402 titluri), `polaritate=True` schimbă **4 articole** (1.052 → 1.049 uniri):
  - 3 despart articole diferite care fuseseră unite: „Not SpaceX. Not Nvidia. This Is the AI Stock…” / „Anthropic vs. SpaceX: Which Stock…”, „Nvidia is not Enron” / „comparisons of Nvidia and Enron”, „No Merger, No Problem: SpaceX…” / „Merger Fallout An Arithmetic Problem”;
  - **1 greșită**: „Trump Demands No Rate Hike” / „Trump Demands Rate Cuts”, aceeași poziție spusă în două feluri.

**Pachetul r31 refăcut pe codul de acum** (`stiri_alias.py`, `news.py` și `test_stiri_27.py` neschimbate pe calculator față de baza r31), în același pachet cu M2.

**Test:** `tests/test_stiri_28.py` (3 verificări):
- testul critic în `grupare`;
- cele 5 reguli, plus 7 perechi care NU trebuie despărțite;
- lotul și examenul.
Pică pe codul vechi (lipsesc `stiri_stare` și `stiri_lot`) și trece pe cel nou. Suita completă în cloud, cu cp1252, pe 7def5a108db9 + pachet: **152/152** (amprenta așteptată be10b87d2005).

**Încărcarea:** garda a fost ocupată de 3ca59d24aa19 (executantul de lucrări al sesiunii principale): „Cod nou detectat” la 05:17:33, instalat la 05:36:15, **„merge bine” la 05:46:19**. Am refăcut baza (`lucrari.py`, `engine.py`, `web.py`, `index.html`, `test_comp_08.py`; amprenta 3ca59d24aa19, reprodusă exact) și am rulat din nou suita completă: 152/152. Rândul l-am anunțat în AUDIT la 05:22. **Încărcat la 05:46:39**: 7 fișiere, 0 respinse. `stiri_poveste.py`, `news.py` și `stiri_alias.py` erau neschimbate și au fost scrise cu expectedMtimeMs.

**Verificarea:**
- La 05:47:02, sesiunea principală a pus `lucrari.py` + `test_comp_08.py`, așa că ciclul a fost **fb06c818f422** = pachetul meu + al ei. Amprenta e reprodusă exact în cloud, unde suita combinată trece: 152/152.
- Supraveghetorul: „Cod nou detectat” la 05:47:20, **instalat la 06:06:19 (toate testele au trecut pe Windows)**, **„merge bine” la 06:16:23**. 0 respingeri.

**MiniLM (07 §2.1):** din 05:25 e „ÎN LUCRU” la sesiunea principală, prin executantul de lucrări (`company/lucrari.py`; coada `m07_01_mediu_text` → `m07_02_minilm`). Culoarul nu dublează descărcarea. Contribuția mea e **examenul**: `stiri_lot.examen({"minilm": f})`, unde `f(titlu_a, titlu_b) → bool` e pragul pe similaritatea MiniLM. Licența Apache-2.0 e confirmată pe fișa modelului. huggingface.co e blocat din cloud (403 la proxy).

**Pentru rularea 33 (în ordinea valorii):**
1. Verific pachetul r32 pe stație: povești 24 h, cu și fără `polaritate`, și legăturile QQQX / US100 în 24 h (ținta: 0 titluri despre bursa Nasdaq).
2. 07 §2.1 MiniLM, când `m07_02_minilm` e gata (`lucrari\gata`, `rezultate_minilm.json`): examenul pe `stiri_lot` (pe pereche), cu o lucrare a culoarului în coadă (`stiri_minilm_lot`). De bătut: acoperirea 0,484 la precizie ≥ 0,861, cu 0 contradicții sintetice unite în plus. Apoi MiniLM + `stiri_stare` (similaritatea pentru uniri, regulile pentru contradicții).
3. M2 / U2: evenimentele „știre” în „Cine urmează?”, cu `_examen` separat pe sursă. Întâi acordul sesiunii principale, prin AUDIT.
4. A doua etichetare independentă a lotului (acordul), ca examenul textual să nu mai fie provizoriu.
5. S5: ora publicării / recepției / reviziei pe fiecare sursă din `stiri_surse.py`.

## Rularea 33 — 11.12.2026, 08:59 (ora României)

**Evaluarea rulării 32 (04:59–06:19):**
1. Sarcina — M2 (testul critic al negației + lotul de 205 perechi reale și 24 sintetice) plus pachetul r31: **dusă la capăt**, încărcată la 05:46:39. Verdict: făcută (1/1).
2. Execuția — fb06c818f422 instalat la 06:06:19 (toate testele trecute pe Windows), „merge bine” la 06:16:23, 0 respingeri. Cele două respingeri de după (06:49 și 07:16, `test_comp_08` al sesiunii principale) au revenit tot la fb06c818f422, deci pachetul a rămas pe stație (`stiri_stare.py`, `stiri_lot.py`, `test_stiri_28.py` cu mtime-urile r32). Efectul pe datele de acum (prin `/api/stiri`, în 3,2 h după instalare, 61 de știri legate): **0 legături QQQX / US100 și 0 titluri cu „Nasdaq” legate**. Înainte, 6 din ultimele 10 legături QQQX erau despre bursa Nasdaq (tokenizarea, 10.12). Polaritatea e numai în umbră, deci n-are efect pe ordine. Verdict: instalat, efect confirmat pe ce se poate vedea.
3. Concordanța — M2 avansat (testul critic + lotul, statut provizoriu). U2-declanșatorul a trecut la sesiunea principală (G1-STI în `generatia.py`).

**Ce s-a întâmplat între rulări:** 93d1cf8ccf73 ([CONT] r25), c38447627c51 și 1387480d2641 (sesiunea principală), apoi baff3b85607c (instalat la 09:28:03, „merge bine” la 09:38:07). Toate instalate, 0 respingeri după 07:16.

**Alegerea:** mandatul 10 §2.1, scris în PLAN pentru culoarul Știri „la rularea următoare”: sănătatea fiecărei surse (ultima știre nouă, erorile consecutive, cursorul, latența), „sănătoasă fără noutăți” separat de „blocată”, reluare cu așteptare progresivă, deduplicare înaintea inferenței, prima recepție imuabilă, pornirea colectoarelor cu Windows. L-am marcat „ÎN LUCRU” la 09:25.

**O încercare picată, cu cifra ei:** copia bazei. `memorie.db` are acum **434 MB**, peste limita de **400 MB** pe fișier a punții. Copia a fost refuzată, deci nicio sarcină nu mai poate copia baza întreagă (la 01:14 avea 312 MB). Am lucrat cu:
- `/api/autonomie` și `/api/stiri`, citite din aplicația de pe calculator (numai citire);
- copia de bază din `date\baseline` (10.12 09:42, 231 MB), pentru studiul deduplicării;
- `rapoarte\raport_2026-12-11.md`.

**Studiul (starea reală, `/api/autonomie`, 11.12 07:06 UTC):** **43 de incidente „sursă de știri fără citire reușită”**:
- **29 sunt chei care nu mai sunt citite deloc**: 4 grupuri Yahoo de dinainte de schimbarea listei de acțiuni (71 h), 24 de căutări Bing pe o singură monedă sau pe grupuri vechi (8–19 h, fără eroare: ultima citire reușise) și „CoinDesk (oficial)”, scos din cod în rularea 30. Nu sunt blocate: nu mai sunt în configurație.
- **12 grupuri GDELT** fără nicio reușită (429 / ConnectTimeout).
- **Decrypt** (ReadTimeout) și **CoinJournal** (502): „niciodată”, pentru că `_salveaza_stare_surse` rescria `surse_stiri.ultima_reusita` cu NULL la fiecare pornire. Aplicația repornește la fiecare actualizare, iar Decrypt a adus 14 știri noi pe 10.12.

Tabelul vechi nu putea deosebi o sursă retrasă de una blocată sau de una sănătoasă fără noutăți. Pornirea cu Windows e verificată din `_mutare\mutare.log` (01:14:53, „pornire_cu_windows=mutata_pe_D”): `Startup\AITrading.bat` → `cd /d D:\AITrading` → `Porneste.bat` → `run.py`. Colectorul de știri pornește cu aplicația (`engine`: firul „stiri”, la 120 s).

**Schimbarea (numai observație și ritmul cererilor; nu schimbă ce știri intră, orele lor, legarea sau vocea știri):**
- `pariuai/stiri_sanatate.py` (nou): tabelul `surse_sanatate`, separat de `surse_stiri`, ca o revenire la codul vechi să nu strice scrierea pe 12 coloane fixe. Pe cheie:
  - ultimul succes și ultima ȘTIRE NOUĂ (titlu necunoscut sursei), păstrate peste reporniri;
  - erorile consecutive și pauza;
  - cursorul, adică cea mai nouă publicare văzută;
  - latența: mediana (recepție − publicare) pe ultimele 50 de știri noi live;
  - golurile: o citire reușită după o întrerupere, fără niciun titlu comun cu ce știam și cu cel mai vechi titlu mai nou decât cursorul. Nu se aplică pentru Bing / GDELT;
  - starea: `sanatoasa` / `fara_noutati` (răspunde, nimic nou de 6 h) / `erori` (1–2) / `blocata` (≥ 3 erori consecutive, sau erori și nicio reușită de mult timp) / `retrasa` (în afara configurației, necerută de 6 h) / `noua`.
  - La prima pornire, ultimul succes vine din `surse_stiri`, iar ultima știre nouă din `stiri_vazute`.
  - Instantaneul `rapoarte\stiri_surse.json` (în afara codului, nu declanșează supraveghetorul) se scrie cel mult o dată la 10 minute. Pe el se verifică pe stație și din el poate citi [RADAR].
- `stiri_surse.py`: așteptarea progresivă (`asteptare_s`):
  - prima eroare se reîncearcă la interval;
  - de la a doua, max(interval, 120 s) · 2^(k−1), plafon 30 min;
  - la 429: 15 → 30 → 60 min (înainte, mereu 15).
  - Erorile și pauza continuă după repornire. Cheia sursei e pusă pe fiecare titlu.
- `news.py`:
  - **deduplicarea înaintea inferenței**: titlul deja văzut de aceeași sursă și deja legat nu mai trece prin legare, ton și clasificare; titlul al cărui id e deja în `news` nu mai primește ton;
  - clasificarea Claude (dacă există cheie) primește numai titluri necunoscute;
  - `surse_stiri` păstrează ultima reușită, cea mai nouă publicare și numărul de titluri până la prima reușită a instanței noi (UPSERT, aceleași 12 coloane).
- `contabilitate_schema.py` ([CONT], numai adăugare): descrierea tabelului `surse_sanatate`, ca C11 să nu-l raporteze nedocumentat.

**Cifra:**
- **Deduplicarea**, pe aceleași 180 de cicluri reconstruite din memoria de bază (6 h, 832 de titluri pe ciclu; cod vechi → nou):
  - timp de ingest **60,1 s → 16,3 s** (334 → 91 ms pe ciclu);
  - apeluri de ton **88.125 → 106**; apeluri de legare 148.815 → 55.736;
  - rezultatul scris e **identic**: aceleași 3.422 de știri și 4.559 de rânduri în `stiri_vazute` (aceeași amprentă a tabelelor).
  - O variantă care sărea și titlurile văzute, dar nelegate (legare 55.736 → ~0), am respins-o: ar fi pierdut 5 legături în 50 h (titluri legate abia după o actualizare a alias-urilor, de exemplu Anthropic / Nebius).
- **Stările**, pe cele 43 de incidente de la 07:06 UTC: **29 retrase** (nu sunt incidente), **12 GDELT blocate**, **2 cu erori** (Decrypt, CoinJournal, cu ultima reușită reală în loc de „niciodată”). Numărul real pe stație va fi în `rapoarte\stiri_surse.json`.
- **GDELT**: cu 429 la fiecare grup, cererile scad de la ~1 la 37 min (rotația) la cel mult ~1 la 74 min pe grup, după a treia eroare.

**Test:** `tests/test_stiri_29.py` (25 de verificări; pică pe codul vechi, pentru că lipsește `stiri_sanatate`). `test_stiri_26` are a treia verificare rescrisă după specificația nouă: eroarea izolată e fără pauză, apoi pauza crește (înainte: 4 cereri din 4 cicluri; acum 3). Suita completă, în cloud, cu cp1252:
- pe 1387480d2641 + pachet: 157/157;
- pe baff3b85607c + pachet: **157/157** (amprenta așteptată **1c83b4cebab1**; baza reprodusă exact).

**Încărcarea:** rândul a fost anunțat în AUDIT la 09:31. Garda: baff3b85607c „merge bine” la 09:38:07. Am reverificat mtime-urile (`news.py` 1796960800020, `stiri_surse.py` 1796936539749, `contabilitate_schema.py` 1796934735496, `test_stiri_26.py` 1796936539763, neschimbate) și am **încărcat la 09:38:33** 6 fișiere, 0 respinse. Copia e în `stiri_gata\rularea33\`.

**Verificarea (pasul 6):**
- La 09:38:37–09:38:50, sesiunea principală a pus și ea un pachet (`ciclu.py`, `engine.py`, `risk.py`, `web.py`, `lucrari.py`, `index.html`, `contabilitate_schema.py`, 4 teste). Ciclul a fost deci **89a5ffbe5384** = pachetul meu + al ei, nu 1c83b4cebab1. Descrierea mea a `surse_sanatate` din `contabilitate_schema.py` a rămas: ea a re-citit fișierul după mine.
- Amprenta e reprodusă exact în cloud, unde suita combinată trece: **161/161**.
- Supraveghetorul: „Cod nou detectat” la 09:39:08, **instalat la 10:00:06 (toate testele au trecut pe Windows)**, **„merge bine” la 10:10:11**. 0 respingeri.

**Primul instantaneu de pe stație** (`rapoarte\stiri_surse.json`, 10:00:20, primul ciclu după instalare):
- 127 de chei: **29 retrase** (24 Bing, 4 Yahoo, CoinDesk oficial), exact cele 29 numărate din incidente; 98 active.
- Deduplicarea: din 614 titluri, 390 deja văzute și legate au fost sărite, cu 0 inferențe.
- Două defecte de stare la prima instalare:
  - 20 de grupuri GDELT (429, nicio reușită) apăreau „fara_noutati”, pentru că erorile nu erau preluate din `surse_stiri` la prima pornire;
  - 46 de căutări Bing fără istoric de noutăți erau luate drept „nimic nou de 6 h”.
  - Ambele se corectau singure în 2–6 h. Le-am reparat totuși, ca să nu se vadă greșit.
- RSS „fara_noutati” reale, de urmărit:
  - Decrypt: nimic nou de la 10.12 22:18 UTC, deși răspunde; pe 10.12 aducea 14 pe zi;
  - MarketWatch: de la 00:18 UTC;
  - Bitcoin Magazine: de la 21:16;
  - CoinGape: de la 20:08.

**Reparația 33b (încărcată la 10:10:35):**
- `stare()`: o cheie cerută, fără nicio reușită cunoscută și fără erori numărate, e „noua”, nu „fara_noutati”. O cheie fără istoric de noutăți e „noua” cât timp e urmărită de sub 6 h (coloana nouă `prima_observare`, adăugată cu ALTER pe tabelul deja creat; citirea folosește numai coloanele existente).
- `initializeaza()`: erorile instanței de dinainte vin din `surse_stiri`. Toate cererile se numără dacă n-a reușit niciuna, deci GDELT cu 429 la 3 din 3 e „blocata”.
- `contabilitate_schema.py`: coloana nouă e descrisă.
- `test_stiri_29.py`: 25 → 29 de verificări; cele noi pică pe 89a5ffbe5384.
- Suita: 161/161 pe 89a5ffbe5384 + reparație (amprenta așteptată 85c3a8f83909).
- La 10:10:40, culoarul AI a pus rularea 43 (`sesiune.py`, `coordinator.py`, `registry.py`, `urmeaza.py`, `test_ai_38.py`). Ciclul e **af14f41c8b8b** = reparația + [AI] r43, cu amprenta reprodusă exact. „Cod nou detectat” la 10:10:56.
- af14f41c8b8b a fost **instalat la 10:29:35 (toate testele au trecut pe Windows)** și a primit **„merge bine” la 10:39:40**. 0 respingeri în această rulare.

**Starea surselor pe stație după reparație** (`rapoarte\stiri_surse.json`, 10:30 UTC; 127 de chei, 102 active):
- **blocată 1: Decrypt** (4 ReadTimeout la rând, timeout de citire 10 s; o singură reușită la 08:00 și nicio știre nouă de la 10.12 22:18);
- **erori 12**: grupurile GDELT, 429 / ConnectTimeout, cu pauza progresivă pornită;
- **fără noutăți 5**: Bitcoin Magazine, CoinGape, MarketWatch, CoinJournal, Kraken Blog;
- sănătoase 31, noi 53, retrase 25;
- deduplicarea: 576 de titluri, 363 sărite înaintea inferenței, 1 inferență;
- latența mediană pe surse: 11,2 min (eșantion mic).

**Verdictele rulării 33:**
- Sarcina: 10 §2.1 făcut, plus reparația stărilor inițiale (1/1).
- Execuția: 2 încărcări, ambele instalate („merge bine” la 10:10:11 și 10:39:40), 0 respingeri; 157/157, apoi 161/161 și 162/162 pe ciclurile reale; incidente-sursă estimate 43 → 1 blocată, când sesiunea principală folosește `surse_sanatate`; tonuri 88.125 → 106 pe 180 de cicluri, cu rezultat identic.
- Concordanța: mandatul 10 §2.1 (Știri) închis; 06 S5 avansat (recepția și latența pe sursă; ora reviziei rămâne).

**Lecția:** o stare dedusă la prima instalare trebuie să pornească din ce știe deja sistemul (erorile din `surse_stiri`), nu de la zero. Altfel, prima imagine e greșită exact când e privită: 20 de surse blocate au apărut drept „fără noutăți”. Iar „niciun istoric” nu e totuna cu „nimic nou de 6 h”.

**Pentru rularea 34 (în ordinea valorii):**
1. **Decrypt:** timeout de citire 10 s, blocată. Măsor durata reală (`surse_stiri.ms`) și încerc un timeout mai lung numai pentru Decrypt, sau găsesc cauza: flux mare sau server lent. Fără ocolirea blocărilor.
2. **„Fără noutăți” la fluxuri care publică zilnic** (MarketWatch, Bitcoin Magazine, CoinGape): flux înghețat sau doar zi liniștită? Compar cu ritmul lor din `stiri_vazute` (7 zile) și adaug starea „înghețată” dacă depășește de 10× pauza tipică.
3. S5 (06 §3 P3): ora reviziei (`updated` din flux) separată de publicare. Plus răspunsul sesiunii principale la `_verifica_incidente`.
4. M2: a doua etichetare a lotului, ca examenul textual să nu mai fie provizoriu; examenul MiniLM pe `stiri_lot`, după `m07_02_minilm`.
5. Baza de peste 400 MB: o copie redusă pentru studii (cu sesiunea principală).

## Rularea 34 — 11.12.2026, 12:59 (ora României)

**Evaluarea rulării 33 (08:59–10:43):**
1. Sarcina — 10 §2.1 (sănătatea surselor, pauza progresivă, deduplicarea înaintea inferenței) + reparația 33b: **dusă la capăt** (1/1).
2. Execuția — 89a5ffbe5384 și af14f41c8b8b instalate, „merge bine” la 10:10:11 și 10:39:40, 0 respingeri. După ele au urmat 5 cicluri ale altor culoare (d8fe48bf23c0, a4fcdcd019ef, 28610e735f13, d4b4b81c123c, 93e27d2bae37 „merge bine” la 13:01:53), toate instalate, 0 respingeri; fișierele mele au rămas cu mtime-urile r33. **Efectul pe datele de acum** (`rapoarte\stiri_surse.json`, 11:31 UTC, 128 de chei):
   - RSS: 20 sănătoase, 3 fără noutăți (Bitcoin Magazine, Crypto News Flash, Kraken Blog), **0 blocate** — Decrypt (blocată la 10:30 UTC, 4 ReadTimeout) și-a revenit singură după pauza progresivă;
   - blocate 15 = toate grupuri GDELT (429, real), erori 3 (tot GDELT), retrase 25 (nu mai apar ca incidente);
   - deduplicarea: **387 din 608 titluri (64%) sărite înaintea inferenței**, 0 inferențe în ciclu.
   Verdict: instalat, efect confirmat pe stație.
3. Concordanța — mandatul 10 §2.1 închis; 06 S5 avansat (recepția și latența pe sursă; ora reviziei rămâne).

**Alegerea:** M2 [ȘTIRI] (07 §1 / §2.1 / §5) — primul punct deschis al culoarului în 07–08. Partea care se poate face acum: **examenul MiniLM pe lotul etichetat** („compară cu gruparea existentă”; „pe ≥ 200 de perechi… precizie, acoperire și erori de unire cu metoda actuală”). U2-declanșatorul e la sesiunea principală (G1-STI). Marcat „ÎN LUCRU” la 13:12.

**Ce era pe stație:** MiniLM descărcat o singură dată de sesiunea principală (`m07_02_minilm`, 05:47): revizia e8f8c211226b…, onnxruntime 1.20.1 în `env_text`, 114 titluri/s, sume în `manifest_modele.json`. Comparația ei (prag cos 0,80, 2.000 de titluri) era fără referință → „provizoriu”. Examenul pe cele 229 de perechi nu existase.

**Constrângeri:** huggingface.co e blocat din cloud (403 la proxy) → MiniLM rulează numai pe stație; `D:\AITrading_lucru` nu e conectat sesiunii, deci nu pot pune lucrarea direct în coadă; `memorie.db` (434 MB) depășește puntea. Soluția: aplicația pune ea lucrarea (executantul acceptă lucrări de la orice culoar).

**Schimbarea (numai observație; influența pe ordine = 0):**
- `pariuai/stiri_minilm.py` (nou, `stiri-minilm-1`):
  - `pas()` (din `news.collect`, cel mult o dată la 2 min, NUMAI pe baza reală `D:\AITrading\date\memorie.db` — o bază temporară din teste nu atinge stația): dacă lipsesc similaritățile, pune O singură lucrare `stiri_minilm_lot_1` (`python: text`, `resursa: text`, 30 min), cu scriptul și titlurile lotului scrise în `D:\AITrading_lucru\modele\`; id fix, fără dubluri, o lucrare terminată nu se repune (un eșec rămâne vizibil);
  - scriptul lucrării: `HF_HUB_OFFLINE=1`, **nicio descărcare**; găsește în `hf_cache` instantaneul la revizia fixată, `onnx/model.onnx` + `tokenizer.json`; mean pooling pe masca de atenție (ca sentence-transformers), cosinus; scrie în `rapoarte\stiri_minilm_lot.json` similaritatea pe fiecare pereche + revizia găsită, sha256 al fișierului ONNX, dacă suma e în manifest, viteza; la eroare, motivul și conținutul `modele\`;
  - `examen()`: când sosesc similaritățile, scrie o dată `rapoarte\stiri_minilm_examen.json`. Metode fixate ÎNAINTE de a vedea vreo similaritate: actual, stare, `minilm_vi`, `minilm_vi+stare`, `(actual SAU minilm_vi)+stare`, `minilm_vi+stare+categorie`, pragul a priori 0,80 (cu / fără stare) și curba 0,50–0,95. **Pragul MiniLM e ales în afara foii**: 5 părți (nr − 1) % 5; pe fiecare parte, cel mai mic prag cu precizia ≥ 0,861 pe celelalte 4. Coloana sintetică (negația) folosește pragul ales pe toate perechile reale. Bootstrap pe perechi (2.000, sămânța 20261211) pentru Δacoperire și Δprecizie față de actual; listele câștigate / ratate / unite greșit.
  - **Verdict preînregistrat:** MiniLM + stare bate reperul dacă, pe perechile reale, acoperirea din afara foii > 0,484 cu precizia ≥ 0,861 și cel mult 2/18 contradicții sintetice unite. Statut: provizoriu (un etichetator).
- `news.py`: un apel în `collect`, după sănătatea surselor, într-un `try` propriu.

**Verificat în cloud, cap-coadă, cu un model fals** cu aceeași semnătură (ONNX `input_ids` / `attention_mask` / `token_type_ids` → `last_hidden_state`, `tokenizer.json`, aceeași structură `hf_cache\hub\models--…\snapshots\e8f8c211…`), în onnxruntime 1.20.1 + tokenizers 0.21.0 ca în `env_text`: scriptul a găsit modelul la revizia fixată, a codat 393 de titluri și a scris 229 de similarități (cod 0); examenul reproduce reperele pe aceleași perechi: actual precizie 0,861 / acoperire 0,484 și 17/18 contradicții unite, stare 2/18.

**Test:** `tests/test_stiri_30.py` (5 verificări: lotul, scriptul fără rețea, lucrarea fără dubluri și validă pentru `lucrari.valideaza`, examenul cu pragul în afara foii și reperele, pasul + poarta bazei temporare + legătura din `news.collect`); pică pe codul vechi (ImportError). Suita completă în cloud, cp1252, pe 93e27d2bae37 + pachet: **171/171**; amprenta așteptată **9e3750dcfc07** (baza 93e27d2bae37 reprodusă exact).

**O încercare picată, cu cifra ei:** suita rulată cu 12 procese pe containerul de 2 nuclee → 5 fișiere ale bazei (`test_audit`, `test_ai_03`, `test_v16`, `test_v17`, `test_simulare`) au depășit 1.200–1.500 s (fire OpenMP suprasolicitate, încărcare 11–14); rulate pe rând, aceleași fișiere trec în 11–35 s. Lecția: cel mult 2 procese de test în paralel pe 2 nuclee; au costat ~45 min.

**Încărcarea:** anunțat în AUDIT la 14:10; garda liberă (ultimul eveniment: 93e27d2bae37 „merge bine” 13:01:53); `news.py` neschimbat (mtime 1796974711250, scris cu expectedMtimeMs). **Încărcat la 14:32:45**: `pariuai/stiri_minilm.py`, `pariuai/news.py`, `tests/test_stiri_30.py`, 0 respinse. Copie în `stiri_gata\rularea34\`.

**Verificarea (pasul 6):**
- Supervizorul: „Cod nou detectat” la 14:33:04 (**9e3750dcfc07**, exact amprenta calculată), **instalat la 14:55:21 (toate testele au trecut pe Windows)**, **„merge bine” la 15:05:27**. 0 respingeri; e noua versiune bună.
- Lucrarea pe stație: `stiri_minilm_lot_1`, pusă de aplicație la primul ciclu de știri după repornire, **cod 0 în 1,0 min (14:56:04)**:
  - 393 de titluri, 229 de perechi, **101,2 titluri/s** (codare 3,9 s; cu încărcarea modelului, 7,5 s), onnxruntime 1.20.1 / numpy 1.26.4;
  - modelul găsit: `modele\minilm\onnx\model.onnx` (dosarul local al sesiunii principale, nu `hf_cache`), sha256 10f7a088…a05a, **prezent în `manifest_modele.json`**, deci revizia fixată e confirmată prin sumă. 0 descărcări.
- **Examenul** (`rapoarte\stiri_minilm_examen.json`, 14:58:09), pe aceleași 199 de perechi reale notate (6 incerte excluse) și 24 sintetice:

| Metoda | Precizie | Acoperire | Uniri corecte / greșite | Contradicții sintetice unite |
|---|---|---|---|---|
| actual (reper) | 0,861 | 0,484 | 31 / 5 | 17/18 |
| stare (reper) | 0,861 | 0,484 | 31 / 5 | 2/18 |
| MiniLM, prag în afara foii | 0,829 | 0,453 | 29 / 6 | 17/18 |
| **MiniLM + stare (verdictul)** | **0,829** | **0,453** | 29 / 6 | 2/18 |
| (actual SAU MiniLM) + stare | 0,796 | 0,672 | 43 / 11 | 3/18 |
| MiniLM + stare + categorie | 0,917 | 0,344 | 22 / 2 | 2/18 |
| MiniLM ≥ 0,80 a priori + stare | 1,000 | 0,375 | 24 / 0 | 2/18 |

  - Pragurile alese în afara foii: 0,719–0,772 pe cele 5 părți.
  - **Verdictul preînregistrat: MiniLM + stare NU bate reperul.** Bootstrap pe perechi: Δacoperire [−0,189; +0,127], Δprecizie [−0,196; +0,128]: nicio diferență demonstrabilă față de regula actuală.
  - Similaritatea pe clase (mediana): D 0,944, C 0,709 (minim 0,27), A 0,489 (maxim 0,791), **K (contradicții) 0,882**. Contradicțiile seamănă între ele mai mult decât confirmările: MiniLM singur unește 17/18, ca regula actuală, iar `stiri_stare` le oprește (2/18). Asta confirmă, acum pe referința independentă, ce a văzut sesiunea principală pe perechi construite.
  - Ce câștigă MiniLM (12 perechi C pe care regula le rata): parafraze („Tesla Merger Breakdown…” / „Tesla-SpaceX merger collapse…”, 0,802; „Anthropic bans Claude usage for cracking…” / „Anthropic Limits Claude's Ability to Crack Cryptography”, 0,803).
  - Ce unește greșit: titluri diferite despre același subiect larg (prețul BTC sub un prag, propunerile cuantice), la 0,72–0,79.
  - Ce ratează: aceeași poveste din alt unghi („Key takeaways from Nvidia's delayed 10-Q” / „Jensen Huang Takes $1 Salary…”, 0,27).
- **Explorator (după ce am văzut similaritățile, deci NU e verdict):** actual SAU MiniLM ≥ 0,80 + stare (pragul 0,80 a fost fixat de sesiunea principală la 05:47, înaintea lotului) dă **precizie 0,886, acoperire 0,609** (+12,5 pp față de 0,484), 5 uniri greșite, dar 3/18 contradicții (una peste reper). E candidatul de preînregistrat și de examinat pe un lot nou.
- Sursele după repornire (`stiri_surse.json`, 13:02 UTC): blocate 16 (toate GDELT), RSS fără noutăți 3; deduplicarea sare 395 din 612 titluri, cu 5 inferențe.

**Verdictele rulării 34:**
- Sarcina: examenul MiniLM pe lot (07 §2.1 + §5) făcut și rulat pe stație (1/1).
- Execuția: 171/171 în cloud; 9e3750dcfc07 instalat la 14:55:21, „merge bine” la 15:05:27, 0 respingeri; lucrarea cod 0 în 1 min; examen MiniLM pe lot 0 → 1; MiniLM + stare 0,829 / 0,453 față de 0,861 / 0,484 (nu bate). O încercare picată: 12 procese de test pe 2 nuclee.
- Concordanța: M2 / 07 §2.1 + §5 avansate — comparația cu gruparea existentă pe ≥ 200 de perechi etichetate independent e făcută; MiniLM nu se adoptă; influența pe ordine rămâne 0.

**Lecția:** similaritatea de embedding măsoară subiectul, nu faptul. Contradicțiile (0,88) sunt mai apropiate decât confirmările (0,71). MiniLM e util numai ca a doua cale de unire pentru parafraze, cu `stiri_stare` deasupra; singur nu bate regula pe cuvinte.

**Pentru rularea 35 (în ordinea valorii):**
1. M2: un lot NOU (perechi din 11–12.12, etichetate înainte de a vedea similaritățile) + preînregistrarea „actual SAU MiniLM ≥ 0,80 + stare”. Ținta: acoperire > 0,484 la precizie ≥ 0,861 și ≤ 2/18 contradicții. Dacă trece pe lotul nou, intră în umbră în `stiri_poveste` (fără vocea știri).
2. A treia contradicție unită de uniune: care e și ce regulă lipsește în `stiri_stare`.
3. S5: ora reviziei (`updated`) pe fiecare sursă.
4. RSS fără noutăți (Bitcoin Magazine, Crypto News Flash, Kraken Blog): flux înghețat sau zi liniștită.
5. Suitele în cloud: pe rând sau cel mult 2 procese (lecția de azi; [AI] a găsit la fel).

## Rularea 35 — 11.12.2026, 16:59 (ora României)

**Evaluarea rulării 34 (12:59):**
1. Sarcina — examenul MiniLM pe lotul etichetat (M2 / 07 §2.1 + §5): **dusă la capăt** (lucrarea pusă de aplicație, rulată pe stație, examenul scris). Verdict: 1/1.
2. Execuția — 171/171 în cloud; 9e3750dcfc07 instalat la 14:55:21, „merge bine” la 15:05:27, 0 respingeri; lucrarea cod 0 în 1 min. Pe datele de acum: similaritățile de pe stație (`rapoarte\stiri_minilm_lot.json`) reproduc în cloud exact examenul (MiniLM + stare 0,829 / 0,453 față de 0,861 / 0,484). De atunci, 4 versiuni bune la rând (0d60680b85f9, 793e07fd0589, 65330fd7ff35, ae46c71805e4 „merge bine” la 17:22:42), deci pasul MiniLM nu a stricat nimic. Verdict: instalat, cifra stabilă.
3. Concordanța — M2 / 07 §2.1 + §5 avansat: comparația MiniLM cu gruparea existentă pe ≥ 200 de perechi făcută. Rămăsese deschis: examenul era „provizoriu” (un singur etichetator) și uniunea „actual SAU MiniLM ≥ 0,80” fusese găsită după ce văzusem similaritățile.

**Alegerea:** primul punct deschis al culoarului în 07–08: **M2 [ȘTIRI]**. Partea care se poate face acum: **a doua (și a treia) etichetare independentă** a lotului 1 (ca examenul să nu mai fie „provizoriu”) și **lotul 2 cu examenul preînregistrat**, construit de aplicație din titlurile de după lotul 1. U2-declanșatorul rămâne la sesiunea principală (G1-STI).

**Etichetarea 2 și 3 (07 §5):**
- Aceleași 205 perechi reale, date la **doi agenți separați** (contexte Claude fără acces la prima etichetare, la straturi, la similarități sau la deciziile metodelor). Fiecare a primit perechile în altă ordine, cu A / B inversate la întâmplare, numai cele două titluri și un ghid scris (D / C / K / A / I). Primul etichetator văzuse și sursele și orele.
- **Acordul** (unire D/C față de separare A/K, fără I): Cohen κ **1–2 = 0,889**, **1–3 = 0,854**, 2–3 = 0,987; **Fleiss κ = 0,915**; 184 din 194 de perechi unanime. Pe 5 clase: 0,791 / 0,797 / 0,897.
- **Majoritatea** (≥ 2 din 3 pe decizia binară): A 146 / C 47 / D 8 / I 4 (etichetatorul 1: A 135 / C 55 / D 9 / I 6). Primul etichetator a unit mai ușor („aceeași poveste” mai largă).
- Limită spusă deschis: toți trei sunt modele Claude, nu oameni; 2 și 3 au același ghid, de aici acordul lor de 0,987.

**Examenul pe majoritate (aceleași similarități de pe stație, același cod de prag în afara foii):**

| Metoda | Etichetatorul 1 (r34) | Majoritatea (3) |
|---|---|---|
| actual = stare (reper) | 0,861 / 0,484 | **0,811 / 0,545** |
| MiniLM + stare, prag în afara foii | 0,829 / 0,453 | **0,771 / 0,491** |
| MiniLM ≥ 0,80 + stare | 1,000 / 0,375 | 0,958 / 0,418 |
| (actual SAU MiniLM în afara foii) + stare | 0,796 / 0,672 | 0,727 / 0,727 |
| **(actual SAU MiniLM ≥ 0,80) + stare** | 0,886 / 0,609 | **0,822 / 0,673** |

- **Verdictul nu se schimbă: MiniLM + stare NU bate reperul** pe niciunul din cei 3 etichetatori, nici pe majoritate. Concluzia rulării 34 e robustă la etichete.
- Uniunea 0,80 + stare: Δacoperire față de actual **+12,8 pp** pe majoritate, bootstrap [+0,044; +0,224] (pe fiecare etichetator limita de jos > 0), Δprecizie [−0,041; +0,058]. Rămâne **explorator**: combinația a fost aleasă după ce s-au văzut similaritățile lotului 1. De aici lotul 2.
- Contradicții sintetice unite (coloana fixă): uniunea 3/18, reperul 2/18. A treia e „Nvidia files delayed 10-Q” / „Nvidia board mulls further delay to 10-Q” (similaritate 0,882; regula pe cuvinte nu le unește, `stiri_stare` nu vede „depus” față de „încă amânat”). Nu am schimbat `stiri_stare` pentru ea: ar fi fost potrivire pe coloana de test.

**Lotul 2 (07 §5, proba adevărată), preînregistrat ÎNAINTE de date — `pariuai/stiri_lot2.py` (`stiri-lot2-1`):**
- Fereastra: titlurile din `news` cu avail_ts ≥ **11.12 04:00 UTC** (lotul 1 se oprește la ~03:00 UTC), legate de o piață; titlurile identice o dată. Aplicația construiește lotul **o singură dată, la primul ciclu după 12.12 04:00 UTC** (06:00 ora României) în care ies ≥ 200 de perechi; altfel reîncearcă până la 14.12 04:00 UTC și scrie ce are („incomplet”).
- Straturi (aceeași piață, ≤ 24 h, sămânța 20261212): „stare” 45 (≥ 2 cuvinte comune și stări diferite; întâi perechile pe care `stiri_stare` le desparte = negative grele și corecții), „poveste” 70 (≤ 3 pe poveste), „două cuvinte” 60, „un cuvânt” 30; un titlu în cel mult 3 perechi.
- **Etichetare oarbă prin construcție:** `rapoarte\stiri_lot2_perechi.json` are numai numărul, titlurile, sursele și orele (fără strat, similaritate sau decizie); straturile stau în `stiri_lot2_intern.json`. Lucrarea MiniLM `stiri_minilm_lot_2` e pusă **abia după** ce există etichetele (`pariuai/stiri_lot2_etichete.py`, 3 etichetatori, cu amprenta lotului).
- **Verdictul preînregistrat** (`PREREG`): candidatul „(actual SAU MiniLM ≥ 0,80) + stare” față de reperul „stare”, pe majoritatea celor 3, prag 0,80 fix: (a) Δacoperire, limita de jos a bootstrapului 95% > 0; (b) precizia ≥ reper − 0,03; (c) contradicțiile reale unite ≤ ale reperului. Toate trei → intră în umbră în `stiri_poveste` (fără vocea știri); altfel nici în umbră.
- `stiri_minilm.py`: scriptul lucrării ia numele raportului ca al doilea argument (implicit lotul 1); `_pune` comun pentru lucrări; `examen_3et` → `rapoarte\stiri_minilm_examen_3et.json` (examenul pe 1 / 2 / 3 / majoritate, pe stație, din aceleași similarități); pasul cheamă lotul 2. Examenul vechi (etichetatorul 1, verdictul din r34) neschimbat.

**Test:** `tests/test_stiri_31.py` (5 verificări: etichetările și acordul, examenul cu 3 etichetatori, argumentul scriptului, construcția lotului 2, pasul lotului 2 cap-coadă cu poarta). Pică pe codul vechi (lipsesc `stiri_lot2`, `ETICHETE_2`).

**O încercare picată, cu cifra ei:** suita completă cu 2 procese pe 2 nuclee: `test_ai_03` a stat **peste 13 minute** și `test_ai_04` peste 9 (LightGBM / numpy își iau toate nucleele, iar două procese se blochează reciproc); pe rând, aceleași fișiere trec în **15 s** și **10 s**. ~15 minute pierdute. Lecția (a treia oară pe culoare): suita în cloud **numai pe rând**.

**Încărcarea:** suita completă în cloud, cp1252, pe rând: **178/178** pe ae46c71805e4 + pachet (amprenta reprodusă exact); între timp [AI] a încărcat c4926d9854ee (`neuronal*.py`, `test_ai_41.py`, fișiere diferite de ale mele) → am refăcut baza (c4926d9854ee reprodusă exact) și am rulat din nou suita completă: **179/179** pe c4926d9854ee + pachet (amprenta așteptată **e04d590e7da3**). Garda: „Cod nou detectat” c4926d9854ee la 17:33:18 → am așteptat în pași de ≤ 5 minute; „merge bine” la 18:05:28. `stiri_lot.py` și `stiri_minilm.py` neschimbate pe calculator (scrise cu expectedMtimeMs). **Încărcat la 18:06**: `pariuai/stiri_lot2.py` (nou), `pariuai/stiri_lot.py`, `pariuai/stiri_minilm.py`, `tests/test_stiri_31.py` (nou), 0 respinse. Copie în `stiri_gata\rularea35\`.

**Verificarea (pasul 6):**
- Supraveghetorul: „Cod nou detectat” la 18:06:14 (**e04d590e7da3**, exact amprenta calculată), **instalat la 18:28:40 (toate testele au trecut pe Windows)**, **„merge bine” la 18:38:44**. 0 respingeri.
- Pe stație, la 18:28:54 (14 s după repornire), aplicația a scris `rapoarte\stiri_minilm_examen_3et.json` (`stiri-minilm-3et-1`): **identic cu cloudul** — Fleiss κ 0,915; majoritate: reper 0,811 / 0,545, MiniLM + stare 0,771 / 0,491 (NU bate, pe niciun etichetator), uniunea 0,80 + stare 0,822 / 0,673, bootstrap Δacoperire [+0,044; +0,224]; aceeași sumă ONNX (10f7a088…) și același lot (dd5262ac8f6c). Examenul vechi (r34) a rămas neatins.
- Lotul 2: până la 12.12 04:00 UTC pasul răspunde „așteaptă fereastra”; nicio lucrare nouă în coadă.

**Verdictele rulării 35:**
- Sarcina: a doua și a treia etichetare + examenul pe majoritate + lotul 2 preînregistrat (1/1).
- Execuția: 178/178 și 179/179 în cloud; e04d590e7da3 instalat la 18:28:40, „merge bine” la 18:38:44, 0 respingeri; etichetatori pe lot 1 → 3, Fleiss κ 0,915; examenul pe majoritate reprodus exact pe stație. O încercare picată: 2 procese de test pe 2 nuclee (`test_ai_03` > 13 min, pe rând 15 s).
- Concordanța: M2 / 07 §5 avansat — examenul textual nu mai e pe un singur etichetator (3, majoritate, acord raportat); lotul nou are verdictul scris înaintea datelor și etichetarea oarbă prin construcție. MiniLM singur tot nu se adoptă; influența pe ordine 0.

**Lecția:** etichetele schimbă reperul (0,861 / 0,484 → 0,811 / 0,545), dar nu clasamentul: pe toți trei etichetatorii MiniLM + stare pierde, iar uniunea câștigă acoperire cu limita de jos > 0. O metodă aleasă după ce ai văzut datele se verifică pe date noi, cu regula scrisă înainte.

**Pentru rulările următoare (în ordinea valorii):**
1. M2, lotul 2 (prima rulare după 12.12 06:00 ora României, deci rularea 39 de la 08:59; rulările 36–38 lucrează la 3–4): stage NUMAI `rapoarte\stiri_lot2_perechi.json` (nu `stiri_lot2_intern.json`, nu similarități); 3 etichetatori independenți (eu + 2 agenți separați, ghidul din `stiri_lot`), apoi `pariuai/stiri_lot2_etichete.py` (ETICHETE 1/2/3 + AMPRENTA). Aplicația pune lucrarea MiniLM și scrie `stiri_lot2_examen.json` cu verdictul preînregistrat.
2. Dacă lotul 2 trece: uniunea 0,80 + stare în umbră în `stiri_poveste` (fără vocea știri), cu numărătoarea poveștilor înainte / după.
3. S5: ora reviziei (`updated`) pe fiecare sursă din `stiri_surse.py`.
4. RSS fără noutăți (Bitcoin Magazine, Crypto News Flash, Kraken Blog): flux înghețat sau zi liniștită.
5. Suitele în cloud: numai pe rând.
