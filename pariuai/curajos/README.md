# Cum se adaugă un cititor la jucătorul „oracol”

Un cititor strânge un soi de informație (anunțuri, știri, momente din piață) și dă semnale; suma, levierul, ordinele și ieșirile sunt ale contului. Totul e virtual.

1. Fișierul: `pariuai/curajos/cititori/<nume>.py`, cu o clasă `Cititor` care moștenește `cititori.Cititor` și are `id` (scurt, fără punct) și `nume` (pentru ecran). Gazda îl găsește singură la pornire.
2. `la_secunda(self, t_ms)` întoarce o listă, de obicei goală, de semnale. Opțional, `la_eveniment(self, t_ms, pf, fel)`, la fiecare schimbare a pieței; trebuie să fie foarte scurt.
3. Semnalul: `self.semnal(fel, piata, sens, t_ms, siguranta_pct, castig_pb, pierdere_pb, orizont_s, de_ce)`. `piata` ca „PF_FETUSD”; `sens` +1 LONG, −1 SHORT; `de_ce` = o propoziție pentru om.
4. `siguranta_pct`: din 100 de semnale ca ăsta, câte ies pe plus după costuri. `castig_pb` și `pierdere_pb`: cât aduce când iese și cât pierde când nu, după costuri (100 = 1% din preț).
5. Ținta e `castig_pb`, stopul e `pierdere_pb`, iar după `orizont_s` se iese oricum; altele: `tinta_pb=`, `stop_pb=`. `t_ms` = ora la care știam, nu ora faptului; intrarea e valabilă 3 secunde (`valabil_ms=`).
6. `fel` e soiul semnalului („listare”, „delistare”); fiecare fel se verifică separat: ce siguranță a zis, câte au ieșit, câte au fost.
7. Un fel nou joacă întâi 30 de tranzacții de câte 200 USD pe un cont de probă. Trece în contul mare dacă au ieșit pe plus la un loc, cu t peste 1; cu un studiu în spate (`n_dovezi=`, `t_sursa=`), ajunge să fie pe plus. Acolo toate tranzacțiile lui țin la un loc cel mult 1× contul la primele 30, cel mult 2× până la 100, apoi regula obișnuită; pe minus la un loc, rămâne la 1×, oricâte ar avea. Toate felurile cu un astfel de plafon țin împreună cel mult 2× contul. Mereu numai cât duce piața (registrul de acum, 1% din volumul pe zi și `usd_max=`, dacă îl dai). Dacă ultimele 30 ies pe minus, se întoarce la probă.
8. Rețeaua nu se citește de aici: un fir sau un program separat scrie într-un fișier din `self.dosar`, iar `la_secunda` numai îl citește. Fără chei, fără conturi, numai date publice.
9. `self.piete["PF_…"]` are, numai de citit: `mijloc`, `bid`, `ask`, `spread_pb`, `marcaj`, `vol24`, `date_bune`. Acolo sunt piețele urmărite acum; toate contractele Kraken, cu volumul și finanțarea lor, la zi din oră în oră, sunt în `self.la_bursa`. `self.vreau("PF_…", de_la_ms, pana_la_ms)` aduce una pe viu, fără repornire. `self.citite += 1` și `self.ultima_la = secunda` țin la zi rândul lui din „Surse”.
10. `stare()` și `reia(d)` trec peste o repornire; `rezultat(op, rez)` spune cum a ieșit, iar `rez["motiv"]`, de ce s-a închis (vezi `jucator.py`). Cât bursa ține o piață suspendată nu se iese din ea. O greșeală se notează; după 20 într-o oră cititorul tace până la repornire. Exemplu întreg: `test_oracol` din `tests/test_curajos.py`.

# Casierul: cine cât primește din cont

