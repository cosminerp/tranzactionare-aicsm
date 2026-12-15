# Mandatul 26: observă fiecare secundă, prezice ora următoare, învață din fiecare eroare matură

Baza de lucru a fost `36971fe`, cu schimbările ulterioare păstrate (manifestul M25 și repararea panoului). Totul rulează în simulare izolată:
- nicio comandă și nicio cheie;
- nicio schimbare a limitelor, a modului sau a opțiunilor proprietarului;
- nicio rescriere automată de cod.

Ce se poate schimba singur: parametrii, ferestrele, trăsăturile și specialiștii, numai prin șabloane validate (`model_m26.valideaza_config`).

Fiecare cerință are o stare separată: **test local**, **instalat pe Windows**, **proces pornit** și **ciclu observat cu date reale**. Stările sunt în `MANDAT_26_manifest.json`.

## 0. Probele pachetului (reproduse independent, Python standard)

| Probă | Rezultat | Fișierul CSV |
|---|---|---|
| `verifica26.py` (radar la 24 h) | 480 de cazuri, 80 peste prag: 40 corecte, 28 fără semnal, 12 inverse; 48 depășiri temporare; martorul aleator 36,33 | identic (sha256 `64733e78…`) |
| `predictie26.py` (60 → 60) | 14.832 de cazuri: precizie 51,31% față de 49,89%; Brier 0,250510 față de 0,250359 pentru martor. Candidatul **nu** îmbunătățește probabilitățile | identic (`36316523…`) |
| `orar26.py` (execuție decalată) | impuls −17,54 pb, inversare −17,65 pb; modelul simplu a refuzat tot | identic (`569f1fd0…`) |

Pragul de diagnostic nu a fost reglat.

## 1. Corecturile de dinaintea primei generații (verificate întâi în cod)

| Observația din mandat | Găsită în cod | Reparația | Testul |
|---|---|---|---|
| `healthy()` acceptă 80% acoperire și 120 s pe pereche; `{**rest, **ws}` lasă o pereche WS veche să acopere o cotație REST nouă | da (`wsfeed.py`, `engine._get_tickers`) | `cotatii_m26.alege`, pe fiecare pereche: câștigă cea mai nouă cotație coerentă, după timpi comparabili (ora serverului la ambele surse, altfel ora recepției la ambele). La egalitate, `ws` înaintea `rest`. Se resping bid > ask, prețul lipsă și ceasul imposibil. REST se citește la 15 s cât timp există perechi vechi | `test_m26_cotatii`: 99 de perechi sănătoase plus una blocată; la versiunea veche ar fi câștigat fluxul blocat |
| Vârstele fluxului, cotației și tranzacției erau amestecate | da | Câmpuri separate: `ts_server`, `ts_primit`, `ts_cotatie`, `ts_tranzactie`, `varsta_*` | idem |
| Mesajele regresive nu erau respinse | da | Ora serverului mai mică decât ultima acceptată duce la respingere; respingerile sunt numărate | idem |
| `snapshot()` resetează extremele pentru toți consumatorii | da | Extremele se țin **pe consumator** („motor”, „observator”), atomic, sub lacăt; `vedere()` dă o copie imuabilă | idem |
| Lipseau tranzacțiile și cartea de ordine | — | Fluxul `trade` pe toate piețele: deduplicare pe uid, refacere din instantaneu după reconectare. Fluxul `book` pe primele 10 piețe după volum: secvență verificată, reabonare la gol | idem |
| M25: `INSERT OR IGNORE` permanentizează rezultatele fără finanțare | da (`continuare_m25.py`, `deja_r`) | Tabelul append-only `rezultat_rev` (k, revizie, hash inițial, disponibil_la, motiv, versiune). Finanțarea se reîncearcă cu aceleași prețuri și ore. O etichetă devine utilizabilă de la ora completării și o singură dată. La corectarea unei etichete folosite, modelul se reconstruiește din lista lui de intrări | `test_m26_continuare` |
| M25: decizia scrisă târziu era evaluată la prețul de la ora 6 | da | Execuția are loc la prima cotație **strict după** scriere + 2 s (`executie2`). Retrospectiva la +6 h e separată (`brate_retro`) și nu intră în brațe | idem (decizii tardive executate după scriere) |
| M25: stopul abia de la ora 6 | da (`_stop` pornea de la q6) | Stopul pornește de la intrare, cu volatilitatea din cele 24 h **dinaintea** intrării. Volatilitatea primelor 6 ore rămâne trăsătură separată. Fără traseu (sub 21 din 24 de ore) sau fără volatilitate, rezultatul e **incert** | idem (salt la ora 2, deci stop înainte de decizie) |
| `lichiditate_usd` cu unitate neverificată | da (`bid_size` din inst21) | Rămâne în afara modelului, marcată „neverificată” | — |
| M25 fără text | da („indisponibil”) | Instantaneul versionat de știri (`stiri_m26`) e legat prin `numara(simbol, intrare, scriere)`. Rezultatul se înregistrează cu versiunea, dar **nu** intră în model | `test_m26_continuare`, `test_m26_stiri` |
| Reconciliere, orfane, stopuri, dubluri, întreruperi, SQLite | — | `verificare_m26.verifica`, numai citire. „Activ” înseamnă o dovadă din ultimele 24 h; altfel incidentul e „istoric” | `test_m26_generatii` (date de test: abatere, dublură și gol sunt active; blocajul de acum 3 zile e istoric) |

