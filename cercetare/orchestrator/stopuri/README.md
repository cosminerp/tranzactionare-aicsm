# Stopuri, ținte și mărimea poziției (24.12.2026)
**Răspuns.** La trendul săptămânal, niciun stop și nicio țintă nu ajută: toate patru au ieșit mai slab decât fără stop. Mărimea după volatilitatea HAR arată ceva mai bine, dar nedovedit. Regula rămâne neschimbată; nu propun portofoliu paralel, deci nu există `regula.py`.
La contul vechi, un stop de 2 ori mai larg, la același risc, pierde cam jumătate pe intrare. Circa patru cincimi din diferență vine însă din poziția mai mică, nu din stop.

**1. Trendul săptămânal** (Binance cu delistate, 449 de săptămâni, 2018–2026)
| Variantă | Net/an | t | Scădere max. | Cea mai rea săpt. | Randament/risc (Sharpe) | Diferență Sharpe (t; p Holm) |
|---|---|---|---|---|---|---|
| Fără stop (acum) | +23,1% | 2,21 | 29,4% | −16,3% | 0,70 | – |
| Stop fix 10% | +15,2% | 1,68 | 35,4% | −9,1% | 0,51 | −0,20 (−1,43; 0,33) |
| Stop la 1 × vol. | +11,0% | 1,09 | 39,4% | −13,9% | 0,33 | −0,37 (−3,50; 0,002) |
| Stop la 2 × vol. | +20,5% | 1,99 | 30,8% | −14,7% | 0,62 | −0,08 (−2,04; 0,17) |
| Stop 2 × + țintă 2 × vol. | +19,4% | 1,96 | 26,7% | −14,7% | 0,61 | −0,09 (−1,59; 0,33) |
| Mărime după HAR | +21,1% | 2,46 | 26,0% | −11,4% | 0,78 | +0,08 (+1,51; 0,33) |

- De ce strică stopul: la 1 × vol. ieșirea se face în medie la −17,1%, iar aceleași poziții, ținute până joi, ar fi ajuns la −14,9%; 63% și-au revenit măcar în parte. Ieșirile la zile aleatorii au dat rezultate mai bune decât stopurile pe volatilitate.
- Stopul fix taie cea mai rea săptămână, dar mărește scăderea maximă, fiindcă pierderile mici se adună.
- Mărimea HAR bate 97% dintre martori și e mai bună până în 2023, dar **mai slabă din 2024** (0,59 față de 0,68). O parte din scăderea mai mică vine din expunerea mai mică (40% față de 47%).

**2. Contul vechi** (41 de piețe, 513.342 de intrări pe variantă, ambele sensuri, fără nicio direcție calculată; R = riscul pe tranzacție)
| Stop față de acum | Distanță mediană | Ating stopul în 6 h | Net 6 h | Net 24 h | Net 6 h la aceeași volatilitate |
|---|---|---|---|---|---|
| × 0,5 | 1,4% | 47% | −0,247 R | −0,255 R | −0,159 R |
| × 1 (acum) | 2,7% | 19% | −0,128 R | −0,132 R | −0,128 R |
| × 2 | 5,4% | 4% | −0,067 R | −0,068 R | −0,116 R |
| × 3 | 8,2% | 1% | −0,046 R | −0,047 R | −0,112 R |

- Brutul la 6 h e practic zero la toate: pierderea este costul. Stopul îngust cere o poziție mai mare, deci plătește mai mult. La 10.000 $ și risc 1%: circa 12,8 $ pe intrare acum, 6,7 $ la × 2.
- × 2 și × 3 trec criteriul scris dinainte (t 29), dar pe fiecare dolar tranzacționat câștigul e mic: 1,8 pb din 37. Pe Kraken (177 de piețe, 6 luni) pierderea în R scade la fel, dar pe dolar tranzacționat nu se vede niciun câștig.
- Un stop larg nu creează avantaj; dacă direcția ar avea unul, și câștigul pe tranzacție ar fi mai mic.

**Recomand:** (a) trendul săptămânal rămâne fără stop și fără țintă; (b) nu îngustați stopul pe contul vechi; (c) stopul × 2 la același risc e o opțiune care reduce costurile, de hotărât de Cosmin; riscul lui pe tranzacție nu se atinge; (d) pârghia adevărată e mai puține intrări și cost mai mic.

**Limite.** Aceleași date au fost folosite și la studiile dinainte. Stopul se execută exact la nivel, plus alunecare dublă; într-o prăbușire poate fi mai rău, iar lumânările Kraken nu arată salturi (deschiderea e mereu închiderea dinainte). Lista orară e aleasă azi. Un stop mai are un rost pe care studiul nu îl măsoară: limitează o pierdere extremă încă nevăzută, de pildă la SHORT cu levier. Volatilitatea 2018 (primele trei trimestre) e EWMA simplă, fiindcă nu erau destule date de antrenare.

**Verificări.** Varianta de acum redă exact +23,1%, t 2,21. A doua implementare dă același rezultat; cu viitorul stricat, volatilitatea de dinainte rămâne identică. O eroare de cod (ATR zero) a fost corectată înainte să apară cifrele.
**Refacere:** `greu python3 partea1.py`, `partea3.py` (1,3 GB), `test_stopuri.py`. Protocol: `protocol.json`, cu amprentă.
