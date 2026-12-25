# Fluxul Kraken nou, după prima sondă (25.12.2026)
**Răspuns: poate fi principal, cu cel vechi ca rezervă până la 1 martie 2027.** Înainte de comutare mai trebuie o sondă de 30 de minute: în cele 5 minute de până acum, fluxul nou a rămas o dată în urmă și a căzut. Codul se poate instala oricum. Cu fișierul `FLUX_KRAKEN` = `vechi`, aplicația merge exact pe fluxul de azi.

**De ce.** Kraken închide `wss://futures.kraken.com/ws/v1` la 1 martie 2027. Îi ia locul `wss://uws.kraken.com/v2/public`, spot și derivate la un loc.

## Ce a arătat sonda (01:46–01:51, 190 de piețe)
| Întrebare | Răspuns |
|---|---|
| Cele 84 de tranzacții lipsă din 1.907 | **Un singur gol adevărat, nu marginile ferestrei.** Celelalte 1.823 se potrivesc una câte una, la cel mult 1 ms. Fluxul nou a căzut o dată, pe la secunda 280. Au dispărut cam 12 secunde de tranzacții |
| De ce a căzut | Biblioteca WebSocket a tăiat conexiunea: răspunsul la ping nu venise în 10 s. Mesajele încă soseau, deci cel mai probabil erau vechi de vreo 10 s. Nu știm dacă din cauza serverului nou, a rețelei sau a stației |
| Tăcerea, „8 din 8” | Nu e o problemă. Tickerul vine cam o dată pe secundă, ca la fluxul vechi, deci perechile tăcute sunt rare. Regula cerea 20 ca să tragă o concluzie |
| `event_trigger: bbo` | Kraken îl refuză limpede la derivate. Codul s-a abonat fără el. „Timeout” era altă eroare, lipită greșit în verdict de sonda mea |
| Mark, finanțare, contracte deschise, volum | Vin în ticker, deși documentația nu le pomenește. Aceleași valori ca pe fluxul vechi |
| Cartea de ordine | 14.876 de sume de control bune, 0 greșite |

## Ce am schimbat după sondă
1. **Cotațiile târzii nu mai trec drept proaspete.** Fiecare mesaj are ora serverului. Peste 2 s întârziere, cotația primește vârsta ei adevărată; peste 5 s fluxul nu mai e bun și contează REST-ul.
2. **Cartea de ordine are conexiunea ei.** Aduce 5 din 6 mesaje și ținea cotațiile în loc. Probă pe un server local, cu 3 fire care calculează în același proces, patru rulări: pe o singură conexiune, cotațiile aveau de obicei 2–5 s vechime și păreau de 1–2 s. Acum au 0,6–0,7 s, față de 0,5 s când nu calculează nimeni.
3. **Biblioteca nu mai taie conexiunea după ping.** O închidem noi, dacă tace 15 s sau vine un minut cu peste 5 s întârziere. Un server care acceptă conexiunea și apoi nu răspunde nu mai blochează firul.
4. **Căderile se numără și se scriu în jurnal**, cu motivul și cu tranzacțiile pierdute, cel mult un rând la 10 minute. Kraken nu retrimite tranzacțiile din gol: volumul acelui minut iese mai mic în observatorul M26, iar un ordin simulat care s-ar fi umplut chiar atunci se umple mai târziu.
5. **De la 3 căderi în 30 de minute se trece singur pe fluxul vechi**, cât există.
6. Dacă întârzierea vine din procesul nostru ocupat, rezerva nu pornește: ar aduce și mai multe mesaje de citit.

Consumatorii văd aceleași câmpuri și aceleași metode; testul le compară unul câte unul, cu mesajele venite pe viu.

## Sonda de 30 de minute
`sonda_flux.py` și `wsfeed_nou.py` se pun în `modele\`, `"timeout_min": 45`, nu în timpul suitei de teste. Primul rând din `verdict` (`lucrari\sonda_flux2.json`) spune **PRINCIPAL: DA** sau **NU**. Cere cel mult 2 căderi, cel mult 1% secunde întârziate și cel mult 1% tranzacții lipsă. Ultimele 5 minute au 3 fire care calculează și arată cât rămâne în urmă fiecare flux pe calculatorul adevărat.

## Instalare
Ramura `flux_peste_final`. La DA: fără steag. La NU sau fără sondă: `D:\AITrading\FLUX_KRAKEN` cu textul `vechi`. Se citește din mers; ștergerea lui trece pe fluxul nou, fără repornire. Starea se vede în `/api/stare`, la `flux`.

**De mutat până la 1 martie:** plasa adâncă are conexiunea ei la fluxul vechi (`pariuai/plasa/fluxuri.py`), neatinsă aici.

## Surse
[Anunțul de închidere](https://docs.kraken.com/exchange/api-reference/futures-websocket/open_orders) · [Fluxul unificat](https://docs.kraken.com/exchange/api-reference/unified-websocket.md) · [ticker](https://docs.kraken.com/exchange/api-reference/unified-ws/ticker.md) · [book](https://docs.kraken.com/exchange/api-reference/unified-ws/book.md) · [suma de control](https://docs.kraken.com/exchange/guides/websockets/book-checksum-v2.md) · [tranzacții v2](https://docs.kraken.com/api/docs/websocket-v2/trade) · [trade_id numără fără salturi (REST)](https://docs.kraken.com/api-reference/market-data/get-trade-history) · [reconectarea, la spot](https://docs.kraken.com/api/docs/guides/spot-ws-intro/) · [Kraken recomandă conexiuni de rezervă](https://support.kraken.com/hc/en-us/articles/360044504011-WebSocket-API-unexpected-disconnections-from-market-data-feeds)