**Știrile** (`stiri_m26`):
- Disponibilitatea = max(publicare, recepție, procesare, versiune).
- Istoricul nu devine disponibil retroactiv.
- Fără o recepție credibilă (lipsă, sau mai devreme de publicare − 2 min), știrea e exclusă.
- O corecție creează o versiune nouă; versiunea veche rămâne.
- Textul nu are drept de comandă.

**Versiunile M25.** Motorul M25 a devenit `m25-continuare-2`. Tabelele v1 rămân neatinse, ca istoric.

## 2. Ciclul permanent 60 → 60 (`observator_m26`, `companie_m26`)

Firul `m26-observator` rulează la fiecare secundă, independent de bucla motorului. Sursa e fluxul WS sănătos (copia consumatorului „observator”), altfel tickerele REST.

**La fiecare secundă:**
- Se verifică toate piețele catalogului valabil atunci (versiuni în `simboluri`), inclusiv cele fără poziții.
- Secunda fără cotație nouă rămâne marcată 0; ultimul preț nu se repetă.
- Volumul vine numai din tranzacțiile reale.
- Cozile circulare au 3.600 de secunde. Barele de minut (o, h, l, c, spread, secunde cu date, secunde verificate, volum, număr de tranzacții) dau agregatele de 5, 15 și 60 de minute, 6 h și 24 h.

**Scorul de anomalie** e incremental și ușor:
- randamentul pe 5 s față de volatilitatea EWMA;
- spreadul;
- volatilitatea pe 60 s;
- participarea pieței.

Pragul e **înghețat pe zi UTC**, calculat din histograma zilei anterioare (țintă: 60 de episoade pe zi; valoarea inițială e 9). Alerta e imediată și deduplicată pe episod. Evaluarea ei e separată: porțiunea rămasă la +60 min.

**La fiecare minut UTC:**
- Se emite prognoza cu barele închise din ultima oră; contextul de 24 h e separat (`ctx_sigma`).
- Ieșirile salvate: P(sus mare), P(jos mare), P(rest), P(creștere), cuantilele 10/50/90, netul pe sens, incertitudinea, alegerea virtuală și refuzurile (cu cod).
- Sub 45 de bare cu date în ultima oră: calitate 0 și refuz „date insuficiente”.
- Etichetele se maturizează la +60 min, din barele închise. Ordinea: întâi notarea cu probabilitățile înghețate (`scor_minut`), apoi învățarea online (E26-M41).
- Checkpointul (ponderi + cursor) e atomic: o etichetă actualizează o singură dată, și după repornire.

**Cohorta de la minutul 00** (ferestre fără suprapunere):
- Execuția virtuală: intrarea la prima cotație strict după emitere + 2 s; ieșirea la prima cotație după sfârșitul orei.
- Costurile: comision 8 pb pe latură plus spreadul real.
- Finanțarea e cea anunțată la intrare, revizuită (append-only) cu tabelul orar al motorului.
- Fișele episoadelor se scriu tot pe această cohortă.

