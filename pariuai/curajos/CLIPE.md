# Clipele umplerilor (`date/curajos/clipe/<ziua UTC>.jsonl.gz`)

La fiecare umplere vie a plasei mari (`plasa`) și a umbrei Bătrânului (`batranul`) se păstrează ce era în jur, de la 10 secunde înainte la 120 după. Un rând JSON = o fereastră pe o piață; umplerile apropiate de pe aceeași piață stau în aceeași fereastră, care se lungește (cel mult 10 minute). Citire: `from pariuai.curajos.clipe import citeste; for d in citeste(cale): …`

| câmp | ce e |
|---|---|
| `piata`, `pas` | contractul Kraken și pasul lui de preț; toate prețurile din serii sunt în pași (preț = număr × `pas`) |
| `t0`, `dt`, `n` | ora primei stări (ms UTC, ora bursei Kraken), pasul de timp (250 ms), câte stări sunt |
| `kc`, `qc` | cel mai bun preț de cumpărare pe Kraken și cantitatea de acolo, la fiecare pas; 0 = registru fără date bune |
| `kv`, `qv` | la fel, la vânzare |
| `bin` | ultimul preț Binance văzut, adus la unitatea Kraken, tot în pași; null = fără pereche sau fără legătură |
| `tr` | tranzacțiile publice Kraken: [ms de la `t0` când am primit-o, întârzierea față de ora bursei (ms), +1 cumpărare grăbită / −1 vânzare grăbită, prețul în pași, cantitatea] |
| `umpleri` | umplerile noastre: `t` (ms), `cine`, `sens` (+1 am cumpărat, −1 am vândut), `inchide` (1 = ieșire), `pret`, `cant`, `cum`, `k` (lățimea ordinului), `corect` (prețul corect atunci), `S`, `sigma` (pb), `marcaj` |
| `tr_lasate`, `taiata` | numai dacă e cazul: câte tranzacții au rămas peste limita de 3.000; de ce s-a întrerupt fereastra („oprire”, „pas de preț nou”) |

- Starea de la pasul `i` e ce știam noi la `t0 + i·250` ms, deci cu tot cu întârzierea fluxului (Kraken 40–60 ms, Binance 40–100 ms); bucla o notează cu cel mult câteva zeci de ms după.
- `cum`: „trecut” = o tranzacție publică a trecut prin prețul nostru; „la rând” = la prețul nostru, după cei dinainte; „atins” = piața a trecut peste noi fără tranzacții; „luat” = ordin imediat (ieșirea după 24 de ore); „închis de cont” = la golirea contului.
- `sens` = −1 cu `inchide` = 0 înseamnă o intrare SHORT. Pentru „cât se mișcă Binance în secunda umplerii”: `sens · (bin[j+2] / bin[j−2] − 1)`, cu `j = (t − t0) // 250`.
- O zi are cel mult 20 MB comprimați; ce trece peste nu se scrie. Fișierele se păstrează 200 de zile. Un fișier poate avea la capăt un rând neterminat, dacă procesul a fost oprit brusc; `citeste` îl sare.
- La repornire se pierd ferestrele începute numai dacă oprirea a fost bruscă.
