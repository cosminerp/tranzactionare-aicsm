# Strategii (24.12.2026)
**Răspuns: nimic nu trece pragul. Nu recomand niciun portofoliu virtual nou.** Trendul săptămânal rămâne pozitiv pe Binance, cu tot cu monedele delistate, dar mai slab: **+23,1% pe an net, t 2,21** (Kraken: +35,0%, t 2,61). Promițător, nedovedit.

**1. Regula înghețată pe Binance** (funcția `tinte` nemodificată; 449 săptămâni, 2018–2026; 592 de monede, 204 delistate)
- Scădere maximă 29,4%; interval 95%: +2,6% … +43,6%. Pozitiv în toți cei 9 ani.
- Perioade: până în 2020 +25,5% (t 1,24); 2021–2023 +24,6% (t 1,38); din 2024 +19,5% (t 1,22).
- LONG +17,0% (t 2,09), dar din 2024 numai +5,8%. SHORT +6,2% (t 0,68), scădere 78,8%.
- Întârziere 1…6 zile: +23,1 / +18,3 / +12,9 / +9,9 / +9,0 / +7,6% pe an; t scade de la 2,19 la 0,75.
- Alte zile de început: +18…+25% pe tot istoricul, dar din 2024 numai +2…+6% de sâmbătă până miercuri (vineri +15%, joi +19,5%).
- Fără cele mai bune 10 săptămâni: +5,4% (t 0,63). Bate 99,7% din martorii cu sens întors, dar numai **88,4%** din cei cu momentul mutat (cerut: 95%).
- De ce a scăzut: aproape numai fiindcă lipsește 2017. Pe aceleași 448 de săptămâni Kraken dă +25,7%, Binance +23,8%. Delistările costă circa 2 puncte (numai supraviețuitoare: +25,4%); doar 10 au prins o poziție deschisă.

**2. Cele 8 stiluri** (net pe an, t, p Holm pe 9 variante)
| Stil | Net | t | Holm | Din 2024 | Verdict |
|---|---|---|---|---|---|
| Moment transversal | +6,7% | 0,65 | 1,00 | +0,3% | nu trece |
| Revenire 1–5 zile | −53,1% | −7,04 | 0,00 (pierdere) | −35,3% | nu trece |
| Canal 55/20 + ATR | +16,3% | 1,34 | 0,72 | +7,7% | nu trece |
| Trend BTC/ETH | +40,6% | 2,57 | 0,081 | +33,6% | nu trece, cel mai aproape |
| Sezonalitate pe zile | −62,6% | −2,34 | 0,14 | −15,4% | nu trece |
| Volatilitate mică − mare | +16,0% | 1,58 | 0,57 | +31,8% | nu trece |
| Ținere egală | +0,8% | 0,03 | 1,00 | −39,7% | nu trece |
| Combinația fixată dinainte | −6,3% | −0,85 | 1,00 | +0,7% | nu trece |

Trendul BTC/ETH pică numai la prag (Holm bilateral 0,081; unilateral ar fi 0,046, dar protocolul cere bilateral). Scădere 51,5%; fără cele mai bune 10 săptămâni +14,0% (t 1,19). Trendul pe BTC era deja cunoscut ca bun din studiul Kraken, deci nu e o dovadă nouă.

**3. Corelații.** Trendul și canalul sunt același pariu (0,91); trend și BTC/ETH 0,66; trend și volatilitate mică 0,10. Combinația fixată pierde fiindcă ia și brațe slabe. Trend + BTC/ETH + volatilitate mică ar fi dat +27,2%, t 3,13, dar am ales-o **după** ce am văzut cifrele: e ilustrare, nu dovadă.

**Recomand:** (a) trendul săptămânal existent merge mai departe neschimbat, cu bani virtuali; în aplicație să apară și +23,1%, t 2,21 lângă +35,0%; (b) scrierea să se facă în prima zi, fiindcă întârzierea mănâncă randamentul; (c) fără `regula.py`: nu a trecut nimic.

**Limite.** Aceleași monede în aceiași ani: corelația Binance–Kraken e 0,946, deci proba e independentă de listă și sursă, nu de timp. La acest raport randament/risc ar trebui circa 16 ani ca t să ajungă la 3. SHORT pe orice monedă, fără cost de împrumut, e o presupunere. Randamente adunate la capital constant, nu compuse. Fișierul poate să nu conțină chiar toate perechile scoase.

**Verificări.** Același cod redă Kraken exact (35,0%; 2,61). Cu viitorul stricat intenționat, deciziile dinainte rămân identice la toate brațele. A doua rulare completă: identică. Două erori tehnice (tip de număr, scriere JSON) au fost corectate înainte să apară rezultatele. Rulare: `greu python3 ruleaza.py` (2,5 min, vârf 1,2 GB).
