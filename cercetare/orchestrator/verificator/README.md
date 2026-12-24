# Verificarea independentă a variantei A
**Verdict: REAL DAR NETRANZACȚIONABIL**, după pragurile scrise înainte. Pe Binance, ordonarea piețelor e reală. Pe Kraken, câștigul e pozitiv, dar nedovedit: +19,8% pe an, t 2,07 (pragul era 3).

**1. Cifra se reproduce.** Codul meu, scris numai din protocol: +35,6% pe an, t 3,91 (al lui: +34,5%, t 3,86; corelație zilnică 0,97). Scorurile lui în contabilitatea mea dau +34,5%, t 3,80. Diferența vine din detalii de trăsături.

**2. N-am găsit scurgeri.** Cu prețurile de după data t stricate, scorurile până la t rămân identice bit cu bit, la 3 date, în codul meu și în al lui. Purjare de 30 de zile: +36,8% (t 4,1). Țintă amestecată: −14,1%. Fără acțiuni tokenizate, aur și stabile: +36,0% (t 3,9).

**3. Realism** (net pe an; t)

| Test | Binance | Kraken, piețe listate atunci |
|---|---|---|
| De bază | +35,6%; 3,91 | +19,9%; 2,21 |
| O zi întârziere (Kraken: SHORT din primele 30) | +32,5%; 3,59 | **+19,8%; 2,07** |
| Cost dublu (Kraken: și întârziere) | +26,9%; 2,95 | +12,6%; 1,32 |
| Numai LONG | +21,9%; 1,64 | +20,0%; 1,66 |
| Numai SHORT, primele 30 | +13,3%; 0,80 | −0,4%; −0,02 |
| Alfa după piață, BTC, volatilitate, trend | +13,9%; 2,38 | +11,2%; 1,46 |

- La prețurile săptămânale Kraken: +12,8% (t 1,14).
- Ani pe Kraken: 2019 +4, 2020 +48, 2021 −27, 2022 +70, 2023 −17, 2024 +14, 2025 +74, 2026 −4.
- Fără cele mai bune 5% zile: −23,4%; fără cele mai bune și cele mai rele 5%: +34,6%.
- Fără 1% cele mai extreme randamente: +49,7%; fără 1% cele mai favorabile: +8,7% (t 0,9).
- Primele 5 monede aduc 29% din câștig; fără ele +25,8% (t 2,4).
- Scăderea pe Kraken poate veni doar din numărul mai mic de piețe: 40 de liste aleatorii de aceeași mărime dau în medie +25,8% (abatere 6,3).

**4. Dincolo de „volatilitate mică”?** Nedovedit în bani. Regula simplă dă +31,1% (t 2,7) pe Binance; modelul o depășește cu 4,4% (t 0,6), iar din 2024 rămâne în urmă cu 2,6%. Alfa peste regulă: +18,4% (t 2,95) pe Binance, +15,2% (t 1,86) pe Kraken. Corelația de rang rămâne însă și după scoaterea volatilității (0,07; t 8,6 pe Kraken).

**5. Finanțarea reală** (perpetue Kraken, 217 zile): SHORT-ul din portofoliul Kraken a plătit 11,8% pe an din valoarea lui, LONG-ul 1,0%. Câștigul ar dispărea abia la 48,6% pe an plătit de SHORT. Pe Binance, 28% din SHORT era în monede fără contract la Kraken.

**Limite.** Lista Kraken conține doar monede existente azi. Istoricul perpetuelor are 6 luni. Testele din `adaugate_dupa_protocol` au fost gândite după primele cifre și nu schimbă verdictul.

**Recomand:** numai umbră, cu `protocol_prospectiv.json`: oprire posibilă la 26 de săptămâni, decizie despre ordonarea piețelor la 52. Dovada în bani (t 3) ar cere cam 14,5 ani.
