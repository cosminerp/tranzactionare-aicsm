# SCHEMA_DATE — baza de date a aplicației (`date\memorie.db`)

Generat din `pariuai/contabilitate_schema.py` [CONT] P0.6. Aceeași descriere e verificată de controlul **C11** la fiecare bară, în log (o dată) și în `controale_test`: un tabel sau o coloană nouă fără descriere apare ca „documentație incompletă” (nu e deficiență și nu pică testele altui culoar); o coloană documentată dispărută, o unitate de timp greșită sau o interogare standard care nu mai rulează apar ca deficiență. Cine adaugă un tabel îl descrie în `TABELE` și regenerează fișierul: `python -c "from pariuai import contabilitate_schema as s; open('SCHEMA_DATE.md','w',encoding='utf-8').write(s.genereaza_md())"`.

Ultima verificare pe baza reală: 84/84 tabele și 779/779 coloane documentate; 120 coloane de timp verificate, 0 greșite; 16/16 interogări standard rulează. Descrise în total: 89 tabele (unele apar în bază abia la primul lor rând).

## Unități

| unitate | înseamnă |
|---|---|
| ms | milisecunde de la 1.1.1970 UTC (epoch ms) |
| s | secunde de la 1.1.1970 UTC (epoch s) |
| zi | text AAAA-LL-ZZ, ziua UTC |
| USD | dolari (numerarul simulării sau al laboratorului) |
| fracție | 0,01 = 1% (randament, spread relativ la mijloc, rată) |
| pb | puncte de bază: 1 pb = 0,01% = 0,0001 |
| % | procente: −1,5 = −1,5% (pierderile și stresul contului companiei) |
| preț | prețul pieței, în moneda de cotare (USD) |
| unități | cantitate din activul de bază (contracte de 1 unitate pe Kraken Futures) |
| -1..1 | semnal sau ton, negativ = scădere / rău |
| ±1 | latura: +1 LONG, -1 SHORT (0 = fără latură) |
| 0/1 | boolean |
| nr | număr întreg (numărătoare) |
| text | text liber |
| json | text JSON |
| ore | ore |
| bare | bare orare de 1 h |
| simbol | piața, în forma ccxt: BTC/USD:USD (perpetual Kraken) sau tickerul sursei (Yahoo, FRED) |

## Capcane (de citit înainte de orice interogare)

1. Timpul e în ms peste tot, cu 6 excepții în SECUNDE: equity.ts, log.ts, models.ts, lab_incercari.ts, lab_strategii.adaugat, studiu_piete.adaugat. Pentru o zi: date(ts / 1000, 'unixepoch') la ms, date(ts, 'unixepoch') la s.
2. Latura e text în trades.side și jurnal_ai_tranzactii.side (long / short) și număr ±1 în lab_tranzactii, lab_mijloc, studiu_pozitii, retea_invatare, executii.sens.
3. trades.pnl nu are comisionul de intrare și nici fundingul; netul pe tranzacție = Σ jurnal_contabil.suma_usd pe trade_id (interogarea net_pe_tranzactie).
4. lab_tranzactii.pnl / ret nu au comisionul de intrare (5 pb); netul pe aceeași bază cu producția: contabilitate_lab.LaboratorPeAceeasiBaza (/api/pnl_lab).
5. Spreadul e fracție relativă la mijloc în toate tabelele (0,0005 = 5 pb); *_pb sunt deja în puncte de bază.
6. candles.c e ultima tranzacție, nu mijlocul cotației: pentru costuri și umpleri reale folosiți spread_istoric (bid/ask) sau executii.mijloc.
7. acoperire.pnl / fee sunt rotunjite la cenți; sumele exacte sunt în jurnal_contabil.
8. jurnal_contabil.finantare / acoperire_finantare: până la instalarea [CONT] r21 (10.12 seara) simularea plătea la fiecare bară nouă B poziția întreagă × rata cu eticheta B (a orei care abia începe) pentru ora încheiată, fără fracțiuni de oră; după: continuu, perioada [L, L + 1 h) la rata cu eticheta L din `funding`, proporțional cu timpul ținut, cu un rând și la ieșire / ajustare (contabilitate_finantare.py).
9. executii cu sursa_mijloc = 'ref' (până la 9.12 17:57 UTC) nu au mijlocul real: costul lor față de mijloc e 0 prin construcție.
10. vol24 are două sensuri: în inregistrari e volumul pe 24 h în USD; în jurnal_ai și studiu_pozitii e volatilitatea (abaterea randamentelor orare pe 24 h, fracție).
11. Citiți o copie: memorie.db + memorie.db-wal împreună (fără WAL lipsesc ultimele minute); niciodată scriere în date\.

## Tabele