**Termenul de 6 h** (00, 06, 12, 18 UTC) e descris la §4. Rulează în lucrătorul unic, separat de secundă. Nu se relansează după repornire.

**Stocarea** e coloanară, partiționată pe zile (`date/m26/zi/AAAA-LL-ZZ.db`): un rând pe minut cu tablouri comprimate pe toate piețele, scrise în loturi. Se păstrează 21 de zile.

**Măsurarea** (`test_m26_sarcina`), pas cu minut complet: bare, prognoză, etichete, învățare, checkpoint.

| Piețe | p95 | p99 | Maximul | Octeți pe zi (estimați) |
|---:|---:|---:|---:|---:|
| 100 | 0,25 ms | 24 ms | 26 ms | 8,8 MB |
| 195 | 0,35 ms | 48 ms | 52 ms | 14,4 MB |
| 390 | 0,65 ms | 102 ms | 106 ms | 26,4 MB |

Criteriul (p99 sub 1 s) e îndeplinit și la dublul universului curent.

Dacă întârzierea p99 depășește 1 s, termenul de 6 h amână antrenarea, astfel încât monitorizarea are prioritate (testat). Pentru calcul se folosește un singur antrenament concurent, numai pe CPU. VRAM-ul nu e folosit; se raportează ca „neutilizat”.

## 3. Cum învață din ce nu a văzut

**Fișa episodului** (tabelul `episod`) cuprinde:
- prima informație observabilă: prima alertă, emiterea și prima atingere a pragului, la nivel de minut;
- predicțiile de la −60, −45, −30 și −15 min;
- acțiunea și alternativa (numerar și sensul opus);
- costurile și excursia (diagnostic ulterior, care nu e intrare în model);
- trăsăturile.

**Tipurile de episod:** captat, salt ratat, sens invers, semnal tardiv (alerta după prima atingere), semnal fals, pierdere evitată.

**Cauza** se stabilește întâi verificabil: datele (cotații rare) sau execuția (spread de peste 3× mediana). Abia apoi vin ipotezele concurente: lider, compresie, piață, anomalie ignorată, regim, text. Nicio explicație nu vine din titluri apărute ulterior.

**Exemplu de dezvoltare automată** (E26-M57 + E26-M18): ipoteza „lider”, repetată în ≥ 3 zile distincte și în ≥ 10 cazuri, produce:
- copilul `spec-lider_r15_lag`, care adaugă **numai** mișcarea BTC între −30 și −15 minute;
- martorul `ctrl-lider-permutat`, care diferă numai prin permutarea liderului.

Ipotezele deja încercate nu se repetă; registrul păstrează și rezultatele negative.

**Obiectivele sunt separate:**
- anticiparea: calitatea probabilităților la emitere;
- reacția: porțiunea rămasă după alertă;
- captarea: netul executabil al cohortei 00.

Se raportează și: alarme false, salturi ratate, salturi prinse, depășiri temporare (eticheta „depasire_temporara”, separată de final) și martorii.

## 4. Metode implementate și registrul celor 72

Registrul (`metode_m26.registru`, afișat în panou) are 72 de intrări cu modul, date, stare, test, metrică, ultima activitate și motivul blocării. O intrare în registru nu e implementare: „activ în umbră” apare numai dacă stația a produs un rezultat în ultimele 26 de ore.

**Prima serie (implementată și testată):**
- E26-M02 (salt, logistică);
- E26-M03 (sens condiționat de salt);
- E26-M10 (logistică la ora 6, pe aceleași intrări ca M25);
- E26-M13 (recuperare din minus);
- E26-M41 (actualizare cu rezultat întârziat; martorul este campionul înghețat la fiecare termen);
- E26-M49 (contribuția vocilor în bani, cu și fără fiecare voce, eroare standard, decizii schimbate, pe regim; contribuțiile nu se adună);
- E26-M57 (naștere din erori recurente);
- E26-M58 (mutație controlată: o singură schimbare permisă, diferența salvată).

