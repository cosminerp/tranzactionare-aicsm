# Arborii pe monede (1 ianuarie 2027): semnal adevărat, dar nu primesc bani

**De ce.** La companii, arborii găseau de câteva ori mai mult semnal brut decât rețelele, pe același tabel. Pe monede nu fuseseră încercați.

**Cum.** Tabelul Strategului, 78 de trăsături, primele 150 de piețe. Ținta: câștigul pe 1, 3 sau 5 zile fără partea BTC. LightGBM, 5 semințe, antrenat an cu an. Poziția merge spre cea cerută cu 0,3 pe zi, fără direcția pieței. Alegerea numai pe 2020–2024; regulile, scrise înainte de cifre.

| 2020–2024 | Binance, 100 de piețe | Kraken, din 07.2022 | media |
|---|---|---|---|
| Strategul de azi | 1,91 | 1,15 | 1,53 |
| Arbori, o zi | 2,80 (t 6,3) | 1,32 | 2,06 |
| Arbori, 3 zile | 2,51 | 1,16 | 1,83 |
| Arbori, 5 zile | 1,85 | 0,89 | 1,37 |
| Strategul + arbori o zi, la risc egal | 2,89 | 1,53 | **2,21** |

**Încercări de a-l strica, tot pe 2020–2024.** Costuri ×1,5: 2,37 pe Binance, 0,65 pe Kraken. Opt martori cu scorurile altor piețe: toți între −1,0 și 0,1. Semnalul e iute: pe Kraken, intrarea la 00:00 UTC dă 1,11, la o oră 0,80, la 12 ore 0,30. Strategul de azi nu pierde nimic cu ora (partea lui fără direcție, pe 2025–2026: 2,19 la 00:00, 2,34 la 12 ore).

**Examenul 2025–2026, pe Kraken, o singură dată.** Strategul 1,98; arborii singuri 1,29 (2025: 2,83; 2026: 0,22); amestecul 2,04 (3,53; 1,02). Trece la limită condițiile de semnal.

**Regula întreagă a contului** (plafon 3%, minimum 200 USD, condiția scrisă înainte): pe tot 1,84 → 1,88, scăderea 40% → 39%, dar pe 2025–2026 2,81 → **2,63**. Condiția era să nu scadă cu peste 0,05. **Picat ca sursă.**

**Arborii ca ceas al intrărilor** (o schimbare așteaptă cel mult două zile dacă arborii sunt împotriva ei), 2022–2024: fără ceas 0,97; prag 0,4: 1,06; 0,6: 0,91; 0,8: 0,97; pe dos: 0,82. Nu ține la pragurile vecine, deci **picat**; examenul nu s-a deschis.

**Rețelele pe șiruri** (`siruri_antreneaza.py`, torch), o singură sămânță pe an, oprite: Binance 1,2, Kraken sub zero, amestecul cu rețeaua de azi 1,95 față de 2,06.