| tabel | culoar | cine scrie | regim | cheie | coloane |
|---|---|---|---|---|---|
| [jurnal_contabil](#jurnal_contabil) | CONT | contabilitate.RegistruContabil (apelat din broker.PaperBroker) | append-only (declanșatoare SQLite) | id | 8 |
| [reconciliere](#reconciliere) | CONT | contabilitate.RegistruContabil.reconciliaza (o dată pe bară) | adaugă | — | 7 |
| [reper_zi](#reper_zi) | CONT | contabilitate_reper.fotografiaza (din Engine._risk_gate, la fixarea referinței zilei) | append-only (declanșatoare SQLite) | id | 11 |
| [executii](#executii) | CONT | contabilitate.RegistruContabil.executie (din broker._executie) | append-only (declanșatoare SQLite) | — | 14 |
| [controale_test](#controale_test) | CONT | contabilitate_controale.TesterControale (după fiecare reconciliere) | upsert (zi, control) | zi, control | 8 |
| [performanta](#performanta) | CONT | contabilitate_performanta.Cronometru (bucla principală, din `Engine.run`) | upsert (INSERT OR IGNORE; o fereastră nu se rescrie) | fereastra, pas | 12 |
| [trades](#trades) | AI | broker.PaperBroker (open / close / update_stop); store.SCHEMA | adaugă + actualizează (închidere, stop) | id | 15 |
| [equity](#equity) | AI | engine.Engine (o dată pe minut) | upsert (ts, mode) | ts, mode | 3 |
| [acoperire](#acoperire) | AI | broker.PaperBroker.hedge | adaugă | — | 7 |
| [intentii](#intentii) | AI | exchange.Exchange.place_orders (doar bani reali) | upsert | id | 9 |
| [inregistrari](#inregistrari) | AI | engine.Engine (la fiecare bară, toate piețele) | upsert; păstrare 120 de zile | ts, symbol | 8 |
| [funding](#funding) | AI | engine.Engine (istoricul de funding Kraken) | upsert | symbol, ts | 3 |
| [candles](#candles) | AI | store.Store.save_candles (engine) | upsert | symbol, ts | 7 |
| [candles_1m](#candles_1m) | AI | neuronal (rețeaua pe minut) | upsert; păstrare 45 de zile | symbol, ts | 7 |
| [spread_istoric](#spread_istoric) | AI | cost (profilul de spread Kraken analytics) | upsert | symbol, ts | 5 |
| [log](#log) | toate | store.Store.log | adaugă | — | 3 |
| [predictions](#predictions) | AI | brain.Brain (la fiecare bară); evaluare engine/brain | adaugă + actualizează (evaluare); păstrare 60 de zile | id | 11 |
| [jurnal_ai](#jurnal_ai) | AI | meta.MetaModel (la fiecare bară) | upsert + actualizează (evaluare) | ts, symbol | 22 |
| [jurnal_ai_tranzactii](#jurnal_ai_tranzactii) | AI | brain (explicația fiecărei tranzacții închise) | upsert | trade_id | 20 |
| [ponderi_decizie](#ponderi_decizie) | AI | brain (la fiecare bară) | upsert; păstrare 60 de zile | ts | 5 |
| [retea_invatare](#retea_invatare) | AI | brain (alegerea pieței de învățare) | upsert | ts, latura, sursa | 7 |
| [models](#models) | AI | brain.Brain (antrenarea creierului) | adaugă | version | 9 |
| [neuronal_istoric](#neuronal_istoric) | AI | neuronal (rețeaua pe oră) | upsert | ts | 10 |
| [neuronal_istoric_1m](#neuronal_istoric_1m) | AI | neuronal (rețeaua pe minut) | upsert | ts | 10 |
| [neuronal_pred](#neuronal_pred) | AI | neuronal (rețeaua pe oră) | upsert + actualizează (realizat) | ts, symbol | 4 |
| [neuronal_pred_1m](#neuronal_pred_1m) | AI | neuronal (rețeaua pe minut) | upsert + actualizează | ts, symbol | 4 |
| [daily](#daily) | AI | istoric15.LongMemory (Yahoo, 15 ani) | upsert | ticker, d | 7 |
| [macro](#macro) | AI | istoric15.LongMemory (Fed FRED sau Yahoo) | upsert; o serie se rescrie întreagă | serie, d | 3 |
| [macro_sursa](#macro_sursa) | AI | istoric15.LongMemory | upsert | serie | 2 |
| [studiu_piete](#studiu_piete) | AI | universe.StudyUniverse | upsert + actualizează | symbol | 6 |
| [candles_studiu](#candles_studiu) | AI | universe.StudyUniverse | upsert; păstrare 400 de zile | symbol, ts | 3 |
| [news](#news) | STIRI | news.NewsEngine | upsert + actualizează (migrări) | id | 11 |
| [reactions](#reactions) | STIRI | news.NewsEngine (după 1, 24, 168 h) | upsert | news_id, symbol | 8 |
| [stiri_vazute](#stiri_vazute) | STIRI | news.NewsEngine | upsert | id, sursa | 8 |
| [surse_stiri](#surse_stiri) | STIRI | news.NewsEngine | upsert | cheie | 12 |
| [migrari](#migrari) | STIRI | news.NewsEngine (o singură dată) | upsert | nume | 2 |
| [beculete](#beculete) | RADAR | panou (la fiecare bară) | adaugă (OR IGNORE); păstrare 120 de zile | ts, symbol | 8 |
| [lab_strategii](#lab_strategii) | LAB | laborator.Laborator | upsert + actualizează (activ) | id | 6 |
| [lab_tranzactii](#lab_tranzactii) | LAB | laborator.Laborator._close | adaugă | — | 8 |
| [lab_mijloc](#lab_mijloc) | LAB | laborator.Laborator (umbra la mijloc) | adaugă | — | 9 |
| [lab_capital](#lab_capital) | LAB | laborator.Laborator | upsert + actualizează | strategie, zi | 3 |
| [lab_baza](#lab_baza) | LAB | laborator.Laborator (D4) | upsert; păstrare 30 de zile | ts, symbol | 4 |
| [lab_incercari](#lab_incercari) | LAB | validare (registrul încercărilor) | upsert | id | 12 |
| [lab_scenarii](#lab_scenarii) | LAB | experiment_scenarii (M3) | upsert | ts, symbol, h | 9 |
| [lab_scenarii_decizie](#lab_scenarii_decizie) | LAB | experiment_scenarii (M3) | upsert | ts, symbol | 15 |
| [studiu_pozitii](#studiu_pozitii) | LAB | laborator.Laborator (pozițiile de studiu) | adaugă | — | 23 |
| [lab_univers](#lab_univers) | LAB | validare_oportunitati.salveaza_univers | adaugă (OR IGNORE) | ts, univ | 3 |
| [lab_examen2](#lab_examen2) | LAB | validare_examen.pas (din laborator._examen_pas, o dată pe bară) | upsert (INSERT OR REPLACE) | trial_id | 11 |
| [lab_examen2_sigiliu](#lab_examen2_sigiliu) | LAB | validare_examen.pas | append-only (INSERT OR IGNORE) | trial_id | 10 |
| [comp_trials](#comp_trials) | LAB | validare_companie.pas (din laborator._k3_pas, o dată pe bară) | append-only (INSERT OR IGNORE) | trial_id | 15 |
| [comp_trial_evaluari](#comp_trial_evaluari) | LAB | validare_companie.pas | append-only (INSERT OR IGNORE) | trial_id, zi | 12 |
| [comp_audit](#comp_audit) | LAB | validare_companie.pas | append-only (INSERT OR IGNORE) | zi | 8 |
| [comp_trial_dezvoltare](#comp_trial_dezvoltare) | LAB | validare_companie.pas (k3-2) | append-only (INSERT OR IGNORE) | trial_id | 9 |
| [comp_trial_sigiliu](#comp_trial_sigiliu) | LAB | validare_companie.pas (k3-2) | append-only (INSERT OR IGNORE) | trial_id | 10 |
| [reg_incercari](#reg_incercari) | LAB | laborator._m9_pas (validare_registru.sincron) | append-only (INSERT OR IGNORE) | id | 10 |
| [reg_audit](#reg_audit) | LAB | laborator._m9_pas (validare_registru.sincron) | append-only (INSERT OR IGNORE) | zi | 7 |
| [lab_levier](#lab_levier) | LAB | laborator._step_oglinda (experiment_levier.inregistreaza) | append-only | strategie, ts, symbol, latura | 9 |
| [levier_umbra](#levier_umbra) | AI | levier (rețeaua de levier M12, în umbră) | adaugă (OR IGNORE) + actualizează (rezultat) | ts, symbol, latura | 9 |
| [levier_istoric](#levier_istoric) | AI | levier (rețeaua de levier M12) | upsert | ts | 12 |
| [comp_instrumente](#comp_instrumente) | COMPANIE | company.orchestration (în umbră) | adaugă (OR IGNORE) | symbol | 4 |
| [comp_puls](#comp_puls) | COMPANIE | company.orchestration | adaugă (OR IGNORE) | ts, desk | 9 |
| [comp_oportunitati](#comp_oportunitati) | COMPANIE | company.orchestration | adaugă (OR IGNORE) + actualizează (realizat_pb) | ts, desk, symbol, sens | 16 |
| [comp_portofoliu](#comp_portofoliu) | COMPANIE | company.orchestration (CIO + CRO) | adaugă (OR IGNORE) + actualizează (realizat_pb) | ts, symbol, sens | 8 |
| [comp_cicluri](#comp_cicluri) | COMPANIE | company.orchestration (COO; evaluarea CFO/Audit) | adaugă (OR IGNORE) + actualizează (evaluare) | ts | 15 |
| [comp_manifest](#comp_manifest) | COMPANIE (K3, [LAB]) | company.orchestration._bara | adaugă (OR IGNORE) | ts, symbol | 7 |
| [comp_maturizare](#comp_maturizare) | COMPANIE (K3, [LAB]) | company.orchestration._evalueaza | adaugă + actualizează până la starea finală | ts | 11 |
| [comp_candidati](#comp_candidati) | COMPANIE (K1, [AI]) | company.orchestration.ciclu_v2 (specialistul generația 2) | adaugă (OR IGNORE) + actualizează (realizat_pb) | ts, model, desk, symbol, sens | 16 |
| [comp_candidati_portofoliu](#comp_candidati_portofoliu) | COMPANIE (K1, [AI]) | company.orchestration.ciclu_v2 (CIO + CRO) | adaugă (OR IGNORE) + actualizează (realizat_pb) | ts, model, symbol, sens | 9 |
| [comp_candidati_cicluri](#comp_candidati_cicluri) | COMPANIE (K1, [AI]) | company.orchestration.ciclu_v2 (evaluarea: _evalueaza_v2) | adaugă (OR IGNORE) + actualizează (evaluare) | ts, model | 18 |
| [comp_registru](#comp_registru) | CONT (K2, CFO al companiei) | company.finance.inregistreaza (din company.orchestration.ciclu) | append-only (declanșatoare SQLite) | ts, model, symbol, sens, tip | 12 |
| [comp_risc](#comp_risc) | CONT (K2, CRO al companiei) | company.risk_control.scrie_risc (din company.orchestration._bara) | adaugă (OR IGNORE) | ts | 19 |
| [comp_registru_candidati](#comp_registru_candidati) | CONT (P1, CFO al companiei) | company.finance.inregistreaza_candidat (din company.orchestration.ciclu_v2, la fiecare bară) | append-only (declanșatoare SQLite) | ts, model, symbol, sens, tip | 13 |
| [comp_verdicte_risc](#comp_verdicte_risc) | CONT (P1, CRO al companiei) | company.risk_control.scrie_verdict (din company.orchestration._bara și _bara_v2) | append-only (declanșatoare SQLite) | ts, model | 17 |
| [acad_roluri](#acad_roluri) | LAB (K3, Academia) | company.academy.migreaza | adaugă (OR IGNORE) | analyst_id | 6 |
| [acad_bare](#acad_bare) | LAB (K3, Academia) | company.academy.Academie (pasul barei) | adaugă (OR IGNORE) | ts | 10 |
| [acad_prognoze](#acad_prognoze) | LAB (K3, Academia) | company.academy.Academie | adaugă (OR IGNORE) | ts, analyst_id, model, h, symbol, sens, mediu | 14 |
| [acad_scor](#acad_scor) | LAB (K3, Academia) | company.academy.Academie (scorul la maturizare) | upsert (INSERT OR REPLACE, rev + 1) | analyst_id, model, h, ts | 11 |
| [acad_modele](#acad_modele) | LAB (K3, Academia) | company.academy.Academie (reantrenarea) | adaugă (OR IGNORE) | analyst_id, model, h, antrenat_ts | 8 |
| [acad_trials](#acad_trials) | LAB (K3, Academia) | company.academy.Academie (încercările) | adaugă (OR IGNORE) + actualizează (decizia) | trial_id | 18 |
| [acad_stare](#acad_stare) | LAB (K3, Academia) | company.academy.Academie | upsert (ON CONFLICT) + actualizează | analyst_id | 12 |
| [acad_evenimente](#acad_evenimente) | LAB (K3, Academia) | company.academy.Academie | adaugă | id | 6 |
| [acad_puls](#acad_puls) | LAB (K3, Academia) | company.academy | upsert (INSERT OR REPLACE) | cheie | 3 |
| [acad_etichete](#acad_etichete) | LAB (K3, Academia) | company.academy.migreaza / scorul | upsert | ts, h | 4 |
| [acad_emiteri](#acad_emiteri) | LAB (K3, Academia) | company.academy (emiterea prognozelor) | adaugă (OR IGNORE) | ts, h | 4 |
| [acad_scor_0](#acad_scor_0) | LAB (K3, Academia) | company.academy (prima închidere a barei) | adaugă (OR IGNORE) | analyst_id, model, h, ts | 7 |
| [acad_decizii](#acad_decizii) | LAB (K3, Academia) | company.coordinator (coordonatorul de birou) | adaugă (OR IGNORE) + actualizează (rezultatul) | ts, desk, model, h | 22 |
| [acad_decizii_fara](#acad_decizii_fara) | LAB (K3, Academia) | company.coordinator (controlul fără rol) | adaugă (OR IGNORE) + actualizează (net_pb) | ts, desk, model, rol | 8 |
| [acad_coord_x](#acad_coord_x) | LAB (K3, Academia) | company.coordinator | adaugă (OR IGNORE) | ts, desk, symbol | 9 |
| [acad_experimente](#acad_experimente) | LAB (K3, Academia) | company.coordinator | adaugă (OR IGNORE) + actualizează (rezultatul) | id | 8 |

### jurnal_contabil

Registrul contabil: un rând pentru fiecare mișcare de numerar. Σ suma_usd pe mod = numerarul.

Scrie: contabilitate.RegistruContabil (apelat din broker.PaperBroker). Regim: append-only (declanșatoare SQLite). Cheie: id. Culoar: CONT.

| coloană | unitate | ce este |
|---|---|---|
| `id` | nr | numărul rândului (crescător) |
| `ts` | ms | momentul mișcării |
| `mod` | text | simulare / real |
| `simbol` | simbol | piața (NULL la capital_initial, resetare) |
| `tip` | text | capital_initial, comision_intrare, comision_iesire, pnl_realizat, finantare, acoperire_pnl, acoperire_comision, acoperire_finantare, resetare, diferenta_neexplicata |
| `suma_usd` | USD | cu semn: + intră în numerar, − iese |
| `trade_id` | nr | trades.id (NULL la acoperire și capital) |
| `nota` | text | explicație (reconstituire, corectură) |

Notă: O corectură se scrie ca rând nou, niciodată UPDATE/DELETE.

### reconciliere

Reconcilierea pe bară: 10.000 + Σ registru față de numerarul brokerului.

Scrie: contabilitate.RegistruContabil.reconciliaza (o dată pe bară). Regim: adaugă. Cheie: —. Culoar: CONT.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara (începutul ei) |
| `mod` | text | simulare / real |
| `sold_registru` | USD | Σ jurnal_contabil.suma_usd pe mod |
| `numerar` | USD | numerarul brokerului |
| `abatere` | USD | numerar − sold_registru (toleranța 0,01) |
| `inregistrari` | nr | rânduri în registru |
| `ok` | 0/1 | 1 = abatere ≤ 0,01 USD |

### reper_zi

N2: fotografia reperului zilei (`capital_inceput_zi`): ora, numerarul, ultimul rând din registru inclus în numerar și evaluarea fiecărei poziții și a acoperirii BTC la prețurile folosite de motor. Puntea „Azi” (istoric._punte) pornește de aici și se închide la cent.

Scrie: contabilitate_reper.fotografiaza (din Engine._risk_gate, la fixarea referinței zilei). Regim: append-only (declanșatoare SQLite). Cheie: id. Culoar: CONT.

| coloană | unitate | ce este |
|---|---|---|
| `id` | nr | numărul rândului (crescător) |
| `zi` | zi | ziua UTC a referinței |
| `ts` | ms | momentul în care motorul a fixat referința |
| `mod` | text | simulare (pe real nu se scrie) |
| `capital` | USD | referința zilei = numerar + evaluare_pozitii + evaluare_acoperiri (rotunjit la cent) |
| `numerar` | USD | numerarul brokerului la reper (= 10.000 + Σ jurnal_contabil până la jurnal_id_max) |
| `evaluare_pozitii` | USD | Σ latura × unități × (preț de marcaj − intrare); fără preț = la intrare (0) |
| `evaluare_acoperiri` | USD | Σ unități × (preț de marcaj − intrare) pe acoperirea BTC |
| `jurnal_id_max` | nr | jurnal_contabil.id maxim inclus în numerar; puntea adună rândurile cu id mai mare |
| `pozitii` | json | [{tip: pozitie / acoperire, symbol, trade_id, side, size / units, entry, pret, sursa_pret, evaluare_usd}] |
| `motiv` | text | zi_noua |

Notă: Un rând pe zi (la prima verificare de risc a zilei UTC). După „Repornește simularea” referința se schimbă, iar puntea ignoră fotografia cu alt capital (cade pe metoda veche, cu nota ei).

### executii

Fiecare execuție (intrare, adăugare, ieșire, acoperire) cu mijlocul cotației din acel moment.

Scrie: contabilitate.RegistruContabil.executie (din broker._executie). Regim: append-only (declanșatoare SQLite). Cheie: —. Culoar: CONT.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | momentul execuției |
| `mod` | text | simulare / real |
| `simbol` | simbol | piața |
| `trade_id` | nr | trades.id (NULL la acoperire) |
| `faza` | text | intrare / adaugare / iesire / acoperire |
| `sens` | ±1 | +1 cumpărare, −1 vânzare |
| `cantitate` | unități | cantitatea executată |
| `pret_ref` | preț | ultimul preț (referința) |
| `mijloc` | preț | (bid + ask) / 2 folosit la execuție |
| `sursa_mijloc` | text | cotatie = bid/ask real; ref = lipsă cotație, mijloc = pret_ref (înainte de 9.12 17:57) |
| `pret_executie` | preț | prețul plătit / primit |
| `spread` | fracție | (ask − bid) / mijloc |
| `cost_usd` | USD | costul față de mijloc: sens × (pret_executie − mijloc) × cantitate |
| `cost_model_usd` | USD | același cost față de ultimul preț: sens × (pret_executie − pret_ref) × cantitate |

Notă: De la V4 (10.12, 06:03 UTC) simularea execută la mijloc × (1 ± (spread/2 + 3 pb)): cost_usd = costul modelului, mereu ≥ 0, iar cost_model_usd poate fi negativ (ultimul preț în afara cotației: RAY 06:04, −1,57 USD). Înainte, umplerea pornea de la ultimul preț: cost_model_usd era costul modelului, iar cost_usd sărea (7 din 35 sub mijloc).

### controale_test

Testarea controalelor C0–C11: rezultatul ultimei bare din fiecare zi.

Scrie: contabilitate_controale.TesterControale (după fiecare reconciliere). Regim: upsert (zi, control). Cheie: zi, control. Culoar: CONT.

| coloană | unitate | ce este |
|---|---|---|
| `zi` | zi | ziua testului |
| `control` | text | C0…C11 |
| `ts` | ms | momentul testului |
| `nume` | text | numele controlului |
| `populatie` | nr | elemente testate |
| `exceptii` | nr | elemente în abatere |
| `rezultat` | text | eficient / deficiență / deficiență de proiectare / fără populație / dezactivat de Cosmin (demo) / netestat |
| `detalii` | json | {detalii: [...], cifra: {...}} |

### performanta

A8: măsurătorile pe stație, la 10 minute: cât stau stopurile neverificate, durata pașilor buclei, latența deciziei după închiderea barei, CPU/RAM, mărimea bazei. Citit de C12.

Scrie: contabilitate_performanta.Cronometru (bucla principală, din `Engine.run`). Regim: upsert (INSERT OR IGNORE; o fereastră nu se rescrie). Cheie: fereastra, pas. Culoar: CONT.

| coloană | unitate | ce este |
|---|---|---|
| `fereastra` | ms | începutul ferestrei de 10 minute (UTC) |
| `pas` | text | bucla / stopuri / tick / bara / bara_pana_la_decizie / decizie_dupa_inchidere / tranzactionare / stiri / stiri_rapide / reactii / proces; din 10.12 (A8 pasul 3) și etapele barei: lumanari (în firul lor), trasaturi / voci / laborator; `bara` fără descărcarea lumânărilor |
| `n` | nr | măsurători în fereastră |
| `erori` | nr | pași încheiați cu excepție (ex. tick eșuat: Kraken 503) |
| `p50_ms` | nr | mediana duratei, milisecunde (exactă pe fereastră) |
| `p95_ms` | nr | percentila 95, milisecunde |
| `p99_ms` | nr | percentila 99, milisecunde |
| `max_ms` | nr | maximul, milisecunde |
| `total_ms` | nr | suma duratelor, milisecunde |
| `hist` | json | histogramă logaritmică {treaptă: număr}, 4 trepte pe dublare (±9%), de unit pe zile |
| `detalii` | json | „stopuri”: {goluri: [{de_la, pana_la (s), s, pozitii, cauza, pasi_s, tick_esuate, neexplicat_s}], prag_s}; „proces”: {cpu_pct, nuclee, ram_mb, fire, db_mb, wal_mb} |
| `scris_la` | ms | momentul scrierii |

Notă: Timpul ferestrei e în ms, dar `de_la` / `pana_la` din golurile din `detalii` sunt în SECUNDE (ceasul procesului).

### trades

Tranzacțiile contului (simulare sau real): una pe poziție.

Scrie: broker.PaperBroker (open / close / update_stop); store.SCHEMA. Regim: adaugă + actualizează (închidere, stop). Cheie: id. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `id` | nr | numărul tranzacției |
| `symbol` | simbol | piața |
| `side` | text | long / short (text!) |
| `size` | unități | cantitatea |
| `leverage` | nr | levierul declarat |
| `entry_ts` | ms | intrarea |
| `entry` | preț | prețul de intrare (cu spread și alunecare) |
| `stop` | preț | stopul curent |
| `target` | preț | ținta (de obicei NULL) |
| `exit_ts` | ms | ieșirea (NULL = deschisă) |
| `exit` | preț | prețul de ieșire |
| `pnl` | USD | P&L la închidere, FĂRĂ comisionul de intrare și fără funding (netul: jurnal_contabil) |
| `reason` | text | stop-loss / timp expirat / stop de protecție a profitului / … |
| `mode` | text | simulare / real |
| `why` | text | motivul intrării ([învățare] / peste prag, E_net, voci) |

Notă: Netul pe tranzacție = Σ jurnal_contabil.suma_usd WHERE trade_id = id.

### equity

Capitalul contului (numerar + nerealizat) în timp.

Scrie: engine.Engine (o dată pe minut). Regim: upsert (ts, mode). Cheie: ts, mode. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | s | momentul (SECUNDE, nu ms) |
| `mode` | text | simulare / real |
| `equity` | USD | capitalul marcat la piață |

Notă: ts e în secunde: la comparația cu ms se împarte la 1000.

### acoperire

Operațiile de acoperire BTC (beta × expunere).

Scrie: broker.PaperBroker.hedge. Regim: adaugă. Cheie: —. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | momentul |
| `symbol` | simbol | BTC/USD:USD |
| `delta` | unități | schimbarea poziției, cu semn |
| `price` | preț | prețul de execuție |
| `pnl` | USD | P&L realizat de schimbare (rotunjit la cenți) |
| `fee` | USD | comisionul (rotunjit la cenți) |
| `mode` | text | simulare / real |

Notă: Sumele exacte sunt în jurnal_contabil (acoperire_pnl, acoperire_comision).

### intentii

Ordinele trimise pe bursă (bani reali), cu id-ul clientului, ca să nu se trimită de două ori.

Scrie: exchange.Exchange.place_orders (doar bani reali). Regim: upsert. Cheie: id. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | cliOrdId |
| `ts` | ms | trimiterea |
| `symbol` | simbol | piața |
| `side` | text | buy / sell |
| `amount` | unități | cantitatea |
| `type` | text | market / stop |
| `price` | preț | prețul stopului (NULL la market) |
| `status` | text | răspunsul bursei |
| `info` | json | răspunsul complet |

Notă: Gol pe simulare (0 rânduri).

### inregistrari

Fotografia pieței la fiecare bară: preț, mark, spread, funding, interes deschis, volum.

Scrie: engine.Engine (la fiecare bară, toate piețele). Regim: upsert; păstrare 120 de zile. Cheie: ts, symbol. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `last` | preț | ultimul preț |
| `mark` | preț | prețul mark |
| `spread` | fracție | (ask − bid) / mijloc |
| `funding` | fracție | rata relativă de funding pe oră |
| `oi` | unități | interesul deschis |
| `vol24` | USD | volumul pe 24 h în moneda de cotare |

### funding

Istoricul ratelor de funding.

Scrie: engine.Engine (istoricul de funding Kraken). Regim: upsert. Cheie: symbol, ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | piața |
| `ts` | ms | ora de funding |
| `rate` | fracție | rata relativă pe oră (+ = LONG plătește) |

### candles

Barele de 1 h ale piețelor Kraken Futures.

Scrie: store.Store.save_candles (engine). Regim: upsert. Cheie: symbol, ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | piața |
| `ts` | ms | începutul barei |
| `o` | preț | deschidere |
| `h` | preț | maxim |
| `l` | preț | minim |
| `c` | preț | închidere (ultima tranzacție, nu mijlocul) |
| `v` | unități | volumul |

### candles_1m

Bare de 1 minut.

Scrie: neuronal (rețeaua pe minut). Regim: upsert; păstrare 45 de zile. Cheie: symbol, ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | piața |
| `ts` | ms | începutul barei |
| `o` | preț | deschidere |
| `h` | preț | maxim |
| `l` | preț | minim |
| `c` | preț | închidere |
| `v` | unități | volumul |

### spread_istoric

Cotațiile bid/ask orare: baza costului de execuție în studiu și laborator.

Scrie: cost (profilul de spread Kraken analytics). Regim: upsert. Cheie: symbol, ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | piața |
| `ts` | ms | ora |
| `bid` | preț | cea mai bună cerere |
| `ask` | preț | cea mai bună ofertă |
| `spread` | fracție | (ask − bid) / mijloc; > 0,5 = eroare, sărit |

### log

Jurnalul aplicației (ce vede Cosmin în fereastră).

Scrie: store.Store.log. Regim: adaugă. Cheie: —. Culoar: toate.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | s | momentul (SECUNDE) |
| `level` | text | info / warn / error |
| `msg` | text | mesajul |

### predictions

Prezicerea fiecărei voci, pe fiecare piață și bară, apoi rezultatul real.

Scrie: brain.Brain (la fiecare bară); evaluare engine/brain. Regim: adaugă + actualizează (evaluare); păstrare 60 de zile. Cheie: id. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `id` | nr | numărul |
| `ts` | ms | bara prezicerii |
| `symbol` | simbol | piața |
| `voice` | text | vocea (trend, revenire, relatii, stiri, maestri, ml, …, ansamblu_context) |
| `horizon` | bare | orizontul (6) |
| `signal` | -1..1 | semnalul vocii |
| `expected` | fracție | randamentul așteptat pe orizont |
| `price` | preț | prețul la prezicere |
| `realized` | fracție | randamentul realizat pe orizont (NULL până la evaluare) |
| `evaluated` | 0/1 | 1 = evaluată |
| `regime` | nr | regimul pieței (0–3, −1 necunoscut) |

### jurnal_ai

Trăsăturile deciziei pe piață și bară (intrarea meta-modelului) și rezultatul.

Scrie: meta.MetaModel (la fiecare bară). Regim: upsert + actualizează (evaluare). Cheie: ts, symbol. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `semnal` | -1..1 | semnalul final |
| `consens` | nr | câte voci sunt de acord |
| `vol24` | fracție | volatilitatea: abaterea randamentelor orare pe 24 h |
| `atr_pct` | fracție | ATR(14) / preț |
| `spread` | fracție | (ask − bid) / mijloc |
| `clasa_cod` | nr | clasa activului (0 = crypto) |
| `regim` | nr | regimul (0–3) |
| `ora` | nr | ora UTC |
| `trend` | -1..1 | vocea trend |
| `revenire` | -1..1 | vocea revenire |
| `relatii` | -1..1 | vocea relații |
| `stiri` | -1..1 | vocea știri |
| `maestri` | -1..1 | vocea maeștri |
| `ml` | -1..1 | vocea ML |
| `kronos` | -1..1 | vocea Kronos (0 = neinstalat) |
| `istoric` | -1..1 | vocea istoric 15 ani |
| `price` | preț | prețul la bară |
| `horizon` | bare | orizontul |
| `realized` | fracție | randamentul realizat |
| `evaluated` | 0/1 | 1 = evaluată |

### jurnal_ai_tranzactii

De ce a câștigat / pierdut fiecare tranzacție: factor BTC, mișcarea proprie, știri, voci.

Scrie: brain (explicația fiecărei tranzacții închise). Regim: upsert. Cheie: trade_id. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `trade_id` | nr | trades.id |
| `ts` | ms | închiderea |
| `symbol` | simbol | piața |
| `side` | text | long / short |
| `invatare` | 0/1 | 1 = tranzacție de învățare |
| `ore` | ore | durata |
| `miscare_pb` | pb | mișcarea prețului pe latură |
| `sursa` | text | mijloc / executie (de unde e măsurată mișcarea) |
| `btc_pb` | pb | mișcarea BTC în aceeași fereastră |
| `beta` | nr | beta față de BTC (336 h) |
| `factor_pb` | pb | beta × BTC |
| `propriu_pb` | pb | mișcarea − factor |
| `stiri_piata` | nr | știri despre piață în fereastră |
| `stiri_macro` | nr | știri macro în fereastră |
| `stire` | text | cea mai importantă știre |
| `voci_corecte` | text | voci cu latura corectă (listă) |
| `voci_gresite` | text | voci cu latura greșită (listă) |
| `latura_corecta` | 0/1 | 1 = piața a mers pe latură |
| `pnl` | USD | trades.pnl |
| `text` | text | explicația pentru panou |

### ponderi_decizie

Ponderile vocilor folosite la decizia fiecărei bare (ca decizia să se poată reface exact).

Scrie: brain (la fiecare bară). Regim: upsert; păstrare 60 de zile. Cheie: ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `regim` | nr | regimul |
| `ponderi` | json | voce → pondere |
| `jumatate` | 0/1 | 1 = ponderi înjumătățite („în dificultate”) |
| `versiune` | nr | versiunea modelului |

### retea_invatare

Ce piață ar alege rețeaua neuronală față de E_net pentru tranzacția de învățare.

Scrie: brain (alegerea pieței de învățare). Regim: upsert. Cheie: ts, latura, sursa. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `latura` | ±1 | latura |
| `sursa` | text | retea / e_net |
| `symbol` | simbol | piața aleasă |
| `scor` | nr | scorul (prezicerea rețelei sau E_net) |
| `spread` | fracție | spreadul pieței alese |
| `eligibile` | nr | piețe eligibile |

### models

Versiunile modelului ML și validarea lor.

Scrie: brain.Brain (antrenarea creierului). Regim: adaugă. Cheie: version. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `version` | nr | versiunea |
| `ts` | s | antrenarea (SECUNDE) |
| `status` | text | campion / … |
| `auc` | nr | AUC pe validare |
| `sharpe` | nr | Sharpe pe validare |
| `dsr` | nr | Deflated Sharpe Ratio |
| `trials` | nr | încercări numărate |
| `n_rows` | nr | rânduri de antrenare |
| `note` | text | rezumatul pe voci |

### neuronal_istoric

Antrenarea rețelei neuronale orare și calitatea ei live.

Scrie: neuronal (rețeaua pe oră). Regim: upsert. Cheie: ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `neuroni` | nr | neuroni |
| `incercari` | nr | încercări |
| `acceptat` | 0/1 | 1 = folosită |
| `ic_validare` | nr | IC (Spearman) pe validare |
| `ic_live_24h` | nr | IC pe prezicerile verificate din 24 h |
| `n_live_24h` | nr | preziceri verificate în 24 h |
| `directie_live_24h` | fracție | direcția nimerită |
| `randuri` | nr | rânduri de antrenare |
| `secunde` | nr | durata antrenării, secunde |

### neuronal_istoric_1m

Ca neuronal_istoric, pentru rețeaua pe bare de 1 minut.

Scrie: neuronal (rețeaua pe minut). Regim: upsert. Cheie: ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | momentul |
| `neuroni` | nr | neuroni |
| `incercari` | nr | încercări |
| `acceptat` | 0/1 | 1 = folosită |
| `ic_validare` | nr | IC pe validare |
| `ic_live_24h` | nr | IC live 24 h |
| `n_live_24h` | nr | preziceri verificate |
| `directie_live_24h` | fracție | direcția nimerită |
| `randuri` | nr | rânduri |
| `secunde` | nr | durata, secunde |

### neuronal_pred

Prezicerile rețelei orare și eticheta reală (aceeași scară ca la antrenare).

Scrie: neuronal (rețeaua pe oră). Regim: upsert + actualizează (realizat). Cheie: ts, symbol. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `pred` | nr | prezicerea (randament normalizat) |
| `realizat` | nr | eticheta reală, după orizont |

### neuronal_pred_1m

Prezicerile rețelei pe minut.

Scrie: neuronal (rețeaua pe minut). Regim: upsert + actualizează. Cheie: ts, symbol. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | momentul |
| `symbol` | simbol | piața |
| `pred` | nr | prezicerea |
| `realizat` | nr | eticheta reală |

### daily

Bare zilnice pe 15 ani (memoria lungă).

Scrie: istoric15.LongMemory (Yahoo, 15 ani). Regim: upsert. Cheie: ticker, d. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ticker` | simbol | tickerul Yahoo (BTC-USD, ^VIX, …) |
| `d` | zi | ziua |
| `o` | preț | deschidere |
| `h` | preț | maxim |
| `l` | preț | minim |
| `c` | preț | închidere |
| `v` | unități | volumul |

Notă: Rar, o / h / l = 0 când sursa dă doar închiderea (3 rânduri pe 10.12): filtrați o > 0 la intervale.

### macro

Serii macro zilnice (dolar, dobânzi, …).

Scrie: istoric15.LongMemory (Fed FRED sau Yahoo). Regim: upsert; o serie se rescrie întreagă. Cheie: serie, d. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `serie` | text | id-ul seriei (ex. DTWEXBGS) |
| `d` | zi | ziua |
| `val` | nr | valoarea, în unitatea seriei |

### macro_sursa

De unde vine fiecare serie macro.

Scrie: istoric15.LongMemory. Regim: upsert. Cheie: serie. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `serie` | text | id-ul seriei |
| `sursa` | text | fed / yahoo |

### studiu_piete

Piețele de studiu din afara Kraken (Yahoo).

Scrie: universe.StudyUniverse. Regim: upsert + actualizează. Cheie: symbol. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | tickerul |
| `sursa` | text | yahoo / … |
| `nume` | text | numele afișat |
| `adaugat` | s | adăugarea (SECUNDE) |
| `ultima` | ms | ultima bară descărcată |
| `eroare` | text | ultima eroare (NULL = merge) |

### candles_studiu

Închiderile orare ale piețelor de studiu.

Scrie: universe.StudyUniverse. Regim: upsert; păstrare 400 de zile. Cheie: symbol, ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | tickerul |
| `ts` | ms | bara |
| `c` | preț | închiderea |

### news

Știrile legate de piețe, cu ora la care puteau fi folosite (fără viitor: avail_ts ≥ ts).

Scrie: news.NewsEngine. Regim: upsert + actualizează (migrări). Cheie: id. Culoar: STIRI.

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | hash-ul știrii |
| `ts` | ms | ora publicării |
| `title` | text | titlul |
| `source` | text | sursa |
| `url` | text | adresa |
| `symbols` | text | piețele legate, cu virgulă (MACRO = macro) |
| `sentiment` | -1..1 | tonul |
| `category` | text | categoria |
| `importance` | fracție | importanța 0–1 |
| `avail_ts` | ms | ora de la care știrea poate intra într-o decizie |
| `received_ts` | ms | ora primirii |

### reactions

Reacția pieței după fiecare știre (pentru vocea știri).

Scrie: news.NewsEngine (după 1, 24, 168 h). Regim: upsert. Cheie: news_id, symbol. Culoar: STIRI.

| coloană | unitate | ce este |
|---|---|---|
| `news_id` | text | news.id |
| `symbol` | simbol | piața |
| `category` | text | categoria știrii |
| `sent_sign` | ±1 | semnul tonului |
| `asset_class` | text | crypto / actiuni / traditional |
| `r1` | fracție | randamentul după 1 h |
| `r24` | fracție | după 24 h |
| `r168` | fracție | după 168 h |

### stiri_vazute

Fiecare titlu citit din fluxuri, legat sau nu de o piață (rata de legare).

Scrie: news.NewsEngine. Regim: upsert. Cheie: id, sursa. Culoar: STIRI.

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | hash-ul |
| `sursa` | text | fluxul |
| `ts` | ms | ora publicării |
| `first_seen` | ms | prima observare |
| `titlu` | text | titlul |
| `simboluri` | text | piețele legate |
| `legata` | 0/1 | 1 = legată de cel puțin o piață |
| `rezumat` | text | rezumatul din flux |

### surse_stiri

Starea fiecărei surse de știri pe calculatorul lui Cosmin.

Scrie: news.NewsEngine. Regim: upsert. Cheie: cheie. Culoar: STIRI.

| coloană | unitate | ce este |
|---|---|---|
| `cheie` | text | cheia sursei |
| `sursa` | text | numele |
| `url` | text | fluxul |
| `cereri` | nr | cereri |
| `reusite` | nr | reușite |
| `ultima_incercare` | ms | ultima cerere |
| `ultima_reusita` | ms | ultima reușită |
| `http` | nr | codul HTTP |
| `eroare` | text | ultima eroare |
| `itemi` | nr | titluri în ultimul răspuns |
| `cea_mai_noua_pub` | ms | cea mai nouă publicare |
| `ms` | nr | durata cererii, milisecunde |

### migrari

Migrările de date făcute deja.

Scrie: news.NewsEngine (o singură dată). Regim: upsert. Cheie: nume. Culoar: STIRI.

| coloană | unitate | ce este |
|---|---|---|
| `nume` | text | numele migrării |
| `ts` | ms | momentul |

### beculete

Beculețele radarului pe piață și bară.

Scrie: panou (la fiecare bară). Regim: adaugă (OR IGNORE); păstrare 120 de zile. Cheie: ts, symbol. Culoar: RADAR.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `semnal` | -1..1 | semnalul |
| `verzi` | nr | beculețe verzi |
| `rosii` | nr | beculețe roșii |
| `lumini` | json | voce → −1 / 0 / 1 |
| `pret` | preț | prețul |
| `spread` | fracție | spreadul |

### lab_strategii

Strategiile laboratorului.

Scrie: laborator.Laborator. Regim: upsert + actualizează (activ). Cheie: id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | id-ul |
| `nume` | text | numele |
| `params` | json | parametrii |
| `adaugat` | s | adăugarea (SECUNDE) |
| `activ` | 0/1 | 1 = rulează |
| `sursa` | text | productie / idee / experiment D1…D10, M8, U3 / fosta |

### lab_tranzactii

Tranzacțiile închise ale fiecărei strategii (capital virtual 10.000).

Scrie: laborator.Laborator._close. Regim: adaugă. Cheie: —. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `strategie` | text | lab_strategii.id |
| `symbol` | simbol | piața |
| `side` | ±1 | latura (număr!) |
| `t0` | ms | intrarea |
| `t1` | ms | ieșirea |
| `ret` | fracție | pnl / noțional |
| `pnl` | USD | P&L FĂRĂ comisionul de intrare (V1; netul corect: contabilitate_lab) |
| `motiv` | text | stop / timp / rebalansare / … |

### lab_mijloc

Aceeași tranzacție cu umplerea la mijlocul cotației.

Scrie: laborator.Laborator (umbra la mijloc). Regim: adaugă. Cheie: —. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `strategie` | text | lab_strategii.id |
| `symbol` | simbol | piața |
| `side` | ±1 | latura |
| `t0` | ms | intrarea |
| `t1` | ms | ieșirea |
| `notional` | USD | noționalul de intrare |
| `pnl` | USD | P&L cu umplerea laboratorului |
| `pnl_mijloc` | USD | P&L cu umplerea la mijloc |
| `motiv` | text | motivul ieșirii |

### lab_capital

Capitalul fiecărei strategii pe zi.

Scrie: laborator.Laborator. Regim: upsert + actualizează. Cheie: strategie, zi. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `strategie` | text | lab_strategii.id |
| `zi` | zi | ziua |
| `equity` | USD | capitalul virtual |

### lab_baza

Baza perp – index spot la fiecare bară.

Scrie: laborator.Laborator (D4). Regim: upsert; păstrare 30 de zile. Cheie: ts, symbol. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `perp` | preț | perpetualul la mijloc |
| `idx` | preț | indexul spot Kraken |

### lab_incercari

Registrul tuturor încercărilor (numărul lor intră în Deflated Sharpe).

Scrie: validare (registrul încercărilor). Regim: upsert. Cheie: id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | id-ul |
| `ts` | s | înregistrarea (SECUNDE) |
| `culoar` | text | AI / STIRI / RADAR / CONT / LAB |
| `experiment` | text | D1–D10 / idee / … |
| `nume` | text | numele |
| `set_date` | text | setul de date |
| `metrica` | text | metrica |
| `valoare` | nr | valoarea, în unitatea metricii |
| `n` | nr | observații |
| `sharpe_zi` | nr | Sharpe zilnic |
| `zile` | nr | zile |
| `verdict` | text | activ / exploratoriu / slabă / nu trece Holm / retrasă / … |

### lab_scenarii

Rezultatul brut și net pe piață, bară și orizont, la mijlocul cotației.

Scrie: experiment_scenarii (M3). Regim: upsert. Cheie: ts, symbol, h. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara de intrare |
| `symbol` | simbol | piața |
| `h` | bare | orizontul |
| `sp0` | fracție | spreadul la intrare |
| `sp1` | fracție | spreadul la ieșire |
| `fund_pb` | pb | fundingul |
| `brut_pb` | pb | mișcarea mijlocului |
| `net_long_pb` | pb | netul LONG după cost |
| `net_short_pb` | pb | netul SHORT după cost |

### lab_scenarii_decizie

Vocile și decizia reală la fiecare bară, pentru scenarii.

Scrie: experiment_scenarii (M3). Regim: upsert. Cheie: ts, symbol. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `mid0` | preț | mijlocul la bară |
| `ansamblu` | -1..1 | semnalul ansamblului |
| `rang` | nr | rangul AI |
| `retea` | nr | rețeaua |
| `trend` | -1..1 | trend |
| `revenire` | -1..1 | revenire |
| `relatii` | -1..1 | relații |
| `stiri` | -1..1 | știri |
| `maestri` | -1..1 | maeștri |
| `ml` | -1..1 | ML |
| `istoric` | -1..1 | istoric |
| `exec_latura` | ±1 | latura executată (0 = nimic) |
| `exec_invatare` | 0/1 | 1 = tranzacție de învățare |

### studiu_pozitii

Pozițiile de studiu (toate piețele, fără bani): rezultatul și trăsăturile de la intrare.

Scrie: laborator.Laborator (pozițiile de studiu). Regim: adaugă. Cheie: —. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | piața |
| `side` | ±1 | latura |
| `t0` | ms | intrarea |
| `t1` | ms | ieșirea |
| `ret` | fracție | randamentul net (umplere ± spread/2 + alunecare, 2 comisioane) |
| `motiv` | text | stop / timp |
| `semnal` | -1..1 | semnalul |
| `consens` | nr | consensul |
| `vol24` | fracție | volatilitatea 24 h |
| `atr_pct` | fracție | ATR / preț |
| `spread` | fracție | spreadul |
| `clasa` | text | crypto / actiuni / traditional |
| `regim` | nr | regimul |
| `ora` | nr | ora UTC |
| `miscare` | fracție | mișcarea așteptată |
| `trend` | -1..1 | trend |
| `revenire` | -1..1 | revenire |
| `relatii` | -1..1 | relații |
| `stiri` | -1..1 | știri |
| `maestri` | -1..1 | maeștri |
| `ml` | -1..1 | ML |
| `kronos` | -1..1 | Kronos |
| `istoric` | -1..1 | istoric |

Notă: Piețele cu spread > 5% (CHF, GBP pe 10.12) au ret mediu −12%: 6% din poziții, 36% din Σ ret.

### lab_univers

Universul din care un braț putea alege la fiecare bară (comparația cu aleatorul de pe aceeași bară).

Scrie: validare_oportunitati.salveaza_univers. Regim: adaugă (OR IGNORE). Cheie: ts, univ. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `univ` | text | lichid / d2 / 1m |
| `simboluri` | json | lista piețelor |

### lab_examen2

A3: examenul 2 al academiei pe fiecare încercare activă: martorul rolului cu interval pereche pe blocuri de zile și Holm, martorii separați (selecție, direcție, intrare), costurile adverse 1,5× / 2×, starea ferestrei sigilate.

Scrie: validare_examen.pas (din laborator._examen_pas, o dată pe bară). Regim: upsert (INSERT OR REPLACE). Cheie: trial_id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | încercarea (acad_trials) |
| `analyst_id` | text | analistul |
| `model` | text | modelul candidat |
| `rol` | text | rolul |
| `versiune` | text | examen-2 |
| `amprenta` | text | amprenta regulilor înghețate |
| `calculat_la` | ms | momentul calculului |
| `pana_la` | ms | datele citite până la |
| `zile_dezvoltare` | nr | zile cu bare complete în dezvoltare (din 14) |
| `verdict` | text | verdictul examenului 2 |
| `rezultat` | json | cifrele examenului |

### lab_examen2_sigiliu

A3: singura consultare a ferestrei finale sigilate a unei încercări (după ce dezvoltarea a trecut); nu se recalculează.

Scrie: validare_examen.pas. Regim: append-only (INSERT OR IGNORE). Cheie: trial_id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | încercarea |
| `analyst_id` | text | analistul |
| `model` | text | modelul |
| `versiune` | text | examen-2 |
| `amprenta` | text | amprenta regulilor |
| `consultat_la` | ms | momentul consultării |
| `de_la` | ms | începutul ferestrei sigilate |
| `pana_la` | ms | sfârșitul ferestrei sigilate |
| `verdict` | text | promovabil_examen2 / respins_la_sigiliu |
| `rezultat` | json | cifrele ferestrei sigilate |

### comp_trials

K3: registrul încercărilor companiei (ResearchTrial): fiecare model × birou × orizont × codul modelului × configurația, cu ipoteza, hiperparametrii, amprentele și părintele (versiunea anterioară).

Scrie: validare_companie.pas (din laborator._k3_pas, o dată pe bară). Regim: append-only (INSERT OR IGNORE). Cheie: trial_id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | identitatea încercării (amprentă) |
| `parent_trial` | text | încercarea anterioară a aceluiași model × birou × orizont |
| `model` | text | modelul (specialist-ridge-v1, specialist-v2-h…) |
| `desk` | text | biroul |
| `h` | nr | orizontul în ore |
| `rol` | text | campion / candidat |
| `ipoteza` | text | ipoteza încercării |
| `hiperparametri` | json | hiperparametrii și intervalele (antrenare, validare, test) |
| `cod_sha` | text | amprenta codului modelului |
| `config_sha` | text | amprenta configurației |
| `date_def` | text | definiția etichetelor |
| `reguli` | text | amprenta regulilor k3 la înregistrare |
| `seed` | nr | seed-ul încercării |
| `de_la` | ms | prima bară cu idei evaluate |
| `inregistrat_la` | ms | momentul înregistrării |

### comp_trial_evaluari

K3: fotografia zilnică a fiecărei încercări: cifrele pe birou față de martorul aleator, martorul simplu, cash și campion, cu p Holm pe tot registrul, și verdictul (nu se rescrie).

Scrie: validare_companie.pas. Regim: append-only (INSERT OR IGNORE). Cheie: trial_id, zi. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | încercarea |
| `zi` | text | ziua UTC a fotografiei |
| `calculat_la` | ms | momentul calculului |
| `de_la` | ms | prima bară |
| `pana_la` | ms | ultima bară |
| `zile` | nr | zile cu bare evaluate |
| `bare` | nr | bare evaluate |
| `idei` | nr | idei cu etichetă |
| `date_sha` | text | amprenta datelor |
| `metrici` | json | cifrele încercării (k3-2: numai zilele de dezvoltare) |
| `verdict` | text | insuficient / trece_dezvoltarea_asteapta_sigiliul / campion_cu_avantaj / campion_fara_avantaj(_la_sigiliu) / promovabil_pe_birou / respins(_la_sigiliu) |
| `motiv` | text | motivul verdictului |

### comp_audit

K3: semnătura zilnică a raportului companiei (amprentele codului, datelor și regulilor + amprenta raportului); un rezultat slab nu se mai poate rescrie, iar `verifica_semnatura` arată orice modificare.

Scrie: validare_companie.pas. Regim: append-only (INSERT OR IGNORE). Cheie: zi. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `zi` | text | ziua UTC |
| `calculat_la` | ms | momentul semnării |
| `reguli` | text | amprenta regulilor k3 |
| `cod_sha` | text | amprenta codului (modelele + evaluarea) |
| `date_sha` | text | amprenta datelor |
| `raport_sha` | text | amprenta raportului semnat |
| `n_incercari` | nr | încercări în registru |
| `rezumat` | json | raportul semnat |

### comp_trial_dezvoltare

K3 partea 2: dezvoltarea unei încercări a companiei, înghețată la prima trecere a tuturor comparațiilor; fereastra sigilată = următoarele 7 zile cu etichete de după `pana_la`.

Scrie: validare_companie.pas (k3-2). Regim: append-only (INSERT OR IGNORE). Cheie: trial_id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | încercarea (comp_trials) |
| `versiune` | text | k3-2 |
| `reguli` | text | amprenta regulilor k3 |
| `trecut_la` | ms | momentul primei treceri |
| `de_la` | ms | începutul dezvoltării |
| `pana_la` | ms | sfârșitul dezvoltării (începutul sigiliului) |
| `zile` | nr | zile încheiate în dezvoltare |
| `bare` | nr | bare evaluate în dezvoltare |
| `rezultat` | json | cifrele dezvoltării la trecere |

### comp_trial_sigiliu

K3 partea 2: singura consultare a ferestrei sigilate a unei încercări a companiei (zilele 15–21 ale ei), după ce dezvoltarea (primele 14 zile) a trecut toate comparațiile; nu se recalculează.

Scrie: validare_companie.pas (k3-2). Regim: append-only (INSERT OR IGNORE). Cheie: trial_id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | încercarea (comp_trials) |
| `versiune` | text | k3-2 |
| `reguli` | text | amprenta regulilor k3 |
| `consultat_la` | ms | momentul consultării |
| `de_la` | ms | începutul ferestrei sigilate |
| `pana_la` | ms | sfârșitul ferestrei sigilate |
| `zile` | nr | zile în fereastra sigilată |
| `bare` | nr | bare evaluate în fereastra sigilată |
| `verdict` | text | promovabil_pe_birou / respins_la_sigiliu / campion_cu_avantaj / campion_fara_avantaj_la_sigiliu |
| `rezultat` | json | condițiile (net, aleator, simplu, campion) și cifrele ferestrei sigilate |

### reg_incercari

M9: registrul comun și permanent al TUTUROR încercărilor aplicației (laborator, academie, companie, rețele, creier); N-ul lui intră în Deflated Sharpe (verdictul laboratorului și poarta U7). Nu se rescrie, nu se șterge.

Scrie: laborator._m9_pas (validare_registru.sincron). Regim: append-only (INSERT OR IGNORE). Cheie: id. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | sursa:id_local (contoarele: sursa:#k sau sursa:eE#k) |
| `sursa` | text | lab / academie / companie / companie_exp / retea_1h / retea_1m / levier / creier |
| `culoar` | text | culoarul sursei |
| `familie` | text | experimentul, generația sau tabelul sursă |
| `nume` | text | descrierea scurtă a încercării |
| `creat_la` | ms | momentul încercării în sursa ei |
| `inregistrat_la` | ms | momentul intrării în registrul comun |
| `stare` | text | starea la înregistrare (verdict, decizie, acceptat / neacceptat / neales) |
| `metrica` | text | metrica valorii, dacă sursa o are |
| `valoare` | nr | valoarea la înregistrare |

### reg_audit

M9: fotografia zilnică a registrului comun: N pe surse, amprenta identităților și lanțul zilelor (`validare_registru.verifica` arată orice rând șters sau adăugat după fotografie).

Scrie: laborator._m9_pas (validare_registru.sincron). Regim: append-only (INSERT OR IGNORE). Cheie: zi. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `zi` | zi | ziua UTC (AAAA-LL-ZZ) |
| `versiune` | text | m9-1 |
| `calculat_la` | ms | momentul fotografiei |
| `n_total` | nr | încercări în registru la fotografie |
| `pe_sursa` | json | încercări pe sursă |
| `ids_sha` | text | amprenta identităților |
| `lant_sha` | text | amprenta lanțului (ziua precedentă + ziua aceasta) |

### lab_levier

M12 (b): fiecare intrare a brațelor oglindă (rețeaua de levier, fix, aleator) pe intrările producției din laborator, cu multiplicatorul mărimii folosit; și intrările sărite.

Scrie: laborator._step_oglinda (experiment_levier.inregistreaza). Regim: append-only. Cheie: strategie, ts, symbol, latura. Culoar: LAB.

| coloană | unitate | ce este |
|---|---|---|
| `strategie` | text | exp_m12_levier / exp_m12_fix / exp_m12_aleator |
| `ts` | ms | bara intrării (= t0 în lab_tranzactii) |
| `symbol` | simbol | piața |
| `latura` | ±1 | latura |
| `m` | nr | multiplicatorul mărimii (0–3; 1 la brațul fix și „fără m”) |
| `sursa` | text | model / fix / aleator / fără m / pauza |
| `notional` | USD | noționalul deschis (0 = sărită) |
| `risc` | USD | riscul la stop = noțional × distanța stopului (0 = sărită) |
| `motiv` | text | deschisa / m0 (sărită de rețea) / risc (sub minim sau plafon) / pauza (stop zilnic sau total) |

Notă: Brațele copiază intrările și ieșirile brațului „productie” (aceeași piață, bară, latură, preț); diferă doar mărimea.

### levier_umbra

Multiplicatorul de risc propus de rețeaua de levier pe piață, bară și latură, apoi rezultatul.

Scrie: levier (rețeaua de levier M12, în umbră). Regim: adaugă (OR IGNORE) + actualizează (rezultat). Cheie: ts, symbol, latura. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `symbol` | simbol | piața |
| `latura` | ±1 | latura |
| `mult` | nr | multiplicatorul riscului de 1% (0 = nu intra, plafon 3) |
| `mu_r` | nr | câștigul așteptat, în R |
| `risc_pb` | pb | 1 R = vol24 × √6, în pb |
| `executat` | 0/1 | 1 = poziția a fost executată |
| `realizat_pb` | pb | netul realizat la 6 h |
| `realizat_r` | nr | netul realizat, în R |

### levier_istoric

Antrenarea rețelei de levier și creșterea pe date nevăzute.

Scrie: levier (rețeaua de levier M12). Regim: upsert. Cheie: ts. Culoar: AI.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `neuroni` | nr | neuroni |
| `incercari` | nr | încercări |
| `acceptat` | 0/1 | 1 = folosită |
| `g_validare` | nr | creșterea log pe tranzacție (validare) |
| `g_fix` | nr | aceeași cu m = 1 |
| `g_aleator` | nr | aceeași cu m amestecat |
| `mult_mediu` | nr | multiplicatorul mediu acum |
| `intra_pct` | nr | % din oportunități cu m > 0 |
| `randuri` | nr | rânduri de antrenare |
| `randuri_val` | nr | rânduri de validare |
| `secunde` | nr | durata, secunde |

### comp_instrumente

Piețele companiei și biroul lor.

Scrie: company.orchestration (în umbră). Regim: adaugă (OR IGNORE). Cheie: symbol. Culoar: COMPANIE.

| coloană | unitate | ce este |
|---|---|---|
| `symbol` | simbol | piața |
| `desk` | text | biroul |
| `clasa` | text | clasa biroului |
| `prima_data` | ms | prima bară văzută |

### comp_puls

Starea fiecărui birou la fiecare bară.

Scrie: company.orchestration. Regim: adaugă (OR IGNORE). Cheie: ts, desk. Culoar: COMPANIE.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `desk` | text | biroul |
| `stare` | text | shadow / … |
| `n_instrumente` | nr | piețe |
| `n_eligibile` | nr | piețe eligibile (spread mic, semnal) |
| `n_idei` | nr | oportunități propuse |
| `n_experiment` | nr | din ele, experiment |
| `evidenta` | nr | exemple maturizate ale specialistului |
| `scris_la` | ms | momentul scrierii |

### comp_oportunitati

Oportunitățile propuse de birouri, cu distribuția netului, apoi rezultatul.

Scrie: company.orchestration. Regim: adaugă (OR IGNORE) + actualizează (realizat_pb). Cheie: ts, desk, symbol, sens. Culoar: COMPANIE.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `desk` | text | biroul |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `h` | bare | orizontul |
| `mu_pb` | pb | netul așteptat |
| `q05_pb` | pb | cuantila 5% |
| `q95_pb` | pb | cuantila 95% |
| `p_net_pozitiv` | fracție | probabilitatea unui net > 0 |
| `incertitudine_pb` | pb | incertitudinea |
| `evidenta` | nr | exemple |
| `model` | text | modelul |
| `experiment` | 0/1 | 1 = experiment |
| `spread` | fracție | spreadul |
| `realizat_pb` | pb | netul realizat |
| `schema` | nr | versiunea schemei companiei |

### comp_portofoliu

Portofoliul unic al companiei la fiecare bară: ponderea CIO și cea aprobată de CRO.

Scrie: company.orchestration (CIO + CRO). Regim: adaugă (OR IGNORE) + actualizează (realizat_pb). Cheie: ts, symbol, sens. Culoar: COMPANIE.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `desk` | text | biroul |
| `mu_pb` | pb | netul așteptat |
| `w_cio` | fracție | ponderea propusă de CIO |
| `w_cro` | fracție | ponderea aprobată de CRO |
| `realizat_pb` | pb | netul realizat |

### comp_cicluri

Un ciclu al companiei pe bară și evaluarea lui față de generația existentă și de aleator.

Scrie: company.orchestration (COO; evaluarea CFO/Audit). Regim: adaugă (OR IGNORE) + actualizează (evaluare). Cheie: ts. Culoar: COMPANIE.

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `brut_cio` | fracție | expunerea brută propusă |
| `brut_cro` | fracție | expunerea aprobată |
| `verdict` | text | verdictul CRO |
| `motive` | json | motivele CRO |
| `conflicte` | json | conflictele CIO |
| `motiv_cio` | text | motivul CIO |
| `limite` | text | versiunea limitelor de risc |
| `n_eligibile` | nr | piețe eligibile |
| `scris_la` | ms | momentul scrierii |
| `net_companie_pb` | pb | netul companiei |
| `net_generatie_pb` | pb | netul generației existente |
| `net_aleator_pb` | pb | netul aleatorului |
| `aleator_p` | fracție | p față de aleator |
| `evaluat_la` | ms | evaluarea (NULL = nematurizat) |

### comp_manifest

Manifestul barei la T: universul văzut de companie la decizie (pozițiile și ponderile sunt în comp_portofoliu). Generația existentă și aleatorul se evaluează pe acest univers, nu pe ce etichete au sosit.

Scrie: company.orchestration._bara. Regim: adaugă (OR IGNORE). Cheie: ts, symbol. Culoar: COMPANIE (K3, [LAB]).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `symbol` | simbol | piața |
| `desk` | text | biroul |
| `sp0` | fracție | spreadul cunoscut la T (cotația barei sau cel înregistrat la decizie) |
| `ansamblu` | -1..1 | ansamblul la T |
| `eligibil` | 0/1 | 1 = spread < 1% și ansamblu cunoscut |
| `scris_la` | ms | momentul scrierii |

### comp_maturizare

Starea maturizării fiecărei bare a companiei v1, ca academy.scoreaza: pending / partial / complete / expired_missing. O etichetă întârziată intră o singură dată; o bară finală (complete, expired_missing) nu se mai rescrie.

Scrie: company.orchestration._evalueaza. Regim: adaugă + actualizează până la starea finală. Cheie: ts. Culoar: COMPANIE (K3, [LAB]).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `stare` | text | pending / partial / complete / expired_missing |
| `n_pozitii` | nr | poziții aprobate (w_cro > 0) |
| `n_etichete` | nr | din ele, cu etichetă |
| `n_univers` | nr | piețe eligibile în manifest |
| `n_univers_etichete` | nr | din ele, cu etichetă |
| `n_generatie` | nr | alegerile generației existente (4) |
| `n_generatie_etichete` | nr | din ele, cu etichetă |
| `manifest` | text | la T / reconstituit (barele de dinainte de K3) / vechi (închise de regula veche) |
| `rev` | nr | a câta rescriere (0 = prima) |
| `actualizat_la` | ms | ultima scriere |

### comp_candidati

Ideile candidatului generația 2 (specialist-v2-h1/h6/h24), cu componentele netului așteptat, apoi rezultatul.

Scrie: company.orchestration.ciclu_v2 (specialistul generația 2). Regim: adaugă (OR IGNORE) + actualizează (realizat_pb). Cheie: ts, model, desk, symbol, sens. Culoar: COMPANIE (K1, [AI]).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `model` | text | specialist-v2-h{orizont} |
| `desk` | text | biroul |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `h` | bare | orizontul |
| `mu_pb` | pb | netul așteptat = selecție − cost − funding |
| `selectie_pb` | pb | mișcarea relativă așteptată, în sensul laturii |
| `cost_pb` | pb | costul dus-întors cunoscut la decizie |
| `funding_pb` | pb | fundingul așteptat (+ = încasat de latură) |
| `incertitudine_pb` | pb | abaterea reziduală |
| `evidenta` | nr | exemple ale biroului |
| `experiment` | 0/1 | 1 = sub pragul învățat (cash) |
| `spread` | fracție | spreadul cotat |
| `realizat_pb` | pb | netul realizat (lab_scenarii) |
| `schema` | nr | versiunea schemei companiei |

### comp_candidati_portofoliu

Portofoliul candidatului la fiecare bară, prin același CIO și CRO ca v1.

Scrie: company.orchestration.ciclu_v2 (CIO + CRO). Regim: adaugă (OR IGNORE) + actualizează (realizat_pb). Cheie: ts, model, symbol, sens. Culoar: COMPANIE (K1, [AI]).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `model` | text | modelul |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `desk` | text | biroul |
| `mu_pb` | pb | netul așteptat |
| `w_cio` | fracție | ponderea propusă de CIO |
| `w_cro` | fracție | ponderea aprobată de CRO |
| `realizat_pb` | pb | netul realizat |

### comp_candidati_cicluri

Un ciclu al candidatului pe bară și orizont: pragul învățat și netul față de generația existentă și aleator.

Scrie: company.orchestration.ciclu_v2 (evaluarea: _evalueaza_v2). Regim: adaugă (OR IGNORE) + actualizează (evaluare). Cheie: ts, model. Culoar: COMPANIE (K1, [AI]).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `model` | text | modelul |
| `h` | bare | orizontul |
| `prag_pb` | pb | pragul de intrare învățat (NULL = cash) |
| `prag_detalii` | json | prag -> [idei, medie pb, t] |
| `n_idei` | nr | idei propuse |
| `n_peste_prag` | nr | idei peste prag |
| `bare_antrenare` | nr | bare maturizate în antrenare |
| `brut_cio` | fracție | expunerea propusă |
| `brut_cro` | fracție | expunerea aprobată |
| `verdict` | text | verdictul CRO |
| `motiv_cio` | text | motivul CIO |
| `scris_la` | ms | momentul scrierii |
| `net_pb` | pb | netul candidatului |
| `net_generatie_pb` | pb | generația existentă, aceeași expunere |
| `net_aleator_pb` | pb | aleatorul, aceeași expunere |
| `aleator_p` | fracție | p față de aleator |
| `evaluat_la` | ms | evaluarea (NULL = nematurizat) |

### comp_registru

Registrul contului virtual al companiei (10.000 USD, capitalul alocat o dată: fiecare ciclu primește o tranșă de 10.000 / 6). La maturizarea unei poziții, patru rânduri: brut, comision, spread, funding; Σ = noțional × realizat. Σ pe birouri = total; equity = 10.000 + Σ suma_usd.

Scrie: company.finance.inregistreaza (din company.orchestration.ciclu). Regim: append-only (declanșatoare SQLite). Cheie: ts, model, symbol, sens, tip. Culoar: CONT (K2, CFO al companiei).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei (ciclul) |
| `ts_realizare` | ms | ts + 6 h: momentul în care P&L-ul devine realizat |
| `model` | text | companie-v1 |
| `desk` | text | biroul |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `tip` | text | brut (mijloc→mijloc în sensul laturii) / comision (intrare + ieșire) / spread (spread/2 + alunecare, la intrare și la ieșire) / funding (+ = încasat) |
| `pb` | pb | componenta, pe valoarea intrării |
| `w` | fracție | ponderea aprobată de CRO (din tranșă) |
| `notional_usd` | USD | tranșa × w |
| `suma_usd` | USD | noțional × pb / 10.000 |
| `scris_la` | ms | momentul scrierii |

Notă: Nerealizatul nu intră: o poziție vie are doar noționalul (scenariile au doar orizonturile 1/6/24 h).

### comp_risc

Starea CRO la fiecare bară de decizie: equity-ul companiei realizat până la bară, pierderea zilei și cea totală (stopurile certificate 3% / 10% sau ale proprietarului, dacă sunt mai stricte), expunerea deschisă, stresul comun BTC ±10%.

Scrie: company.risk_control.scrie_risc (din company.orchestration._bara). Regim: adaugă (OR IGNORE). Cheie: ts. Culoar: CONT (K2, CRO al companiei).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `equity` | USD | 10.000 + Σ registru realizat până la ts |
| `varf` | USD | vârful equity-ului |
| `pierdere_zi_pct` | % | față de equity-ul de la 00:00 UTC |
| `pierdere_totala_pct` | % | față de vârf |
| `expunere_deschisa` | fracție | ciclurile vii, din capital (Σ brut_cro / 6) |
| `expunere_noua` | fracție | ciclul acestei bare, din capital (brut_cro / 6) |
| `beta_net` | fracție | Σ noțional × latură × β față de BTC / equity (β din 336 h de randamente la mijloc) |
| `stres_btc_jos_pct` | % | din equity, la BTC −10% (negativ = pierdere) |
| `stres_btc_sus_pct` | % | din equity, la BTC +10% |
| `stop_zi` | 0/1 | stopul zilnic atins |
| `stop_total` | 0/1 | stopul total atins |
| `stop_zilnic_pct` | % | limita zilnică folosită |
| `stop_total_pct` | % | limita totală folosită |
| `pozitii_vii` | nr | poziții vii + cele aprobate acum |
| `cicluri_maturizate` | nr | cicluri cu poziții maturizate la ts |
| `cicluri_inregistrate` | nr | din ele, în registru |
| `limite` | text | versiunea limitelor CRO |
| `scris_la` | ms | momentul scrierii |

Notă: Coloanele *_pct sunt procente (unitatea %), nu pb.

### comp_registru_candidati

Contul virtual INDEPENDENT al fiecărei politici candidate (specialist-v2-h1 / h6 / h24; mandatul 04 §3): același capital (10.000 USD) și aceleași reguli ca v1, tranșe de 10.000 / h. La maturizarea unei poziții (ts + h ≤ bara), patru rânduri: brut, comision, spread, funding; Σ = noțional × netul realizat. CRO judecă v2 din equity-ul acestui cont.

Scrie: company.finance.inregistreaza_candidat (din company.orchestration.ciclu_v2, la fiecare bară). Regim: append-only (declanșatoare SQLite). Cheie: ts, model, symbol, sens, tip. Culoar: CONT (P1, CFO al companiei).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei (ciclul) |
| `ts_realizare` | ms | ts + h: momentul în care P&L-ul devine realizat |
| `model` | text | specialist-v2-h{h} |
| `h` | bare | orizontul politicii |
| `desk` | text | biroul |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `tip` | text | brut / comision / spread / funding (ca în comp_registru) |
| `pb` | pb | componenta, pe valoarea intrării |
| `w` | fracție | ponderea aprobată de CRO (din tranșă) |
| `notional_usd` | USD | tranșa (10.000 / h) × w |
| `suma_usd` | USD | noțional × pb / 10.000 |
| `scris_la` | ms | momentul scrierii |

Notă: Separat de comp_registru (care rămâne numai al lui v1). Equity v2 = 10.000 + Σ suma_usd pe model.

### comp_verdicte_risc

Fiecare verdict CRO (v1 = companie-v1 și fiecare politică v2), cu setul EFECTIV de limite (valorile, sursa fiecăreia: certificat / proprietar, ce ceruse proprietarul, de unde și când a fost citit), starea contului la decizie și intrările verdictului. `risk_control.reconstituie_verdict` refă verdictul numai din rând; după o repornire fără setari.json, limitele se reconstituie din ultimul rând (nu cad pe cele certificate).

Scrie: company.risk_control.scrie_verdict (din company.orchestration._bara și _bara_v2). Regim: append-only (declanșatoare SQLite). Cheie: ts, model. Culoar: CONT (P1, CRO al companiei).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `model` | text | companie-v1 / specialist-v2-h{h} |
| `verdict` | text | approved / reduced / veto |
| `versiune_limite` | text | amprenta setului aplicat |
| `limite` | json | {versiune, valori (toate plafoanele + stopurile), surse, proprietar (cerut), sursa_citire, citit_la (ms), setari_mtime (ms), eroare} |
| `stare_risc` | text | cunoscuta / necunoscuta (registrul necitit: nicio creștere de expunere) |
| `equity` | USD | equity-ul contului (realizat până la ts); NULL dacă starea e necunoscută |
| `pierdere_zi_pct` | % | față de equity-ul de la 00:00 UTC |
| `pierdere_totala_pct` | % | față de vârf |
| `expunere_deschisa` | fracție | ciclurile vii, din capital |
| `cicluri_maturizate` | nr | cicluri cu poziții maturizate la ts |
| `cicluri_inregistrate` | nr | din ele, în registrul contului |
| `brut_cio` | fracție | expunerea propusă de CIO |
| `brut_cro` | fracție | expunerea aprobată |
| `intrari` | json | {ponderi: [[symbol, sens, w_cio, birou, mu_pb]], spreaduri: {symbol: fracție}} |
| `motive` | json | motivele CRO |
| `scris_la` | ms | momentul scrierii |

Notă: Coloanele *_pct sunt procente (unitatea %), nu pb.

### acad_roluri

Cele 200 de posturi ale academiei: 20 de birouri × 10 roluri.

Scrie: company.academy.migreaza. Regim: adaugă (OR IGNORE). Cheie: analyst_id. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `analyst_id` | text | biroul-rolul (ex. C01-R09) |
| `desk` | text | biroul |
| `rol` | text | rolul R01…R10 |
| `nume` | text | numele postului |
| `tip` | text | selectie / cost / regim / prob |
| `creat_la` | ms | crearea |

### acad_bare

O bară procesată de academie: universul, prognozele, durata.

Scrie: company.academy.Academie (pasul barei). Regim: adaugă (OR IGNORE). Cheie: ts. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara deciziei |
| `mediu` | text | mediul (reluare / în timp real) |
| `scris_la` | ms | momentul scrierii |
| `intarziere_ms` | nr | întârzierea față de bară, în milisecunde (durată) |
| `n_univers` | nr | piețe în univers |
| `n_eligibile` | nr | piețe eligibile |
| `n_prognoze` | nr | prognoze scrise |
| `n_analisti` | nr | analiști activi |
| `durata_ms` | nr | durata pasului, în milisecunde (durată) |
| `antrenat` | nr | modele reantrenate la bară |

### acad_prognoze

Prognozele fiecărui analist, scrise ÎNAINTE de rezultat.

Scrie: company.academy.Academie. Regim: adaugă (OR IGNORE). Cheie: ts, analyst_id, model, h, symbol, sens, mediu. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `mediu` | text | mediul |
| `ts` | ms | bara |
| `analyst_id` | text | analistul |
| `model` | text | versiunea modelului |
| `symbol` | simbol | piața |
| `sens` | ±1 | latura |
| `h` | bare | orizontul |
| `desk` | text | biroul |
| `rol` | text | rolul |
| `tip` | text | tipul prognozei |
| `valoare` | nr | prognoza (pb, probabilitate sau scor, după tip) |
| `aux` | nr | valoare auxiliară |
| `ales` | 0/1 | 1 = aleasă de analist |
| `scris_la` | ms | momentul scrierii |

### acad_scor

Scorul pe bară al fiecărui analist și model, din prognoze ⋈ etichete (lab_scenarii).

Scrie: company.academy.Academie (scorul la maturizare). Regim: upsert (INSERT OR REPLACE, rev + 1). Cheie: analyst_id, model, h, ts. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `analyst_id` | text | analistul |
| `model` | text | modelul |
| `h` | bare | orizontul |
| `ts` | ms | bara |
| `valoare` | nr | valoarea rolului pe bară (mai mare = mai bine) |
| `aux` | nr | valoare auxiliară |
| `n_prognoze` | nr | prognoze |
| `n_etichete` | nr | etichete cunoscute |
| `stare` | text | pending / partial / complete / expired_missing |
| `rev` | nr | revizia |
| `actualizat_la` | ms | actualizarea |

### acad_modele

Modelele antrenate (coeficienții), cu bara de antrenare.

Scrie: company.academy.Academie (reantrenarea). Regim: adaugă (OR IGNORE). Cheie: analyst_id, model, h, antrenat_ts. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `analyst_id` | text | *-rolul (comun) sau analistul |
| `model` | text | modelul |
| `h` | bare | orizontul |
| `antrenat_ts` | ms | bara de antrenare T0 |
| `n` | nr | rânduri de antrenare |
| `bare` | nr | bare de antrenare |
| `coef` | json | coeficienții |
| `scris_la` | ms | momentul scrierii |

### acad_trials

Registrul încercărilor academiei: ipoteza, versiunile, examenul și decizia; toate rămân scrise.

Scrie: company.academy.Academie (încercările). Regim: adaugă (OR IGNORE) + actualizează (decizia). Cheie: trial_id. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `trial_id` | text | sha1(analist|model)[:12] |
| `analyst_id` | text | analistul |
| `desk` | text | biroul |
| `rol` | text | rolul |
| `model` | text | modelul |
| `parinte` | text | modelul de la care pornește |
| `generatie` | nr | generația |
| `ipoteza` | text | ipoteza |
| `motiv` | text | eroarea măsurată pe care o atacă |
| `spec` | json | specificația modelului |
| `versiuni` | json | cod, trăsături, etichete, examen |
| `seed` | nr | sămânța |
| `creat_ts` | ms | bara creării |
| `creat_la` | ms | momentul creării |
| `stare` | text | in_examinare / … |
| `decizie` | text | decizia examenului |
| `decizie_ts` | ms | momentul deciziei |
| `rezultat` | json | rezultatul |

### acad_stare

Starea fiecărui analist: lucrează / așteaptă date, blocajul și ultimele momente.

Scrie: company.academy.Academie. Regim: upsert (ON CONFLICT) + actualizează. Cheie: analyst_id. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `analyst_id` | text | analistul |
| `stare` | text | lucreaza / asteapta_date / … |
| `blocaj` | text | de ce nu lucrează |
| `reincercare` | ms | următoarea încercare |
| `prima_prognoza` | ms | bara primei prognoze |
| `ultima_prognoza` | ms | bara ultimei prognoze |
| `ultimul_antrenament` | ms | bara ultimei reantrenări |
| `ultimul_rezultat` | ms | ultima bară cu scor complet |
| `ultima_eroare` | text | ultima eroare |
| `n_prognoze` | nr | prognoze scrise |
| `influenta` | text | influența asupra portofoliului (niciuna) |
| `actualizat_la` | ms | actualizarea |

### acad_evenimente

Jurnalul academiei: ipoteze noi, retrageri, promovări.

Scrie: company.academy.Academie. Regim: adaugă. Cheie: id. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `id` | nr | numărul rândului |
| `ts` | ms | bara |
| `scris_la` | ms | momentul scrierii |
| `tip` | text | tipul |
| `analyst_id` | text | analistul |
| `text` | text | descrierea |

### acad_puls

Starea pasului academiei (rezervare, puls, de unde reia scorul).

Scrie: company.academy. Regim: upsert (INSERT OR REPLACE). Cheie: cheie. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `cheie` | text | rezervare / puls / scor_de_la / etichete_vazute |
| `valoare` | text | valoarea (text sau JSON) |
| `scris_la` | ms | momentul scrierii |

### acad_etichete

Câte etichete (scenarii maturizate) are fiecare bară și orizont.

Scrie: company.academy.migreaza / scorul. Regim: upsert. Cheie: ts, h. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `h` | bare | orizontul |
| `n` | nr | etichete |
| `suma` | nr | suma etichetelor (control) |

### acad_emiteri

Proveniența fiecărei emiteri (bară × orizont): momentul și dacă a fost scrisă înainte de rezultat (shadow) sau la reluare.

Scrie: company.academy (emiterea prognozelor). Regim: adaugă (OR IGNORE). Cheie: ts, h. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `h` | bare | orizontul |
| `emis_la` | ms | momentul emiterii |
| `provenienta` | text | shadow / replay / provenienta_neconfirmata |

### acad_scor_0

Scorul cunoscut la PRIMA închidere a barei (nu se rescrie la revizii) și proveniența lui.

Scrie: company.academy (prima închidere a barei). Regim: adaugă (OR IGNORE). Cheie: analyst_id, model, h, ts. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `analyst_id` | text | analistul |
| `model` | text | modelul |
| `h` | bare | orizontul |
| `ts` | ms | bara |
| `valoare_0` | nr | scorul la prima închidere |
| `prov` | text | proveniența |
| `inchis_la` | ms | momentul închiderii |

### acad_decizii

Decizia LONG / SHORT / CASH a fiecărui birou și model de coordonator, trecută prin CRO, apoi rezultatul la maturizare (în umbră).

Scrie: company.coordinator (coordonatorul de birou). Regim: adaugă (OR IGNORE) + actualizează (rezultatul). Cheie: ts, desk, model, h. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `desk` | text | biroul |
| `model` | text | coord-ctl-1 / coord-g1 |
| `h` | bare | orizontul |
| `decizie` | text | LONG / SHORT / CASH |
| `pozitii` | json | pozițiile |
| `motive` | json | motivele |
| `surse` | json | prognozele folosite |
| `refuzat` | json | candidații refuzați |
| `cro` | text | verdictul CRO |
| `cro_motive` | json | motivele CRO |
| `comparatie` | json | comparația cu controlul |
| `emis_la` | ms | emiterea |
| `provenienta` | text | proveniența |
| `snapshot_id` | text | fotografia folosită |
| `net_pb` | pb | netul realizat |
| `net_pb_0` | pb | netul la prima închidere |
| `contrafactual_pb` | pb | netul contrafactual |
| `n_etichete` | nr | etichete |
| `stare` | text | pending / partial / complete / expired_missing |
| `rev` | nr | revizia |
| `actualizat_la` | ms | actualizarea |

### acad_decizii_fara

Decizia biroului FĂRĂ fiecare rol, pe același snapshot: contribuția rolului = echipa completă − echipa fără el.

Scrie: company.coordinator (controlul fără rol). Regim: adaugă (OR IGNORE) + actualizează (net_pb). Cheie: ts, desk, model, rol. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `desk` | text | biroul |
| `model` | text | modelul |
| `rol` | text | rolul scos (sau duplicat) |
| `schimbat` | 0/1 | 1 = decizia se schimbă fără rol |
| `decizie` | text | decizia fără rol |
| `pozitii` | json | pozițiile |
| `net_pb` | pb | netul realizat |

### acad_coord_x

Intrările coordonatorului pe piață: voturile de selecție și estimările de sens, cost, funding, stres.

Scrie: company.coordinator. Regim: adaugă (OR IGNORE). Cheie: ts, desk, symbol. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `ts` | ms | bara |
| `desk` | text | biroul |
| `symbol` | simbol | piața |
| `voturi` | nr | voturile de selecție |
| `pl` | fracție | șansa de net pozitiv LONG |
| `ps` | fracție | șansa de net pozitiv SHORT |
| `cost` | nr | costul estimat |
| `fund` | nr | fundingul estimat |
| `pstres` | fracție | probabilitatea de stres |

### acad_experimente

Experimentele declarate înainte de rezultat: ipoteza, factorul, comparația și criteriul de abandon.

Scrie: company.coordinator. Regim: adaugă (OR IGNORE) + actualizează (rezultatul). Cheie: id. Culoar: LAB (K3, Academia).

| coloană | unitate | ce este |
|---|---|---|
| `id` | text | experimentul |
| `ipoteza` | text | ipoteza |
| `factor` | text | factorul testat |
| `comparatie` | text | comparatorii |
| `criteriu_abandon` | text | criteriul de abandon |
| `creat_la` | ms | crearea |
| `stare` | text | in_desfasurare / … |
| `rezultat` | json | rezultatul |

## Interogările standard ale studiului orar

Parametrii: `mod` = 'simulare'; un moment în ms (de ex. acum − 24 h); ziua 'AAAA-LL-ZZ'. Toate sunt doar citire și se compilează la fiecare bară (C11).

### sold_registru

Σ registru pe mod (= numerarul; 10.000 e rândul capital_initial) (parametri de exemplu: [])

```sql
SELECT mod, ROUND(SUM(suma_usd), 4) AS sold, COUNT(*) AS randuri FROM jurnal_contabil GROUP BY mod
```

### reconciliere_ultima

ultima reconciliere pe bară și abaterea ei (parametri de exemplu: ['simulare'])

```sql
SELECT ts, sold_registru, numerar, abatere, ok FROM reconciliere WHERE mod = ? ORDER BY ts DESC LIMIT 1
```

### registru_pe_zi_si_tip

situația P&L din registru: fiecare zi pe tipuri (parametri de exemplu: ['simulare', 0])

```sql
SELECT date(ts / 1000, 'unixepoch') AS zi, tip, ROUND(SUM(suma_usd), 2) AS usd, COUNT(*) AS n FROM jurnal_contabil WHERE mod = ? AND ts >= ? GROUP BY zi, tip ORDER BY zi, tip
```

### net_pe_tranzactie

netul real pe tranzacție (pnl + ambele comisioane + funding), cu latura (parametri de exemplu: ['simulare', 0])

```sql
SELECT t.id, t.symbol, t.side, t.entry_ts, t.exit_ts, t.pnl AS pnl_trades, ROUND(SUM(j.suma_usd), 4) AS net FROM trades t JOIN jurnal_contabil j ON j.trade_id = t.id AND j.mod = t.mode WHERE t.mode = ? AND t.exit_ts >= ? GROUP BY t.id ORDER BY t.exit_ts
```

### net_pe_latura

LONG față de SHORT, din registru (parametri de exemplu: ['simulare', 0])

```sql
SELECT t.side, COUNT(DISTINCT t.id) AS n, ROUND(SUM(j.suma_usd), 2) AS net FROM trades t JOIN jurnal_contabil j ON j.trade_id = t.id AND j.mod = t.mode WHERE t.mode = ? AND t.exit_ts IS NOT NULL AND t.exit_ts >= ? GROUP BY t.side
```

### cost_executie

costul execuției față de mijloc și față de ultimul preț, pe fază și sursa mijlocului (parametri de exemplu: ['simulare', 0])

```sql
SELECT faza, sursa_mijloc, COUNT(*) AS n, ROUND(SUM(cost_usd), 2) AS cost, ROUND(SUM(cost_model_usd), 2) AS fata_de_ultimul, ROUND(AVG(spread) * 10000, 1) AS spread_pb FROM executii WHERE mod = ? AND ts >= ? GROUP BY faza, sursa_mijloc
```

### controale_azi

rezultatul controalelor C0–C11 de azi (parametri de exemplu: ['2026-12-10'])

```sql
SELECT control, nume, populatie, exceptii, rezultat FROM controale_test WHERE zi = ? ORDER BY ts, control
```

### capital_48h

curba capitalului (equity.ts e în SECUNDE) (parametri de exemplu: ['simulare', 0])

```sql
SELECT ts * 1000 AS ts_ms, equity FROM equity WHERE mode = ? AND ts >= ? ORDER BY ts
```

### bare_lipsa

barele reconciliate pe zi (24 = nicio oră fără aplicație) (parametri de exemplu: ['simulare'])

```sql
SELECT date(ts / 1000, 'unixepoch') AS zi, COUNT(DISTINCT ts) AS bare FROM reconciliere WHERE mod = ? GROUP BY zi ORDER BY zi
```

### finantare_pe_tranzactie

fundingul plătit / primit pe fiecare poziție (parametri de exemplu: ['simulare', 0])

```sql
SELECT trade_id, simbol, COUNT(*) AS ore, ROUND(SUM(suma_usd), 4) AS usd FROM jurnal_contabil WHERE mod = ? AND tip = 'finantare' AND ts >= ? GROUP BY trade_id ORDER BY usd
```

### acoperire_pe_zi

acoperirea BTC pe zi: P&L, comision, funding (parametri de exemplu: ['simulare', 0])

```sql
SELECT date(ts / 1000, 'unixepoch') AS zi, tip, ROUND(SUM(suma_usd), 2) AS usd FROM jurnal_contabil WHERE mod = ? AND tip LIKE 'acoperire%' AND ts >= ? GROUP BY zi, tip ORDER BY zi
```

### laborator_pe_strategie

brațele laboratorului (pnl fără comisionul de intrare: −5 pb × noțional) (parametri de exemplu: [0])

```sql
SELECT s.nume, t.strategie, COUNT(*) AS n, SUM(t.side > 0) AS long, SUM(t.side < 0) AS short, ROUND(SUM(t.pnl), 2) AS pnl, ROUND(AVG(t.ret) * 10000, 1) AS ret_pb, ROUND(AVG(t.pnl > 0), 3) AS castig FROM lab_tranzactii t LEFT JOIN lab_strategii s ON s.id = t.strategie WHERE t.t1 >= ? GROUP BY t.strategie ORDER BY pnl DESC
```

### voci_7z

fiecare voce: preziceri evaluate și media semnal × realizat (parametri de exemplu: [0])

```sql
SELECT voice, COUNT(*) AS n, AVG(signal * realized) * 10000 AS scor_pb FROM predictions WHERE evaluated = 1 AND realized IS NOT NULL AND ts >= ? GROUP BY voice ORDER BY scor_pb DESC
```

### stiri_legate_24h

rata de legare a știrilor pe sursă (parametri de exemplu: [0])

```sql
SELECT sursa, COUNT(*) AS n, ROUND(AVG(legata), 3) AS legate FROM stiri_vazute WHERE first_seen >= ? GROUP BY sursa ORDER BY n DESC
```

### spread_pe_piata_24h

spreadul mediu pe piață (fracție → pb), pentru costuri (parametri de exemplu: [0])

```sql
SELECT symbol, COUNT(*) AS bare, ROUND(AVG(spread) * 10000, 1) AS spread_pb, ROUND(AVG(vol24)) AS vol24_usd FROM inregistrari WHERE ts >= ? GROUP BY symbol ORDER BY spread_pb DESC
```

### avertismente_24h

avertismentele din log (log.ts e în SECUNDE) (parametri de exemplu: [0])

```sql
SELECT ts * 1000 AS ts_ms, msg FROM log WHERE level = 'warn' AND ts >= ? ORDER BY ts DESC
```
