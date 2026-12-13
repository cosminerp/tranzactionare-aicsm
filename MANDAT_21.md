# Mandatul 21 — implementare (13.12.2026)

Totul rămâne în simulare. Poarta LIVE e închisă; limitele, levierul, cheile, modul și protecțiile nu sunt schimbate. N-am șters și n-am resetat date. Contul principal de exerciții, contul economic M17 și noul cont virtual M21 sunt separate. Nicio promovare automată.

## 0. Versiunea de plecare, verificată
- La începerea lucrului, stația rula `e47006fe8846` (= commit 9b2af53, M20 §2), declarată „merge bine” de supraveghetor.
- Fișierele stației sunt identice cu git (comparate fără `\r`).
- fa56a32 (M20 complet) a fost scris pe stație la 15:33 UTC și trece prin testele supraveghetorului.
- Pachetul M21 a fost reprodus integral pe fa56a32, cu rezultate identice: `probe21.json`, `rezultate21.json`, `executie21.json`, `cohorte_24h.csv`, iar cele 12 teste din `test_registru21` trec.

## 1. P0 — validarea prospectivă: registrul M21 (`registru_m21.py`)
- **Bază dedicată.** `date/m21/registru.db` (WAL, tranzacții scurte), separată de baza motorului. Tabelele sunt doar-adăugare, cu trigger-e, iar fiecare rând are SHA-256 verificat la citire. Manifestele cohortelor sunt arhivate separat în `date/m21/manifeste/`.
- **Ce conține fiecare predicție.** Cheia include cohorta (hash model + hash cod + hash configurație + ora exactă a înghețării), strategia, orizontul, instrumentul și momentul planificat. Se mai salvează:
  - ora reală a emiterii și ultima informație disponibilă;
  - copia variabilelor și amprenta lor;
  - probabilitatea și valorile estimate pe ambele sensuri;
  - costul, ponderea și motivul abținerii;
  - versiunea surselor și decalajul ceasului.
- **Abținerea** se salvează explicit (pondere 0).
- **Decizia ratată** se scrie în `lipsa21`: nu e abținere, nu primește rezultat zero și nu se retrodatează.
- **Fereastra de emitere** e de 60 s după închiderea barei, înghețată în manifestul cohortei. O emitere mai târzie devine „ratată”.
- **Sursa veche.** Dacă ultima bară disponibilă nu e exact bara închisă acum (colectorul de 6 h e în urmă), decizia devine „lipsă” cu motiv.
- **Cotații** (`inst21`, `exec21`):
  - intrarea = prima cotație bilaterală validă STRICT după emitere, în cel mult 120 s;
  - ieșirea = prima cotație după intrare + H;
  - se salvează ora recepției, adâncimea și sursa (Kraken Futures v3 tickers);
  - lipsa unei cotații e marcată și publicată în acoperire.
- **Maturizarea** punctează numai verdictul original din registru, prin asociere exactă pe cheie. `decide` și `model.predict` nu sunt apelate pe traseul de evaluare; testul o dovedește înlocuind `decide` cu o excepție.
  - Finanțarea vine din ratele relative orare pe (intrare, ieșire]. Dacă seria e incompletă, rezultatul nu se calculează, iar episodul se reîncearcă la rularea următoare.
  - Un rezultat istoric nu se suprascrie; corecturile merg în `rev21`, ca revizie separată cu explicație.
- **Integritatea** (`verifica`) controlează amprentele, trigger-ele, rezultatele fără predicție și manifestele. Un registru corupt sau ilizibil aruncă excepție și blochează verdictul; nu e tratat ca registru gol.
- **Emitentul** (`emitent_m21.py`) e un fir permanent al motorului, separat de antrenare:
  - Ceasul e corectat cu ora serverului Kraken.
  - Rulează la fiecare oră fixă: 6 h la 00/06/12/18 UTC, 24 h la 00 UTC.
  - Aduce datele mark și finanțarea proaspete și aplică modelul ÎNGHEȚAT al cohortei. Amprenta modelului e verificată; coeficienții modificați sunt refuzați.
  - Primul moment eligibil e strict după înghețare.
  - Trăsăturile de finanțare folosesc acum numai ratele publicate strict înainte de decizie, deci aceeași definiție la antrenare și la emitere. Testul a găsit diferența: la emitere rata marcată la T nu exista încă.
