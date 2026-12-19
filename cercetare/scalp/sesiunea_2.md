# TAI-SCALP-01 · sesiunea 2 (19.12.2026, 23:00) — ce poate vedea modelul la decizie

Inventar rulat pe stație, numai citire (`inventar_date.py`). 37 de baze de date în `D:\AITrading\date`.

| Sursa | Ce conține | Acoperire | Calitate |
|---|---|---|---|
| Lumânări de o oră (`candles`) | deschidere, maxim, minim, închidere, volum | 6.06 → 19.12 (196 de zile), 184 de piețe, 100% pe zi | completă |
| Lumânări de 1 minut (`candles_1m`) | la fel | 8.12 → 19.12 (11,6 zile), 73–110 piețe pe zi, 83–98% | fără goluri mai mari de 1 minut și fără duplicate pe primele 10 piețe; multe bare fără volum (ex.: 8.715 din 10.081 la AAPLX, 1.127 la ADA) |
| Fotografii de cotații (`inregistrari`) | ultim, mark, spread, finanțare, poziții deschise, volum 24 h | din 6.12, **o dată pe oră**, 225 de piețe | spread niciodată lipsă/zero/negativ; spread mediu 52 pb (multe piețe subțiri) |
| Finanțare (`funding`) | rata pe oră | 922.912 rânduri, 238 de piețe | — |
| Observatorul M26 (futures) | **un rând pe minut** cu 9 valori pe ~215 piețe + prognoze, etichete, alerte | 6 zile (14–19.12); 17.12 are 45% din minute | secundele există numai în memorie (coadă de 3.600 s), nu pe disc |
| Observatorul M26 (spot) | la fel, ~190–206 piețe | 5 zile | la fel |
| Cotații bid/ask la secundă | — | **nu există pe disc** | — |
| Tranzacții cu partea agresivă | — | **nu există pe disc** | — |
| Carte de ordine pe niveluri | — | **nu există pe disc** | — |

## Ce orizonturi se pot evalua
- **15 s și 30 s: neevaluabile** — nu avem nimic sub un minut pe disc.
- **60 s, 120 s, 300 s: evaluabile numai aproximativ**, pe lumânări de 1 minut (11 zile): fără bid/ask, deci costul de execuție e ipoteză, nu măsură; ordinea evenimentelor în interiorul minutului nu se cunoaște (stop și țintă în aceeași bară → se raportează ambele limite).
- **O oră și mai sus: evaluabile** pe 196 de zile (și pe 2 ani cu datele publice Kraken).

## Colectorul pasiv
Scris: `pariuai/scalp_colector.py` + `tests/test_scalp_colector.py`. Notează bid, ask, cantitățile de la primul nivel și ultimul preț pentru cele mai tranzacționate 20 de piețe: un rând la fiecare schimbare (cel mult unul pe secundă) și un rând de control la 10 s; respinge și numără cotațiile încrucișate, fără preț, cu ceas în viitor sau sosite în ordine greșită; păstrează 5 zile; bază proprie, pe zile, în `date/scalp/zi/`. **Oprit implicit**: pornește numai dacă există fișierul `SCALP_COLECTOR` lângă `Porneste.bat`.

## Găsit pe drum (din „Rețeaua vie”, date reale 19.12 23:10)
- Rețelele neuronale care cresc singure rulează **în umbră**: prognoza lor nu intră în decizie (nu există voce a rețelei în ansamblu).
- Rețeaua „minut” a ajuns la **256 de neuroni = plafonul**; 189 din 256 fără efect la ieșire. Rețeaua „ora”: 71 de neuroni, 48 fără efect; legătura cu realitatea pe date nevăzute −0,010.
- Vocile Trend, Relații, Știri, Maeștri, Model complet spun „în jos” pe **184 din 184** de piețe; Istoric spune „în sus” pe 184 din 184; ansamblul: „în jos” pe 174 din 184.
