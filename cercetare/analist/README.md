# Analistul: ce se învață din toate tranzacțiile, lansate sau nu

Cererea proprietarului, 27.12.2026: AI-ul să învețe din tranzacțiile lansate și din cele studiate și nelansate, zeci de mii, din toate unghiurile, și să-și tragă singur concluziile.

**Ce e o tranzacție studiată:** o zi × o piață Kraken × un sens, ținută 7 zile, cu costuri. 267.724 din iunie 2022 până în decembrie 2026, cu contractele scoase între timp; pe viu se adaugă circa 180 pe zi. Fiecare e privită din 23 de unghiuri (`pariuai/analist/unghiuri.py`), toate știute în seara dinainte. Lansată sau nu, contează la fel.

**Ce a aflat singur** (cât la sută din cincimea de sus și din cea de jos bat mijlocul zilei; t pe săptămâni):

| Piețele … | sus | jos | t | în ultimul an |
|---|---|---|---|---|
| mai agitate decât celelalte | 43 | 57 | −8,2 | −5,6 |
| mai vechi la Kraken | 56 | 45 | +7,7 | +3,7 |
| mari, cu volum mult | 55 | 47 | +6,5 | +2,7 |
| alese LONG de Modelul zilnic A | 53 | 49 | +4,1 | +2,9 |
| care au urcat ieri | 47 | 49 | −3,9 | −0,4: a slăbit |

**Semnalele lăsate afară pierdeau.** Pe aceeași istorie, ce ar fi lansat contul prudent cu regula de 200 USD a adus în medie +0,40% în 7 zile (45.345 de cazuri); semnalele prea slabe, −0,13% (78.649).

**Examenul:** 47 de luni, fiecare judecată numai cu ce se știa înainte. Ordinea dată de el se potrivește cu ce a urmat: 0,017, t 2,4. Folosit ca mărime în contul prudent: −1,9% pe an, t −0,5. **Nu trece, deci nu mută bani.** Încercări făcute, toate: patru cu toate unghiurile și ținta absolută (t între −2,0 și −3,3), una relativă cu 26 de unghiuri, săptămânală (pe plus la un loc, dar pe minus până în 2024), cea livrată. Niciuna nu a trecut.

**Pe viu** învață în fiecare zi și dă examenul scris în `motor.EXAMEN`: cel puțin 90 de zile judecate, t ≥ 2,5 la ordine și t ≥ 1,5 la bani, pe hârtie. Dacă trece, intră singur în mărimile celor două conturi: aceiași bani pe fiecare parte, cel mult dublu la o piață. Dacă nu mai trece, iese singur.