- `casier.json`, citit la pornire: `"stare": "umbra"` = contul se împarte ca până acum, iar casierul numai socotește, scrie ce ar face și numără zilele vii; `"stare": "conduce"` = împarte el de la pornirea următoare: în jos pe loc, în sus cel mult 1/30 din cerere pe zi. Orice altceva înseamnă umbră. `"treapta"`: îndrăzneala lui când contul stă la 3. `"hotarat"`: data hotărârii.
- Se dă singur înapoi în umbră dacă, la conducere, stă oprit două zile la rând sau dacă două zile la rând plasa mare nu are ziua scrisă. Acolo rămâne și după reporniri, chiar dacă fișierul spune tot „conduce”. Ca să conducă din nou se schimbă `"hotarat"` (sau treapta). Pagina și tabelul `evenimente` spun când și de ce.
- La orice întoarcere în umbră, împărțirea de până acum revine fără salt: în jos pe loc, în sus cel mult 1/30 din cerere pe zi.
- Costul căderilor stă numai în `marimi.json`, blocul `caderi`: trei sume în USD și `masurat`. De acolo îl iau împărțirea contului, casierul și textele treptelor; se schimbă fără cod, de la pornirea următoare.
- Ce scrie: tabelele `casier_minute` (ce ar da în fiecare minut) și `zile_motoare` (ziua fiecărui motor, 00:00 UTC). `casier.py` e regula pură, `casierie.py` o leagă de cont. O greșeală a lui se notează și nu oprește nimic; după cinci într-o zi stă până a doua zi.

# Cine conduce plasa mare și cât ascultă ea de straturi

Fișierul `date/curajos/reteta.json`, citit din mers la 5 secunde. Fără el totul merge ca înainte; un fișier stricat lasă hotărârea dinainte. Codul: `conducere.py` (cine și cât), `reteta.py` (regula).

```json
{"mod": "umbra", "conducator": "vera-1", "pe": "tot", "motiv": "a trecut examenul pe iulie–septembrie"}
```

- `mod`: `oprit`; `umbra` = numai pe hârtie; `jumatati` = jumătate din piețe, trase la sorți în fiecare zi UTC; `tot`. Conturile pe hârtie merg în toate, în afară de `oprit`.
- `reteta`: ce intră în contul adevărat la `jumatati` și `tot`: `intreaga` (dacă lipsește) sau numai `iesirea` mai departe, care nu are nevoie de straturi.
- `conducator`: lipsă = campionul fabricii; `batranul`; sau un creier viu, care preia la prima oră în care Bitcoin s-a mișcat sub 1,5%. Pozițiile nu se închid. `pe`: `tot` sau `jumatate`.
- Bătrânul se întoarce singur la −400 USD într-o zi sau la 600 în urma lui în cinci zile (după două). Ca să mai încerce o dată, scrie alt `motiv`.
- Cosmin, din pagină, trece peste fișier; Claude din aplicație, nu.
- Părerea vine din `date/straturi/parere.npz`; mai veche de trei minute sau lipsă = ieșirea obișnuită, piață cu piață.
- Unde se vede: `stare.json` → `reteta` (`text`, `perechi` pe zile cu t, `preluat`, `intors`); în registru, `reteta_umpleri`, `reteta_zile`, `reteta_perechi`.

# Când Kraken tace

- Sub un minut: ordinele stau la bursă, iar ce trimitem ajunge abia la întoarcere. Până atunci le lovesc tranzacțiile din pauză și prețul de la întoarcere.
- După 60 de secunde fără nicio dată de la Kraken, bursa ne anulează singură toate ordinele, ca funcția ei „dead man's switch” (`cancelallordersafter`, 60 de secunde). Le mai lovește numai ce s-a tranzacționat până atunci, iar ce am trimis în pauză se pierde.
- La întoarcere tot ce mai e nevoie se pune la loc în cel mult 3 secunde, fără pauză de siguranță: plasa, direcția, țintele. Un ordin care mai avea de așteptat 10 minute mai așteaptă 10 minute: pauza nu se pune la socoteală. Aceeași regulă la toate conturile și la toate umbrele. Încercările de legare vin la cel mult 10 secunde una de alta.
- Semnul de viață costă 25 de unități din cele 500 la 10 secunde ale bursei, deci ordinele care așteaptă au 375, iar cele imediate 100.
- Unde se vede: evenimentele „pauza” (una la împlinirea minutului, una la întoarcere) și `stare.json` → `date.pauze`: `peste_un_minut`, `ordine_anulate`.
