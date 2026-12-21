# Astra 02 — sesiunea în plus (21.12.2026, 11:00): vocile în dosar și „originalul” știrilor

## 1. Vocile Wall TAI în dosar

Înainte: dosarul trimitea `voci_absente` = toate cele 8 voci, cu motivul „necitită încă”.

Acum (`astra_cititor.voci_la`, numai citire din `date/memorie.db`):
- bara T = cea mai nouă bară al cărei **prim ciclu „bara”** (`cicluri.scris_la`) e ≤ ora cohortei E. În practică T = E − 2 h, decisă la E − 59 min (bara E − 1 h se decide abia la E + ~61 s, deci nu intră).
- semnalele = prima copie din `predictions` pentru (T, piață, voce). Motorul le scrie o singură dată, la bara nouă (`engine` → `brain.log_predictions`, numai când `new_bar`). Gardă suplimentară: id < primul id al barei T + 1 h.
- fiecare voce devine o probă cu ID propriu (`C1.voce_trend` …) și originea rândului (`memorie.db/predictions#<id>`); schema strictă a răspunsului le acceptă automat.
- ce lipsește rămâne `null` (nu 0), cu motiv pe caz: piață în afara universului motorului (M26 are 222 de piețe, motorul 184); Kronos fără prognoză proaspătă la decizie; motorul nu scrie semnalele 0 (zero sau necalculată — nu se ghicește); bază lipsă / bară mai veche de 6 h.
- `ansamblu` și umbrele lui (verdictul agregat local) NU intră.

Proba pe datele stației (citire, 21.12 09:08 UTC): cohorta 09:00 → bara 07:00, folosibilă de la 08:01:19; 184 din 222 piețe cu voci; Kronos 63 (0 la cohortele 07:00 și 08:00, 183 la 05:00). Citirea durează 0,02 s.

**Constatare (nu e curățenie și nu am schimbat motorul):** la aceeași bară, pe 184 de piețe, vocile au foarte puține valori distincte (ultimele 3 zile):
Știri 1 (aceeași valoare pentru toate piețele), Relații 1–2, Istoric 2, Trend 2–5, Maeștri 5–13, Model complet 3–10, Revenire 5–19; numai Kronos e diferit pe fiecare piață.
Cauza: semnalul fiecărei voci = probabilitatea calibrată izoton (`brain.py`, `IsotonicRegression`); pentru experți cu AUC ≈ 0,5 calibrarea se turtește în 1–5 trepte. Rezultat: Știri și Relații nu spun nimic despre o piață anume. De studiat separat, cu măsurătoare, înainte de orice schimbare a motorului.

## 2. Știri — câmpul „originalul”

Verificat pe stație (ultimele 24 h): colectorul păstrează adresa articolului în `memorie.db/news.url` pentru **toate** știrile (324/324), adresa editorului final (și pentru Yahoo / Bing), plus rezumatul fluxului în `stiri_vazute.rezumat` (~54% din știrile văzute). `stiri.db` (M26) nu le copiază — de aceea lecția le vedea „fără proveniență”.

Soluția, fără a atinge colectorul (`astra_lectii.amprente_stiri`, numai citire):
- `url` = adresa canonică (fără schemă, „www.”, fragment, parametri de urmărire); aceeași adresă = același articol primit pe mai multe fluxuri → numărat o dată;
- `original` = ID-ul comunicatului / anunțului când adresa îl conține (PR Newswire, GlobeNewswire, Business Wire, Accesswire, anunțurile Bitget, Binance, Kraken); altfel None — o adresă diferită NU dovedește o sursă independentă;
- `text` = rezumatul din flux (≥ 8 cuvinte) → preluările aceluiași text se unesc (amprentă ≥ 0,8);
- fără original și fără text: proveniență necunoscută (nu se ghicește).

Proba pe datele stației (24 h): 321 articole, toate cu adresă, 24 cu original (anunțuri Bitget), 198 cu text → 305 articole unice, 214 surse independente, 99 necunoscute (înainte: 321 necunoscute din 321).

Reparat și: măsurarea orară `stiri_proveninta:E` compara secunde cu milisecundele din `stiri.db` → număra mereu 0 știri. Acum se citește în ms și se notează: brut, publicații, titluri distincte, cu adresă, cu original, cu text, articole unice, surse independente, fără proveniență.

Limită spusă direct: ID-ul comunicatului apare numai când adresa e chiar a agenției sau a bursei; când un site republică un comunicat la adresa lui, se unește doar dacă rezumatul fluxului are același text.

## Teste
`tests/test_astra_voci.py` (6): bara corectă și prima copie; nimic de după ora cohortei (bara următoare, rând scris târziu, evaluarea ulterioară nu schimbă id-ul și amprenta); fără bază → absente cu motiv, null; probele trec în cerere și în schemă; proveniența din adresă și rezumat (6 articole → 5 unice → 2 surse, 2 necunoscute) cu `stiri.db` neatins; exemplele lecției neschimbate.