**În plus:**
- E26-M01 (prag după volatilitate, înghețat la emitere);
- E26-M09 (cuantile 10/50/90);
- E26-M18 (prin copilul „lider” și martorul permutat);
- E26-M25…M28 (entități, povești, noutate, clase pe reguli; partea învățată a M28 e în „lipsă date”: nu există exemple etichetate);
- E26-M34 și M35 (studiul zilnic);
- E26-M40 (ramura cu text, ca mutație posibilă);
- E26-M43 (derivă Page–Hinkley, care naște un concurent cu memorie scurtă, fără promovare);
- E26-M64 (activ după ≥ 20 de candidați încheiați, cu 20% explorare și eșecurile incluse).

**Fără date suficiente** (stare „lipsă date”):
- E26-M22: cartea de ordine se colectează acum pentru 10 piețe;
- E26-M33: nu există consens datat;
- E26-M65 și M66: există numai execuții simulate.

Restul metodelor sunt „propus”, cu dependențele lor.

**Limitele de pornire** (numai pentru calcul): 2 copii noi pe ciclu, cel mult 8 concurenți în evaluare, o singură schimbare pe copil.

**Cine nu poate atinge ce:**
- Executorul (`generatii_m26`), evaluatorul imuabil (`model_m26.scoruri/prag/cost`, cu SHA înregistrat la fiecare termen) și registrul de versiuni sunt separate.
- Cheile interzise (cost, prag, risc, levier, mod, evaluator, istoric, permisiuni) sunt respinse la validare.

## 5. Validarea

- **Cronologie.** Antrenarea pe lot folosește numai etichetele încheiate înainte de termen (purjare). Scalerul e calculat pe trecut.
- **Comparația cu părintele.** Se notează pe aceleași minute. Se compară diferențele pereche pe zile complete, cu t pe blocuri de 1 zi și sensibilitatea pe blocuri de 2 zile.
- **Respingere și promovare.** O regresie clară (t < −3) duce la respingere oricând. **Promovarea** se face numai la termenul fix săptămânal (luni, 00 UTC), cu Holm pe familie, și schimbă doar campionul de cercetare.
- **Martori economici:**
  - numerar;
  - impuls;
  - inversare;
  - refuz aleator cu aceeași activitate (așteptare exactă);
  - selecție aleatoare cu același număr pe sens (așteptare exactă).

  M24 și M25 nu sunt aplicabili orizontului de o oră; sunt raportați separat, pe intrările lor.
- **Numărul tuturor variantelor încercate** apare în panou.
- **Referința economică** cere ≥ 90 de zile prospective și ≥ 620 de poziții mature. Până atunci verdictul este **nedovedit**.
- **Laboratorul M15** (10–100 de exerciții) rămâne neatins.

## 6. Recepție automată

| Test | Ce dovedește |
|---|---|
| `test_m26_ciclu` | ceas virtual, 50 h la secundă, 8 termene de 6 h, o cădere; repetarea e identică (amprentă sha256 a prognozelor, etichetelor și execuțiilor); modificarea viitorului nu schimbă prognozele anterioare; după cădere: aceleași prognoze înainte, gol înregistrat, zero dubluri, fiecare etichetă învățată o dată; mesaj vechi sau duplicat, spread invalid, oră lipsă, finanțare sosită târziu, checkpoint stricat restaurat, regresie de latență, termen nerelansat, mutație interzisă, Holm |
| `test_m26_continuare` | decizia la timp, revizii, stopul înainte de ora 6, M10/M13, corectarea care reconstruiește modelul, repornirea |
| `test_m26_cotatii` | 99 + 1, respingeri, extreme pe consumator, tranzacții, carte |
| `test_m26_stiri` | disponibilitate, credibilitate, corecții, povești, noutate |
| `test_m26_generatii` | M57/M18, M64, M43, M49, reconcilierea (activ vs istoric), registrul, M34 |
| `test_m26_sarcina` | 100 / 195 / 390 de piețe |

