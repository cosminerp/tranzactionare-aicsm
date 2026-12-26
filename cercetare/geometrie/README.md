# Studiul formelor geometrice

Programele cu care s-a ales creierul geometric (`pariuai/geometrie`): `studiu.py`, `examen.py`, `mers.py`, `retete.py`, `bucati.py`, în ordinea asta.

- Datele: panoul orar al contractelor Kraken Futures, martie 2022 – decembrie 2026, 476 de contracte, cu tot cu cele scoase de la tranzacționare. Panoul nu e în depozit; dosarul lui se dă prin variabila `GEO`, iar dosarul aplicației prin `AITRADING`.
- Un caz: 48 de forme, pe 1 oră, 4 ore și o zi. Intrare la închiderea barei care confirmă, stop 1,5 ATR, țintă 2,25 ATR, cu costuri. În total 642.977 de cazuri.
- Rezultatul: toate formele la un loc, −0,259% de formă după costuri. Prima rețetă, −0,003%. Cea mai bună din 12 rețete, +0,180%, t 1,62, cu 8 trimestre din 12 pe plus.
- Cât de tare ține: aceeași rețetă, pe 14 trimestre calendaristice (iulie 2023 – decembrie 2026) în loc de 12 bucăți de 91 de zile, aduce numai +0,084%, t 0,81. Jumătate din câștig ținea de locul în care se tăia timpul. Suprapunerea formelor ținute mai multe zile contează puțin: pe bucăți de 10 zile, t e 0,70. Pe ceasuri: o oră −0,06%, 4 ore +0,12%, o zi +0,72% (t 1,45, numai 6.144 de forme; observație făcută după ce s-au văzut datele).
- Concluzia: încă nu e o dovadă. Geometria primește bani de probă numai după trei examene trecute la câte 30 de zile unul de altul (în nopți vecine examenul vede aproape aceleași forme) și numai dacă cel puțin 200 de forme alese pe viu, de la primul examen încoace, au ieșit pe plus după costuri. O rețetă nouă o ia de la capăt.
