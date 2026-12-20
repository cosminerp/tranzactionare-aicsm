# TAI-SCALP-01 · sesiunea 6 (20.12.2026, 07:00–08:20) — învățarea cu rezultate întârziate și pagina „Scalping”

## Registrul de predicții (`pariuai/scalp_registru.py`, 7 teste)
- Bază proprie `date/scalp/registru.db`; memoria aplicației se deschide numai pentru citire. Nu trimite ordine și nu intră în decizie.
- La fiecare bară de 1 minut închisă, pe cele mai tranzacționate 20 de piețe, cele 13 reguli din `scalp_reguli.py` sunt întrebate. Un semnal devine o predicție scrisă ÎNAINTE de rezultat: ID unic, prețul de decizie, cotația accesibilă (de la colector, dacă există), prognoza brută (mișcarea măsurată a regulii în sesiunea 4), costul și versiunea lui (`c21-v1`), netul estimat, decizia și motivul, intrările.
- Bara sosită cu peste 90 s întârziere nu se folosește (rezultatul ar putea fi deja cunoscut); se numără.
- Evaluare o singură dată, la 33 de minute după semnal: la piață (21 pb) și cu intrare pe limită (12,5 pb; neexecutată dacă prețul nu trece de limită în 3 minute). Rândurile nu se pot modifica sau șterge (declanșatoare în bază).
- Semnalele refuzate (costul nu e acoperit) se păstrează și se evaluează la fel — „ce ar fi fost dacă intram”.
- Nimic nu-și rescrie singur codul, regulile sau evaluatorul. Pornește numai cu fișierul `SCALP_REGISTRU` (creat pe stație).

## Pagina „Scalping” (`static/scalp.js`, în meniu la Cercetare)
- Marcaj SIMULAT; ora României; Azi / 7 zile / 30 de zile / interval ales; filtre piață, LONG/SHORT, la piață/pe limită.
- Totaluri care se desfac în tranzacțiile care le compun (apeși pe total sau pe o regulă); un caz concret: preț de decizie, preț accesibil, prognoză brută, costuri, net estimat, net realizat, identificator.
- Catalogul celor 39 de reguli din cărți + cele 5 din mandat/clip, cu starea și rezultatul măsurat; tabelul puterii impulsului; tabelul 1/3/5 USD; candidații.
- Când nu sunt date se spune cauza exactă.
- Verificat în browser cu date de probă: se desenează, fără derulare orizontală (și la 1.024 px lățime).

## Găsit și reparat
- `monitor.js` e închis într-o funcție: paginile din fișiere separate (`viu.js`, `scalp.js`) nu-i vedeau starea și uneltele. „Rețeaua vie” rămânea de aceea la „Se citesc indicatorii…”. Reparat printr-o punte numai-citire (`page`, `tab`, `paused`, `get`, `show`, `esc`) și așteptarea încărcării fișierului.
- Fișierele `.json` din `static/` nu sunt servite; catalogul vine acum prin `/api/monitor/scalp_rezultate`.

## Starea pe stație
- 08:00: scrise registrul, decizia, pagina (prima variantă), cârligul din motor și fișierul `SCALP_REGISTRU`; în teste până pe la 09:05.
- Reparațiile de mai sus (puntea, ruta catalogului) sunt pe GitHub și se instalează după ce se termină testele — la sesiunea 7.
