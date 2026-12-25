# Contul AI: `pariuai/cont_ai/`
Un cont virtual de 10.000 USD, numai date publice, niciun ordin, nicio cheie. Nu atinge `web.py`, planul P+V, `model_zilnic/`, `directia_lenta.py`; le folosește numai citindu-le.

| Fișier | Ce face |
|---|---|
| `__init__.py` | firul pornit de steagul `CONT_AI` (o linie în `engine._porneste_studii_separate`): cotații, evaluare, finanțare pe oră, limite, ordine, `date/cont_ai/stare.json` |
| `calcul.py`, `date.py`, `m2.py` | proces separat: aduce lumânările Kraken și datele Binance în `piete.db`, cheamă sursele, dă multiplicatorii; nu atinge registrul |
| `antrenare.py` | alt proces, o dată pe lună, noaptea, cu prioritatea cea mai mică: antrenează modelul 2 din tot istoricul |
| `surse/`, `fise.py` | câte o funcție pură `tinte(date, zi, carte)` pe sursă; numele, familia, mărimea, starea și dovada stau în `fise.py` |
| `ponderi.py` | risc egal pe familii, volatilitate pe 60 de zile, joia, bandă 20%, jumătate din drum (identic cu `combina.py`) |
| `plan.py` | ținta netă pe piață, regulile de intrare, compensarea, motivele în cuvinte |
| `cont.py`, `registru.py` | contabilitatea ca funcție pură de rânduri; SQLite numai cu adăugări, SHA-256 în lanț |
| `executie.py` | `ExecutorPasiv` de la EXECUȚIE, neschimbat |
| `alaturi.py`, `burse.py`, `perechi/` | exercițiile alăturate contului, în procesul lor; modulele autorilor, neschimbate |
| `instrumente.py`, `evenimente.py` | ce fel de instrument e și la ce bursă; împărțirile și dividendele |
| `siguranta.py`, `stare.py` | siguranța zilnică, verdictele la 4, 13, 26 și 52 de săptămâni, pagina |
| `protocol.py`, `inghetat.py` | regula înghețată și amprenta ei; un fișier schimbat fără amprentă nouă = contul nu pornește |
| `protocol.json`, `surse.json`, `amprenta.json` | versiunea 1, neatinsă: numai pentru drumul înapoi al supraveghetorului |

**O zi.** La 00:16 UTC pornește calculul (circa 9 minute de cereri). Alegerea se scrie o singură dată, apoi pleacă ordinele: așteaptă cel mult 15 minute la cel mai bun preț, apoi intră imediat. Deci totul e gata în prima oră. Dacă Binance nu răspunde, se reia până la 01:30 (la prima pornire, o oră și jumătate), apoi se alege fără modelul 2. Ce nu încape până la minutul 43 trece la ora următoare; după 6 ore ziua rămâne „ratată”. Prima alegere vine îndată după pornire, la orice oră. Modelul 2 mută zilnic numai ce iese din banda de cost; trendurile se mută joia.

**Cererile.** O cerere de cotații la 5 minute; la 7 secunde numai cât există ordine. Calculul, antrenarea și ordinele noi stau în afara minutelor 0–15, deci nu ating ferestrele P+V.

**Banii.** Fiecare sursă are o carte de exercițiu de 10.000 USD, cu poziții, costuri, finanțare și jurnal proprii, fie că e în cont, fie că nu. În cont intră numai sursele `in_cont`. Pe piață se ține suma unităților lor, iar costul se împarte după parte, așa că sumele surselor dau contul la cent. Finanțarea e rata reală Kraken a fiecărei ore; pentru orele cu aplicația oprită, piețele din cont o iau din istoricul public. O piață scoasă de Kraken se închide la ultimul preț știut.

**Limitele.** Se aplică valoarea mai strictă dintre setări și protocol: levier 3, risc 1% pe piață la o mișcare de 2 abateri zilnice. Frâna: mărimea ×0,75 la −8%, ×0,5 la −13%, oprire la −20%, confirmată de a doua citire a cotațiilor. Nu se intră pe piețe anunțate pentru scoatere (cele deschise se închid), cu spread peste 60 pb sau cu volum sub 50.000 USD pe zi. O carte de ordine goală (spread peste 5%) nu schimbă valoarea contului și nu se tranzacționează. Finanțarea F7, dacă intră în cont, are regula ei de oprire (verdictul judecătorului).

**O sursă nouă:** o funcție în `surse/`, numele ei în `MODULE`, fișa în `fise.py`, câteva săptămâni `in_exercitiu`, apoi `in_cont`. **Un instrument nou** (de exemplu spot plătit integral) intră ca alt `sim` în aceleași rânduri: prețul, unitățile și costul sunt deja generale, iar fără rată nu plătește finanțare. Registrul nu cere migrare; de adăugat vor fi numai cotația lui și capitalul blocat.
