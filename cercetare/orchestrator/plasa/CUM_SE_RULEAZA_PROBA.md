# Proba scurtă pe stație, cu pachetul final
1. Copiază **un singur fișier**, `proba_live.py`, în `D:\AITrading_lucru\proba_plasa\`.
2. `D:\AITrading\.venv\Scripts\python.exe D:\AITrading_lucru\proba_plasa\proba_live.py` (10 minute + ~40 s). Mai scurt: `--minute 4`.
3. Rezultatul: `D:\AITrading_lucru\proba_plasa\proba_live_rezultat.json` (~100 KB).

Nu atinge aplicația: codul probei e împachetat în fișier și se despachetează în `proba_plasa\cod_…`; datele rămân în `proba_plasa\rulare_…`. Numai date publice, fără chei, fără ordine.
La 60% din timp rupe singură legătura Kraken, la 80% pe cea Binance.

Ce mă interesează în rezultat: `fara_date_pct` (prima probă: 33%, din cauza Binance; acum ar trebui sub ~5%), `poarta.maxim_10s` (≤ 500), `pe_dinafara` (MOVR, cât e așa), `valuri.la_cel_mai_bun_pret_pct`, `verdict.cod` (0), `proces_separat`.
