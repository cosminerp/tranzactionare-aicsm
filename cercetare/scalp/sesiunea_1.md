# TAI-SCALP-01 · sesiunea 1 (19.12.2026) — verificarea pachetului, diagnosticul în dolari, traseul costurilor

## Pachetul de documentare
`verifica.py` rulat local (Python izolat): **OK — 5 PDF, 12 fișe, 4 teste aritmetice**. Sursele B03, S01–S04 corespund amprentelor din `surse.json`.

## Diagnosticul în dolari (rulat pe stație, numai citire)
Perioadă fixată înainte: 2026-12-05 00:00 → 2026-12-19 18:00 UTC, toate instrumentele, mod „simulare”. Script: `diagnostic_usd.py`; rezultat: `diagnostic_usd_rezultat.json`.

| | Tranzacții | Brut USD | Cost în registru USD | Net USD | Sens corect | Net pozitiv |
|---|---|---|---|---|---|---|
| Total | 1.529 (13 zile, 103 instrumente) | −371,77 | 68,39 | −440,16 | 695 (45,5%) | 664 |
| SHORT | 1.162 | −203,94 | 40,64 | −244,58 | 505 | 488 |
| LONG | 367 | −167,82 | 27,76 | −195,58 | 190 | 176 |

- **De ce cenți:** noționalul median al unei tranzacții este **26,91 USD**; 1.389 din 1.529 sunt sub 100 USD. Mișcarea mediană este 128 pb → 0,34 USD. Pentru 1 USD net la mărimea asta trebuie o mișcare de ~377 pb; au atins-o 65 de tranzacții.
- **Unde s-au pierdut banii:** 329 de ieșiri pe stop-loss = **−815,90 USD** (în medie −323 pb); 1.043 de ieșiri la expirarea timpului = **+375,21 USD** (în medie +55 pb). Pierderile rare și mari anulează câștigurile dese și mici.
- **Costul a întors semnul** la 31 de tranzacții (brut pozitiv, net ≤ 0).
- **Pe ore (UTC):** 06–12: −274,90 USD; 12–18: −109,74; 00–06: −70,00; 18–24: +14,48.
- **Zile pe plus:** 3 din 13.

### Nepotrivire găsită în registru
Coloana `trades.pnl` conține un cost median de **5 pb** — adică numai comisionul de ieșire. Comisionul de intrare se scade din numerar la deschidere (`broker.py`, „comision_intrare”) și nu apare în `pnl`; alunecarea și spreadul sunt deja în prețuri. Costul real pe tranzacție este deci mai mare decât arată coloana; reconcilierea completă cu jurnalul contabil rămâne pentru sesiunea 3 (testul 10).

## Traseul costurilor (secțiunea 4) — verificat în cod
- `cost.py`: `FEE_PB = 5`, `SLIP_PB = 3`; `broker.py`: `FEE_RATE = 0.0005`, `SLIPPAGE = 0.0003` — confirmate.
- **Spread lipsă ≠ spread zero, dar codul le tratează diferit în două locuri:** `cost.py` (scorul economic) înlocuiește un spread lipsă SAU zero cu 5 pb (`... .get("spread") or 0.0005`), iar `broker.py` (execuția simulată) tratează lipsa ca zero (`D(spread or 0)`). Scorul și execuția nu folosesc aceeași ipoteză. Test comparativ: sesiunea 3.
- `horizon × ore_pe_bara`: `int(horizon) * float(ore_pe_bara)` — `int()` se aplică numărului de bare, nu orelor; la bare de 15, 60 și 300 s fracțiunea de oră se păstrează. Fără trunchiere pe traseul acesta.
- Probele de recepție din mandat (21 pb = 2,10 USD; +20 pb → −0,10; +30 pb → +0,90; −30 pb → −5,10; prag 85%) sunt reproduse de `verifica.py`.
