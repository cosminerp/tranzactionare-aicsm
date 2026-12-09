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
