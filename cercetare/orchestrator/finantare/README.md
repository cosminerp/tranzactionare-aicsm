# Finanțarea: cine o plătește și se poate câștiga din ea (24.12.2026)
**Răspuns.** Portofoliul relativ pe finanțare **NU TRECE** pragul scris dinainte: pe Kraken, în 2022–2024, a pierdut 6,1% pe an. Rămâne totuși candidat, fiindcă pe Binance a mers (+25,2% pe an, t 3,55), iar în seif, pe Kraken 2025–2026, a dat +21,6% (Sharpe 2,38). Pariul contra aglomerării și neutrul pe monede: **NU**. Neutrul pe acțiuni tokenizate: **promițător**, dar are un singur an de date.

**1. Portofoliu relativ**: LONG finanțare mică, SHORT finanțare mare, beta zero, expunere brută 1. Net pe an (t):

| Variantă | Binance 2020–2024 | Kraken 2022–2024 |
|---|---|---|
| media pe 1 zi | +8,9% (1,22) | −22,1% (−2,60) |
| 3 zile | +23,8% (3,44) | −10,0% (−1,10) |
| **7 zile (aleasă)** | **+25,2% (3,55)** | **−6,1% (−0,64)** |
| 14 zile | +18,7% (2,74) | −8,3% (−0,90) |
| media celor patru | +25,2% (3,60) | −6,9% (−0,75) |
| 7 zile minus media pe 60 | +19,7% (3,15) | −12,2% (−1,38) |
| numai extremele, ținute 7 zile | +19,4% (2,40) | −15,5% (−1,28) |
| 7 zile, curățat de moment | +19,4% (3,01) | −9,7% (−1,12) |

| Varianta aleasă, pe an | Preț | Finanțare | Cost | Net | Net la cost ×1,5 |
|---|---|---|---|---|---|
| Binance DEV | +20,0 | +12,5 | 7,4 | +25,2 | +21,5 |
| Kraken DEV | −7,5 | +8,7 | 7,3 | −6,1 | −9,8 |
| Seif, Kraken 2025–2026 | +16,6 | +12,4 | 7,4 | +21,6 (t 3,38) | +17,9 |

- Pe toată istoria Kraken (04.2022–12.2026): numai +5,6% pe an, t 0,89.
- Seif: 2025 +24,7%, 2026 +18,0%; scădere maximă 5,4%; rotație 0,16 pe zi; beta −0,03. Luni de urcare +0,5%, coborâre +29,4%, lateral +24,1% pe an.
- Corelație pe zi sub 0,2 cu celelalte 8 fluxuri.
- **Îndoieli.** (a) Minusul de pe Kraken nu vine doar din numărul mic de piețe (18, 36, 93 în medie pe an): 40 de liste aleatorii de aceeași mărime, pe Binance, dau +12,0% ± 6,8, iar niciuna nu e atât de slabă. (b) Pe Binance, fără 2021, rămâne +13,6% (t 2,07). (c) Știam din literatură că 2025–2026 a fost bun pentru acest semn, deci seiful nu e complet orb. (d) În 2025–2026 extremele finanțării pe Kraken sunt mult mai mari (abaterea între piețe: 29–32% pe an, față de 14–16% în 2022–2024). Dacă revin la nivelul vechi, sursa are mai puțin de încasat.
- **Verificări în seif:** cu prețuri Binance +20,7%; cu o zi întârziere +19,3%; a doua contabilitate, pe unități și numerar, dă același rezultat; primele 5 monede aduc 28% din câștigul brut.

**2. Aglomerare** (finanțare la extrema propriului an și interes deschis Bybit în creștere, contra mulțimii, 7 zile): monede +1,7% (t 0,13) pe Binance, −4,8% (t −0,28) pe Kraken; BTC și ETH +18,6% (t 1,07) și +1,1% (t 0,07). **NU.** Util: monedele cu finanțare extrem de negativă au continuat să scadă față de BTC (−4,5% și −5,7% în 14 zile), mai mult decât au plătit. Nu merită cumpărate doar pentru finanțare.

**3. Neutru LONG spot + SHORT perpetuu** (pe capital, cu 25% marjă)
- **Monede: NU.** Spotul Kraken costă acum 0,40% / 0,80% (mărit la 09.07.2026). BTC și ETH: 1,5–2,2% pe an, sub cei 4% fără risc. Regula, marcată la spot: +1,4% … +4,1%.
- **Acțiuni tokenizate:** spotul costă 0% / 0,08%. Din aprilie 2026, regula fixă a dat **+11,4%** (imediat) … **+13,6%** (ordin care așteaptă) pe an, marcat la acțiunea reală; scădere 1,7%; toate cele 13 piețe pe plus în ultimele 6 luni, înainte de costuri. În decembrie ritmul a coborât la 0,6–0,8% pe lună. Aplicația nu are picior spot. **Refăcut cu prețul și spreadul spot reale: vezi `README_neutru.md`.**
- Perechi de perpetue pe aur (adăugat după): NU. Tot câștigul vine din GLDX, cu 11.000 USD volum pe zi.

**4. Kraken față de Binance** (ultimul an, % pe an plătit de LONG; mediana monedelor)

| Locul după volum | 1–5 | 6–20 | 21–40 | 41–80 | peste 80 |
|---|---|---|---|---|---|
| Kraken | +3,6 | −1,4 | −3,2 | −6,8 | −19,1 |
| Binance | +2,4 | +2,7 | −0,5 | +0,3 | −1,8 |

La 68% din monede finanțarea Kraken e mai mică. **Pe Kraken, la monedele mici plătește SHORT.** Presupunerea „10% plătit de LONG, 0 de SHORT” trebuie înlocuită în toate sursele: `finantare_zilnica_kraken.csv.gz` (zi × piață, din 2022) sau `cost_tinere.py` (medii).

**Limite.** Finanțarea Kraken reală există numai din 17.12.2025; înainte e estimată din Binance. Semnalul cere zilnic finanțarea Binance.

**Recomand:** F7 numai în umbră, cu `protocol_prospectiv.json`; neutrul pe acțiuni, pornit virtual cu `neutru_actiuni.py`; costul de ținere, schimbat acum peste tot.
**Fișiere:** `protocol.json`, `rezultat.json`, `semnal.py` + `test_semnal.py`, `semnal_neutru.py`, `finantare_kraken.json`, `panou_finantare.py`, `cost_tinere.py`, `kraken_fata_de_binance.json`; flux: `comun/fluxuri/finantare.csv` (Kraken) și `flux_binance_dev.csv` (2020–2024).
