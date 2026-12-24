# Trecerea la fluxul Kraken nou
**Ce se întâmplă.** Kraken închide `wss://futures.kraken.com/ws/v1` la 1 martie 2027. Îi ia locul fluxul unificat, spot și derivate pe aceeași conexiune: `wss://uws.kraken.com/v2/public`. REST-ul (`/derivatives/api/v3`) nu e atins de anunț.

**Unde îl folosim.** Într-un singur loc: `pariuai/wsfeed.py`, deschis din `engine.load_markets`. Observatorul M26, colectorul scalp și Astra citesc de la motor, nu au conexiuni proprii. M31 și colectorul Kraken folosesc numai REST. Fluxul spot (`wsfeed_spot.py`) e altul și rămâne.

## Ce diferă și ce am făcut
| | Vechi | Nou | Rezolvare |
|---|---|---|---|
| Abonare | `event`, `feed`, `product_ids` | `method`, `channel`, `symbol`, plus `asset_class: derivatives` | același cod de piață (`PF_XBTUSD`) |
| Ticker | cu mark, finanțare, contracte deschise | fără ele | vin din citirea REST pe care motorul o face oricum la ~12 s |
| Când vine un mesaj | la ~1 s pe piață | numai la schimbare | tăcerea trece drept „neschimbat” numai cât timp REST o confirmă (≥ 90%); altfel se ia cotația REST |
| Tranzacții | `uid` | `trade_id` | fără dubluri, nici la trecerea dintre fluxuri |
| Carte | secvență | sumă CRC32 pe 10 niveluri | verificată; exemplul din documentație iese exact (3310070434) |
| Viață | ping WebSocket | heartbeat la ~1 s, ping cerut la 60 s | ping la 25 s; 15 s de tăcere = reconectare |

**Ce văd consumatorii:** exact aceleași câmpuri și metode; testul le compară câmp cu câmp. Niciun consumator nu s-a schimbat.

## Principal, rezervă, oprire
- Fluxul nou e principal. Dacă 15 s la rând e căzut, acoperă sub 80% din piețe, e departe de REST sau nu anunță schimbările de bid/ask, pornește cel vechi și preia. După 60 s bune se revine la cel nou.
- Din 1 martie 2027 cel vechi nu se mai încearcă; rezerva rămâne REST-ul motorului, ca azi.
- Fiecare trecere scrie un rând în jurnal, cu motivul. Starea se vede în `/api/stare`, la `flux`.
- **Steagul:** fișierul `FLUX_KRAKEN` în rădăcina aplicației, cu textul `vechi` = numai fluxul vechi. Se citește din mers, fără repornire.

**Câștig pe loc, și pe fluxul vechi:** biblioteca WebSocket verifica fiecare mesaj literă cu literă în Python: ~96 µs de procesor, față de 10 µs prelucrarea noastră. Am oprit verificarea pe ambele fluxuri și, într-un commit separat, pe cel spot; JSON-ul o face oricum. Într-o rafală, o piață se prelucrează cel mult de 5 ori pe secundă, iar ultimul mesaj nu se pierde.

## Ce nu știu încă (de aceea sonda)
Documentația pe care am putut-o deschide e copia din 27–28 octombrie, dinaintea lansării din 12 noiembrie. Ghidul de migrare nu s-a deschis. Rămân de aflat pe viu:
1. dacă la derivate se acceptă `event_trigger: bbo` (documentat numai la spot). Codul îl cere, iar dacă e refuzat se abonează fără el. Atunci tickerul anunță probabil numai tranzacțiile, iar codul va prefera singur fluxul vechi, cât există;
2. dacă toate cele ~184 de piețe există pe fluxul nou;
3. câte mesaje pe secundă vin și cât procesor costă;
4. dacă suma de control și câmpurile tranzacțiilor la derivate sunt cele de la spot.

**Sonda:** `sonda_flux.py` și `wsfeed_nou.py` în `modele\`, `"python": "sistem"`. Ține 5 minute, numai date publice, fără aplicație. Rulează codul real pe ambele fluxuri și le compară între ele și cu REST. Rezultatul: `D:\AITrading_lucru\lucrari\sonda_flux.json`, cu `verdict` pe scurt.

## Surse
[Anunțul de închidere](https://docs.kraken.com/exchange/api-reference/futures-websocket/open_orders) · [Fluxul unificat](https://docs.kraken.com/exchange/api-reference/unified-websocket.md) · [ticker](https://docs.kraken.com/exchange/api-reference/unified-ws/ticker.md) · [book](https://docs.kraken.com/exchange/api-reference/unified-ws/book.md) · [simbolul PF_XBTUSD](https://docs.kraken.com/exchange/api-reference/unified-ws/add_order.md) · [suma de control](https://docs.kraken.com/exchange/guides/websockets/book-checksum-v2.md) · [tranzacții v2](https://docs.kraken.com/api/docs/websocket-v2/trade) · [ping](https://docs.kraken.com/exchange/api-reference/spot-websocket-v2/ping.md) · [heartbeat](https://docs.kraken.com/api/docs/websocket-v2/heartbeat) · [reconectare](https://docs.kraken.com/exchange/guides/websockets/reconnection.md) · [lansarea](https://blog.kraken.com/product/api/unified-websocket-for-futures-is-live)
