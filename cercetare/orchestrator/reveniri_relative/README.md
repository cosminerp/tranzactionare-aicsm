# Reziduuri, perechi, șocuri, ore (24.12.2026)
**Răspuns: NU. Niciuna dintre cele 12 variante nu trece, nici pe total, nici în lunile în care piața stă. Nu puneți nimic din tema asta în contul comun.** Seiful, deschis o singură dată pentru varianta cu t cel mai mare (C1), confirmă: −4,7% pe an, Sharpe −0,21.

**DEV 2021–2024, Binance orar, procente pe an.** „Cost măsurat” = noul cost al ordinului care așteaptă.

| Variantă | Brut (t) | Net imediat (t) | Net la cost măsurat | Luni laterale, cost măsurat | Kraken orar, net imediat |
|---|---|---|---|---|---|
| A1 reziduu 24 h | −4,9 (−0,4) | −30,9 (−2,3) | −23,1 | −28,5 | −30,3 |
| A2 idem, numai volum mic | +12,1 (1,4) | −7,5 (−0,9) | −1,3 | −4,4 | −17,9 |
| A3 prag 3, 6 h, ținut 24 h | +11,6 (1,1) | −4,5 (−0,4) | +0,3 | −6,1 | −16,1 |
| A4 preț rezidual 10 zile | −6,9 (−0,5) | −35,7 (−2,4) | −27,6 | −25,8 | −2,4 |
| A5 învățată, orar | −14,5 (−1,0) | −34,4 (−2,4) | −28,6 | −14,9 | −49,0 |
| A6 învățată, zilnic, cu cele scoase | −11,5 (−0,7) | −41,4 (−2,5) | −34,4 | −20,6 | – |
| B1 perechi cu aceeași poveste | +1,8 (0,5) | −3,7 (−1,0) | −2,4 | +0,3 | −12,4 |
| B2 perechi după câștigul trecut | −0,7 (−0,1) | −7,3 (−1,1) | −5,8 | −3,2 | −3,7 |
| **C1 cădere a pieței, LONG 24 h** | +8,7 (0,9) | **+5,1 (0,5)** | +6,1 | −3,1 | −12,4 |
| C2 șoc pe o monedă | −8,4 (−0,9) | −17,5 (−1,8) | −15,3 | −1,1 | −11,3 |
| C3 ca C1, ordin sub preț | +6,8 (0,7) | +4,3 (0,5) | +4,8 | −0,8 | −16,3 |
| D1 orele 21–23 UTC, BTC+ETH | **+27,0 (2,8)** | −19,0 (−2,0) | +0,6 | −15,7 | −25,1 |

**De ce nu merge**
- **Revenirea relativă e prea mică la monedele lichide.** Volumul mic ajută, ca în literatură (A2 peste A1 cu 17 puncte brut, t 1,6), dar câștigul e de 5–6 pb pe dolar tranzacționat, exact cât costul. Trei sferturi vin în prima oră: cu o oră întârziere, brutul A2 scade de la +12,1% la +3,1%.
- **Nici execuția ideală nu ajunge:** la 2 pb pe latură (numai comisionul), cel mai mare t e 1,2 (D1).
- **Orele 21–23 sunt reale brut, dar costul le omoară:** 3,7 pb pe dolar, cost 3,5–6,2; în 2022 au pierdut. Cel mult un sfat pentru EXECUȚIE, nedovedit: LONG se cumpără înainte de 21:00 UTC și se vinde după 23:00 (în medie +6,7 pb la BTC, +8,1 la ETH, pe plus în 3 din 4 ani).
- **C1 nu se deosebește de noroc:** 91 de episoade, bate 72% dintre 1.000 de martori, pe plus în 2 din 4 ani; fără expunerea la BTC −0,5%.

**Important pentru toți: lista orară de azi umflă rezultatele LONG.** După o zi cu mișcare relativă mare și volum de peste 3 ori normalul, monedele din lista de azi câștigă a doua zi +117 pb față de BTC și ETH, iar celelalte pierd 59 pb (diferența are t 3,5). Pe lista completă, cu cele scoase, rămâne aproape zero. Și fără nicio condiție, lista de azi primește gratis circa 9 pb pe zi față de lista completă. Ce câștigă LONG pe `orar.csv.gz` trebuie refăcut pe panoul complet.

**Pistă verificată, nu e sursa căutată** (descriptiv, adăugat după, fără seif): urcările relative de 3 zile cu volum mare continuă (+179 pb în 3 zile, t 3,6 pe cazuri, dar 1,6 pe zile), însă numai în lunile de urcare (+349 pb); în cele laterale +40 pb (t 0,6), în coborâre −155.

**Verificări.** Al doilea cod dă cifre identice. O revenire de 6% sădită în prețuri iese brut cu t 2,2, una de 15% cu t 6,6: metoda ar fi văzut-o. Cu viitorul adăugat, deciziile rămân identice.
**Limite.** 23–34 de monede orare, alese azi. Kraken orar are deocamdată numai contracte de azi; `kraken.py` le ia singur pe cele scoase când sosește `kraken_scoase_orar.csv.gz`. La C1 marja e de ±20% pe an: nu pot exclude un efect mic.
**După protocol, aceleași variante:** costul de așteptare măsurat (nu reglaj), apoi spreadul istoric Kraken și finanțarea reală Binance. Cu ele, la ordin care așteaptă: A2 −4,5, A3 −2,1, B1 −1,4, D1 −2,9, C1 +6,1 (t 0,6). Concluzia e aceeași.
**Fișiere:** `protocol.json`, `rezultat.json`, `ruleaza.py` (7 s), `kraken.py`, `tabele.py`, `supravietuire.py`, `dif_lista.py`, `pista.py`, `date_bune.py`, `verifica_aleasa.py`, `test_motor.py`, `semnal.py`, `test_semnal.py`. Fluxul C1 din `comun/fluxuri/reziduuri.csv` e numai pentru evidență.
