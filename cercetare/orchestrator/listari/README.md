# LISTĂRI NOI: răspunsul e NU (24.12.2026)

**Pe scurt:** SHORT pe monedele proaspăt listate, acoperit cu LONG pe BTC și ETH, nu intră în contul comun. Pe DEV, varianta aleasă are +7,3% pe an net, dar t 0,96 (pragul e 2), iar pe universul Kraken real numai 6 din 13 variante sunt pe plus. Cumpărarea imediat după listarea pe Kraken pierde: −6,2% pe an, t −1,9.

**De ce nu merge:** moneda obișnuită (mediana) chiar pierde 0,6–1,2% pe zi față de piață în zilele 14–90. Media însă e aproape zero pe Kraken, fiindcă puține monede explodează (WIF, POPCAT, GALA) și mănâncă tot câștigul. SHORT-ul singur, fără piață: −3,8% pe an pe Kraken (t −0,5), +1,2% pe Binance (t 0,1).

**Varianta aleasă (F14_90):** vârsta 14–90 de zile, invers volatilității, cel mult 4% pe monedă, 50% total SHORT, reechilibrare lunea.

| | net pe an | t | Sharpe | scădere maximă |
|---|---|---|---|---|
| DEV, universul Kraken real (înainte de 03.2022: Binance) | +7,3% | 0,96 | 0,49 | 28,6% |
| DEV, tot Binance | +14,1% | 1,46 | 0,73 | 30,0% |
| Seif 2025–2026, Kraken real (2025: +20,6%, 2026: +3,3%) | +12,1% | 1,34 | 0,93 | 10,6% |
| Seif 2025–2026, tot Binance (29 de monede; informativ) | −8,8% | −0,48 | −0,33 | 58,0% |

- **Descompunere DEV Kraken, pe an:** brut +8,6%, cost 0,6%, finanțare −0,7%. La cost ×1,5: +6,9%. Rotație 1,2% pe zi, beta 0,01.
- **Regimuri DEV, pe an:** urcare +17,6% (t 1,3), coborâre +5,1% (t 0,7), lateral −4,4% (t −0,5).
- **Ani:** 2020 +40,7%, 2021 −8,9%, 2022 +1,7%, 2023 +2,4%, 2024 −3,1%. Tot câștigul DEV vine din 2020, pe Binance.
- **Cel mai rău:** o monedă în 7 zile −8,0% din capital (WIF, 03.2024), coșul în 30 de zile −24,8% (Binance). Teoretic, o monedă ×10 într-o singură zi ar costa 36% din capital: plafonul de 4% nu apără de un salt.
- **Întâmplarea:** cel mai bun din 13 arată cel puțin atât de bine în 65% din cazuri, fără niciun avantaj real.

**De ce nu mă conving cifrele bune din seif:** tot câștigul vine dintr-un singur trimestru (ianuarie–martie 2025: +20,6%, cu 13 monede deodată); în următoarele 21 de luni a făcut în total +3,3%. Pe coșul larg Binance aceeași regulă pierde; acolo SHORT-ul a plătit finanțare de 10% din capital pe an. Pe Kraken materia primă s-a terminat: 0–2 monede eligibile din primăvara lui 2025; pe 21.12.2026 semnalul nu ține nimic.

**Monede dispărute:** panoul Kraken inițial avea numai contractele rămase în viață; Kraken a scos peste 300. Fără ele, SHORT-ul părea mai slab: 4,8% în loc de 7,3% pe DEV, 4,6% în loc de 12,1% în seif. Pe Binance spot, cu tot cu perechile scoase: +5,6% pe an, t 0,4. Concluzia nu se schimbă.

**Limite:** pe Kraken real sunt doar 2–3 monede în medie; finanțarea Kraken există numai din 17.12.2025, înainte am folosit-o pe cea Binance; universul corectat și varianta 13 (VECHI_LARG) sunt adăugate după primele cifre și notate în protocol. Înainte de alegere am văzut un rezumat al finanțării Kraken pe ultimul an; criteriul era deja fixat.

**Recomand:** nu o băgați în cont. De reluat numai dacă pe Kraken apar din nou cel puțin 10 monede eligibile deodată.

**Fișiere:** `protocol.json`, `rezultat.json` (toate variantele, curba, seiful), `motor.py`, `studiu.py`, `curba.py`, `seif.py`, `dupa_seif.py`, `semnal.py` + `test_semnal.py` (reproduce fluxul la 1e-16), `nasteri.json`, `kraken_scoase.csv`. Flux: `comun/fluxuri/listari.csv`.