**Comenzile:**
- `python tests/test_m26_ciclu.py`
- `python tests/test_m26_sarcina.py`
- `python tests/test_m26_continuare.py`
- celelalte teste, în același fel.

**Panoul** are secțiunea „Observă la secundă · prezice ora următoare · M26”, cu carduri care se deschid la clic: fluxul la secundă, predicții de evaluat, mișcări mari ratate, ce a învățat (inclusiv vocile în bani), generații, execuție și martori, metode și verificări. Datele vin din `/api/m26`. Cardul M25 arată v2: execuția la timp, M10, M13, știrile.

**Exemplu de traseu complet** (simulare, pereche BTC, emitere la minutul 00):

1. **Prognoza.** P(sus mare) 0,175, P(jos mare) 0,188, P(rest) 0,637; q50 −13,7 pb; net long −31,7 pb, net short −4,3 pb; alegerea: refuz.
2. **Eticheta** la +60 min (disponibilă exact atunci): −364 pb, clasa „jos mare”.
3. **Execuția virtuală.** Intrarea la emitere + 3 s, ieșirea la +3.603 s. Net long −262,3 pb, net short +226,8 pb. Revizia 1 a adus finanțarea orară, cu aceleași prețuri și ore.
4. **Fișa.** Tip „salt ratat”. Prima alertă la aceeași secundă cu emiterea, după ce prognoza era deja scrisă; prima atingere a pragului la +20 min; ipoteze: necunoscut.

**Migrațiile sunt reversibile:**
- `date/m26/` se poate șterge;
- tabelele noi din `date/m25/continuare.db` (`decizie2`, `executie2`, `rezultat_rev`, `model2`) se pot șterge, iar v1 rămâne;
- `cercetare_m26: false` în setări oprește firul. Aceasta nu e o limită a proprietarului: e un comutator nou de cercetare, implicit pornit.

## 7. Capitole și legături (cererea proprietarului, 14.12, 23:17)

Toată partea M26 e împărțită în 10 capitole: cotații, observator, model, generații, știri, continuare, voci, verificări, companie, panou. Capitolele comunică numai prin contractele scrise într-un singur modul: `pariuai/legaturi.py`. Contractele acoperă:
- funcțiile, cu parametrii lor;
- tabelele, cu coloanele lor;
- cheile fiecărui fișier de stare;
- rutele HTTP;
- cheile citite de panou.

`tests/test_legaturi.py` rulează un ciclu scurt real și verifică faptic fiecare legătură. Verifică și în ambele sensuri dacă panoul citește exact cheile declarate. Supraveghetorul îl rulează înaintea oricărei instalări, așa că o legătură ruptă nu ajunge la stație.

Instalarea din 14.12, 20:42 UTC a fost respinsă corect de supraveghetor. Cauza: un test citea „primul” fișier zilnic, iar ordinea fișierelor diferă între Linux și Windows. Testul citește acum toate partițiile, și a fost verificat pe stație într-o copie separată.

## 8. Pe stație, cu date reale (15.12, 00:20 UTC)

Versiunea `b30257b` a fost instalată la 22:06 UTC și declarată „merge bine” la 22:16 UTC. Observatorul verifică 195 de piețe la fiecare secundă prin WebSocket, cu p99 de aproximativ 117 ms. Starea de la 00:20 UTC:
- **Prognoze și învățare:** au fost notate prognozele emise până la 23:20 UTC (cele mature). Au rezultat 1.940 de actualizări online, ultima la 00:20 UTC.
- **Alerte:** 280 de alerte la nivel de secundă.
- **Generația de la 00:00 UTC:** a rulat și a născut 2 copii. Nu s-a antrenat nimic, pentru că nicio etichetă nu se încheiase înainte de 23:00 UTC; așa funcționează corect purjarea. Prima antrenare reală va fi la 06:00 UTC.
- **Metode:** 14 sunt active în umbră.
- **Contribuția vocilor (M49):** calculată.
- **Verificări active:**
  - abaterea registru–broker (−1,05 USD, cunoscută);
  - întreruperile de la repornirile supraveghetorului;
  - blocaje SQLite.

Verdictul economic: nedovedit. Detaliile sunt în `MANDAT_26_manifest.json`.