- **După o întrerupere,** momentele trecute devin „ratate”. Nu se inventează tranzacții.
- **Cohorte noi.** O schimbare de SHA sau de intrări înseamnă cohortă nouă. Un provocator reantrenat apare săptămânal (luni 00 UTC, după emitere); emit cele mai noi 3 cohorte. Strategiile eliminate prospectiv (≥ 30 de zile independente, interval la cost +50% sub zero) nu mai intră în cohortele noi.
- **`m20_umbra.csv`** rămâne arhivă exploratorie și nu mai e completat. Funcția `valideaza_viitor` e înlocuită de `reluare_dupa_inghetare`, etichetată „reluare recalculată, NU validare prospectivă”.
- **Cronologia** (`cronologie_m20.py`):
  - folosește prima cotație după momentul cerut, nu cea mai apropiată;
  - compară prin diferențe pereche pe aceeași populație;
  - separă mișcarea pieței până la intrare de latența calculului;
  - măsoară separat costul intrării și costul episodului întreg (cu finanțare; lipsa e marcată).

## 2. P0 — denumirea variantei C
- Fostul `C_economic` se numește acum `total_logit_economic`, cu alias marcat în rapoarte. Comportamentul e identic: −5,193 și +8,889 pb, exact ca înainte.
- `C_mereu` = semnul lui β·mu_BTC + mu_reziduu.
- **`C_beta_reziduu` e nou:** mu_i = β_i × mu_BTC + mu_reziduu_i, cu semnul β păstrat și pentru β negativ.
  - Incertitudinea e calibrată din predicții cronologice ÎN AFARA antrenării (4 blocuri, purjare h), pe benzi de scor (cvintile) × regim de volatilitate (terțile).
  - Eroarea standard e calculată pe ZILE, nu pe rânduri, cu regularizare spre banda comună și apoi spre zero.
  - Strategia se abține când limita conservatoare nu depășește costul și finanțarea.
- Proba inversării coeficienților A_mu/B_mu schimbă `C_mereu` (174) și `C_beta_reziduu` (94), dar nu `total_logit_economic` (0).

## 3. P0 — profitul separat de contribuția AI-ului
- **Martori condiționați la fiecare moment:**
  - aceleași numere exacte LONG/SHORT/abțineri, permutate între active (`selectie_moment`) și numai în grupuri apropiate de volatilitate și beta (`selectie_grup_risc`);
  - coș cu aceeași expunere netă;
  - expunere constantă.
- LONG, SHORT și direcția comună sunt marcate „descriptiv”.
- **Riscul comparabil** folosește o scalare cunoscută la decizie (1/vol 168 h).
- **Etichete separate** (Holm pe familie): „profit pozitiv”, „avantaj de sincronizare”, „avantaj de selecție”, „superior la risc comparabil”, „insuficient”. Zilele independente sunt numărate separat: 6 poziții corelate fac o singură zi.
- **„Candidată”** cere toate condițiile de mai jos și nu duce la promovare automată:
  - prospectiv suficient;
  - profit;
  - selecție sau sincronizare;
  - nicio inferioritate față de vreun martor.
- Proba auditului (+profit, dar −10 pb față de SHORT) iese acum „în probă”, cu eticheta „profit pozitiv” și „inferior față de short”, nu „candidată”.

## 4. Contul virtual M21 (`portofoliu_m21.py`)
- **Semnalul:** același flux `total_logit_economic` 24 h, din registru, emis la timp.
- **Trei variante simultane:**
  - rotație (referința);
  - diferență: la aceeași cotație, în același sens, cu continuitate;
  - beneficiu marginal: păstrează când predicția nouă se abține, dar valoarea păstrării (fără intrarea deja plătită) depășește zona de inacțiune calibrată pe erorile de prognoză din registru.
- **Mecanica:**
  - nominal fix de 10.000 USD virtual pe variantă, fără compunere;
  - cel mult 1/6 pe activ, rotunjit la lotul contractului;
  - cumpărare la ask, vânzare la bid, plus 5 pb comision și 3 pb alunecare pe latură;
  - finanțarea relativă orară pe deținere.
