# Lecții în fiecare minut

În fiecare minut, pentru fiecare piață din fluxul contului curajos, un model spune care piețe urcă și care coboară față de celelalte peste 1, 3, 5, 15, 30, 60, 120, 240, 480, 720, 1.440, 4.320 și 10.080 de minute. Prognoza se scrie întâi. Când vine rezultatul, își dă notă și abia apoi învață. Vede și ce a făcut contul (intrare, deținere, refuz și motivul lui, cerere neexecutată), deci învață și din ce s-a refuzat sau s-a ratat.

Extensia a venit de la proprietar (pachetul „Pascal_Invatare_Continua”, `CITESTE_INTAI.md`). Codul: `pariuai/lectii/`.

## Ce am găsit reluând-o pe date reale

106 zile, 1 iulie – 14 octombrie 2026, 290 de piețe, bare de 5 minute; fiecare prognoză făcută numai din trecut. Cifra e diferența de eroare (Brier) față de datul cu banul, × 0,00001; minus = mai bine.

| Termen | Cum a venit | Reparată, cu două dintre creierele noastre | Nimerite |
|---|---:|---:|---:|
| 5 minute | −7 | −5 (t −10) | 50,5% |
| 30 de minute | −20 | −22 (t −11) | 51,1% |
| 1 oră | +4 | −31 (t −9,5) | 51,3% |
| 4 ore | +69 | −46 (t −6,3) | 51,7% |
| 12 ore | +243 | −50 (t −4,1) | 52,0% |
| 1 zi | +689 | −20 (t −1,6) | 51,4% |

Cum a venit, de la o oră în sus era mai rea decât banul: mersul întregii piețe se repetă de sute de ori în lecții. Reparația: se învață numai ce deosebește piețele între ele, lecțiile care se suprapun cântăresc cât partea lor nouă, iar creierele noastre spun și ele ce cred.

**În bani nu ajunge încă.** Aceeași regulă care merge acum pe viu, privită o singură dată pe ultimele 74 de zile: 733 de tranzacții, −0,02 USD brut și −2,54 USD net în medie, la 1.500 USD. Priceperea e adevărată, dar de vreo zece ori mai mică decât costul unei tranzacții.

## Drumul spre bani, fără mână de om

`protocol.json`, scris înaintea primului semnal: numai termene dovedite pe viu, numai alegeri cu net estimat peste zero → tranzacții de probă de 200 USD în simulatorul contului → după 60 de tranzacții și cel puțin 10 zile, cu dovada pe zile, intră singure în cont → ies singure dacă ultimele 30 pierd. O regulă fără niciun avantaj trece din noroc în 2,3% din simulări; cu costuri de 16 pb, în 0,5% (`tests/test_lectii_drumul.py`).

Se judecă procedeul de învățare, nu un model înghețat: el nu are nimic de ales după ce vede rezultatul, iar fiecare prognoză e scrisă dinainte. Alături merge mereu o copie fixată la începutul zilei, care arată dacă lecțiile zilei ajută.

## Cum pornește

- `samanta.json`: ce se putea învăța din cele 106 zile, numai la termenele care au bătut banul acolo (5 minute – 12 ore). Sunt sumele regresiei, fără date de piață. Pe ultimele 30 de zile, pornirea cu ce știa cu 45 de zile înainte a fost în prima săptămână puțin mai bună decât pornirea de la zero (la 2 ore, −57 față de −49). Dovada pe viu se numără de la zero.
- Procesul e separat de al contului, cu prioritate mai mică; dacă moare, pornește din nou după zece minute. Contul face exact aceleași tranzacții cu el sau fără el (`tests/test_lectii_alaturi.py`).
- Un minut cu 200 de piețe: 34 ms de calcul și 91 KB; baza ajunge la circa 1,2 GB și se oprește din crescut (nouă zile). Sub 4 GB liberi, lecțiile așteaptă.

## Fișiere

`samanta.py proba | scrie` (reluarea și starea de pornire), `verifica_flux.py`, `verifica_saptamana.py` (din pachet). Datele studiului stau la proprietar.
