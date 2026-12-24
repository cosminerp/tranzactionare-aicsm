# MODEL2 în aplicație (pentru agentul MANAGER)
**Pe scurt:** o dată pe zi, după 00:00 UTC: circa 1.900 de cereri publice (3–4 minute), 20 s de calcul, 1,5 GB memorie în vârf, într-un proces separat care se închide. O dată pe lună, încă 40 s de antrenare. Un singur fir, fără placă video, fără chei, fără ordine. Regula e înghețată: nu se reglează nimic în aplicație.

**Fișiere**

| Fișier | Rol |
|---|---|
| `semnal.py` | trăsături, antrenare, ponderi: funcții pure; cere numai numpy, pandas, lightgbm (fără sklearn) |
| `date_zilnice.py` | ce cereri se fac, cum se citesc răspunsurile, cum se lipește ziua nouă; nu face el cererile |
| `istoric_model2.npz` | istoricul 2017 – 23.12.2026, punctul de pornire |
| `model_2026-12.json` | modelul lunii decembrie, gata antrenat (1,1 MB) |
| `reper_2026-12-23.json` | ponderile de referință pentru testul de paritate pe calculator |
| `test_date_zilnice.py`, `test_semnal.py` | testele; al doilea cere datele din `orch/date` |

**Rutina zilei**
1. După 00:01 UTC, pentru ziua `zi` tocmai încheiată: `L = cereri(zi, spot, perp, kraken)`; listele vin din `liste()` + `simboluri(...)` (3 cereri).
2. `date = lipeste(citeste(istoric), zi, răspunsuri)`, apoi `salveaza(date, istoric)`. Dacă lipsesc zile, se lipesc pe rând, de la cea mai veche.
3. `w, stare = calculeaza(date, zi, detinut, model)`. Dacă modelul e din altă lună, îl antrenează singur; `stare['model_obiect']` se salvează cu `salveaza_model`.
4. Execuția începe în prima oră, cu ordin care așteaptă. La o oră întârziere s-a pierdut pe DEV cam o șesime din câștig, la 8 ore o treime.

**`detinut` = cartea-umbră a acestei surse**, nu contul compensat: `{PF_simbol: pondere}`, fracție din capitalul sursei, la prețurile de acum. Banda de cost are nevoie de ea. Cu `detinut=None` iese ținta întreagă, fără bandă, iar rotația crește de la 18% la 51% pe zi: pe DEV netul scade de la +9,7% la +3,8%. La prima pornire: `detinut={}`; expunerea începe pe la 0,6–0,7 și ajunge la 0,9 în câteva zile.

**Ce întoarce.** Ponderi cu suma modulelor de circa 0,9 și suma aproape zero. O piață care nu apare în `w` se închide. `stare['straine']` = poziții pe piețe dispărute din date: se închid și ele. Volatilitatea sursei la mărimea asta e 9–10% pe an. Ține 95–115 piețe și dă 30–55 de ordine pe zi. Ordinul minim de 10 USD nu strică: pe DEV netul rămâne între +9,0% și +10,5%, și când sursa are numai 10% din cont.

**Cererile zilei** (listele de azi)

| Adresa | Câte | Limita |
|---|---|---|
| Binance spot `klines` 1d | ~450 | 6.000 de puncte pe minut, 2 pe cerere |
| Binance fapi `klines` 1d (are și cumpărările agresive) | ~640 | 2.400 de puncte pe minut, 1 pe cerere |
| Binance fapi `premiumIndexKlines` 1d | ~640 | aceeași |
| Binance fapi `fundingRate`, toate simbolurile, pe bucăți de 4 ore | 6 | 500 la 5 minute; dacă o bucată are exact 1.000 de rânduri, se cere restul de la ultimul timp |
| Kraken `charts/v1/trade/PF_…/1d` | ~160 | o cerere la 0,3 s |
| Kraken `tickers` (spread), frică/lăcomie, stablecoins, 3 liste | 6 | – |

**Durate, măsurate aici pe un fir** (timp de procesor; pe ceas s-a dublat, fiindcă mașina era ocupată)

| Pas | Timp | Memorie în vârf |
|---|---|---|
| citirea istoricului | 9 s | 0,6 GB |
| trăsături + ponderi, zilnic | 22 s | 1,4 GB |
| antrenarea, lunar (352.507 rânduri) | 40 s | 1,5 GB |

**Când NU se calculează** (rămân pozițiile de ieri, se scrie în jurnal): lipsesc peste 5% din lumânările `perp` ale zilei; lipsesc BTC sau ETH; `stare['piete']` sub 60. Rangurile compară piețele între ele, deci o zi pe jumătate completă mută tot clasamentul.

**De verificat la instalare**
- `test_date_zilnice.py` trece. Apoi `calculeaza(citeste('istoric_model2.npz'), '2026-12-23', None, citeste_model('model_2026-12.json'))` trebuie să dea ponderile din reper, cu diferențe sub 0,001.
- Testat aici cu numpy 2.5.3, pandas 3.0.5, lightgbm 4.7.0, pe Linux. **Nu am putut proba Windows, pandas 3.1 și cererile reale** (de aici nu am acces la Binance și Kraken); cititorii sunt probați pe răspunsuri construite din panourile noastre. Prima zi reală se compară cu lumânările vechi.
- Pe alt procesor sau altă versiune, LightGBM poate da arbori puțin diferiți. De aceea modelul lunii se antrenează o singură dată, se salvează și se folosește toată luna.

**Limite.** Monedele care există numai pe Kraken nu intră fără 60 de zile și 1 milion USD pe zi; piețele noi de felul acesta, apărute după 23.12.2026, sunt excluse (pot fi acțiuni tokenizate). Dacă frica/lăcomia sau stablecoins lipsesc o săptămână, modelul merge mai departe fără ele.
