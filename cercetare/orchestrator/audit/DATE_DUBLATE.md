# Date care se repetă și cum se curăță

**Nu s-a șters nimic.** Măsurat pe calculator în 24 decembrie, ora 23:24. Baza principală are 2,4 GB, 205 tabele și 16,4 milioane de rânduri; în 10 decembrie avea 0,23 GB. Crește cu 150 MB pe zi. Scalpingul mai adaugă 105 MB pe zi, iar M26 încă 80. Pe disc sunt 156 GB liberi, deci nu e urgent. Modulele moarte și tabelele fără cititor sunt în `CURATENIE.md` al arhitectului.

| Ce se repetă | Dovada | Plan | Risc |
|---|---|---|---|
| **Studiile în umbră**: academia, generațiile și „Cine urmează” | 7 din 16,4 milioane de rânduri; nu votează | ce e mai vechi de 60 de zile trece într-o arhivă | mic, după ce se verifică ce fereastră citește fiecare raport |
| **Semnalele celor 8 voci**, în 4 tabele: `predictions`, `beculete`, `jurnal_ai`, `lab_scenarii_decizie` | `beculete` se reface întreg din `predictions`: 12.880 din 12.880 de rânduri verificate | pagina de probabilități citește din `predictions`, apoi `beculete` se oprește din scris | mic, dacă se schimbă întâi citirea |
| **Cotația Kraken**, în 9 locuri; lumânările în 5; finanțarea în 6 | fiecare studiu își ține copia | studiile noi citesc din `spread_istoric`, `candles` și `funding` | mic pentru cele noi; **mare** dacă se umblă la probe în curs |
| **Știrile**, în 3 locuri: `news`, `stiri_vazute`, `m26/stiri.db` | 93% din `news` e și în `stiri_vazute` | în `stiri_vazute` rămân numai cheia și ora | mic |
| **Predicții scrise de două ori** | 8.722 de rânduri, toate din 7 decembrie | se marchează la citire | mic: sunt dinaintea probei |
| **M43 și M43-net**: aceeași probă, de două ori | prima nu scade toate costurile | **oprită** în pachetul motorului; registrul rămâne | niciunul: M43-net citește numai calibrarea, care e înghețată |
| **Conturile M11 și cele 9 portofolii M17/M18** | conturile A, B și C au 0,00 în 297 de ore | se dă verdictul, apoi se opresc și se arhivează | mic, după verdict |
| **În jur de 25 de conturi virtuale** | fiecare are 10.000 USD ai lui, deci sumele nu se compară | pe ecran rămâne Contul AI; celelalte numai în Arhivă | niciunul: e numai afișare |

**Adrese:** organizarea firmei se cere în 5 feluri, rețeaua neuronală în 3, ziua de azi în 3. Pe acestea nu le cere nicio pagină și se pot scoate la o versiune nouă: marime_ai, spot, evenimente, urmeaza/actiuni, urmeaza/relatie, voci, factor_comun, organizatie, organizare, neuronal, examen_zilnic, surse, radar/cache.

**Ordinea sigură**
1. Cu pachetul motorului: se oprește M43.
2. După câteva zile de verificare: citirea trece pe `predictions`, apoi se oprește scrierea în `beculete`.
3. O dată pe lună, din februarie: rândurile mai vechi de 60 de zile se copiază în arhivă, se numără în ambele locuri și abia apoi se scot din baza principală.
4. **Nu se atinge nimic** din probele în curs (P+V, H-V1, M26, direcția lentă, modelul zilnic) până la verdictul lor.