- **Siguranță:**
  - O modificare atomică pe (variantă, termen); reîncercările nu dublează nimic.
  - Predicție lipsă → ieșire integrală (o predicție de 24 h nu devine poziție de 48 h).
  - Cotație lipsă → „date expirate”, iar poziția se închide la prima cotație validă.
  - Divergențele impuse de risc sunt numărate.
- **Raportul pe variantă:**
  - capitalul la lichidare și variația;
  - costul execuției, economia și finanțarea;
  - scăderea maximă în perioadă și la evaluare (00 UTC), separat;
  - expunerea brută.

## Înainte / după (date publice reale, ian–12 dec 2026; toate EXPLORATORII)
| | înainte (fa56a32) | după (M21) |
|---|---|---|
| CSV-ul de umbră modificat → poziții C raportate la 24 h | 301 (recalculate, CSV ignorat) | nu mai există CSV de evaluare; registrul punctează numai sensul emis, care rămâne identic la date și coeficienți schimbați |
| înghețarea cerută la 00:47 | salvată 00:00, include decizia de 00:00 | păstrată 00:47:00, primul moment strict după |
| inversarea A_mu/B_mu: schimbări C_mereu / „C_economic” | 612 / 0 (denumire înșelătoare) | 174 / 0 pentru `total_logit_economic` (redenumit); `C_beta_reziduu` reacționează |
| stări: profit, dar −10 pb față de SHORT | „candidată” | „în probă”, etichete separate, inferior față de short |
| `total_logit_economic` 6 h / 24 h, pb pe decizie/zi | −5,193 / +8,889 | identic (comportament păstrat) |
| `C_beta_reziduu` 6 h / 24 h | — | −0,16 / −0,10 (se abține aproape mereu: limita calibrată nu depășește costul) |
| cont 24 h, rotație → diferență, cost mediu pe termen | 8,370 → 5,745 pb (31,36%, executie21) | 8,291 → 5,668 pb (31,64%) în reluarea cu mecanica de producție (`instrumente/reluare_cont_m21.py`), cu loturi |
| cont 24 h, variația la lichidare (101 zile) | — | rotație +3.552 USD, diferență +3.817 USD din 10.000 (nominal fix) |

Reluarea contului acoperă o perioadă de scădere a pieței: SHORT permanent a câștigat și el. Media fără cele mai bune 5 zile e negativă, iar intervalul la 24 h include zero. Nimic din această reluare nu e o dovadă de profit. Dovada vine doar din registrul prospectiv, după cel puțin 90 de zile independente și 620 de poziții. La ritmul observat, asta înseamnă aproximativ 219 zile, iar panoul afișează estimarea.

## Teste noi
- `test_registru_m21.py` (15): cele 12 ale prototipului, plus finanțarea lipsă, revizia distinctă și lipsa explicită.
- `test_m21_flux.py` (34): fluxul complet cu un Kraken fals și ceas injectat, plus acceptanța:
  - date și coeficienți schimbați;
  - `decide` stricat;
  - registru corupt;
  - repornire după 36 h;
  - emitere întârziată și bară veche;
  - cotații lipsă;
  - duplicate;
  - rutele și panoul.
- `test_m21_cercetare.py` (13): probele probe21 pe codul remediat.
- `test_cercetare_m20.py` și `test_cronologie_m20.py` au fost actualizate.

## Panou
- Secțiunea „Portofoliul prospectiv (M21)” e pe primul ecran.
- Pentru laborator, economic M17, M21 rotație / diferență / marginal: capitalul la lichidare, variația, costul, economia, scăderea maximă (în perioadă și la evaluare) și expunerea.
- Stările predicțiilor: emise la timp, maturizate, în așteptare, ratate, fără cotație.
- Pragul 90 zile / 620 poziții, cu durata estimată.
- Cohorta (model, cod, ora înghețării), ultima bară mark, ultima cotație, decalajul ceasului și SHA-ul rulat.
- Episoadele sursă: predicțiile și tranzacțiile contului.

## Revenire
- Supraveghetorul revine singur dacă testele sau proba de 10 minute eșuează.
- Revenire manuală: `git revert` pe commitul M21.
- Emitentul poate fi oprit fără efect asupra ordinelor: se șterge blocul `[M21]` din `Engine._cercetare_m19`.
- Fișierele din `date/m21/` nu sunt citite de motorul de ordine și nu se șterg.
