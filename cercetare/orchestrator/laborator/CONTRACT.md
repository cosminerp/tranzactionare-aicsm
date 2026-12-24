# Contractul dintre laborator și ecran: „Laborator”
Laboratorul scrie un singur fișier mic, `D:/AITrading_lucru/laborator/stare.json` (circa 50 KB, scriere atomică). Ecranul numai îl citește. Lipsește fișierul → `{"stare":"nepornit"}`. Timpul = milisecunde UTC; zilele = `AAAA-LL-ZZ`. Procentele sunt numere cu cel mult două zecimale (5.6 = 5,6%); pe ecran ajunge una. `null` = „încă nu știm”: se arată „—”, niciodată 0.
```json
{"schema":"laborator-1","la":1798150000000,"stare":"gata","mesaj":"Laboratorul a terminat. Date până la 23.12.2026.","minute":0.6,
 "pornit_la":"2026-12-24","date_pana_la":"2026-12-23","luna":"2026-11","urmatoarea":"2027-01-02",
 "pe_scurt":"29 de combinații măsurate… Nimic de propus…",
 "rezumat_verdicte":{"nu":19,"de urmărit":10,"de propus":0,"s-a stricat":0},
 "incercari":{"total":60,"luna":27,"prag_t":3.14,"zile_nevazute_cerute":730},
 "comparat_cu":{"pana":"2026-11-23","refacut":true},
 "schimbari":[{"fel":"verdict","metoda":"trend","clasa":"metale","din":"nu","in":"de urmărit","text":"propoziție gata de afișat"},
  {"fel":"piete_scoase","piete":["PF_ACEUSD"],"text":"Piețe scoase de Kraken: ACE."}],
 "metode":[{"id":"trend","nume":"Trend pe fiecare piață","ce_face":"…","sursa":"studiul TRADIȚIONAL"}],
 "clase":[{"id":"metale","nume":"Aur, argint, cupru","scurt":"Metale","piete":5,"tranzactionabile":4,"lista":["XAU","XAG"],"finantare_long_an_pct":11.3,"cost_latura_pb":7.5}],
 "casute":[{"metoda":"trend","clasa":"metale","nume":"Trend pe fiecare piață · Aur, argint, cupru","verdict":"de urmărit","motiv":"…","stare":"afara",
   "luna_pct":1.23,"luna_in_curs_pct":0.67,"an_pct":5.74,"an_zile":365,"pornire_pct":null,"pornire_zile":0,
   "an_cost_pct":1.1,"an_finantare_pct":-2.08,"an_cost_x15_pct":5.19,"nevazut_de_la":"2025-01-01","nevazut_zile":722,"nevazut_pe_an_pct":11.48,"t_nevazut":1.5,
   "tot_pe_an_pct":-5.78,"t_tot":-1.12,"scadere_max_pct":57.59,"scadere_acum_pct":31.02,"din":"2022-03-23","pana":"2026-12-23","luni_pct":[["2026-11",1.23],["2026-12",0.67]]}],
 "nu_se_aplica":[{"metoda":"finantare","clasa":"metale","motiv":"cere cel puțin 10 piețe în clasă"}],
 "avertismente":["propoziții gata de afișat"],"piete_kraken":["PF_XBTUSD"]}
```
**Câmpurile care contează**
- `stare`: `nepornit`, `ruleaza` (tabelul vechi rămâne; `mesaj` spune la ce pas e), `gata`, `eroare` (tabelul vechi rămâne; `mesaj` spune de ce). La prima pornire, până la `gata`, există numai `schema`, `la`, `stare`, `mesaj` și liste goale: se arată mesajul, fără tabel.
- `casute[].verdict`: exact unul din „nu”, „de urmărit”, „de propus”, „s-a stricat”. `motiv` = de ce, gata de afișat.
- `casute[].stare`: `in_cont`, `in_exercitiu`, `afara`.
- Banii sunt neți, după costul și finanțarea Kraken, la 100 de dolari dați metodei. `luna_pct` = ultima lună încheiată (`luna`); `an_pct` = ultimele 12 luni; `pornire_pct` = de la 24.12.2026.
- `an_zile` sub 365: se scrie lângă cifră („98 de zile”), altfel pare un an întreg.
- `neactualizata: true` pe o căsuță = acum nu s-a putut calcula; cifrele sunt cele vechi.
- `luni_pct`: ultimele 13 luni, pentru un grafic mic. `comparat_cu.refacut: true` = prima rulare, comparată cu tabelul de acum o lună, refăcut cu aceleași reguli.
- `schimbari[].fel`: `verdict`, `semn`, `piete_noi`, `piete_scoase`, `casuta_noua`; `text` e gata de afișat, în ordinea importanței. `metoda` și `clasa` lipsesc la `piete_noi` și `piete_scoase`, care au în schimb `piete`.

**Ce să arate ecranul, în ordine:** `pe_scurt` și data; ce s-a schimbat; tabelul metodă × clasă (rânduri `metode`, coloane `clase`; căsuțele din `nu_se_aplica` rămân goale, cu motivul la atingere); piețele pe clase; jos, câte încercări s-au făcut și pragul de acum. Lângă tabel, mereu: „Laboratorul numai propune. Nu tranzacționează.”

**Tabelul încape întreg pe ecran, fără derulare stânga–dreapta:** antet din `clase[].scurt`, în căsuță numai `an_pct` și culoarea verdictului; restul la atingere. Pe telefon: câte o clasă, metodele una sub alta.

**Alte fișiere** (nu pentru ecran): `arhiva/<ultima zi>.json` (același format, câte unul pe rulare), `fluxuri/<metoda>__<clasa>.csv` (zilnic; zilele scrise nu se mai schimbă), `registru.jsonl` (încercările, numai crește), `dovezi.json` (ce promitea fiecare metodă la pornire), `jurnal.txt`.
