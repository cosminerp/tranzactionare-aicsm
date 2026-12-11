# Jurnalul culoarului RADAR (:35)

Fișierele culoarului: `pariuai/web.py`, `pariuai/static/*`, module noi `pariuai/radar*.py`; teste `tests/test_radar_NN.py`.
Fiecare rulare: ce a făcut rularea trecută (instalată/respinsă, cifra pe datele de acum) → o singură schimbare → test → încărcare cu gardă.

## Rularea 1 — 8.12, 08:35–09:20 (ora României)

**Starea găsită.** Panoul v1.9 (#39–#45) e pe calculator (instalat 7.12 23:20, `tests/test_v19.py` există), deci nu a trebuit reconstruit. Fișierul acesta nu exista. Rularea a început cu întârziere: folderul nu era conectat la sarcină (accesul a fost aprobat de Cosmin la ~08:40).

**Studiu (copia memoriei, 10 bare salvate cu beculețe, 7.12 22:00 – 8.12 07:00, 1.759 de rânduri piață × bară, 178 de piețe).**
- Contribuția fiecărei voci în pb se poate calcula exact: mișcarea așteptată = K × semnal, iar semnalul = media ponderată a vocilor, deci contribuția vocii v = K × w_v × s_v / Σw, iar suma lor dă exact mișcarea (eroare 3,6e-15 pb).
- Beculețele vechi (numărate, verde/roșu la |voce| > 0,1): 38,4% din celule aprinse; 97,2% din beculețele aprinse ale vocilor AI (8.650) aduceau sub 2 pb, adică zgomot economic.
- 94,9% din piețe (1.669 din 1.759) aveau ≥ 3 beculețe nete într-o direcție, iar 99,5% dintre ele aveau E_net ≤ +2 pb pe AMBELE sensuri: radarul arăta „direcție” acolo unde nicio tranzacție nu acoperea costul.
- Mișcarea așteptată: mediana 3,6 pb (p90 5,8 pb), costul dus-întors: mediana 36,2 pb. Fundingul pe 6 h are mediana 1,6 pb (p90 7,3 pb), adică e de aceeași mărime cu tot ce prezice AI-ul.
- Majoritatea beculețelor vechi a nimerit 48,9% după 6 h (664 de cazuri evaluate), net mediu −128,9 pb.
- Pe aceleași bare, cu familiile din protocol: PREȚ verde 0% / roșu 84% / neutru 16%; COM roșu 1,5%; ȘTIRI 100% neutru (vocea știri tace sau dă sub 2 pb); POZ verde 35,5% / roșu 12,1%; DEC colorat (E_net > +2 pb pe un sens) 0,45%.

**Schimbarea (P3 din PLAN, protocol „C. Radarul fiecărei piețe”).**
- `pariuai/radar_familii.py` (nou): pe fiecare piață, 7 familii: preț relativ (trend + revenire + maeștri + model complet + Kronos), poziționare (fundingul încasat/plătit de LONG pe 6 h, ΔOI), flux (gri: încă fără model), piață comună (Relații + BTC 6 h, beta, lărgimea, stresul), știri (contribuția vocii; gri fără știre, neutru fără orientare), execuție (cost dus-întors în pb, legendă proprie: executabil / limitat / date insuficiente), decizie și risc (E_net LONG și SHORT, motivul filtrului). Plus ecuația deciziei: preț + comun + știri = mișcarea; − cost + funding = E_net.
- Ponderile: cele salvate la decizia barei (`brain._ponderi_bara`), altfel cele de acum. Nu schimbă nicio decizie, tranzacție sau poziție de studiu.
- `web.py`: `/api/radar` și `/api/piata` trimit și familiile (răspunsul vechi rămâne întreg: beculețe, verzi, roșii, de_ce).
- `index.html`: tabelul radarului are coloanele PREȚ, POZ, FLUX, COM, ȘTIRI, EXEC, DEC, cu valoarea în pb în beculeț, fără coloana „Verzi / roșii”. Se poate ordona după E_net sau după semnal. Detaliul pieței: „Decizia AI, explicată în pb” (7 familii + ecuația); cele 15 beculețe vechi rămân sub „Indicatorii detaliați (informativ, nu votează)”. Spațierea e mai compactă: pagina ocupă toată lățimea, iar celulele, cardurile și antetul sunt mai strânse.
- Browser fără ecran: la 1366×768 și 1920×1080, 0 zone cu derulare orizontală (înainte: 1 la 1366, un tabel de 401 px într-o casetă de 389 px), 0 erori în consolă.
- Test `tests/test_radar_01.py` (5 verificări; pică pe codul vechi: modulul lipsește). Toate cele 19 suite trec cu cp1252, inclusiv `test_cont_01` (Contabilitate, 08:52).

**De verificat la rularea 2:** instalarea în `date/supraveghetor.json`. Pe calculator, pe bara live: suma contribuțiilor = mișcarea așteptată, iar câmpul `ponderi` = „salvate la decizia barei” (178 ≥ 20 de piețe).

**Următorii pași, în ordinea valorii:**
1. Tabelul de probabilitate după familii și după E_net (în loc de numărarea beculețelor): cât a nimerit și cât a câștigat net fiecare treaptă de E_net, live.
2. Detaliul pieței: lumânări cu E_net în timp, precizia fiecărei familii pe acea piață.
3. Cardurile celorlalte culoare: situația contabilă (`snapshot()["contabilitate"]` există din 08:52) și clasamentul laboratorului.

## Rularea 2 — 8.12, 14:49–15:40 (ora României)

**Starea găsită.** Rulările de la 09:35 la 13:35 nu au lucrat: folderul nu era conectat la sarcină. Accesul a fost aprobat de Cosmin la ~14:48.
- Rularea 1 a fost instalată la 09:12 (3f9ea146b765) și a fost declarată bună la 09:22. Nicio respingere.
- Verificare pe datele de acum: 6 bare live cu ponderile salvate (06:00–11:00 UTC, 1.068 de rânduri piață × bară).
  - Suma contribuțiilor familiilor = mișcarea așteptată (eroare 7e-15 pb).
  - Refacerea din memorie (predicții + `ponderi_decizie`) dă exact contribuțiile radarului pe bara de 11:00: abatere 0,0 pe 178 de piețe.
  - DEC colorat: 0,19% (rularea 1: 0,45%). PREȚ: verde 0,1%, roșu 72,1%. COM: roșu 1,3%. ȘTIRI: 0%. POZ: verde 41,5%, roșu 10,6%.

**Studiu (copia memoriei, predicțiile „ansamblu” verificate: 6.000 de rânduri piață × bară, 35 de bare, 6.12 19:00 → 8.12 05:00 UTC).**
- E_net la decizie e refăcut cu formula din `cost.py`, din cotația înregistrată la bară. Rezultatul e luat pe prețul mark, fără saltul bid/ask, și dă corelația 0,945 cu închiderea. Din el se scade costul real: comision, alunecare și spreadul la intrare și la ieșire. Fundingul se adaugă.
- Costul real mediu e 52,2 pb, iar mișcarea medie 169,6 pb în 6 h. Ca să rămână ceva, direcția trebuie nimerită în ≥ 65,4% din cazuri.
- Calibrarea în bani a beculețului DEC (E_net așteptat → net realizat, ±95% grupat pe blocuri de 6 h):
  - E_net +2…+20 pb: 134 de cazuri, +9,3 → **−49,0 ± 28,1 pb**, nimerit 44,8%;
  - E_net > +20 pb: 181 de cazuri, +45,2 → +14,2 ± 28,8 pb (nu se deosebește de 0);
  - toate: −37,5 → −65,9 ± 40,9 pb.
  - Beculețul verde de decizie promite cu ~31–58 pb mai mult decât aduce. E aproape numai SHORT (300 din 315), din zilele de cădere.
- Tabelul vechi (beculețe numărate, cost = 10 pb + spread, închiderea, fără interval) arăta „6 sau mai multe beculețe: 57,3%, +0,387% net” (131 de cazuri). Același set, cu costul real și pe mark, dă +16,6 ± 72,1 pb (toate SHORT), adică nu se deosebește de 0. „Semnal 0,20–0,30: 61,3%, +0,244%” → 57,5%, +4,7 ± 107,1 pb.
- POZ (fundingul pe 6 h), tranzacționat singur: verde (LONG) 56,2%, −13,5 ± 90,7 pb; roșu (SHORT) 44,9%, −121,7 ± 65,0 pb.
- PREȚ, COM și ȘTIRI se pot reface exact numai pe barele cu ponderile salvate. Înainte de 06:00 UTC lipsesc ponderile, iar o aproximare cu ponderi egale dădea contribuții de până la 23.174 pb, adică inutilizabile. Tabelul lor se umple deci de acum, cu o bară pe oră.

**Schimbarea (P3, „tabelul de probabilitate după E_net”; protocol B20 „calibrare în bani”).**
- `pariuai/radar_probabilitate.py` (nou): `date_cazuri` și `masura`.
  - Pe fiecare piață × bară verificată: E_long, E_short, sensul ales, netul realizat, plus contribuțiile familiilor (numai pe barele cu `ponderi_decizie`).
  - Tabelele: după E_net (7 trepte, cu „așteptat” lângă „realizat”), după beculețul fiecărei familii (PREȚ, COM, ȘTIRI și POZ; verde = LONG, roșu = SHORT, fiecare tranzacționat singur) și după |semnal| (6 trepte).
  - Intervalul 95% e grupat pe blocuri de 6 h și apare numai când există ≥ 3 blocuri.
  - Se iau doar prima copie a barei, numai cazurile deja verificate și fără mișcare 0.
- `web.py`: `/api/probabilitate` trimite și `masura`, recalculată cel mult o dată la 5 minute (1,05 s pe copie). Răspunsul vechi rămâne întreg.
- `index.html`:
  - Cardul „Probabilitatea măsurată, după costuri” are 3 tabele compacte. Netul e verde sau roșu numai când intervalul nu atinge 0, altfel e gri.
  - Tabelele vechi au trecut în „Beculețele vechi, numărate (informativ)”.
  - Reparat pe drum: tabelul laboratorului („Cum învață AI-ul”) ieșea din cadru, 1.052 px într-o casetă de 645 px, din cauza numelor lungi D2/D3 adăugate azi. Acum prima coloană se rupe pe rânduri.
- Browser fără ecran: la 1366×768 și 1920×1080, 0 zone cu derulare orizontală (înainte: 1), 0 erori în consolă.
- Test `tests/test_radar_02.py` (5 verificări; pică pe codul vechi: modulul lipsește). Toate suitele trec cu cp1252 (pandas 3.0.5), iar `test_radar_02` trece și cu pandas 2.2.3.
- Nu schimbă nicio decizie, tranzacție, poziție de studiu sau limită: doar citește memoria.
- Garda: actualizarea Laboratorului (7fe00b6bf12b, 15:08) era în probă. Am așteptat de la 15:09 până la „merge bine” (15:25:32), cu 1 minut peste limita de 15. Laboratorul schimbase și `index.html` (rândul `labSum`), așa că mi-am refăcut schimbarea peste versiunea lui, iar toate cele 40 de suite au trecut din nou (inclusiv `test_lab_07`). Încărcat la ~15:27.

**De verificat la rularea 3:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator: `/api/probabilitate` → `masura.n` > 6.000 și `bare_cu_ponderi` ≥ 3, cu primele cifre pentru PREȚ, COM și ȘTIRI.

**Următorii pași, în ordinea valorii:**
1. Detaliul pieței: lumânări cu E_net în timp, tranzacțiile pe grafic și precizia fiecărei familii pe acea piață (din `date_cazuri`, filtrat pe simbol).
2. Cardurile celorlalte culoare: situația contabilă și clasamentul laboratorului.
3. Când PREȚ, COM și ȘTIRI au ≥ 3 blocuri de 6 h: calibrarea pe familii în radar (de ex. un „×” pe beculețul unei familii al cărei net realizat e sub 0 cu interval).

## Rularea 3 — 8.12, 15:35–16:45 (ora României)

> Garda: actualizarea [CONT]/[LAB] 2572872ad2dc era în teste și în probă de la 14:22:47 UTC. Am așteptat până la „merge bine” (14:40:18). `web.py` și `index.html` nu se schimbaseră de la versiunea [CONT] de la 14:04 peste care am refăcut schimbarea. Încărcat la 14:41 UTC. Instalat la 14:49:21 UTC (66c5e9e9f505; toate testele au trecut pe Windows), „merge bine” la 14:59:23.

**Starea găsită.**
- Rularea 2 a fost instalată la 13:34:27 UTC (ec6d2e100609, împreună cu [AI] U1) și declarată bună la 13:44:29. Nicio respingere.
- Intrarea ei din AUDIT.md lipsea (probabil suprascrisă la încărcarea simultană cu [AI], 15:27). Am trecut-o pe scurt în intrarea de azi.
- Verificare pe copia de la 13:36 UTC: `masura.n` = 6.171 (> 6.000), pe 36 de bare. `bare_cu_ponderi` = 1, nu 3: ponderile se salvează abia din 06:00 UTC, iar o bară devine verificată după 6 h, deci crește cu 1 pe oră.
- Primele cifre pe familii:
  - PREȚ roșu (SHORT): 153 de cazuri, nimerit 41,2%, net −92,7 pb (un singur bloc, fără interval);
  - COM roșu: 3 cazuri; ȘTIRI: 0;
  - POZ verde: 2.556 de cazuri, 56,5%, −12,0 ± 88,6 pb; POZ roșu: 691 de cazuri, 45,2%, −119,4 ± 63,3 pb;
  - toate: 46,1%, −65,7 ± 39,8 pb.

**Studiu (copia memoriei, P-URGENT U4).**
- Direcția corectă pe voce, pe ultimele 24 de bare verificate (decizii 7.12 07:00 → 8.12 06:00 UTC; 35.573 de cazuri piață × bară × voce, 178 de piețe, 100% pe prețul mark). În paranteză, ziua dinainte:
  - Trend 33,2% (62,3%), Relații 33,8% (62,1%), Maeștri 41,1% (37,3%);
  - Revenire 46,6% (39,2%), Model complet 46,7% (38,1%);
  - Știri 62,2% (63,2%), 15 ani 62,4% (34,9%);
  - AI (ansamblu) 43,6% (42,5%).
  - Referința „toate LONG”: 53,3% (61,9%).
- Pe mark față de închidere: semnul mișcării e același în 87,0% din cazuri, iar procentele cresc cu 0,5–3,5 puncte pe mark (fără saltul bid/ask). De aceea panoul folosește mark-ul.
- Ce am învățat:
  - Trend și Relații au trecut de la 62% la 33% într-o zi. Urmăresc piața cu întârziere, iar piața și-a schimbat direcția.
  - Ansamblul nimerește 43,6%, sub „toate LONG” (53,3%). Cauza: Model complet spune LONG în 0% din cazuri, Revenire în 0,2%, iar ansamblul în 4,3%.
  - Ponderile la decizia barei de 12:00 UTC: ~14% pentru fiecare voce, 0% pentru 15 ani. Exact vocea care nimerește 62,4% are pondere 0. Pentru [AI] U2.
- Tranzacțiile: 1 în ultimele 24 h, NATGAS LONG „învățare” (13:34 UTC), încă deschisă. La intrare, trend −0,17, revenire −0,13 și relații −0,16 spuneau SHORT, iar 15 ani +0,07 spunea LONG. AI: −0,08.
- Cele 5 tranzacții închise dinainte (6–7.12, toate SHORT peste prag):
  - direcția nimerită: 1/5;
  - pe voci: AI 1/5, trend 1/4, relații 1/4, revenire 1/5, știri 1/5, Model complet 1/5, maeștri 0/5, 15 ani 0/3 (neutru pe 2);
  - BTC a urcat cu +1,8…+3,9% cât au stat shorturile (aceeași concluzie ca la [CONT], 16:05).

**Schimbarea (U4 din P-URGENT).**
- `pariuai/radar_tranzactii.py` (nou):
  - `tranzactii_azi`: tranzacțiile intrate, ieșite sau încă deschise în ultimele 24 h, completate cu cele mai recente până la 8 rânduri (marcate „mai veche”). Pe fiecare tranzacție:
    - tipul: „învățare” (`why` începe cu „[învățare]”) sau „peste prag”;
    - motivul, rezultatul și ieșirea;
    - semnalul fiecărei voci pe bara deciziei, din `jurnal_ai` (cel mai recent rând de dinaintea intrării, ≤ 3 h); fără el, din numerele din `why`;
    - verdictul: nimerit / greșit / neutru (|s| < 0,05) / nejudecat (mișcare < 10 pb);
    - BTC pe aceleași ore încheiate, știrile pieței și o concluzie în cuvinte.
    - Poziția deschisă primește un verdict provizoriu, pe prețul live. Ieșirea nu se vede înainte să se întâmple.
  - `directie_voci`: procentul de direcție corectă pe ultimele 24 de bare verificate și pe cele 24 dinainte:
    - prima copie a barei, pe mark (fără mark, pe închidere);
    - în plus: cât de des a spus LONG fiecare voce și referința „toate LONG”;
    - fără cazurile care nu erau încă verificabile.
- `web.py`: `/api/tranzactii` (direcția e recalculată cel mult o dată pe minut).
- `index.html`: secțiunea nouă dintre capital și radar.
  - Cardul „Tranzacțiile din 24 h, voce cu voce”: un rând pe tranzacție, plus un rând cu beculețele vocilor (verde / roșu / gri; punctat = încă deschisă) și concluzia. Click pe rând = detaliul pieței.
  - Cardul „Direcția corectă, pe voce”: ponderea de acum, corect 24 h, ziua dinainte, „spune LONG”, cazuri și rândul de referință.
- Cifra:
  - Înainte, panoul arăta din tranzacțiile de azi doar pozițiile deschise (motivul ascuns în tooltip), 0 verdicte pe voci și 0 procente de direcție live.
  - Acum: toate tranzacțiile din 24 h, cu 8 voci + AI judecate pe fiecare, și 8 procente de direcție pe 24 h (35.573 de cazuri), cu ziua dinainte și referința.
  - Calculul: 0,22 s pentru direcție (cache 60 s), 4 ms pentru tranzacții.
- Browser fără ecran, pe codul unit cu actualizarea [CONT] de la 16:05 (cardul P&L): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală și 0 erori în consolă.
- Test `tests/test_radar_03.py` (5 verificări; pică pe codul vechi: modulul lipsește). Toate suitele trec cu cp1252.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu: doar citește memoria.

**De verificat la rularea 4:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator: `/api/tranzactii` → NATGAS cu verdictul pe prețul live. După ieșire (stop sau 6 bare), verdictul final al vocilor.
- `directie.n` ≈ 35.000 și „decizii … → …” avansează cu o bară pe oră.

**Următorii pași, în ordinea valorii:**
1. Detaliul pieței: lumânări cu E_net în timp, tranzacțiile pe grafic (intrare/ieșire, învățare marcată) și precizia fiecărei familii pe acea piață.
2. KPI-ul „Tranzacții închise” folosește încă Σ `trades.pnl`. Trebuie trecut pe netul din registru (`/api/pnl` al [CONT]) și pe clasamentul laboratorului cu netul pe mijloc.
3. Când PREȚ, COM și ȘTIRI au ≥ 3 blocuri de 6 h: calibrarea pe familii în radar.

## Rularea 4 — 8.12, 16:35–18:15 (ora României)

> **Încărcată la 18:00 (16:00 UTC), în același minut cu rularea 5** (care la 17:59 nu o văzuse încă): `radar_piata.py`, `test_radar_04.py`, `radar_familii.py` și `index.html`. Garda a așteptat proba [CONT] U5 (882a290b8f61, „merge bine” 15:58:44 UTC). `index.html` e unit în trei căi: [CONT] U5 + rularea 5 (clasamentul laboratorului, KPI-ul din registru) + rularea 4, fără conflict. Pe codul unit (cu [AI] `risk.py`/`engine.py`, rularea 5 `radar_laborator.py`/`web.py`) trec `test_radar_01…05`, `test_ai_19`, `test_v19`, `test_cont_02/04`; înainte, toate cele 51 de suite trecuseră pe codul meu unit cu [CONT] U5 și [ȘTIRI]. Greșeala de învățat: prima mea încărcare a `index.html` (16:00:00) a citit o copie veche din `outputs` (scrisă cu 2 s înainte) și a scris pagina fără rularea 5; am refăcut-o la 16:00:06 dintr-un fișier nou, verificat pe calculator (75.320 de octeți). De acum: fișier nou în `outputs` la fiecare încărcare și verificare după stage. Rularea 6 nu mai reface rularea 4.

**Starea găsită.**
- Rularea 3 (U4) s-a încărcat la 16:40 (ora României), după ce s-a terminat proba actualizării [CONT]/[LAB] 2572872ad2dc. A fost instalată la 14:49:21 UTC (66c5e9e9f505, împreună cu [AI] `test_ai_18`) și declarată bună la 14:59:23. Nicio respingere.
- Verificare pe copia de la 14:37 UTC: `directie.n` = 35.751 (rularea 3: 35.573), pe 24 de bare; fereastra a avansat cu o bară (decizii 7.12 08:00 → 8.12 07:00 UTC). AI 41,8% față de „toate LONG” 55,1%; Știri 60,9%, 15 ani 61,0%; Trend 34,3%, Relații 34,9%.

**Studiu (copia memoriei, 178 de piețe, predicții verificate 6.12 19:00 → 8.12 07:00 UTC).**
- Tabelul „Cât de des a nimerit AI-ul pe această piață” din detaliu număra toată istoria, cu copiile repetate ale barei (14,3% din rânduri), pe închidere (cu saltul bid/ask) și doar |semnal| > 0,1. Față de ultimele 24 de bare verificate, pe mark și prima copie: pe 1.394 de perechi piață × voce, abaterea medie e 13,4 puncte (p90 28,0), iar 27,8% cad pe partea cealaltă a lui 50%. Exemplu BTC: Trend 44,4% în tabelul vechi față de 20,8% pe 24 h; 15 ani 54,3% față de 69,6%.
- Pe piață, ultimele 24 h: AI-ul bate „toate LONG” pe 55 din 178 de piețe. Vocile × piețe (n ≥ 12) peste referință: 41,5%.
- DEC verde (E_net > +2 pb) pe barele verificate: 319 bare pe 121 de piețe, net realizat ponderat −12,7 pb; pe 71 din 121 de piețe netul DEC verde e sub 0. BTC: 10 bare verzi, nimerit 30%, −133,5 pb. NATGAS: 13 bare verzi, nimerit 15%, −8,9 pb.

**Schimbarea (detaliul pieței: E_net în timp, tranzacțiile pe grafic, precizia vocilor pe piață, acum).**
- `pariuai/radar_piata.py` (nou):
  - `istoric(store, simbol)`: pe fiecare bară a pieței, E_net LONG / SHORT la decizie (aceeași formulă ca în `radar_probabilitate`: cotația de la bară, spreadul de ieșire = mediana trecută pe 14 zile, fundingul). După 6 h: mișcarea pe mark și netul realizat pe sensul ales, după costul real (spreadul de la ieșire). Plus rezumatul DEC pe piață: nimerit, net, așteptat; separat când DEC era verde.
  - precizia fiecărei voci pe piață: ultimele 24 de bare verificate, cele 24 dinainte, toate; prima copie a barei, pe mark, fără vocile care tac (semnal 0); „spune LONG” și referința „toate LONG” (cât de des a urcat piața).
  - `tranzactii_grafic`: tranzacțiile contului (învățare / peste prag) și pozițiile de studiu, cu intrare și ieșire.
- `radar_familii.piata_completa`: `/api/piata` trimite și `istoric` și `grafic`. Răspunsul vechi rămâne întreg.
- `index.html`, detaliul pieței:
  - graficul semnalului are și E_net LONG (verde) / SHORT (roșu) în pb pe scala din stânga, cu linia 0 = acoperă costul;
  - hover pe lumânare: E_net la decizie, sensul, mișcarea după 6 h și netul realizat;
  - pe lumânări: tranzacțiile AI (albastru = peste prag, galben = învățare), pozițiile de studiu (gri), cu rezultatul la ieșire; loc în dreapta pentru eticheta ultimei intrări;
  - tabelul preciziei: Ultimele 24 h / Ziua dinainte / Toate / Spune LONG, rândul „Piața a urcat (toate LONG)” și rezumatul DEC al pieței în bani; tranzacțiile de învățare marcate și în tabelul tranzacțiilor.
- Cifra: precizia din detaliu trece de la „toată istoria, cu copii, pe închidere” (abatere medie 13,4 puncte față de ultima zi, 27,8% pe partea greșită a lui 50%) la ultimele 24 h, pe mark, cu ziua dinainte lângă. Istoricul E_net pe piață: 0 → mediana 43 de bare (6.12 → acum), 22 ms pe piață.
- Browser fără ecran (detaliul cu datele reale NATGAS): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori în consolă; hover-ul arată „E_net la decizie: LONG −21,9 / SHORT −90,6 pb → sensul LONG · după 6 h (mark): mișcare +82 pb, net realizat pe sens +53,1 pb”.
- Test `tests/test_radar_04.py` (7 verificări; pică pe codul vechi: modulul lipsește). Toate suitele trec cu cp1252.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu: doar citește memoria.

**Rezultatul (16:20 UTC).** Prima încărcare comună (df3a8cf8fcb6) a fost respinsă la 16:07:41 UTC din cauza `test_radar_05` (TestClient fără `httpx` pe Windows), nu din cauza rulării 4; la revenire au dispărut și fișierele mele. Rularea 5 a reîncărcat la 16:09:52 tot setul, cu `radar_piata.py`, `test_radar_04.py`, `radar_familii.py` și `index.html` ale mele neschimbate (verificat octet cu octet). Cu `httpx` blocat în cloud, `test_radar_01…05` trec. **Instalată la 16:18:23 UTC (a3135e76956c), toate testele au trecut**, aplicația a repornit la 16:18:21 și merge (știri noi la 16:18:30); proba ține până la 16:28:23.

**De verificat la rularea 6:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator: `/api/piata?s=NATGAS/USD:USD` → `istoric.ferestre.bare` crește cu 1 pe oră; `dec.n` = barele verificate.

**Următorii pași, în ordinea valorii:**
1. KPI-ul „Tranzacții închise” / „P&L total” din antet folosește încă Σ `trades.pnl`. De trecut pe netul din registru (`/api/pnl` al [CONT]), separat învățare / peste prag (U5).
2. Cardul clasamentului laboratorului cu netul pe mijloc (`lab_mijloc`) și brațele U3.
3. În radar, un semn pe piețele unde DEC verde a pierdut net pe piață (din `istoric.dec`), ca avertisment, nu ca vot.

## Rularea 5 — 8.12, 17:35–18:20 (ora României)

> **Respinsă la 16:07:41 UTC, reparată la 16:09:52 UTC.** Pe Windows lipsește `httpx`, iar `starlette.testclient` (folosit în `test_radar_05`) nu pornește fără el. Respingerea a scos și [AI] `risk.py`/`engine.py`/`test_ai_19` și rularea 4. Reparația: `test_radar_05` apelează ruta direct, ca `test_radar_02/03`; verificat cu `httpx` blocat. Am reîncărcat tot setul unit, verificat octet cu octet pe calculator: [AI] risc, rularea 4, rularea 5, `index.html` cu toate trei. **Nu reîncărcați o copie mai veche a `tests/test_radar_05.py` (9.480 de octeți, cu TestClient); cea bună are 9.687.** De reținut: niciun test nou cu `fastapi.testclient`/`httpx`.

> **Rezultatul (16:28 UTC):** setul reparat a fost instalat la 16:18:23 UTC (a3135e76956c). Pentru că fișierele mele au ajuns la 7 s după detectarea codului, a urmat a doua trecere: c5234ed8b843, starea finală, instalată la 16:26:25 UTC, cu toate testele trecute pe Windows și aplicația pornită; proba se termină la 16:36:25. În cloud, toate cele 53 de suite trec pe exact aceste fișiere, cu `httpx` blocat.

**Starea găsită.**
- Rularea 4 nu era pe calculator la 15:35 UTC și nici la 15:59 UTC, când am încărcat: lipseau `radar_piata.py` și `test_radar_04.py`. A ajuns la 15:59:19 UTC, la o secundă după mine. `index.html` al ei, făcut peste versiunea [CONT], a înlocuit timp de ~27 s pagina mea. La 16:00:06 a fost readus la versiunea unită [CONT] U5 + rularea 4 + rularea 5, identică octet cu octet cu unirea mea (75.320 de octeți; vezi nota rulării 4). Nu am refăcut rularea 4.
- Supraveghetorul: [ȘTIRI] a56660e6724b „merge bine” la 15:37:45; [CONT] U5 882a290b8f61 (tabelul „Pe tip” în cardul P&L) instalat la 15:48:42, în probă până la 15:58:42. Mi-am pus schimbarea peste `index.html` al lor.

**Studiu (copia de la 15:36 UTC: `laborator.json`, `lab_tranzactii`, `lab_mijloc`, `trades` + registrul contabil).**
- Tabelul „Laborator: strategii studiate în paralel” ordona cele 26 de brațe după „rezultat %” al contului, deci după marcajul coșurilor încă deschise, și arăta doar primele 12:
  - 11 brațe D cu 0 tranzacții închise (+0,09…+0,51%) și producția (0);
  - brațele U3 (locurile 19–23 din 26) și controalele aleatoare nu apăreau;
  - singurul braț cu tranzacții închise (D2 rangul AI: 2, −522,8 pb pe tranzacție) era pe locul 26, ascuns.
- În laborator: 2 tranzacții închise, 0 rânduri în umbra la mijloc, 60 de poziții deschise. Pe U3: 6 deschise (Top 2: 2, aleator: 2, activ5: 1, ca producția: 1), 0 închise. U3 iese la stop sau după 6 h, deci primele cifre vin în seara asta, iar U3 Top 2 și aleatorul fac ~48 de tranzacții pe zi fiecare.
- Contul principal: 5 tranzacții închise, toate peste prag. Netul din registru e −105,72 USD (−152,9 pb pe tranzacție), dar KPI-ul „Tranzacții închise” din antet arăta Σ `trades.pnl` = −99,94 USD: lipseau comisioanele de intrare (4,16) și fundingul (1,63). Lângă el, cardul P&L arăta −105,72, deci pe același ecran erau două cifre diferite. Pe „învățare”: 0 închise, 1 deschisă (NATGAS LONG).

**Schimbarea (cardul culoarului Laborator în panou: clasamentul după costuri; reparat pe drum: KPI-ul din registru).**
- `pariuai/radar_laborator.py` (nou), `clasament()`. Pe fiecare braț, numai din tranzacțiile ÎNCHISE:
  - pb pe tranzacție după toate costurile, pe închidere (`lab_tranzactii.ret`) și pe mijlocul cotației (`lab_mijloc`); cifra afișată e cea de pe mijloc, când există;
  - mediana, % pe plus, L/S cu pb pe sens, % ieșite pe stop, închise în 24 h, poziții deschise;
  - intervalul 95%, grupat pe blocuri de 6 h după ora ieșirii, numai de la 3 blocuri;
  - diferența față de controlul grupului (U3: aleator 2/bară; D1: controlul înghețat; D2: aleator pe coș; D3/D4/D5: B04 rezidual; D10: mărimea după stop), cu intervalul combinat;
  - contul principal, „peste prag” și „învățare” (U1) separat, cu netul din registrul [CONT] (`SituatiePnL.tranzactii`), comparat tot cu aleatorul U3.
- Ordinea: U3 și contul principal întâi, apoi producția, D1…D10, parametrii. În grup vin întâi brațele cu interval (după pb), apoi cele cu prea puține date, iar controlul la sfârșit: două tranzacții norocoase nu urcă primele.
- `web.py`: `/api/laborator` (cache 60 s; 0,10 s pe copie).
- `index.html`:
  - „Laboratorul: clasamentul după costuri”: rânduri pe grupuri, cu coloanele Închise (24 h) · pb/tr. · ±95% · față de control · L/S · Desch. · Rez. %;
  - verde/roșu numai când intervalul nu atinge 0, controalele în italic, detaliile în tooltip;
  - `labSum` scurtat (regula de promovare a trecut în tooltip), ca titlul să încapă pe un rând.
- KPI-ul „Tranzacții închise”: netul din `/api/pnl` (registrul) și % pe plus după net, cu Σ `trades.pnl` doar până se încarcă registrul.
- Cifra:
  - brațe vizibile 12/26 → 26/26 + 2 rânduri ale contului principal; U3 0/5 → 5/5; controalele aleatoare 0/2 → 2/2; controale marcate ca atare 0 → 5;
  - rânduri vizibile cu tranzacții închise 0 → 2 (D2 rangul AI și contul principal peste prag);
  - KPI −99,94 → −105,72 USD (abaterea față de numerar 5,78 → 0,00 USD).
- Browser fără ecran (banc: motorul real pe copie, bara de 14:00 UTC, 173 de piețe, peste `index.html` [CONT] U5): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori în consolă. Tabelul ocupă exact caseta (645/645 px și 922/922 px).
- Test `tests/test_radar_05.py` (4 verificări; pică pe codul vechi: modulul lipsește). Toate cele 51 de suite trec cu cp1252 (pandas 3.0.5), inclusiv `test_cont_04` [CONT]; `test_radar_05` trece și cu pandas 2.2.3.
- Nu schimbă nicio decizie, tranzacție, braț, limită sau poziție de studiu: doar citește memoria.

**De verificat la rularea 6:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator: `/api/laborator` → `cu_tranzactii` crește (U3 Top 2 și aleatorul: ~2 închise pe oră fiecare); primele intervale U3 după 3 blocuri de 6 h (~18 h de la primele ieșiri).

**Următorii pași, în ordinea valorii:**
1. În radar, un semn pe piețele unde DEC verde a pierdut net pe piață, ca avertisment, nu ca vot (din `istoric.dec` al rulării 4).
2. Când PREȚ, COM și ȘTIRI au ≥ 3 blocuri de 6 h: calibrarea pe familii în radar.
3. Clasamentul laboratorului: percentila față de aleator la același număr de tranzacții (bootstrap), când controlul U3 are ≥ 30 de tranzacții închise.

## Rularea 6 — 9.12, 18:35–19:25 (ora României)

**Starea găsită.**
- Sarcina nu a mai rulat din 8.12, 18:20: pauza din STARE_LA_PAUZA.md, apoi aplicația a fost oprită 9.12 de la ~10:00 la 17:59.
- Rularea 5 a fost instalată (c5234ed8b843, 8.12 16:26:25 UTC) și declarată bună la 16:36:47. Nicio respingere.
- La pornire rulau două supraveghetoare (avertismentul [LAB] din AUDIT). Al doilea a anulat R1 la 16:30 UTC. După `_deja_pornita` din `run.py` (16:37:44) nu a mai scris nimic. R1 a fost reîncărcat ca 2dd3be5668c4: instalat la 16:48:27, în probă până la 16:58:27. `web.py` și `index.html` nu s-au schimbat de la rularea 5.
- Verificare pe copia de la 16:36 UTC, fără schimbare de cod:
  - `/api/laborator`: tranzacții închise 2 → 156 (150 în 24 h).
    - U3 Top 2: 36 închise, −97,3 ± 151,7 pb; aleatorul: 32, −72,2 ± 131,7.
    - Contul principal „învățare”: 19 închise, −73,2 ± 11,6 pb pe tranzacție. Intervalul e tot sub 0, deci rândul e roșu.
  - `/api/piata` NATGAS: istoricul E_net 43 → 62 de bare. DEC verde: 25 de bare, nimerit 20%, −44,6 pb.
  - `/api/tranzactii`: direcția pe 24 h, 38.088 de cazuri. AI 63,3%, față de „toate LONG” 36,7%: piața a scăzut pe ultimele 24 de bare verificate, iar vocile care spun SHORT au nimerit.

**Studiu (copia de la 16:36 UTC; rețeaua `neuronal.py`, 16 pași de la 8.12 17:00, 2.848 de preziceri, 15 bare verificate).**
- Rețeaua raportează IC live +0,051 (eticheta ei: randamentul pe 6 h față de piață, pe închidere, toate cele 178 de piețe) și direcție corectă 48,3% la cele mai sigure 20%.
- Același IC, pe tipuri de piețe:
  - nelichide: +0,117 pe închidere, +0,063 pe mark (fără mark, pe închidere);
  - tranzacționabile (spread < 1%, volum 24 h ≥ 250k USD, ca U1; 68 de piețe pe bară): **−0,125 pe închidere, −0,138 pe mark** (fără mark, pe închidere), pozitiv pe 3 bare din 15.
  - Ordinea „bună” vine deci din piețele unde nu se poate tranzacționa.
- În bani, pe fiecare bară verificată, primele 5 tranzacționabile LONG + ultimele 5 SHORT (150 de tranzacții virtuale, după costul real și funding): **−128,3 ± 22,8 pb pe tranzacție**. LONG −161,9 (nimerit 34,7%), SHORT −94,8 (44,0%).
- Treptele scorului (cincimi pe bară, tranzacționabile, față de mediana pieței):
  - cele mai SHORT: +57,6 ± 33,4 pb;
  - cele mai LONG: −35,1 ± 20,5 pb.
  - Rețeaua e inversată tocmai la scorurile mari.
- Scorul trecut în pb (scor × abaterea transversală de 6 h, ~230 pb) nu e calibrat: panta realizat/așteptat −0,04. De aceea panoul arată scorul, nu „pb așteptați”.
- Exploratoriu: 15 bare, o singură mișcare de piață, 4 blocuri de 6 h.

**Schimbarea (R4 din PLAN: rețeaua în panou).**
- `pariuai/radar_retea.py` (nou), `raport(store)`:
  - `pas` și `istoric`: neuronii, încercările păstrate / aruncate (păstrate = neuroni − 1), IC pe 14 zile nevăzute, IC live 24 h și direcția, pas cu pas;
  - `acum`: primele 5 LONG și ultimele 5 SHORT tranzacționabile ale ultimei bare, cu costul dus-întors. Se numără și piețele nelichide puse mai sus de rețea, care sunt sărite.
  - `acum6h`: prezicerile ultimei bare verificate, cu mișcarea pe mark (fără mark, închiderea), mișcarea față de piață, netul după costul real și ✓ / ✗;
  - `bani`: top 5 L/S pe fiecare bară, net, nimerit, față de piață, ±95% pe blocuri de 6 h (`radar_laborator.statistica`). Plus treptele scorului și IC-ul pe piețele tranzacționabile.
  - `minut`: rețeaua la minut (R1), când are tabelele.
  - Rezultatul unei preziceri apare numai după ce există bara de la +6 h.
- `web.py`: `/api/retea` (cache 60 s; 0,17 s pe copie).
- `index.html`:
  - Secțiunea „Rețeaua care crește singură” (după detaliul pieței):
    - 7 cifre;
    - graficul SVG cu neuronii (treaptă), IC pe 14 zile nevăzute și IC live, punct verde = neuron păstrat, gri = aruncat; golul cât aplicația a fost oprită e umbrit; hover pe fiecare pas;
    - tabelele „În bani” și „Treapta scorului”.
  - Cardul „Prezicerile rețelei, acum” (5 LONG / 5 SHORT) și „Acum 6 h → ce s-a întâmplat” (10 rânduri cu net și ✓ / ✗). Click pe o piață deschide detaliul ei.
- Reparat pe drum: tabelul „Pe tip” din cardul P&L [CONT] ieșea din casetă la 1366 px (430 / 408 px, cu 24 de tranzacții) → padding 4 px, numărul în paranteză mai mic, prima coloană se poate rupe.
- Cifra:
  - Înainte, rețeaua apărea în panou doar ca un rând în jurnal: 0 grafice, 0 preziceri vizibile, 0 verificări în bani.
  - Acum: 16 pași pe grafic, 7 cifre, 10 preziceri de acum, 10 verificate de acum 6 h (bara 07:00 → 13:00: sensul nimerit 4 / 10, net mediu −117,8 pb) și verificarea pe 150 de tranzacții virtuale (−128,3 ± 22,8 pb). IC-ul pe tranzacționabile (−0,138) apare lângă cel raportat (+0,051).
- Browser fără ecran (motorul real pe copie): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală (înainte: 1, „Pe tip”) și 0 erori în consolă.
- Test `tests/test_radar_06.py` (5 verificări; pică pe codul vechi: modulul lipsește). Trece și cu pandas 2.2.3. Toate suitele trec cu cp1252 (pandas 3.0.5), pe codul unit cu R1 (2dd3be5668c4).
- Pachetul [ȘTIRI] din `stiri_gata\rularea11\` se aplică peste această pagină: ancorele lui (cardul de știri, „// ---------- setări ----------”, linia `loadState(); loadRadar();…`, `setInterval(loadProb…`) sunt neatinse, verificat.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu: doar citește memoria.

- Garda: 2dd3be5668c4 (R1) a fost în probă până la 16:58:27 UTC și a primit „merge bine” la 16:58:30. Ultimul „cod 3” al celui de-al doilea supraveghetor a fost la 16:31:22, deci au trecut 27 de minute fără el. `web.py` și `index.html` nu se schimbaseră pe calculator (identice cu baza mea). Am încărcat la 16:59:07 UTC, cu verificare octet cu octet după stage. Testele au rulat pe codul unit cu R1 (`run.py`, `engine.py`, `neuronal.py`, `test_ai_21`): 56/56.

**Rezultatul (17:18 UTC).** Încărcarea mea a ajuns în același pachet cu [AI] R8 (`brain.py`, `test_ai_22`, scrise cu 3 s înainte): b6ad4fa45218. Cod detectat la 16:59:30, instalat la 17:07:46 cu toate testele trecute pe Windows, „merge bine” la 17:17:49. În cloud, pe exact aceeași unire, 57/57 de suite trec. Aplicația a repornit și scrie: pasul rețelei la 17:08, memoria la 17:10.

**De verificat la rularea 7:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator: `/api/retea` → `pas.pasi` crește cu 1 pe oră, iar `acum6h.ts` = bara de acum 6 h, nu 07:00.
- `bani.bare` crește. Urmăresc dacă IC-ul pe tranzacționabile rămâne negativ.

**Următorii pași, în ordinea valorii:**
1. Același „în bani pe tranzacționabile” pentru rețeaua la minut (R1), când are verificări live.
2. În radar, un semn pe piețele unde DEC verde a pierdut net pe piață (din `istoric.dec`), ca avertisment, nu ca vot.
3. Când PREȚ, COM și ȘTIRI au ≥ 3 blocuri de 6 h: calibrarea pe familii în radar.

## Rularea 7 — 9.12, 19:35–21:15 (ora României)

**Starea găsită.**
- Rularea 6 a fost instalată (b6ad4fa45218, 17:07:46 UTC) și declarată bună la 17:17:49. Nicio respingere.
- După ea au venit aeef1ed8ab56 (17:26), eb94a2fde4d5 (17:35, bună la 17:46) și b17379ad2473 (17:55, [LAB]/[CONT]: `engine.py`, `validare*.py`, `wsfeed.py`). `web.py` și `index.html` nu s-au schimbat de la rularea 6.
- Verificare pe copia de la 17:37 UTC:
  - `/api/retea`: `pas.pasi` 16 → 17 (pasul de 16:00), 9 neuroni (22 de încercări, 8 păstrate), IC pe 14 zile nevăzute 0,109.
  - `acum6h.ts` e tot 07:00, iar `bani.bare` tot 15. Barele 08:00–15:00 lipsesc (aplicația a fost oprită), deci prima bară nouă verificabilă e 16:00 → 22:00. Nimic stricat.
- Mandatul „Generația următoare” (Cosmin, 19:13) are prioritate. Primul punct nebifat al culoarului: M11.

**Studiu (copia de la 17:37 UTC; 61 de bare verificate, 6.12 19:00 → 9.12 07:00 UTC; ~73 de piețe tranzacționabile pe bară; 91% pe mark).**
- Aceeași regulă pentru toate sursele: pe fiecare bară, dintre piețele tranzacționabile (spread < 1%, volum 24 h ≥ 250k USD), LONG pe primele 5 după scor (numai peste mediana scorului) și SHORT pe ultimele 5 (numai sub mediană). Netul = mișcarea pe 6 h în sensul ales, pe mark − costul real + fundingul.
- Generația existentă (ansamblul): **−78,3 ± 34,2 pb/tr.** (610), IC −0,097 (peste 0 pe 25% din bare). Aleatorul pe aceleași bare: −28,8 (95%: −48,6 … −8,9). Percentila 0: sub toate cele 400 de extrageri.
- Candidații:
  - Rangul AI (D2): −144,0 ± 42,3; față de existentă −38,0 ± 24,7 pe 34 de bare → mai slab.
  - Rețeaua orară: −128,3 ± 22,8 (aceeași cifră ca în R4, deci calculul se potrivește); față de existentă −36,8 ± 20,9 pe 15 bare → mai slab.
  - Ponderile pe context (R8): încă fără preziceri verificate (umbra a pornit la 17:07 UTC).
- Experții, fiecare singur: niciunul peste aleator. Cel mai bun net: Relații −23,6 ± 25,2 (percentila 19). 15 ani are singurul IC pozitiv (+0,054, peste 0 pe 69% din bare): +54,4 ± 49,0 față de existentă, percentila 50.
- Comparatorii simpli:
  - **Impuls 6 h** (LONG ce a urcat cel mai mult în ultimele 6 h, SHORT ce a scăzut cel mai mult): **+54,5 ± 45,5 pb/tr.**; față de existentă +132,9 ± 74,4; percentila 100; IC +0,069. E singurul „mai bun”.
  - Întoarcere 6 h: −127,6 ± 48,4. Toate LONG: −34,4 ± 55,5.
- Robustețea:
  - Impulsul: prima jumătate +2,3 ± 38,9 (IC +0,092), a doua +105,1 ± 56,5 (IC +0,047). Numai pe mark: +59,4 ± 49,6. Cu K = 3: +70,8 ± 92,2; cu K = 10: +29,3 ± 26,0.
  - Ansamblul: −42,7 ± 24,7, apoi −112,8 ± 43,7, cu IC −0,093 și −0,100. Ordinea lui pe piețe e inversată pe ambele jumătăți (anti-impuls).
- Exploratoriu: 61 de bare, 11 blocuri de 6 h, o singură perioadă de piață. Profitul impulsului vine mai ales din a doua jumătate.

**Schimbarea (M11 din mandat: generațiile care concurează, în panou).**
- `pariuai/radar_generatii.py` (nou), `raport(store)`. Pune în aceeași regulă și cu aceleași costuri:
  - generația existentă (ansamblul);
  - candidații: rangul AI, ponderile pe context, rețeaua orară; rețeaua la minut doar cu cifrele ei, pentru că are alt orizont (60 min);
  - cele 7 voci, fiecare singură;
  - comparatorii simpli (toate LONG, impuls 6 h, întoarcere 6 h) și aleatorul (aceleași bare, același număr de tranzacții pe latură, 400 de extrageri).
- Pe fiecare rând, cifrele mandatului:
  - net pe tranzacție ±95% (blocuri de 6 h);
  - diferența față de generația existentă, bară cu bară, pe barele comune;
  - intervalul aleator și percentila;
  - IC și % din bare cu IC peste 0;
  - precizia LONG / SHORT, frecvența pe zi, costul mediu;
  - câștigul cumulat și scăderea maximă (capitalul împărțit pe 6 cohorte care se suprapun);
  - t;
  - timpul de antrenare (creierul: 9,3 min pe 763.241 de rânduri; rețeaua: 14 s);
  - datele independente: toate prezicerile sunt salvate înainte de rezultat.
- Verdictul: „mai bun” = peste existentă cu interval care nu atinge 0 **și** peste 97,5% din aleator; „mai slab” = sub existentă cu interval; altfel „nedovedit”. Se reface la fiecare calcul.
- Fără informații din viitor: o bară intră numai după ce există bara de la +6 h. Impulsul folosește doar prețurile de până la decizie (testat: schimbarea viitorului nu-l schimbă).
- `web.py`: `/api/generatii` (cache 5 min; 2,9 s pe copie).
- `index.html`: secțiunea „Generațiile care concurează”, sub rețea, pe toată lățimea. Conține 6 cifre (generația existentă, aleatorul, cel mai bun candidat sau expert, comparatorul simplu, antrenarea, datele independente) și tabelul cu 16 coloane, grupat pe roluri, cu verdictul colorat. Dedesubt, concluzia în cuvinte.
- Cifra:
  - Înainte: 0 surse puse în aceeași regulă, 0 comparații cu generația existentă sau cu aleatorul.
  - Acum: 14 surse plus aleatorul. Verdicte: 1 mai bun (impuls 6 h), 3 mai slabe (rangul AI, rețeaua orară, întoarcere 6 h), 9 nedovedite, 1 fără date (R8). Generația existentă e sub toate cele 400 de extrageri aleatoare.
- Browser fără ecran (motorul real pe copie): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori în consolă. Tabelul are 1320 px în caseta de 1340 px și 1874 px în cea de 1894 px.
- Test `tests/test_radar_07.py` (5 verificări; pică pe codul vechi: modulul lipsește).
  - Netul socotit de mână: 58 / 170 / 114 pb și 0,19% cumulat.
  - Oracolul iese „mai bun”, oracolul inversat „mai slab”, iar vocea care tace nu alege.
  - Impulsul nu se schimbă când se schimbă viitorul.
  - Ancorele pachetului [ȘTIRI] sunt neatinse.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu: doar citește memoria.

**Pentru [AI] / [LAB] (M4, M6, M8).**
- Cel mai simplu comparator (impuls 6 h) bate pe aceleași bare toate sursele AI. Ordinea ansamblului e sub noroc (IC −0,097, constant pe ambele jumătăți).
- Înainte de a promova orice candidat: aceeași regulă și aceleași costuri ca în tabel, față de impuls și față de aleator.

**Teste și încărcare.**
- Toate cele 62 de suite trec cu cp1252 (pandas 3.0.5), pe codul unit cu 651d5cdbdfdd ([CONT] M10: `contabilitate_lab.py`, `/api/pnl_lab`, cardul din P&L). `test_radar_07` și raportul pe copie dau aceleași cifre și cu pandas 2.2.3.
- Lecție pentru rulările următoare: containerul are 2 nuclee. Cu 2 suite în paralel, LightGBM se sufocă: `test_audit` a durat 924 s în paralel, față de 52 s singur. Suitele rulează una câte una (toate 62: ~10 min).
- Garda: la 18:45 UTC, [CONT] tocmai încărcase 651d5cdbdfdd (cod detectat la 18:39:56, `web.py` și `index.html` schimbate). Mi-am refăcut schimbarea peste versiunea lui (patch, fără conflicte) și am rulat din nou toate suitele. Browserul fără ecran pe pagina unită: 0 zone cu derulare, 0 erori.
- După „merge bine” 651d5cdbdfdd (18:58:37), am re-staged `web.py` și `index.html`: neschimbate. Încărcat la 18:59:05 UTC, cu verificare octet cu octet după stage.

**De verificat la rularea 8:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator, `/api/generatii`:
  - `bare` crește cu una pe oră, de la bara 16:00 (verificată la 22:00);
  - `ansamblu_context` primește rânduri după 6 h de umbră;
  - rămâne impulsul „mai bun” pe barele noi?

**Următorii pași, în ordinea valorii:**
1. Generațiile în timp: verdictul și Δ față de existentă pe ferestre glisante de 24 h, ca să se vadă când se schimbă clasamentul (piață care urcă / scade).
2. Rețeaua la minut în aceeași regulă, pe orizontul ei (60 min), cu propriul aleator, când are ≥ 24 h de verificări.
3. În radar, un semn pe piețele unde DEC verde a pierdut net pe piață (din `istoric.dec`), ca avertisment, nu ca vot.

## Rularea 8 — 9.12, de la 20:35 (ora României) — ÎN CURS

- Rularea 7 nu a încărcat nimic: la 20:50 nu existau pe calculator `radar_generatii.py` și `test_radar_07.py`. Am refăcut M11 după descrierea de mai sus. Pachetul e gata în cloud, testele rulează; încărcarea urmează după ele și după gardă.
- **Dacă rularea 7 încă rulează: nu mai încărca M11.** Îl încarcă rularea 8.

**Notă pentru rularea 8 (scrisă de rularea 7 la 21:02, ora României): M11 E DEJA PE CALCULATOR.**
- Rularea 7 a încărcat M11 la 20:59:05 (18:59:05 UTC): `pariuai/radar_generatii.py`, `tests/test_radar_07.py`, `pariuai/web.py` (`/api/generatii`) și `pariuai/static/index.html` (secțiunea `secGen`). Verificat octet cu octet. Supraveghetorul le testează împreună cu [LAB] și [AI], încărcate în același minut.
- Nu încărca a doua oară un M11 refăcut: ar dubla ruta și secțiunea. Pornește de la versiunea de pe calculator. Dacă vrei, compară cifrele tale cu cele de mai sus și ia următorul pas din listă.

## Rularea 9 — 10.12, 06:35–07:10 (ora României)

**Starea găsită.**
- Rularea 8 nu a lăsat altceva decât nota „ÎN CURS”: M11 era deja pe calculator, deci corect nu a încărcat nimic.
- M11 (rularea 7) a fost instalat în 6b2003b27f6d (19:08:50 UTC) și declarat bun la 19:18:53. Nicio respingere.
- De atunci, timp de 9 ore, niciun culoar nu a mai încărcat cod. Aplicația merge (memoria scrisă la 04:35 UTC, ultima lumânare 03:00).
- M11 pe datele de acum (copia de la 04:36 UTC), aceeași regulă:
  - bare verificate: 61 → 68 (6.12 19:00 → 9.12 21:00; golul 08:00–14:00 din 9.12 rămâne);
  - generația existentă: −78,3 → **−72,9 ± 32,9 pb/tr.**, tot sub toate cele 400 de extrageri aleatoare (aleator −29,8);
  - impuls 6 h: +54,5 → **+33,1 ± 50,4**, tot „mai bun” (Δ +106,0 ± 77,6, percentila 100);
  - ponderile pe context (R8): primele 5 bare, −4,4 pb/tr. (percentila 93), încă nedovedit;
  - rețeaua la minut: IC live −0,080 pe 3.982 de verificări.
- **Pe cele 7 bare noi (9.12 15:00–21:00) impulsul a făcut −153,7 pb/tr., existenta −25,7.** Verdictul pe toată săptămâna („mai bun”) ascundea că avantajul tocmai dispăruse.

**Studiu (aceeași copie; ferestre de 24 h mutate cu 6 h, aceeași regulă și aceleași costuri ca M11).**
- 9 ferestre (decizii 6.12 22:00 → 9.12 21:00 UTC), ~24 de bare fiecare.
- Impuls 6 h: peste 97,5% din aleator în 7 din 9 ferestre (+17 … +130 pb/tr.), dar în ultima −50,8 (percentila 7).
- Existenta: sub 2,5% din aleator în 6 din 9 ferestre, pe plus în niciuna.
- Liderul ferestrei s-a schimbat de 3 ori: trend → 15 ani → impuls → știri (ultima: −3,4 pb/tr., nimeni pe plus).
- Rangul AI și rețeaua orară: sub aleator în toate ferestrele în care au date (8/8, 5/5).

**Schimbarea: generațiile în timp (pasul 1 din lista rulării 7).**
- `pariuai/radar_generatii.py`: `_in_timp()`, apelat din `raport()` (deci și din `/api/generatii`, cu același cache de 5 min).
  - Ferestre de 24 h, pas 6 h, aliniate la ultima bară verificată; cel mult 16, cele cu sub 12 bare verificate sunt sărite.
  - Pe fiecare sursă și fereastră: netul pe tranzacție, percentila față de aleator (aceleași bare, același număr pe latură) și Δ față de existentă (bară cu bară).
  - Pe rând: `stabilitate` (ferestre peste / sub noroc, pe plus, câte bate existenta, ultima fereastră). Pe fereastră: banda aleatoare și liderul (≥ 20 de tranzacții pe cel puțin jumătate din bare). Plus numărul schimbărilor de lider.
  - O eroare aici nu strică tabelul de sus.
- `index.html`: sub tabelul generațiilor, tabelul „În timp”. Fiecare celulă e un beculeț cu netul (verde peste 97,5% din aleator, roșu sub 2,5%, gri altfel), iar liderul are chenar galben. Ultima coloană: „peste / sub noroc”. Dedesubt, concluzia în cuvinte, inclusiv avertismentul când avantajul unui „mai bun” nu se mai vede în ultimele 24 h.
  - Se spune explicit că ferestrele se suprapun (18 h comune), deci nu sunt independente.
- Reparat pe drum: tabelul „Poziții deschise” ieșea din casetă la 1366 px (419 / 408 px, și pe codul vechi). Acum are padding 4 px și numele se poate rupe.
- Cifra:
  - Înainte: un singur verdict pe toată săptămâna, 0 ferestre, nicio informație despre când s-a schimbat clasamentul.
  - Acum: 9 ferestre, 3 schimbări de lider. Impulsul: peste noroc în 7/9, dar în ultima −50,8 (percentila 7), avertisment afișat. Existenta: sub noroc în 6/9.
- Browser fără ecran (motorul real pe copie): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală (înainte: 1 la 1366, „Poziții deschise”) și 0 erori în consolă. Tabelul are 1320 / 1874 px în caseta de 1340 / 1894 px.
- Test `tests/test_radar_08.py` (5 verificări; pică pe codul vechi, `KeyError: 'in_timp'`):
  - un candidat bun până la bara 30 și inversat după iese verde la început și roșu la sfârșit, iar liderul se schimbă;
  - o fereastră cât toată perioada dă exact netul, numărul de tranzacții și Δ din tabelul de sus;
  - golurile nu fac ferestre cu sub 12 bare;
  - o eroare nu strică raportul;
  - panoul și ancorele [ȘTIRI] sunt neatinse.
- Toate cele 65 de suite trec cu cp1252 (pandas 3.0.5), rulate una câte una. `test_radar_07` și `test_radar_08` trec și cu pandas 2.2.3.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu: doar citește memoria.
- Garda: supraveghetorul era liber (ultimul eveniment la 19:18:53 UTC, 9.12). `radar_generatii.py` și `index.html` nu se schimbaseră pe calculator. Încărcat la 04:53:26 UTC, verificat octet cu octet.

**Pentru [AI] / [LAB].** Impulsul 6 h, singurul „mai bun” pe săptămână, a pierdut în ultima fereastră (−50,8 pb/tr.; −153,7 pe cele 7 bare noi). Un comparator care câștigă numai într-un regim nu e o generație nouă. Înainte de orice promovare, ferestrele din „În timp” trebuie să arate avantajul și pe barele noi.

**De verificat la rularea 10:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator, `/api/generatii` → `in_timp.ferestre` crește cu una la 6 h.
- Rămâne impulsul sub aleator și pe barele de azi? Schimbă liderul din nou?

**Următorii pași, în ordinea valorii:**
1. Rețeaua la minut în aceeași regulă, pe orizontul ei (60 min), cu propriul aleator.
2. În radar, un semn pe piețele unde DEC verde a pierdut net pe piață (din `istoric.dec`), ca avertisment, nu ca vot.
3. Δ față de impuls (nu doar față de existentă) în tabelul generațiilor, odată ce [LAB] îl ia drept comparator oficial.

**Rezultatul (05:13 UTC).**
- Supraveghetorul a detectat codul la 04:54:29 (51d0caf18334). L-a instalat la 05:02:51, cu toate testele trecute pe Windows, iar la 05:12:54 a dat „merge bine”.
- Aplicația a repornit și scrie: piețele la 05:02:50, rețeaua orară la 05:03:26, știrile la 05:07.
- Pe copia de la 05:13, cu încă o bară verificată (9.12 22:00), ultima fereastră arată:
  - impulsul: −71,5 pb/tr., percentila 0, deci acum sub noroc;
  - liderul: întoarcerea 6 h (−0,5);
  - R8 (ponderile pe context): +18,5, percentila 100. Nu e lider, pentru că are doar 6 bare din 17. Merită urmărit.

## Rularea 10 — 10.12, 07:35–08:15 (ora României)

**Starea găsită.**
- Rularea 9 (generațiile în timp) a fost instalată în 51d0caf18334 (05:02:51 UTC) și declarată bună la 05:12:54. Nicio respingere. După ea: [LAB] M8 (492d296ec112, bună la 05:33:41) și [AI] M1 (b304543abb26, în probă de la 05:43:15).
- Pe datele de acum (copia de la 05:38 UTC), aceeași regulă: bare verificate 68 → 69 (9.12 22:00). Ferestrele rămân 9 (a 10-a apare după încă 5 bare). Liderul ultimei ferestre: întoarcerea 6 h (−0,5 pb/tr.). Impulsul: −71,5 în ultima fereastră (percentila 0), tot „mai bun” pe săptămână. Avertismentul din tabel e deci corect.
- Prezicerile barelor de la 9.12 23:00 se verifică abia după închiderea barei de +6 h, așa că bara 23:00 nu e încă verificată la 05:38. Nu e o eroare.

**Studiu: calibrarea beculețelor în radar (pasul amânat din rulările 2–6).**
- Date: 11.858 de cazuri, 69 de bare. Pentru PREȚ, COM și ȘTIRI sunt doar 34 de bare cu ponderile salvate (8.12 06:00 → 9.12 22:00).
- Pentru fiecare clasă de beculeț (familie × culoare × tărie), am măsurat netul după costuri și adaosul față de bază (toate piețele, pe același sens, în aceleași bare), cu ±95% pe blocuri de 6 h:
  - informative: DEC peste +20 pb, adaos +57,0 ± 27,5 (net +8,5 ± 28,8);
  - inverse: PREȚ roșu tare (< −10 pb), −315,9 ± 185,5 (35 de cazuri, 6 piețe); COM roșu, −416,7 ± 174,7 (37 de cazuri, 5 piețe);
  - fără informație: POZ verde, +1,3 ± 8,4.
- **Verificarea în afara eșantionului a picat.** Am judecat fiecare clasă la fiecare bară numai pe cazurile verificate înainte. Beculețele marcate „invers” au avut apoi adaos +18,3 ± 30,4 (262 de cazuri), adică nu au fost inverse. Cele marcate „informativ” au avut +52,6 ± 47,3 (130 de cazuri, 4 blocuri), iar cele nemarcate −4,0 ± 8,7. Cauza: POZ roșu slab a fost invers până pe 9.12, apoi s-a întors.
- După costuri, toate clasele pierd la fel (net −48 … −60 pb). Un „×” pus pe criteriul „pierde bani” ar fi stat pe aproape tot radarul.
- Concluzie: cu 34 de bare, un semn ✓/× pe beculeț ar fi indus în eroare. Nu îl pun. Reiau studiul când sunt ≥ 72 de bare cu ponderi (~11.12 seara) și pun semnul numai dacă trece și verificarea în afara eșantionului.

**Schimbarea: brațele M8 (conturi conduse de rețele) în clasamentul laboratorului, cerută de [LAB] la 07:15.**
- Înainte, `radar_laborator.clasament` punea brațele M8 în grupul „M8”, care avea trei probleme:
  - nu avea nume;
  - ajungea la sfârșitul tabelului;
  - nu avea control (`CONTROL` nu avea „M8”).
  Deci rețelele nu se comparau cu nimic. O comparație pe grup ar fi fost și ea greșită: D2 aleator are tranzacții din 8.12, iar M8 abia a pornit.
- Acum:
  - `radar_laborator.py`: fiecare braț din `laborator.M8_PERECHI` are perechea lui, adică un control aleator și un comparator simplu (B04 rezidual).
    - Diferența se ia numai pe tranzacțiile deschise de la prima rebalansare a brațului (`m8_de_la`), pe mijloc dacă ambele au umbra, altfel pe închidere. Intervalul e combinat numai când ambele au ≥ 3 blocuri de 6 h.
    - Fără `m8_de_la` nu se face nicio comparație.
    - Grupul „M8 · conturi conduse de rețele” stă imediat după contul principal. `exp_m8_aleator_1h` e marcat control.
    - Interogările citesc și `t0`, cu rezervă pentru tabelele vechi.
  - `index.html`, cardul laboratorului:
    - sub „față de control” apare un rând mic „cmp”, adică diferența față de comparatorul simplu, cu ±95%;
    - tooltipul spune de când se compară;
    - prefixul „M8:” e scos din nume, ca la U3/D.
- Cifra:
  - Brațe M8 comparate pe aceeași perioadă: 0 din 3 → 3 din 3 (rețeaua orară față de D2 aleator și B04, rețeaua la minut față de aleatorul și B04 la 1 h, B04 la 1 h față de aleator).
  - În test, rețeaua orară iese +30 pb față de control pe aceeași perioadă. Cu toată istoria D2 ar fi ieșit +245.
  - Pe calculator, M8 nu are încă tranzacții închise: primele rebalansări sunt la bara de 05:00 UTC, procesată pe la 06:00.
- Browser fără ecran (motorul sintetic + tranzacții M8 inserate): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală și 0 erori în consolă. Tabelul are 645/645 px și 922/922 px.
- Test `tests/test_radar_09.py` (5 verificări; pică pe codul vechi: grupul „M8” nu are nume). Toate suitele trec cu cp1252 (pandas 3.0.5).
- Nu schimbă nicio decizie, tranzacție, braț, limită sau poziție de studiu: doar citește memoria.
- Garda: b304543abb26 ([AI] M1) a primit „merge bine” la 05:53:18 UTC. `radar_laborator.py` și `index.html` nu se schimbaseră pe calculator (re-staged la 05:54). Încărcat la 05:57:35 UTC, verificat octet cu octet.
- [CONT] a încărcat la 05:54 `broker.py` + `test_cont_08`, fără să atingă fișierele mele. Pe codul unit trec `test_radar_03/05/09` și `test_cont_02/06/08`.

**De verificat la rularea 11:**
- Instalarea în `date/supraveghetor.json`.
- Pe calculator, `/api/laborator`: rândurile M8 au `de_la` (prima rebalansare, ~05:00–06:00 UTC), apoi primele tranzacții închise. Rețeaua la minut și aleatorul ei închid din oră în oră, deci primul „față de control” apare în câteva ore, iar intervalul după 3 blocuri de 6 h.

**Următorii pași, în ordinea valorii:**
1. Calibrarea beculețelor (✓/×): numai cu verificarea în afara eșantionului, când sunt ≥ 72 de bare cu ponderi.
2. Rețeaua la minut în tabelul generațiilor, pe orizontul ei (60 min), cu propriul aleator. Acum se poate lua din M8, adică din aceleași brațe.
3. Δ față de impuls în tabelul generațiilor.

**Rezultatul (06:24 UTC).**
- Supraveghetorul a detectat codul la 06:04:07 (2e80c04daef9, împreună cu [CONT] `broker.py`). L-a instalat la 06:13:39 cu toate testele trecute pe Windows, inclusiv `test_radar_09`, iar la 06:23:42 a dat „merge bine”. După repornire, aplicația scrie în memorie (06:15).
- Pe starea de pe calculator (`laborator.json` de la 06:00): cele 4 brațe M8 au `m8_de_la` = 05:00 UTC, câte 4 poziții deschise și 1 rebalansare. În clasament, grupul M8 stă al treilea (după U3 și contul principal), cu perechile corecte. `exp_m8_aleator_1h` e marcat control. Încă 0 tranzacții închise.

## Rularea 11 — 10.12, 08:35–09:25 (ora României)

**Starea găsită.**
- Rularea 10 (brațele M8 în clasamentul laboratorului) a fost instalată în 2e80c04daef9 (06:13:39 UTC) și declarată bună la 06:23:42. Nicio respingere. După ea: [LAB] U1 pe brațele mute (100bf560c1e9, bună la 06:44:12), apoi 4007f65949b5 ([AI] `brain.py`/`features.py` + `test_ai_26`, [ȘTIRI] GDELT + `test_stiri_12/13`), detectat la 06:44:58.
- Efectul rulării 10 pe datele de acum (copia de la 06:36 UTC): cele 4 brațe M8 au câte 4 poziții deschise la bara de 05:00 UTC și o rebalansare, dar încă 0 tranzacții închise. Comparațiile M8 apar după primele închideri (de verificat la rularea 12).

**Studiu 1: semnul „DEC verde a pierdut pe această piață” (pasul amânat din rulările 4–9) — picat, nu-l pun.**
- Date: 178 de piețe, 70 de bare verificate, 12.420 de cazuri; DEC verde (E_net > +2 pb): 346 de cazuri, net −14,1 pb (toate cazurile: −67,7).
- Verificare în afara eșantionului: la fiecare bară, piața e „marcată” numai dacă DEC verde a pierdut în medie pe cazurile ei verificate ÎNAINTE (≥ 3 cazuri). Adaosul față de celelalte DEC verzi din aceeași bară:
  - marcate: −41,8 ± 75,1 pb (42 de cazuri, 11 piețe, 8 blocuri de 6 h);
  - nemarcate: +74,1 ± 115,1 pb (14 cazuri);
  - fără istorie: +2,5 ± 75,4 pb (290 de cazuri);
  - corelația de rang trecut → viitor: +0,19.
- Concluzie: direcția e cea așteptată, dar intervalele se suprapun larg; cu ≥ 5 cazuri rămân 22 marcate pe 3 piețe. Un avertisment pe radar ar fi acum zgomot. Reiau când DEC verde are ≥ 150 de cazuri cu istorie.

**Studiu 2: mărimea tranzacțiilor (M12, cerut de Cosmin la 08:28: „la fiecare tranzacție, levierul ales și de ce”).**
- Toate cele 40 de tranzacții ale contului (35 închise), cu capitalul de la intrare din `equity` (ts în secunde) și netul din registrul [CONT]:
  - `trades.leverage` = 3 pe toate (levierul maxim al pieței), iar jurnalul scrie „levier 3x” la fiecare deschidere. **Levierul efectiv (noțional ÷ capital) e median 0,11× (max 0,30×).**
  - Mărimea vine dintr-o formulă fixă (`risk.RiskGate.size`): bugetul de risc ÷ (stop + cost). 34 din 40 sunt legate de bugetul de risc (învățare: 25% din 1% = ~24,3 $; primele 5, peste prag: ×0,50 = ~50 $). Niciuna n-a atins plafoanele (3× capital, 35% pe poziție): cel mult ~28% din plafon.
  - Riscul median: 0,24% din capital. Costul pus lângă stop: 0,13–0,29%.
  - Rezultatul în R (1 R = pierderea la stopul inițial): **−0,13 ± 0,22 R pe tranzacție** (35, 9 blocuri). LONG +0,34 ± 0,43 R (15), SHORT −0,48 ± 0,50 R (20). Învățare −0,08 ± 0,23 R (30). 8 ieșiri pe stop; 2 pierderi peste 1,2 R; cea mai mare: CRCLX #20, −3,41 R (prețul a sărit peste stop).
- Asta e baza „mărime fixă” față de care rețeaua de levier (M12 b) trebuie să câștige în R și în pierderea maximă.

**Schimbarea: M12, partea panoului — levierul ales și de ce, la fiecare tranzacție.**
- `pariuai/radar_marime.py` (nou):
  - `pe_tranzactie`: levierul efectiv, noționalul, capitalul de la intrare, riscul la stop ($ și % din capital), stopul %, factorul de risc (din motiv „risc 25% din normal”; altfel riscul la stop ÷ riscul normal), costul dus-întors refăcut din buget (buget ÷ noțional − stop), ce a limitat mărimea, procentul din plafoane, rezultatul în R, cele 3 intrări care au decis mărimea (text).
  - Dacă motivul conține „rețeaua de levier …” (când [AI] o va pune să decidă), textul apare lângă formulă.
  - `rezumat`: pe toate tranzacțiile închise — levierul median și maxim, riscul median, R mediu ±95% (blocuri de 6 h după ieșire), LONG/SHORT, învățare/peste prag, cea mai mare pierdere în R, pierderile peste 1,2 R, stopurile.
- `pariuai/radar_tranzactii.py`: `tranzactii_azi(..., setari=)` pune `marime` pe fiecare rând (R provizoriu pe prețul de acum la pozițiile deschise) și `marime` (rezumatul) în răspuns. O eroare aici nu strică tabelul.
- `pariuai/web.py`: `/api/tranzactii` trimite setările lui Cosmin (doar citite).
- `index.html`, „Tranzacțiile din 24 h”:
  - coloana nouă „Mărimea”: levierul efectiv (ex. 0,08×) și riscul în $; tooltipul are cele 3 motive și ce a limitat mărimea;
  - în rezultat, și R (cu * la pozițiile deschise);
  - sub fiecare tranzacție, formula pe un rând: „riscul 0,25% (24,3 $) ÷ (stop 3,00% + cost 0,14%) = 775 $ = 0,08× capital · legată de bugetul de risc · rețeaua de levier (M12) încă nu decide”;
  - sub tabel, rezumatul mărimii (baza pentru M12).
- Cifra:
  - Tranzacții cu levierul efectiv și motivul mărimii vizibile: 0/40 → 40/40. Levierul văzut până acum: „3x” (jurnal); cel real: 0,11× median.
  - Rezultat în R: inexistent → −0,13 ± 0,22 R pe 35 închise (LONG +0,34 / SHORT −0,48).
- Browser fără ecran (motorul sintetic + `/api/tranzactii` din copia reală, 24 de rânduri): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală și 0 erori în consolă. Tabelul are 882/882 px și 1257/1257 px.
- Test `tests/test_radar_10.py` (5 verificări; pică pe codul vechi: `tranzactii_azi` nu are `setari`):
  - capitalul de la intrare (ts în secunde), levierul efectiv ≠ cel maxim, bugetul 20 $, costul refăcut 0,25%, R −1,5 la un gap peste stop;
  - peste prag: factorul ×0,5, +1 R; plafonul pe poziție recunoscut; textul „rețeaua de levier” preluat;
  - poziția deschisă: R provizoriu +0,40;
  - rezumatul (R mediu, LONG/SHORT, cea mai mare pierdere, pierderile peste 1,2 R);
  - o eroare nu strică tabelul, iar memoria nu se schimbă; panoul are coloana, iar ancorele altor culoare sunt neatinse.
- Toate cele 77 de suite trec cu cp1252 (pandas 3.0.5), pe codul unit cu 4007f65949b5. `test_radar_10` și `test_radar_03` trec și cu pandas 2.2.3.
- Nu schimbă nicio decizie, mărime, tranzacție, limită sau poziție de studiu: doar citește memoria.

**Pentru [AI] (M12):** baza „mărime fixă” e −0,13 R pe tranzacție (LONG +0,34, SHORT −0,48). Când rețeaua de levier decide, scrieți în motiv „| rețeaua de levier ×1,40: intrarea 1, intrarea 2, intrarea 3” — panoul o arată lângă formulă, fără altă schimbare. Atenție: mesajul „Deschis … | levier 3x” din `engine.py` arată levierul maxim al pieței, nu pe cel folosit (0,03–0,30×).
**Pentru [CONT]:** CRCLX #20 a pierdut 3,41 R (C3).

**Rezultatul (07:27 UTC).**
- Supraveghetorul a detectat codul la 07:06:07 (5bd91e88aef3). L-a instalat la 07:16:40, cu toate testele trecute pe Windows (inclusiv `test_radar_10`), iar la 07:26:43 a dat „merge bine”.
- Aplicația a repornit la 07:16:38 (195 de piețe) și scrie: prețurile la minut și pasul rețelei la 07:17.
- Pe copia de la 07:19, cu o tranzacție închisă în plus (IOTX #39, stop, −26,83 USD): 41 de tranzacții, toate cu mărimea (23/23 de rânduri în tabel). Levierul efectiv median e 0,11×. Pe 37 de închise: −0,16 ± 0,23 R.

**De verificat la rularea 12:**
- `/api/laborator`: primele tranzacții M8 închise și „față de control” pe aceeași perioadă.
- `/api/tranzactii` → `marime.r` pe tranzacțiile noi.

**Următorii pași, în ordinea valorii:**
1. Calibrarea beculețelor (✓/×): numai cu verificarea în afara eșantionului, când sunt ≥ 72 de bare cu ponderi (~11.12 seara).
2. M12: când [AI] scrie multiplicatorul rețelei de levier (umbra, pasul a), o coloană „mărime fixă vs rețea” în R, pe aceleași tranzacții.
3. Rețeaua la minut în tabelul generațiilor (60 min), din brațele M8; Δ față de impuls.

## Rularea 12 — 10.12, 09:35–10:45 (ora României)

**Starea găsită.**
- Rularea 11 (mărimea și levierul la fiecare tranzacție) a fost instalată în 5bd91e88aef3 (07:16:40 UTC) și declarată bună la 07:26:43. Nicio respingere. După ea: 69e4f2d2bead ([AI] M12 a + [LAB] oportunitățile pereche + pachetul `company/` al sesiunii principale), aa3f9a47f541 (bună la 08:00:54), apoi 2ba50574dcbc ([CONT], detectat la 08:01:54).
- Efectul rulării 11 pe copia de la 07:27 UTC: 42 de tranzacții, toate cu mărimea (24/24 de rânduri în tabel). Pe 37 de închise: −0,16 ± 0,23 R (LONG +0,21 ± 0,49, SHORT −0,48 ± 0,50). Levierul efectiv median 0,11× (max 0,30×).
- M8 (rularea 10): primele tranzacții închise. Rețeaua la minut are 3, cu −51,5 pb pe mijloc. Față de aleatorul ei, pe aceeași perioadă (de la 10.12 05:00 UTC): −39,4 pb, încă fără interval (1 bloc de 6 h). Rețeaua orară și B04 la 1 h n-au încă tranzacții închise.

**Schimbarea: K5, panoul companiei (primul punct nebifat al culoarului, PLAN „COMPANIA”, Cosmin 10.12 09:06).**
- `pariuai/radar_companie.py` (nou). Citește numai registrele companiei (`comp_cicluri`, `comp_oportunitati`, `comp_portofoliu`, `comp_puls`), fără să creeze tabele și fără să scrie ceva:
  - totalul: exact cifrele din `company.orchestration.raport` (testul compară);
  - în plus: compania față de generația existentă și față de aleator, bară cu bară, cu ±95% pe blocuri de 6 h; cumulatul;
  - contribuția fiecărui birou (Σ pondere CRO × realizat). Suma pe birouri = totalul companiei;
  - organigrama: starea fiecărui birou (umbră / cercetare), instrumentele, dovezile, ultima decizie, modelul, rezultatul (toate ideile, cele cu avantaj estimat, LONG/SHORT);
  - ideile ultimei bare, fiecare cu ce au făcut CIO și CRO: aprobat / redus / blocat / conflict / neales / experiment, cu motivul din registru;
  - CRO pe toate ciclurile: aprobat / redus / veto, pozițiile reduse și blocate, motivele;
  - calibrarea: estimatul birourilor față de realizat (IC pe bară, chintile, idei cu avantaj față de fără avantaj);
  - statutul pe trepte, din registre. „Verificat pe stație” = un ciclu scris în ultimele 2 h. „Validat statistic” = peste generație și peste aleator, cu interval.
- `pariuai/web.py`: `/api/companie`, cu cache de 60 s.
- `index.html`: secțiunea „Compania, în umbră”, între detaliul pieței și rețea:
  - 9 cifre sus;
  - organigrama cu 20 de birouri (beculețul = netul ideilor cu avantaj estimat; verde / roșu numai cu interval). Un clic pe un birou arată ideile lui și rezumatul lui;
  - graficul Σ net (compania / generația / aleator) și tabelul „Estimat → realizat”;
  - verdictul CIO / CRO al ultimei bare;
  - tabelul ideilor ultimei bare;
  - treptele statutului;
  - avertismentul când ultima bară a companiei e cu peste 2 h în urmă.
- Cifra:
  - Înainte: compania nu apare în panou (0 birouri, 0 idei, 0 verdicte CRO vizibile).
  - Acum: 20 de birouri (10 în umbră, 10 doar cercetare), 38 de idei pe ultima bară (3 cu avantaj, toate aprobate), 323/323 de poziții aprobate de CRO (0 reduse, 0 blocate), 9 cifre cu interval.
  - Pe reluarea copiei de la 07:27 UTC (66 de bare evaluate, 6.12 19:00 → 10.12 00:00 UTC):
    - compania −25,8 ± 33,3 pb/bară; generația −13,7 ± 31,7; aleatorul −16,3 ± 9,6;
    - **compania − generația: −12,1 ± 30,2 pb/bară (nedovedit); compania − aleator: −9,6 ± 27,3; percentila 50%.**
- Ce arată panoul nou (măsurat din registre):
  - **Ordinea birourilor e inversată:**
    - IC estimat → realizat −0,120 ± 0,182 (60 de bare, 40% pe plus);
    - ideile cu avantaj estimat: −63,6 ± 63,9 pb/idee; cele fără avantaj: −21,1 ± 19,7;
    - chintila cu estimatul cel mai bun (+39 pb) a realizat −60,9 ± 63; cea mai slabă (−80) a realizat −7,1 ± 63.
  - La 5 birouri, ideile cu avantaj pierd cu interval care nu atinge 0: C01 −124,5 ± 61,7; E01 −228,8 ± 144,9; I01 −72,0 ± 51,1; R01 −45,5 ± 17,6; R03 −130,0 ± 32,5.
  - CRO n-a redus și n-a blocat nimic în 78 de cicluri. CIO aplică deja aceleași plafoane (10% / 35% / 60% / 100%). La reluare, „acum” e chiar bara, deci verificarea „decizie mai veche de 2 h” nu poate prinde nimic.
  - Ultima bară a companiei e 10.12 00:00 UTC, deși cotațiile din `spread_istoric` merg până la 07:00 (toate cele 195 de piețe). `lab_scenarii` cu h = 1 se oprește tot la 00:00, deci compania vede bara cu ~7,5 h întârziere. Panoul afișează întârzierea.
- Browser fără ecran (motorul sintetic + registrele companiei din reluarea pe copia reală): la 1366×768 și 1920×1080, 0 zone cu derulare orizontală și 0 erori în consolă, și înainte, și după clic pe un birou. Tabelul ideilor are 1320/1320 px și 1874/1874 px. Etichetele graficului rămân în casetă.
- Test `tests/test_radar_11.py` (6 verificări; pică pe codul vechi: `radar_companie` nu există):
  - totalul și birourile identice cu `orchestration.raport`;
  - Δ față de generație +10,0 ± 0,1, verde; Σ contribuții = total;
  - cele 6 stări ale ideilor, cu motivul;
  - calibrarea inversată se vede; „verificat pe stație” numai cu ciclu recent;
  - fără registre: nu creează nicio tabelă;
  - `/api/companie` nu schimbă registrele; ancorele altor culoare rămân neatinse.
- Toate cele 82 de suite trec cu cp1252 (pandas 3.0.5), pe codul unit cu 2ba50574dcbc ([CONT] P0.6: `test_cont_03/05/09` rulate din nou pe codul unit). `test_radar_11` trece și cu pandas 2.2.3.
- Garda: 2ba50574dcbc era în probă până la 08:21:48 UTC; „merge bine” la 08:21:52. `web.py` și `index.html` nu se schimbaseră pe calculator (re-staged la 08:23). Încărcat la 08:23:37 UTC, verificat octet cu octet.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, poziție de studiu sau registru: doar citește.

**Pentru [AI] (K1):**
- Specialistul `specialist-ridge-v1` ordonează invers: IC −0,12, iar ideile „cu avantaj” pierd de 3 ori mai mult decât restul.
- Generația 2 trebuie să bată și ordinea inversă (−1 × estimatul), nu doar aleatorul.
- Panoul arată tabelul „Estimat → realizat” pe orice `model` nou din registru.

**Pentru [LAB]:** am găsit decalajul independent: `lab_scenarii` (h = 1) stătea la 00:00 UTC, deși cotațiile mergeau până la 07:00. [LAB] l-a reparat în rularea 17 (AUDIT, 08:24 UTC). Avertismentul din panou („ultima bară e cu X h în urmă”) trebuie să dispară după instalarea lui.

**Pentru [CONT] (K2):** CRO n-a avut niciun efect în 78 de cicluri (0 reduse, 0 blocate), pentru că CIO aplică aceleași plafoane.

**De verificat la rularea 13:**
- Instalarea.
- `/api/companie` pe calculator: „verificat pe stație” ✔ (ciclul orar din `engine._companie`), întârzierea ultimei bare și primele bare evaluate live.

**Următorii pași, în ordinea valorii:**
1. Calibrarea beculețelor (✓/×), numai cu verificarea în afara eșantionului, când sunt ≥ 72 de bare cu ponderi (~11.12 seara).
2. Pagina biroului (mandatul §11): pozițiile și tezele (K6), după ce există `company/positions.py`; P&L pe birou din `company/finance.py` (K2).
3. M12: coloana „mărime fixă vs rețea” în R, din `levier_umbra`, după primele verificări la 6 h.

**Rezultatul (08:45 UTC).**
- Supraveghetorul a detectat codul la 08:23:53 (a0092f29c8ef, împreună cu [LAB] rularea 17). L-a instalat la 08:34:23, cu toate testele trecute pe Windows (inclusiv `test_radar_11`), iar la 08:44:26 a dat „merge bine”. După repornire, aplicația scrie: 195 de piețe la 08:34:17, o deschidere la 08:34:51, rețeaua la 08:35.
- Panoul companiei pe copia de la 08:37 UTC (registrele scrise pe calculator):
  - 84 de bare, 72 evaluate. Ultimul ciclu la 08:12 UTC, deci „verificat pe stație” ✔.
  - Ultima bară e 06:00 UTC, adică 2,6 h în urmă (înainte de reparația [LAB]: 7,5 h).
  - Compania −25,3, generația −11,7, aleatorul −15,6 pb/bară. Compania − generația: −13,6 ± 27,7 (nedovedit).
  - IC estimat → realizat: −0,149 ± 0,171 (66 de bare).
  - Ultima bară: 38 de idei, 0 cu avantaj (cash). CRO: 331/331 aprobate.

## Rularea 13 — 10.12, 10:35–11:30 (ora României)

**Starea găsită.**
- Rularea 12 (K5, panoul companiei) a intrat în a0092f29c8ef, împreună cu [LAB] K0. Instalată la 08:34:23 UTC cu toate testele trecute pe Windows și declarată bună la 08:44:26. Nicio respingere.
- K5 pe stație (copia de la 08:36 UTC, același cod ca `/api/companie`):
  - „VERIFICAT PE STAȚIE” ✔: ultimul ciclu scris la 08:12:19 UTC, cu 26 min înainte;
  - 84 de bare, din care 72 evaluate: compania −25,3 ± 30,6 pb/bară, generația −11,7 ± 29,2, aleatorul −15,6 ± 8,9; compania − generația −13,6 ± 27,7 (nedovedit); percentila 49%;
  - CRO: 331/331 de poziții aprobate. IC estimat → realizat −0,149 ± 0,171.
- Efectul [LAB] K0 se vede în panou. Ultima bară a companiei e 06:00 UTC, deci întârzierea e de 2,6 h față de ceas (la rularea 12 era ~7,5 h).
  - Ciclul de la 08:12 a recuperat dintr-odată barele 02:00–06:00.
  - Bara 07:00 trebuie să apară la ciclul de după instalarea K0 (08:34).
- Timpii API pe copia reală: companie 0,10 s, generații 2,7 s, probabilitate 0,9 s, restul ≤ 0,25 s. Nicio problemă de viteză.

**Schimbarea: pagina biroului (MANDAT_COMPANIE §11 „Pagina desk”): direcție, cost sau selecție?**
- `pariuai/radar_birou.py` (nou). Citește numai registrele: `comp_oportunitati`, `comp_portofoliu`, `comp_puls`, `lab_scenarii` și `lab_scenarii_decizie` (h = 6), plus BTC din `candles`. Nu creează tabele și nu scrie nimic.
- Pentru fiecare idee maturizată calculează:
  - **brut** = mișcarea pe sensul ideii, pe mijloc;
  - **cost** = brut − net, adică exact costul cu care e socotit netul: comision 5 pb + alunecare 3 pb pe fiecare latură, ½ spread la intrare și la ieșire, funding;
  - **selecția** = netul ideii − media piețelor eligibile ale aceluiași birou, pe aceeași bară și aceeași latură. Eligibilitatea e aceeași ca la evaluarea companiei (spread < 1%, decizie scrisă).
  - Toate cu ±95% pe blocuri de 6 h; verde / roșu numai când intervalul nu atinge 0.
- Rezumatul tuturor birourilor: idei, piețe eligibile, brut, cost, net, selecție, direcția nimerită, câștigătoare, ideile cu avantaj (net · selecție), perechile LONG + SHORT pe aceeași piață. Aceeași descompunere și pe pozițiile companiei (pondere CRO > 0).
- Pagina unui birou (clic în organigramă sau în tabel):
  - 9 cifre: net, brut, cost, selecție, câștigătoare, speranța (câștig / pierdere medie, raport), scăderea maximă, piețele eligibile, perechile L + S;
  - ideile față de universul lui: toate / cu avantaj / experimente / LONG / SHORT / BTC urcă / BTC scade pe 24 h la decizie, plus universul „mereu LONG” și „mereu SHORT”;
  - Σ cumulat birou față de univers;
  - fiecare piață a biroului: aleasă LONG · SHORT, net când e aleasă, mereu LONG, mereu SHORT, brutul mediu, spreadul, ultima idee;
  - pozițiile biroului (CIO → CRO, brut, cost, net, contribuția);
  - tezele pozițiilor apar ca lipsă (K6 nu există încă), nu sunt inventate.
- `pariuai/web.py`: `/api/birou?d=C01` (numele biroului curățat, cache de 60 s).
- `index.html`: blocul „Pagina biroului: direcție, cost sau selecție?”, între organigramă și ideile ultimei bare. Clicul pe un birou deschide pagina lui, iar al doilea clic arată din nou toate birourile.
- Cifra:
  - Înainte: panoul nu arăta unde se pierd banii (0 din 10 birouri cu brut / cost / selecție; nicio pagină de birou).
  - Acum: 10 din 10 birouri, fiecare cu pagina lui. Pe copia de la 08:36 UTC (2.508 idei maturizate, 66 de bare, 4 zile):
    - **Ideile: brut +1,8 pb, cost 31,4 pb, net −29,6 ± 10,0 pb; direcția nimerită 49,9%; selecția față de universul biroului −0,2 ± 10,0 pb.** Concluzia: birourile nu aleg mai bine decât o piață a lor luată la întâmplare, iar pierderea e costul.
    - **Pozițiile companiei (325, aprobate de CRO): brut −15,5, cost 37,2, net −52,7 ± 61,8 pb/poziție.** Aici pierderea e o treime direcție și două treimi cost.
    - Ideile cu avantaj estimat (440): selecția +5,9 ± 26,9 (nedovedit). La C01, brutul lor e −105,2 și costul 19,3, deci acolo pierderea e direcția, nu costul.
    - Niciun birou nu are o selecție cu interval care să nu atingă 0. Cea mai bună: C02 +32,4 ± 45,3. Cea mai slabă: C03 −16,7 ± 29,2.
    - **Perechile LONG + SHORT pe aceeași piață: 235 din 710 bare-birou.** E01 (1 piață eligibilă), I01 (3) și R03 (3) le au la 71 din 71 de bare: o pereche pierde sigur de două ori costul. Cauza e `desks.TOP = 2` LONG + 2 SHORT, chiar și cu 1–3 piețe.
- Browser fără ecran (motorul sintetic + copia reală de la 08:36), la 1366×768 și 1920×1080: 0 zone cu derulare orizontală și 0 erori în consolă, la încărcare, după clic pe un rând din tabel, pe C02 în organigramă și înapoi. Pagina C02 are 51 de piețe în tabel (cu derulare verticală).
- Test `tests/test_radar_12.py` (5 verificări; pică pe codul vechi: `radar_birou` nu există):
  - brut − cost = net; selecția exactă față de cele 6 piețe eligibile (+20,0 pb, verde); piața cu spread de 2% e exclusă din univers;
  - perechile L + S (E01: 24/24); regimul BTC (48 / 44 de idei); universul mereu LONG / SHORT, exact;
  - piețele, pozițiile, tezele marcate lipsă;
  - fără registre sau fără scenarii: nu creează nicio tabelă; cu registre: nu schimbă nimic;
  - `/api/birou` și ancorele panoului (K5 și celelalte culoare neatinse).
- Toate cele 84 de suite trec cu cp1252 (pandas 3.0.5). `test_radar_11` și `test_radar_12` trec și cu pandas 2.2.3, iar pagina merge și pe copia reală.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, poziție de studiu sau registru: doar citește. Nu adaug tabele, deci nu e nimic de descris în `contabilitate_schema`.
- Pe codul unit cu [ȘTIRI] (dd2f7f3d5c99, `stiri_bing`) și [AI] (`desks.py` / `orchestration.py`, candidații `comp_candidati*`) trec `test_radar_11/12`, `test_comp_01`, `test_ai_28`, `test_cont_03/05/09`, `test_lab_15` și `test_stiri_14`. Pagina citește numai generația 1 (`comp_oportunitati`); candidații [AI] au tabelele lor.
- Garda: dd2f7f3d5c99 era în probă până la 09:06:24 UTC; „merge bine” la 09:06:27. `web.py` și `index.html` nu se schimbaseră pe calculator (re-staged la 09:06). Încărcat la 09:07 UTC, verificat octet cu octet.

**Pentru [AI] (K1, `company/desks.py`):**
- Pierderea companiei e costul, nu direcția. Generația 2 trebuie să estimeze netul după cost și să aleagă cash când brutul așteptat nu acoperă ~31 pb.
- Selecția pe univers e zero (−0,2 ± 10,0). Pagina biroului arată pe fiecare candidat (coloana `model`) dacă selecția devine verde.
- Cu sub 4 piețe eligibile, biroul propune LONG și SHORT pe aceeași piață: E01, I01 și R03 la fiecare bară. Propunere: `TOP = min(2, n_eligibile // 2)` sau o singură latură pe piață.

**Pentru [CONT] (K2):** pe pozițiile companiei, costul (37,2 pb/poziție) e mai mare decât brutul. CFO poate folosi aceeași descompunere (brut / cost / net) pe birou.

**De verificat la rularea 14:**
- Instalarea.
- `/api/birou` pe calculator.
- Întârzierea companiei după K0: bara 07:00 și următoarele să apară în ≤ 2 h.

**Următorii pași, în ordinea valorii:**
1. Calibrarea beculețelor (✓/×), numai cu verificarea în afara eșantionului, când sunt ≥ 72 de bare cu ponderi (~11.12 seara).
2. Pagina pozițiilor (§11), după ce există `company/positions.py` (K6), și P&L pe birou din `company/finance.py` (K2), în aceeași pagină a biroului.
3. M12: coloana „mărime fixă vs rețea” în R, din `levier_umbra`. Pe copia de la 08:36 sunt 14 multiplicatori executați, 9 verificați; prea puțini încă.

**Rezultatul (09:29 UTC).**
- Supraveghetorul a detectat codul la 09:07:28 (ede3289d4448). L-a instalat la 09:18:37, cu toate testele trecute pe Windows (inclusiv `test_radar_12`), iar la 09:28:40 a dat „merge bine”.
- Aplicația a repornit la 09:18:34 (195 de piețe). Scrie din nou: prețurile la minut la 09:19:15, rețeaua la 09:19:25, rețeaua de levier la 09:19:27.
- Compania a scris barele 07:00 și 08:00 UTC la 09:19. Întârzierea a scăzut sub 2 h (1,4 h la 09:21), deci [LAB] K0 se vede pe stație.
- Pe copia de la 09:21, pagina biroului se calculează în 0,2 s, cu aceleași cifre: 2.508 idei, brut +1,8, cost 31,4, net −29,6, selecția −0,2 ± 10,0.

## Rularea 14 — 10.12, 11:35–12:35 (ora României)

**Starea găsită.**
- Rularea 13 (pagina biroului) a intrat în ede3289d4448: instalată la 09:18:37 UTC cu toate testele trecute pe Windows, „merge bine” la 09:28:40. Nicio respingere.
- Pagina biroului pe copia de la 09:37 UTC: 0,17 s; aceleași 2.508 idei maturizate ca la 08:36 (brut +1,8, cost 31,4, net −29,6 ± 10,0, selecția −0,2 ± 10,0); perechile L + S 242 din 730 de bare-birou (înainte 235 / 710).
  - De ce tot 2.508: `lab_scenarii` cu h = 6 avea ultima bară etichetată la 01:00 UTC, deși la 09:37 erau maturizate barele până la 03:00 (h = 1: 06:00 față de 08:00). Etichetele rămân ~2 h în urmă (pentru [LAB]).
- Sesiunea principală a instalat Academia (c80cccfd5758) la 09:41:23, „merge bine” la 09:51:27: secțiunea „Compania AI” sus în panou și `/api/academie*`. PLAN A7 [RADAR] = panoul ei.

**Schimbarea: PLAN A7 — controlul panoului „Compania AI”: DB = API = UI pe același `as_of`.**
- `pariuai/radar_academie.py` (nou), numai citire (conexiune read-only, fără tabele noi):
  - `verificare(db)` întoarce exact sumarul `/api/academie` și, lângă el, aceleași 18 cifre renumărate din registrele `acad_*` pe alt drum: registrul barelor față de prognoze, ceasul scrierii față de eticheta mediului, starea analiștilor față de constanta din API.
  - Același `as_of` pentru tot: amprenta registrelor se ia înainte și după citire; dacă academia a scris între timp, citirea se reia (cel mult 3 ori).
- `pariuai/web.py`: `/api/academie/verificare`.
- `index.html`:
  - `loadAcad` randează sumarul din răspunsul controlului (cu `/api/academie` ca rezervă), apoi citește înapoi din pagină cifrele afișate (UI) și le compară cu API.
  - Insigna din titlu: „✓ / ⚠ DB = API x/18 · UI = API y/17”. Clic = tabelul UI / API / DB, cu felul în care controlul renumără fiecare cifră și notele.
  - Țiglă nouă „Scrise după rezultat”, numai când există. Coloana „În examen” din tabelul rolurilor numără de fapt candidații cu rezultat: redenumită „Cu rezultat”. Țigla „Încercări în examen” ține cifra pe un rând la 1366 px. Secțiunile nu mai intră sub antetul fix la clicul din antet.
- Cifra:
  - Înainte: 0 din cifrele academiei verificate față de registre.
  - Acum: 18 verificate la fiecare minut (DB = API) și 17 citite înapoi din pagină (UI = API).
  - Pe reluarea cauzală a copiei de la 09:37 UTC (86 de bare, 191.285 de prognoze, 130 de analiști care lucrează): **DB = API 17/18, UI = API 17/17.**
  - **Abaterea prinsă: 108 din 2.841 de prognoze „scrise înainte de rezultat” (mediul shadow) au fost scrise după ce rezultatul lor era cunoscut.** Toate sunt h = 1 (Trend și momentum). Cauza: `academy._mediu` pune „shadow” la ≤ 2 h de la bară, nu la bară + orizont. Panoul arată 2.841, iar controlul 2.733.
  - „În examen”: 260 în panou, 400 în registru. Diferența de 140 aparține celor 70 de analiști care așteaptă date (n-au prognoze, deci nici rezultat). Coloana rolurilor arăta 182 sub aceeași etichetă.
- Browser fără ecran (motorul sintetic + registrele academiei din reluarea copiei reale), la 1366×768 și 1920×1080: 0 zone cu derulare orizontală și 0 erori în consolă, la încărcare, cu tabelul controlului deschis și după clic pe C02.
- Test `tests/test_radar_13.py` (5 verificări; pică pe codul vechi: `radar_academie` nu există):
  - pe registre coerente, DB = API 17/18; cele 6 prognoze h 1 plantate după rezultat sunt prinse exact; „în examen” 20 față de 200 e explicat;
  - prinde influența acordată în registru (API: constanta 0; DB: 1), registrul barelor nepotrivit (−3) și datele întârziate;
  - dacă academia scrie în timpul citirii: 2 citiri, DB = API pe aceeași stare;
  - numai citire: baza rămâne identică octet cu octet; fără academie nu creează tabele;
  - ruta, panoul (UI = API), `/api/academie*`, K5 și ancorele altor culoare.
- Testele cu cp1252 (pandas 3.0.5): 79 din 88 de suite au trecut înainte de încărcare, inclusiv toate cele care importă `web.py` sau citesc `index.html` (`test_radar_01…13`, `test_v19`, `test_comp_02`, `test_cont_*`, `test_stiri_*`, `test_lab_*`).
  - Celelalte 9 (`test_ai_01/03/04/06/11/12`, `test_v16/17/18`) nu ating fișierele schimbate (nu importă `web.py` / `radar_academie`, nu citesc `index.html`). Sunt identice cu codul 8f883f87b230, pe care supraveghetorul tocmai îl trecuse prin toate testele; în cloud au rulat mai departe (rezultatul e mai jos).
  - Pe codul unit cu [LAB] 8f883f87b230 (`laborator.py`, `experiment_levier.py`, `contabilitate_schema.py`) trec `test_radar_13` și `test_lab_16`.
- Garda: 8f883f87b230 era în probă și a dat „merge bine” la 10:28:01. `web.py` și `index.html` nu se schimbaseră pe calculator (re-staged la 10:28). Încărcat la 10:28:40 UTC, verificat octet cu octet.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, poziție de studiu sau registru. Nu atinge `company/academy*.py`.

**Pentru sesiunea principală / [AI] (`company/academy.py`, `_mediu`):** eticheta „shadow” ar trebui pusă pe fiecare prognoză, cu `scris_la < ts + h · 1 h`, nu pe bară la ≤ 2 h. Altfel prognozele h 1 ale unei bare procesate cu 1–2 h întârziere sunt numărate „înainte de rezultat”, deși rezultatul lor era deja cunoscut. Controlul din panou arată câte sunt, la fiecare minut.

**De verificat la rularea 15:**
- Instalarea.
- Insigna pe stație: câte prognoze h 1 sunt „după rezultat” în reluarea de la instalarea academiei (09:41) și dacă numărul crește în timp real.

**Următorii pași, în ordinea valorii:**
1. A7 partea a doua: lanțul selectabil analiști → coordonator → CIO → CRO → rezultat, când există A1 (`company/coordinator.py`).
2. Calibrarea beculețelor (✓/×), numai cu verificarea în afara eșantionului, când sunt ≥ 72 de bare cu ponderi (~11.12 seara).
3. Pagina pozițiilor (§11), după K6, și P&L pe birou din K2.

**Rezultatul (10:55 UTC).**
- Supraveghetorul a detectat codul la 10:29:02 (3f5d218640fa, împreună cu [LAB] K3 / A4 și [CONT] 13). L-a instalat la 10:41:35, cu toate testele trecute pe Windows (inclusiv `test_radar_13`), iar la 10:51:39 a dat „merge bine”.
- Aplicația a repornit la 10:41:30 (195 de piețe). Scrie din nou: prețurile la minut la 10:42:16, rețeaua la 10:42:22, știrile la 10:44:21.
- Testele în cloud, după încărcare: 85 din 88 au trecut. `test_ai_03` și `test_v17` au fost oprite de limita de 25 min (CPU partajat, fără nicio verificare picată până atunci), iar `test_v18` a fost oprit la final. Pe Windows au trecut toate trei.
- **Controlul pe datele stației** (copia de la 10:45 UTC: academia pornită la 09:41, 87 de bare, 194.109 prognoze, 130 de analiști care lucrează): 0,09 s; **DB = API 17/18.**
  - **216 din 5.680 de prognoze „shadow” au fost scrise după rezultat**, toate h 1: 108 pe bara 08:00, scrisă la 09:42 (prima reluare), și 108 pe bara 09:00, scrisă la 10:02, adică în timp real.
  - În timp real, bara T ajunge la academie la T + 1,0 h (`acad_bare.intarziere_ms`). Toate prognozele h 1 ale fiecărei bare live sunt deci scrise după ce rezultatul lor e cunoscut. Panoul spune „5.680 scrise înainte de rezultat”; corect sunt 5.464.
  - Prognozele rămân cauzale (trăsăturile sunt ≤ T), dar eticheta „înainte de rezultat” nu e adevărată la h 1. De reparat de sesiunea principală / [AI], în `academy._mediu` (pe prognoză, după bară + orizont), și de [LAB], la întârzierea de ~1 h a fotografiei barei (`lab_scenarii_decizie`).
  - Celelalte 17 cifre sunt egale. „În examen”: 260 în panou și 400 în registru (+140 ale analiștilor care așteaptă date).

## Rularea 15 — 10.12, 12:35–13:25 (ora României)

**Starea găsită.**
- Rularea 14 (A7, controlul DB = API = UI) a intrat în 3f5d218640fa, împreună cu [LAB] K3 și [CONT] A5. Instalată la 10:41:35 UTC cu toate testele trecute, „merge bine” la 10:51:39. Nicio respingere. Cifra de pe stație e mai sus, în rezultatul rulării 14.
- [AI] a încărcat A1 (`company/coordinator.py`, `/api/academie/decizie/{desk}`, blocul „Ultima decizie a biroului”), instalat în 5fc31708e900 la 11:04:30. Asta deblochează A7 partea a doua (lanțul analiști → coordonator → CIO → CRO → rezultat).

**Schimbarea: pagina CEO (MANDAT_COMPANIE §11, prima pagină cerută). GATA, NEÎNCĂRCATĂ.**
- `pariuai/radar_ceo.py` (nou). Conexiune read-only, fără tabele noi. Din setări ia numai 5 câmpuri de risc, nicio cheie. Fiecare cifră are tabelul sursă și ora ei.
  - Scăderea de la vârf, acum și maximă (`equity`).
  - Costurile de la start: comisioane, funding, brut, net (`jurnal_contabil`); spread + alunecare (`executii.cost_usd`), arătat separat, nu scăzut de două ori.
  - Executate față de evaluate: primare / învățare / acoperire / studiu, față de `lab_scenarii`, `acad_scor`, `comp_oportunitati`.
  - Poarta pe cohorta primară, cu aceeași funcție ca poarta (`contabilitate_poarta.cohorta`), plus ora ultimei intrări primare.
  - Expunerea brută și netă, cu acoperirea BTC. Riscul deschis până la stopuri, față de riscul unei tranzacții și de pragurile motorului (aceleași formule ca `Engine.snapshot`).
  - Birourile: primele 3 și ultimele 3 după contribuție, din `radar_companie.raport`.
  - Problemele: avertismentele și erorile din 24 h (comasate), controalele cu deficiență din ziua cea mai nouă, reconcilierea.
  - Experimentele: academia și laboratorul.
  - Starea sistemului: vârsta a 15 registre față de ritmul lor (proaspăt / întârziat / oprit / lipsă).
  - Marcate „lipsă”, nu inventate: equity-ul companiei și P&L pe birou în bani (K2).
- `web.py`: `/api/ceo`, cache 60 s. `index.html`: secțiunea „Pagina CEO” sub cifrele de sus: 10 căsuțe și rândul registrelor (sursa și ora la trecerea cu mouse-ul).
- Cifra:
  - Înainte: 0 din 6 nu apăreau în panou (scăderea contului de la vârf, expunerea netă, riscul deschis, executate / evaluate, controalele cu deficiență, vârsta registrelor).
  - Acum: 6 din 6, plus 15 registre cu vârsta lor.
  - Pe copia de la 10:37 UTC:
    - scăderea de la vârf 4,32% acum, maximă 4,61% (vârful 10.141,38 la 7.12 01:07 UTC, fundul la 9.12 18:03);
    - de la start: brut −278,86, comisioane −66,23, funding +45,57, deci net realizat −299,52 USD; spread + alunecare 52,92 (inclus în brut, 118 execuții);
    - **45 de tranzacții față de 75.189 de evaluări (1.671 pe tranzacție): 5 primare (toate SHORT, −99,94 USD) și 40 de învățare. Ultima intrare primară: 6.12 21:00 UTC, acum 3,6 zile;**
    - expunerea: 73% brută, +16% netă (LONG 3.132, SHORT 2.787, acoperire BTC +1.193 USD), 6 poziții;
    - riscul deschis până la stopuri: 154,91 USD (1,6 tranzacții la risc plin de 97,04). Stopul zilnic și cel total sunt 100% (scoase pe demo);
    - birourile: Σ −1.821,8 pb. Singurul pozitiv e E03 (+81,5); cel mai slab e C03 (−587,2);
    - 4 controale cu deficiență (C2, C9, C10, C11); 80 de avertismente în 24 h, din care 75 sunt Kraken 503; 1 eroare;
    - academia: 554 de încercări (400 în examen, 154 retrase, 0 promovate); laboratorul: 84 (32 active);
    - **13 din 15 registre proaspete. Întârziate: etichetele scenariilor h 1 și h 6, la 3,6 h după maturizare** (cotațiile bid / ask au ultima oră 07:00 UTC). Pentru [LAB].
  - Durata pe copia reală: 0,54 s (la cel mult o dată pe minut).
- Browser fără ecran (motorul sintetic + pagina CEO pe copia reală), la 1366×768 și 1920×1080: 0 zone cu derulare orizontală, 0 erori în consolă, 10 căsuțe, 17 jetoane de registru, nicio valoare tăiată. Secțiunea are 326 px la 1366 și 263 px la 1920.
- Test `tests/test_radar_14.py` (7 verificări; pică pe codul vechi, unde `radar_ceo` nu există):
  - scăderea, costurile (alt mod exclus), expunerea cu acoperirea, riscul deschis și pragurile, exacte;
  - executate / evaluate și poarta, identice cu `cohorta`;
  - avertismentele comasate, controalele zilei celei mai noi, reconcilierea, experimentele, cele 4 stări ale registrelor;
  - birourile;
  - numai citire: baza rămâne identică octet cu octet; pe o bază goală nu creează tabele; o bază inexistentă nu e creată;
  - ruta: cheile puse în setările motorului de test nu apar în răspuns; ancorele altor culoare rămân.
- **Toate cele 94 de suite trec cu cp1252** (pandas 3.0.5), pe codul unit cu 5fc31708e900 ([AI] A1 și [ȘTIRI] ora Bing). `web.py` și `index.html` au fost refăcute peste versiunile lor de la 10:52 UTC.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare, poziție de studiu sau registru.

**De ce nu e încărcată:**
- Garda a fost ocupată toată fereastra de 15 minute (10:52–11:20 UTC):
  - 5fc31708e900 a fost în probă până la 11:14:30;
  - b86773164765 a fost detectat la 11:05:01 și instalat la 11:18:49, cu proba până la 11:28:49.
- Pachetul complet e în `radar_gata/rularea15/`:
  - fișierele unite;
  - `fragmente/`: blocul din `web.py` și cele 3 inserții din `index.html`, fiecare cu ancora lui, ca să poată fi puse peste o versiune mai nouă;
  - `CITESTE.txt`.
- Atenție: [ȘTIRI] are gata un `web.py` nou (`stiri_gata/rularea20`). Dacă intră înaintea mea, aplic fragmentele, nu fișierul întreg.

**Rularea 16, în ordine:**
1. Încarc pagina CEO din `radar_gata/rularea15`: re-stage `web.py` / `index.html`, aplic fragmentele, rulez toate suitele, apoi garda.
2. A7 partea a doua: lanțul selectabil analiști → coordonator → CIO → CRO → rezultat, din `/api/academie/decizie/{desk}` (A1 există acum).
3. Calibrarea beculețelor (✓/×), cu verificare în afara eșantionului, după ≥ 72 de bare cu ponderi (~11.12 seara).

## Rularea 16 — 10.12, 13:35–14:10 (ora României)

**Starea găsită.**
- Rularea 15 (pagina CEO) era gata, dar neîncărcată (garda ocupată toată fereastra). Nimic respins, nimic stricat.
- Pe calculator, `web.py` și `index.html` erau încă versiunile de la 10:52 UTC (mtime neschimbat), peste care fuseseră unite fișierele din `radar_gata/rularea15`. Diferența față de ele: numai cele 4 inserții (blocul `/api/ceo`, CSS, secțiunea, scriptul). [ȘTIRI] rularea 20 nu intrase.
- Între timp au intrat [LAB] examenul 2 și [AI] A1b / E1 (a5e654042c9f, instalat la 11:42:54, probă până la 11:52:54).

**Schimbarea: pagina CEO (MANDAT_COMPANIE §11), încărcată.** Același conținut ca în rularea 15:
- `pariuai/radar_ceo.py` (nou);
- `/api/ceo` în `web.py`;
- secțiunea „Pagina CEO” în `index.html`;
- `tests/test_radar_14.py`.

**Cifra (copia reală de la 11:38 UTC).** Înainte: 0 din 6 cifre apăreau în panou (scăderea de la vârf, expunerea netă, riscul deschis, executate / evaluate, controalele cu deficiență, vârsta registrelor). Acum: 6 din 6, plus 15 registre cu vârsta lor. Durata: 1,18 s, cel mult o dată pe minut.

| Cifră | Rularea 15 (10:37 UTC) | Acum (11:38 UTC) |
|---|---|---|
| Scăderea de la vârf | 4,32% (max. 4,61%) | 4,36% (max. 4,61%) |
| Net realizat de la start, USD | −299,52 | −301,36 (brut −278,98, comisioane −68,19, funding +45,81) |
| Spread + alunecare, USD | 52,92 (118 execuții) | 54,77 (120 de execuții), incluse în brut |
| Tranzacții / evaluări | 45 / 75.189 | 46 / 75.695 (1.646 de evaluări pe tranzacție) |
| Primare | 5, toate SHORT, −99,94 USD | la fel; ultima intrare primară acum 3,6 zile (6.12, 21:00 UTC) |
| Expunerea | 73% brută / +16% netă, 6 poziții | 95% brută / +37,5% netă, 7 poziții (LONG 6.148, SHORT 2.800, acoperire BTC +293 USD) |
| Riscul deschis până la stopuri, USD | 154,91 | 165,63 (1,7 tranzacții la risc plin de 96,99) |
| Avertismente / erori în 24 h | 80 / 1 | 81 / 1 (75 sunt Kraken 503) |
| Controale cu deficiență | 4 | 4: C2, C9, C10, C11; reconcilierea OK (abatere 0) |
| Academia / laboratorul | 554 / 84 | 554 (400 în examen, 154 retrase, 0 promovate) / 87 (35 active) |
| Registre proaspete | 13 din 15 | **12 din 15** |

- **Un registru în plus a rămas în urmă:** cotațiile bid / ask (`spread_istoric`) au tot ultima oră 07:00 UTC, iar la 11:38 au trecut de pragul de 4 h. Etichetele scenariilor h 1 și h 6 sunt complete tot până la 07:00, deci întârziate cu 4,7 h. Pentru [AI] (cotațiile) și [LAB] (etichetele): niciunul nu s-a mai actualizat de 4,7 h.

**Încărcarea (cursă cu [ȘTIRI]).**
- 11:53:22 UTC: garda era liberă („merge bine” a5e654042c9f la 11:52:58). Au intrat `radar_ceo.py`, `index.html` și `test_radar_14.py`.
- `web.py` a fost respins pe mtime: [ȘTIRI] tocmai încărcase la 11:53:16 un `web.py` nou (B15, `/api/evenimente`).
- 11:53:42: am refăcut blocul `/api/ceo` peste versiunea [ȘTIRI], după ruta `/api/birou`, și l-am încărcat. Diferența față de fișierul lor: numai blocul meu.
- Supraveghetorul a detectat codul unit abia la 11:53:58 (d245e1eb33d3), deci testele rulează pe ambele schimbări împreună.
- **Lecția:** se încarcă întâi `web.py`, care e fișierul comun cu cea mai mare șansă de coliziune, apoi fișierele noi. Altfel, o respingere lasă pe disc un test care cere o rută ce lipsește.

**Verificări.**
- **Toate cele 97 de suite trec cu cp1252** (pandas 3.0.5), pe codul a5e654042c9f plus schimbarea.
- După unirea cu [ȘTIRI] B15, **toate cele 99 de suite trec** (inclusiv `test_stiri_16` și `test_stiri_17`).
- `test_radar_14`: 7 verificări; pică pe codul vechi, unde `radar_ceo` nu există.
- Browser fără ecran (motorul sintetic + pagina CEO pe copia reală), la 1366×768 și 1920×1080:
  - 0 zone cu derulare orizontală, 0 erori în consolă;
  - 10 căsuțe, 17 jetoane de registru, 0 valori tăiate;
  - secțiunea are 326 px la 1366 și 263 px la 1920.
- Numai citire: nu schimbă decizii, tranzacții, mărimi, limite, setări, poziții de studiu sau registre și nu adaugă tabele.

**De verificat la rularea 17:**
- Instalarea d245e1eb33d3 (pagina CEO + [ȘTIRI] B15).
- `/api/ceo` pe stație: durata și cele 3 registre întârziate.

**Rularea 17, în ordine:**
1. A7 partea a doua: lanțul selectabil analiști → coordonator → CIO → CRO → rezultat, din `/api/academie/decizie/{desk}` (A1 există).
2. Calibrarea beculețelor (✓/×), cu verificare în afara eșantionului, după ≥ 72 de bare cu ponderi (~11.12 seara).
3. Pagina pozițiilor (§11), după K6, și P&L pe birou din K2.

**Rezultatul (12:11 UTC).**
- Supraveghetorul a detectat codul unit la 11:53:58 (d245e1eb33d3) și l-a instalat la 12:07:05, cu toate testele trecute pe Windows. Proba ține până la 12:17:05.
- Aplicația a repornit la 12:07:02 (195 de piețe). Scrie din nou: prețurile la minut la 12:07:50, rețeaua la 12:08:10, știrile la 12:09:56. A deschis o poziție de învățare (IOTX LONG).
- `radar_ceo.pagina` pe copia de la 12:10 UTC: 0,11 s.
  - Scăderea de la vârf: 4,40%.
  - Net realizat: −292,74 USD; spread + alunecare 56,68 USD (124 de execuții).
  - Avertismente în 24 h: 84. Noul avertisment recurent e „Academia (umbră): database is locked” (×3).

## Rularea 17 — 10.12, 14:35–15:35 (ora României)

**Starea găsită.**
- Rularea 16 (pagina CEO) a intrat în d245e1eb33d3: instalată la 12:07:05 UTC cu toate testele trecute, „merge bine” la 12:17:08. Nicio respingere. Apoi [LAB] r21 și [CONT] 14 au intrat în 9d0e66dff345 („merge bine” la 12:42:10).
- Pe copia de la 12:38 UTC, academia nu mai scrisese nicio bară după 11:05 UTC (ultima bară: 11:00; `acad_puls.eroare` = „database is locked” la 12:32:42). Coordonatorul avea deci tot 2.314 decizii, toate emise la 11:05:00 (reluarea de la instalarea A1); 26 prospective (bara 11:00), restul reluare. Etichetele pe 6 h ajung până la bara 01:00. [AI] a încărcat reparația la 12:43 (`academy.py`, BEGIN IMMEDIATE).

**Schimbarea: PLAN A7, partea a doua — lanțul selectabil al unei decizii de birou: analiști → coordonator → CIO → CRO → rezultat.**
- `pariuai/radar_lant.py` (nou). Numai citire: conexiune read-only, o singură tranzacție de citire (aceeași stare a bazei pentru tot răspunsul), fără tabele noi. Pentru orice bară a oricărui birou:
  1. **analiștii**: versiunea folosită de coordonator; ce a spus fiecare dintre cele 10 roluri (voturile R01/R02/R03/R06/R07, șansele R09/R10, costul R04, fundingul R05, p(stres) R08); cum a ieșit fiecare vot după 6 h, după cost și funding (✓/✗); precizia rolului pe tot istoricul biroului;
  2. **coordonatorul**: candidații (`acad_coord_x`: voturi însumate, L% · S%, cost), cu netul realizat LONG / SHORT;
  3. **CIO**: ce a propus fiecare versiune (control / învățat), cu mărimea, ce a refuzat și de ce;
  4. **CRO**: verdictul, ponderea CIO → CRO, motivele;
  5. **rezultatul**: pe poziție (pondere × net = contribuție) și total, ce ar fi adus refuzatele, echipa fără fiecare rol.
- **Controlul DB = API:** decizia de control e refăcută din prognozele scrise în registru **înainte** de emiterea ei, cu aceeași regulă înghețată (`coordinator.decide_ctl`). Voturile și versiunile din decizie sunt comparate cu `acad_prognoze`, candidații `acad_coord_x` cu voturile refăcute, iar rezultatul fiecărei decizii maturizate e refăcut din `lab_scenarii`. Prognozele scrise după decizie sunt numărate și excluse.
- `web.py`: `/api/academie/lant/{desk}?ts=&intrari=` (+7 rânduri, după `/api/academie/verificare`).
- `index.html`: blocul „Lanțul unei decizii”, sub „Ultima decizie a biroului”:
  - alegi biroul și bara (‹ ›, lista celor 89 de bare cu decizia și netul fiecărei versiuni), plus filtrul „numai barele cu intrare”;
  - clicul pe un birou din organigramă mută și lanțul;
  - 5 coloane legate cu săgeți; insigna „✓ refăcut din registre: decizii x/y · rezultate x/y · UI = API k/k”, iar clicul pe ea arată tabelul controlului;
  - după randare, panoul citește înapoi din pagină bara, voturile, candidații, decizia și rezultatul fiecărei versiuni.

**Cifra (copia reală de la 12:38 UTC, 13 birouri × 89 de bare).**
- Înainte: din cele 89 de bare ale unui birou, panoul arăta 2 (ultima decizie și ultima intrare cu rezultat). Nicio decizie nu era verificată față de registre.
- Acum: **89 din 89** de bare pe birou, adică 2.314 decizii (1.157 de control + 1.157 învățate), fiecare cu lanțul complet.
- Controlul: **decizii de control refăcute 1.157 / 1.157**, voturi și versiuni identice 1.157 / 1.157, **rezultate refăcute 2.054 / 2.054**, prognoze scrise după decizie 0. Pe bara afișată: UI = API 7/7.
- Ce arată lanțul pe toate cele 13 birouri (bare maturizate, 6 h, după costuri):
  - **voturile analiștilor de selecție ies pe plus în 38–40% din cazuri:** R01 38,0% (2.844 de voturi), R02 39,7%, R03 38,8%, R06 39,8%, R07 37,9%. Direcția e nimerită în 48,5–50,5% din cazuri, iar netul mediu pe vot e între −24,4 (R02) și −37,9 pb (R07). Pe acest eșantion, selecția singură nu acoperă costul;
  - **specialiștii de sens sunt calibrați:** R09 dă în medie 40,9%, iar frecvența realizată e 40,9% (9.574 de candidați); R10 dă 40,6%, realizat 40,2%. Costul R04 greșește în medie cu ±4,1 pb, fundingul R05 cu ±2,6 pb;
  - **poarta CIO (R09/R10 ≥ 50%) a ajutat:** pe 1.027 de decizii de control maturizate, cele 113 intrări au adus −831,1 pb, iar candidații refuzați ar fi adus −3.037,3 pb. Candidatul învățat: +100,3 pb pe 114 intrări; refuzatele lui, −3.396,2 pb. În pb din capitalul virtual al biroului, cu poziții de 6 h care se suprapun: e un scor pe cohortă, nu randament de cont.
- Durata: 0,7–1,2 s la prima citire a unui birou (refacerea a 89 de decizii), apoi 0,13–0,2 s (cache 60 s, invalidat la orice decizie nouă sau revizuită).

**Verificări.**
- Test `tests/test_radar_15.py` (7 verificări; pică pe codul vechi, unde `radar_lant` nu există). Academia sintetică rulată de codul real (`academy.pas` → `coordinator.pas`):
  - pe registre coerente: 95/95 decizii refăcute, 178/178 rezultate;
  - pe o bară cu intrare, cifră cu cifră: propunerea CIO, ponderea CRO, rezultatul pe poziție (Σ = net_pb), voturile cu netul lor, candidații, echipa fără rol, precizia R01 numărată de mână;
  - prinse exact: o decizie schimbată în registru, un rezultat +5 pb și 4 prognoze scrise după decizie, care ar fi schimbat decizia și sunt excluse;
  - navigarea (ts, numai intrări, mai nouă / mai veche, birou necunoscut, birou fără decizii);
  - o singură stare pe răspuns: o bară nouă și echipa fără rol, rescrise de alt proces în timpul citirii, apar abia la citirea următoare;
  - numai citire: baza identică octet cu octet, fără tabele noi pe o bază goală, nicio bază creată;
  - ruta, panoul și ancorele altor culoare.
- Testele cu cp1252 (pandas 3.0.5), pe codul unit cu 543440719ae9 ([ȘTIRI] bursele, [CONT] `update_stop` și C11, [AI] r31 la academie): **103 din 106 suite au trecut înainte de încărcare**, inclusiv toate cele care importă `web.py` sau citesc `index.html` (`test_radar_01…15`, `test_v19`, `test_audit`, `test_cont_02/04`, `test_stiri_10/16`). `test_radar_13` și `test_radar_15` au fost rulate din nou pe `academy.py`-ul nou al [AI].
  - Celelalte 3 (`test_v16/17/18`) nu ating fișierele schimbate (nu importă `web.py` / `radar_lant`, nu citesc `index.html`) și sunt identice cu 543440719ae9, pe care supraveghetorul tocmai îl trecuse prin toate testele. În cloud au rulat mai departe, cu `OMP_WAIT_POLICY=PASSIVE` (lecția [CONT]); rezultatul e mai jos.
- Browser fără ecran (motorul sintetic + registrele academiei din copia reală), la 1366×768 și 1920×1080:
  - 0 zone cu derulare orizontală, 0 erori în consolă, 0 celule tăiate;
  - verificat la încărcare, după ‹, cu „numai intrări”, după 6 pași înapoi, pe o bară maturizată și după schimbarea biroului (E03), cu tabelul controlului deschis;
  - coloanele au 364 / 295 / 227 / 170 / 227 px la 1366 și 520 / 423 / 325 / 244 / 325 px la 1920; blocul are 374–388 px la 1366 și 275 px la 1920.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare, poziție de studiu sau registru și nu adaugă tabele. Nu atinge `company/*`.

**Încărcarea.**
- Garda a fost ocupată de la 12:42:56 la 13:21:07 UTC: d9506c55316f (probă până la 13:06), apoi 543440719ae9, cu „merge bine” la 13:21:07.
- Re-staged la 13:21:30: `web.py` și `index.html` erau identice cu baza mea (mtime neschimbat de la 11:53 / 11:53).
- 13:21:42 UTC: întâi `web.py` + `index.html` (cu expectedMtimeMs), apoi `radar_lant.py` + `test_radar_15.py`. Toate verificate octet cu octet.

**Pentru [AI] / sesiunea principală:** lanțul arată acum, pe fiecare bară, cât valorează fiecare rol. Pe tot eșantionul, selecția (R01–R07) nu acoperă costul: 38–40% din voturi ies pe plus. Ce a ajutat e poarta specialiștilor (R09/R10), care sunt calibrați. Candidatul învățat (coord-g1) e +100 pb față de −831 pb ai controlului, pe aceleași 1.027 de decizii maturizate (exploratoriu: câteva zile, poziții suprapuse).

**De verificat la rularea 18:**
- Instalarea.
- `/api/academie/lant` pe stație: durata și controlul pe deciziile noi, prospective, de după reparația [AI] r31.

**Rularea 18, în ordine:**
1. Calibrarea beculețelor (✓/×), cu verificare în afara eșantionului, după ≥ 72 de bare cu ponderi (~11.12 seara).
2. Detaliul pieței: precizia fiecărei voci pe piața aleasă (aceeași numărătoare ca „Pe birou” din lanț, pe o singură piață), dacă lipsește.
3. Pagina pozițiilor (§11), după K6, și P&L pe birou din K2.

**Rezultatul (13:41 UTC).**
- `test_v16/17/18` au trecut în cloud (39–57 s, cu `OMP_WAIT_POLICY=PASSIVE`): **toate cele 106 suite trec cu cp1252.**
- Supraveghetorul a detectat codul la 13:22:08 (88eec1902b23, împreună cu `laborator.py`, `validare_companie.py` și `contabilitate_schema.py`, scrise de alt culoar la 13:21:38; testele mele din cloud nu le includeau, dar cele de pe Windows au rulat pe tot codul unit). L-a instalat la 13:36:46, cu toate testele trecute pe Windows (inclusiv `test_radar_15`). Proba ține până la 13:46:46.
- Aplicația scrie din nou după repornire: `simulare.json` la 13:37:19, `memorie.db` la 13:37:30, WAL-ul la 13:38:42.
- **Lanțul pe datele stației** (copia de la 13:40 UTC): academia a pornit din nou după reparația [AI] r31. Are 91 de bare (ultima 13:00) și 2.366 de decizii: 52 prospective, 26 tardive (bara 12:00), restul reluare.
  - Controlul: **decizii de control refăcute 1.183 / 1.183, rezultate refăcute 2.158 / 2.158, 0 prognoze scrise după decizie**, 0 abateri.
  - Durata: cel mult 1,4 s la prima citire a unui birou.

## Rularea 18 — 10.12, 15:35–16:35 (ora României)

**Starea găsită.**
- Rularea 17 (lanțul unei decizii, `radar_lant.py`) a intrat în 88eec1902b23, împreună cu [CONT] K2 și [LAB] K3: cod nou la 13:22:08 UTC, instalat la 13:36:46 cu toate testele trecute, „merge bine” la 13:46:51. Nicio respingere.
- Apoi [ȘTIRI] a încărcat `news.py` + `stiri_surse.py` (e65dea0a78a3, cod nou la 13:47:36). Nu ating fișierele mele.
- Punctele amânate rămân amânate, cu cifra lor:
  - calibrarea beculețelor: 48 de bare cu ponderi (42 verificate), sub pragul de 72;
  - precizia vocilor pe piața aleasă există deja (`radar_piata`, rularea 5).

**Schimbarea: pagina pozițiilor (MANDAT_COMPANIE §11), pe contul demo.**
- `pariuai/radar_pozitii.py` (nou). Numai citire, cu conexiune read-only. Pentru fiecare poziție deschisă arată:
  1. **de ce a intrat**: motivul scris și E_net-ul scris la intrare;
  2. **ce credea atunci**: rândul `jurnal_ai` al barei deciziei (ultimul de dinaintea intrării, cel mult 3 h): semnalul AI pe sensul poziției, cele 8 voci și E_net pe sens, cu formula detaliului pieței (`radar_piata.istoric`);
  3. **ce crede acum**: aceleași cifre pe ultima bară;
  4. **ce s-a schimbat**: voci întoarse / apărute / tăcute, știrile legate de piață apărute DUPĂ intrare, mișcarea pieței și a BTC;
  5. **stopul / protecția**: distanța, pierderea la stop, pragul de la care stopul trece pe zero pierdere (`engine._trail`);
  6. **P&L**: în USD și în R față de riscul inițial;
  7. **următoarea evaluare**: ora ieșirii la timp, cu amânarea B01 de cel mult 2 bare, și pragul de ieșire la semnal;
  8. **verdictul regulii motorului**: ȚINE / IESE (stop → schimbarea direcției, numai peste prag → timpul). REDUCE nu există în regulă și e spus ca atare.
- Datele lipsă apar scrise ca lipsă (de exemplu „prețul de acum”).
- **Controlul:** aceeași regulă, aplicată pe toate ieșirile reale din `trades`, trebuie să explice motivul scris de motor. Ieșirile la timp întârziate de o oprire a aplicației sunt recunoscute după golul din capitalul la minut (`equity`).
- `web.py`: ruta `/api/pozitii` (+13 rânduri, după `/api/ceo`). Din setări ia numai pragul, timpii de ținere și urmărirea stopului; nicio cheie.
- `index.html`: secțiunea „Pozițiile deschise: de ce, ce credea atunci, ce crede acum”, sub capital și înaintea tranzacțiilor. Are 7 coloane și insigna controlului: „regula motorului explică x/y ieșiri reale · UI = API k/k”; clicul pe insignă deschide excepțiile. Clic pe un rând = detaliul pieței. Cardul vechi „Poziții deschise” rămâne.

**Cifra (copia reală de la 13:37 UTC).**
- Înainte, panoul arăta 2 din cele 8 elemente cerute de §11 pentru o poziție: stopul și P&L-ul. Motivul apărea doar la trecerea mouse-ului.
- Acum arată **8 din 8**, pentru 6 din 6 poziții. Durata: 0,2–0,8 s.
- **Controlul: regula refăcută explică 39 din 42 de ieșiri reale:**
  - stop-loss: 8 din 8;
  - protecția profitului: 1 din 1;
  - timp expirat: 30 din 33. Trei dintre ele au fost întârziate de oprirea aplicației din 9.12, între 08:42 și 16:12 UTC.
- Cele 3 excepții (#3, #4, #5) sunt din 6–7.12: au fost ținute 12 bare, iar regula de acum spune 24. Setarea de atunci nu e în registre.
- UI = API: 6/6 rânduri.
- Ce arată pagina pe cele 6 poziții, toate de învățare:
  - ȚINE 6, IESE 0;
  - P&L −23,25 USD; la stop −135,63 USD;
  - **3 din 6 au intrat contra propriului semnal AI**: RAY, TRX și IOTX LONG, cu semnalul pe sens −0,06 / −0,13 / −0,14;
  - **E_net pe sens la intrare a fost negativ la 5 din 6** (între −13,5 și −20,4 pb). Singura excepție e IOTX, cu +464,8 pb, o piață nelichidă;
  - teza: slăbită la 1 (COINX, −14,5 → −18,9 pb) și mai bună la 1 (RAY);
  - o voce întoarsă: Știri pe RAY, +0,15 → −0,20;
  - știri noi după intrare: ETH 8, COINX 3.

**Verificări.**
- Testul `tests/test_radar_16.py` are 5 verificări și pică pe codul vechi (lipsește `radar_pozitii`). Verifică:
  - regula motorului: stop înaintea direcției, −0,6 × prag, 24 / 6 bare, amânarea, pragul de zero pierdere, lipsa lui REDUCE, datele lipsă;
  - pagina pe registre sintetice cifră cu cifră: bara „atunci” / „acum”, E_net, vocile, știrile (fără cea veche, cea din viitor și cea a altei piețe), BTC, USD, R, stopul;
  - controlul: 5 din 8 ieșiri explicate; sunt prinse exact cele 3 excepții, iar ieșirea întârziată de oprire e explicată;
  - numai citire: baza identică octet cu octet, nicio tabelă pe o bază goală, nicio bază creată;
  - ruta fără chei și ancorele celorlalte culoare.
- Testele cu cp1252 (pandas 3.0.5): **toate cele 109 suite trec**, pe 88eec1902b23 + schimbare. După unirea cu [ȘTIRI] (`news.py`, `stiri_surse.py`, `test_stiri_19`, e65dea0a78a3), **toate cele 110 suite trec**.
- Browser fără ecran (motorul sintetic + `/api/pozitii` pe copia reală), la 1366×768 și 1920×1080:
  - 0 zone cu derulare orizontală, 0 erori în consolă, 0 celule tăiate, la încărcare și cu excepțiile deschise;
  - secțiunea are 472 px la 1366 și 430 px la 1920 (6 poziții).
- Nu schimbă nicio decizie, tranzacție, mărime, stop, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea.**
- Garda a fost ocupată de la 13:47:36 la 14:12:38 UTC: [ȘTIRI] e65dea0a78a3 (instalat la 14:02:34, „merge bine” la 14:12:38).
- Re-stage la 14:12:52: `web.py` și `index.html` erau identice cu baza (mtime neschimbat de la 13:21:42). [ȘTIRI] schimbase doar `news.py` și `stiri_surse.py`, care sunt incluse în testele de mai sus.
- La 14:13:02 UTC am încărcat întâi `web.py` și `index.html` (cu expectedMtimeMs), apoi `radar_pozitii.py` și `test_radar_16.py`. Toate sunt verificate octet cu octet.

**Pentru [AI] / [LAB] (K6):** `radar_pozitii.evaluare` reface regula de ieșire a motorului. Tezele K6 (HOLD / REDUCE / EXIT pe informația de acum) se pot pune în aceeași pagină, lângă regula de acum, ca să se vadă unde diferă.

**Rezultatul (14:42 UTC).**
- Supraveghetorul a detectat codul la 14:13:39 (29bd4db047c0, împreună cu [CONT] r16, încărcat la 14:13:20). L-a instalat la 14:28:43, cu toate testele trecute pe Windows, și a dat „merge bine” la 14:38:47.
- Aplicația merge după repornire: 195 de piețe la 14:28:41, prețurile la minut la 14:29:22, rețeaua la 14:29:30, știrile la 14:31:30, capitalul la minut la 14:32:00.
- `radar_pozitii.pagina` pe copia stației de la 14:32 UTC rulează în 0,18–0,27 s:
  - 6 poziții, ȚINE 6, P&L −23,92 USD;
  - regula explică tot 39/42 de ieșiri;
  - 0 poziții cu date lipsă.
- **O greșeală prinsă pe stație și reparată în aceeași rulare: informație din viitor în coloana „atunci”.**
  - Rândul `jurnal_ai` al barei X se scrie la decizia de la X + 1 h. Eu luam „ultimul rând ≤ ora intrării”, deci, odată ce bara următoare era scrisă, „atunci” arăta bara de DUPĂ intrare. Exemplu: MSTRX a intrat la 13:00:13 pe bara 12:00, dar la 14:32 pagina arăta bara 13:00.
  - Reparația: „atunci” = ultimul rând ≤ intrare − 1 bară; „acum” = ultimul rând ≤ acum − 1 bară.
  - Cifra: semnalul din „atunci” = semnalul scris în motivul intrării (±0,01) la **34/43 de intrări → înainte 29/43**. Restul vin din calea rapidă a știrilor, care recalculează semnalul fără să scrie rând nou.
  - Pe stație, după reparație: teza slăbită 2 (ETH, IOTX), mai bună 1 (COINX), 0 voci întoarse. Vocea Știri „întoarsă” pe RAY venea din bara de după intrare.
  - `test_radar_16` are acum două capcane: bara scrisă după intrare și bara în curs. Testul pică pe versiunea instalată la 14:28 și trece pe cea reparată.
  - Încărcat la 14:39:00 UTC (`radar_pozitii.py`, `test_radar_16.py`, cu expectedMtimeMs), după „merge bine” 29bd4db047c0. Verificat octet cu octet.
- **Aceeași greșeală e în `radar_tranzactii._voci_la_intrare`** (U4, „Tranzacțiile din 24 h, voce cu voce”): „ultimul rând ≤ intrare, cel mult 3 h”. E de reparat la rularea 19, cu aceeași regulă și un test cu capcană.

**De verificat la rularea 19:**
- Instalarea reparației din 14:39.
- `/api/pozitii` pe stație: durata, UI = API, prețurile live.

**Rularea 19, în ordine:**
1. Repararea `radar_tranzactii._voci_la_intrare` (rândul de după intrare), cu cifra înainte / după pe tranzacțiile reale.
2. Calibrarea beculețelor (✓/×), cu verificare în afara eșantionului, după ≥ 72 de bare cu ponderi (acum 48; ~11.12 seara).
3. Contul companiei în USD (K2, `comp_registru`: net pe tip, pe birou, pe zi, identitățile CFO) și clasamentul K3 (`comp_trials`), când au date.

## Rularea 19 — 10.12, 16:35–17:20 (ora României)

**Starea găsită.**
- Rularea 18 (pagina pozițiilor) a intrat în 29bd4db047c0, împreună cu [CONT] r16: cod nou la 14:13:39 UTC, instalat la 14:28:43, „merge bine” la 14:38:47. Nicio respingere.
- Reparația ei („atunci” = bara de după intrare, încărcată la 14:39:00) a intrat în 106d048e8b03, împreună cu [ȘTIRI] r24: instalat la 14:54:27. Apoi 2e0a3d606c3e: detectat la 14:54:57, instalat la 15:10:03, în probă până la 15:20:03.
- Măsurat pe copia de la 14:39 UTC: `/api/pozitii` rulează în 0,93 s, pe 6 poziții; regula explică tot 39/42 de ieșiri.

**Schimbarea: pagina CRO / CFO / Audit (MANDAT_COMPANIE §11), ultima pagină din §11 care lipsea. GATA, NEÎNCĂRCATĂ (garda).**
- `pariuai/radar_control.py` (nou). Numai citire, cu conexiune read-only. Fiecare bloc are sursa și ora lui:
  1. **CFO**: contul companiei exact cum îl calculează [CONT] (`company.finance.situatie` / `verifica` pe `comp_registru`): equity, scăderea maximă, costurile pe tip, netul pe birou / latură / zi, identitățile. Pentru demo: reconcilierea pe 24 h (`reconciliere`);
  2. **CRO**: verdictele pe cicluri (`comp_cicluri`), motivele, conflictele, pozițiile reduse / blocate (`comp_portofoliu`: w_cro față de w_cio), ultima stare de risc (`comp_risc`);
  3. **Audit**: toate controalele zilei (`controale_test`), cu populația, excepțiile, detaliile și istoricul pe zile, plus raportul semnat al încercărilor (`comp_audit`);
  4. **alerte**: `log` warn / error în 24 h, grupate pe mesaj cu cifrele înlocuite, cu prima și ultima apariție;
  5. **incidente**: `date/supraveghetor.json` pe tipuri (instalată, confirmată, respinsă, cădere, pornire) și golurile aplicației (C10);
  6. **blocaje**: stopurile companiei, veto CRO, pauza / oprirea contului demo, poarta pentru bani reali; C4 / C5 (dezactivate de Cosmin pe demo) apar ca informative;
  7. **status validare**: verificările porții (`Engine.gate_real`) și sigiliile testului final (`lab_examen2_sigiliu`).
- **Controlul DB = API**: 8 totaluri renumărate direct în SQL, pe alt drum (equity = capital + Σ registru, Σ birouri, Σ tipuri, Σ verdicte, controalele zilei, Σ excepții, Σ alerte, reconcilierea ok).
- `web.py`: ruta `/api/control` (+25 rânduri, după `/api/pozitii`; cache 30 s; poarta din `engine.gate_real()`, care are cache 60 s). Nicio cheie.
- `radar_ceo.py`: pagina CEO scria „lipsă: equity-ul companiei — K2 nu există încă”, fals de la 13:36 UTC (K2 instalat). Acum lipsa se calculează: când `comp_registru` există, apare jetonul „contul companiei (CFO): 9.690,72 $ · −3,09% · scădere max. −3,17%”.
- `index.html`: secțiunea „CRO · CFO · Audit” după pozițiile deschise, înaintea tranzacțiilor. Are trei casete (CFO, CRO și blocaje, validare și incidente), tabelul controalelor (cu un pătrățel pe zi) și tabelul alertelor. Insigna „DB = API x/y · UI = API k/k” deschide controlul la clic.

**Cifra (copia reală de la 14:39 UTC).**
- Elementele §11 ale paginii afișate complet: **2/7 → 7/7**. Înainte erau complete doar reconcilierea (ultimul rând) și poarta.
- Controalele: **3/13 → 13/13**. Înainte, pagina CEO arăta doar numele celor 3 cu deficiență. Acum fiecare are populația, excepțiile, detaliile și istoricul pe 3 zile: 8 eficiente, C2 și C10 deficiență, C9 deficiență de proiectare, C4 și C5 dezactivate de Cosmin pe demo.
- CFO: înainte lipsea și era declarat „K2 nu există”. Acum:
  - equity **9.690,72 USD** (−3,09%), scădere maximă −3,17%, 331 de poziții;
  - costurile: brut −118,09, comision −51,12, spread −149,95, funding +9,87 USD; **costurile sunt 62% din pierdere**;
  - LONG −302,79 USD (289 de poziții), SHORT −6,49 USD (42);
  - identitățile: **6/6**.
- CRO: înainte 0 cicluri afișate, acum **91/91**. Toate sunt aprobate, cu 0 veto; 332 de poziții propuse, 0 reduse, 0 blocate. Riscul: −0,32% pe zi și −3,09% total, față de limitele de 3% și 10%.
- Alertele: înainte 4 grupuri (după primele 60 de caractere), acum **8 grupuri / 94 de mesaje** (93 de avertismente, 1 eroare), cu prima și ultima apariție.
- Incidentele: înainte doar ultimul eveniment, acum **100 de evenimente pe tipuri**: 36 de actualizări instalate, 28 confirmate, 0 respinse, 0 căderi. La asta se adaugă golul C10 (9.12, 08:00–15:00 UTC, 7 bare).
- Blocajele: înainte 0 rânduri, acum 7, dintre care 1 activ (poarta, 1/9 verificări).
- Controlul: **DB = API 8/8, UI = API 6/6**. Durata: 0,21–0,57 s.
- Ce arată pagina, de transmis:
  - [AI]: „Academia (umbră): database is locked” apare de 12 ori în 24 h (10.12, 11:29–12:52 UTC);
  - Kraken a dat 75 de erori 503 între 08:15 și 08:24;
  - 8 actualizări (36 − 28) au fost înlocuite de alt cod înainte de confirmare. Nu sunt respingeri.

**Verificări.**
- Testul `tests/test_radar_17.py` (6 verificări) pică pe codul vechi, unde lipsește `radar_control`. Verifică:
  - registrul scris de codul real al CFO (`finance.inregistreaza`), apoi citit: equity = 10.000 + Σ tranșă × w_cro × realizat, calculat de mână; netul pe birou; identitățile 6/6;
  - reconcilierea 3/4 în 24 h, cu rândul vechi exclus;
  - CRO: 1 aprobat / 1 redus / 1 blocat, veto 2, motivele, conflictele, poziții reduse 1 și blocate 1;
  - controalele în ordine, clasele lor, istoricul C2 (deficiență → eficient), raportul semnat;
  - alertele: info și cele vechi excluse, cifrele înlocuite, eroarea prima;
  - supraveghetorul: cădere, respingere, pornire; 4 blocaje active; poarta 1/3; 7/7 elemente;
  - controlul: 8/8; cinci cifre stricate în răspuns sunt prinse, fiecare exact o dată;
  - pagina CEO, cu și fără registrul K2;
  - numai citire: baza identică octet cu octet, nicio tabelă pe o bază goală, nicio bază creată;
  - ruta fără chei și ancorele celorlalte culoare.
- Testele cu cp1252 (pandas 3.0.5):
  - **toate cele 112 suite trec** pe 29bd4db047c0 + schimbare;
  - după unirea cu 106d048e8b03 (`radar_pozitii.py`, `news.py`, `test_radar_16`, `test_stiri_20`) trec din nou `test_radar_16/17`, `test_stiri_01/02/07/18/19/20`, `test_radar_14`, `test_v19` și `test_audit`;
  - cele 23 de suite care citesc `index.html` sau importă `web.py` trec pe versiunea finală a paginii.
- Browser fără ecran (motorul sintetic + `/api/control` și `/api/ceo` pe copia reală), la 1366×768 și 1920×1080:
  - 0 zone cu derulare orizontală, 0 erori în consolă, 0 valori tăiate (rezultate, cifre, contoare); textele lungi au „…” și tot textul la trecerea mouse-ului;
  - verificat la încărcare și cu controlul deschis;
  - secțiunea are **521 px la 1366** și 506 px la 1920. Prima variantă avea 794 px; am compactat-o pe loc (rânduri pe o linie, poarta în jetoane, informativele într-un rând).
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea: NU, din cauza gărzii.**
- Garda a fost ocupată toată fereastra mea de 15 minute (14:59:31–15:14:33 UTC):
  - 106d048e8b03 în probă până la 15:04:27;
  - în paralel, 2e0a3d606c3e, cu testele rulând de la 14:54:57; instalat la 15:10:03, cu probă până la 15:20:03.
- Pachetul complet e în `radar_gata\rularea19\` (scris la 15:11 UTC; nu intră în amprenta supraveghetorului). Conține fișierele întregi, `schimbare.patch` (diff -u față de baza de la 14:36) și `CITESTE.txt`.
  - Baza: `web.py` mtime 1796911982884, `index.html` 1796911983552, `radar_ceo.py` 1796903602473, neschimbate de alții până la 15:00.

**Rularea 20, în ordine:**
1. **Încarc pagina CRO / CFO / Audit** din `radar_gata\rularea19`:
   - re-stage `web.py`, `index.html` și `radar_ceo.py`;
   - dacă au aceleași mtime, copiez fișierele întregi; altfel aplic `schimbare.patch`;
   - rulez toate suitele, apoi trec prin gardă.
2. Repararea `radar_tranzactii._voci_la_intrare` (rândul de după intrare, aceeași greșeală ca în rularea 18), cu cifra înainte / după pe tranzacțiile reale și un test cu capcană.
3. Calibrarea beculețelor (✓/×), cu verificare în afara eșantionului, după ≥ 72 de bare cu ponderi (~11.12 seara).

## Rularea 20 — 10.12, 17:35–18:30 (ora României)

**Starea găsită.**
- Rularea 19 (pagina CRO / CFO / Audit) nu era încărcată (garda). Pachetul din `radar_gata\rularea19` era pe aceeași bază: `web.py`, `index.html` și `radar_ceo.py` neschimbate până la 15:46 UTC.
- Între timp au intrat 8fb35083d90a ([CONT] A8 pasul 3; instalat la 15:36:18 UTC, „merge bine” la 15:46:22) și 00ac8daa543e (detectat la 15:47:23, instalat la 16:02:40, probă până la 16:12:40). Acesta schimbă și fișierele mele: `web.py` (rutele `/api/istoric*`), `index.html` (TEMA-2, luminoasă, și navigarea de la cardurile de sus), plus `istoric.py`, `istoric.js`, `test_nav_01` și `academy.py` / `test_ai_32` ale [AI].
- Pachetul rularea 19 + schimbarea de azi au fost unite în 3 căi peste fișierele noi: **0 conflicte**. CSS-ul paginii CRO avea 4 culori fixe ale temei întunecate (#aeb7c7, #161d2a, #1a2231, #ff8a90). Le-am trecut pe variabilele TEMA-2 (`--mut`, `--line`, `--off`, `--dn`).

**Schimbarea: vocile la intrare fără informații din viitor („Tranzacțiile din 24 h, voce cu voce”, U4) + controlul lor. Se încarcă împreună cu pagina CRO / CFO / Audit din rularea 19.**
- Greșeala era aceeași ca în rularea 18. Rândul `jurnal_ai` al barei X se scrie la decizia de după închiderea ei (X + 1 bară). `radar_tranzactii._voci_la_intrare` lua „ultimul rând ≤ intrare”, deci, odată scrisă bara următoare, arăta vocile barei intrării, scrise DUPĂ intrare.
- Reparația: bara deciziei = ultimul rând cu ts ≤ intrare − 1 bară (cel mult 3 h înainte). Fără el, vocile se iau din motiv. E aceeași regulă ca `radar_pozitii` și `brain.explica_tranzactii`.
- `control_intrari` (nou): pe TOATE tranzacțiile contului, numerele din bara aleasă trebuie să fie cele scrise de motor în motiv la intrare (vocile „trend -0.18, …” și „semnal AI x”). Numără și rândurile scrise după intrare, acum excluse. Abaterile au piața, intrarea (marcată „mijlocul barei”), bara și diferențele.
- `radar_pozitii.regula_iesiri`: aceeași regulă la ieșirile „schimbare direcție” (semnalul văzut la ieșire = bara ieșire − 1 bară).
- `index.html`: insigna „≈ voci x/y · AI x/y · n ulterioare excluse” stă sub tabel, lângă legendă, ca antetul să rămână pe un rând. Clicul pe ea arată regula și abaterile. Titlul fiecărui beculeț arată acum bara deciziei sau „numerele scrise în motiv”.

**Cifra (copia reală de la 15:37 UTC, aceleași 48 de tranzacții).**
- Rânduri scrise după intrare folosite de panou: **43 / 48 → 0**.
- Vocile din bara aleasă = cele scrise în motiv la intrare: **173 / 218 (79,4%) → 206 / 211 (97,6%)**.
- Semnalul AI = cel scris: **26 / 42 (61,9%) → 33 / 40 (82,5%)**.
- Cele 7 abateri rămase: 6 intrări din mijlocul barei (calea rapidă a știrilor recalculează semnalul fără rând nou) și RAY 10.12 00:00, unde bara 23:00 n-are rând (semnal −0,03, sub pragul de scriere 0,05).
- **Efectul pe panou (29 de tranzacții în 24 h):** direcția nimerită de voci pe tranzacții scade de la 97 / 181 (53,6%) la 88 / 175 (50,3%). Informația din viitor umfla vocile cu +3,3 pp. Pe voci:
  - Trend 13/22 → 11/21;
  - Relații 14/25 → 11/23;
  - Maeștri 12/23 → 11/22;
  - 15 ani 12/26 → 11/24;
  - Model complet 14/22 → 13/23;
  - AI 14/26 → 13/25;
  - Revenire și Știri neschimbate.
- `radar_pozitii`: registrele n-au nicio ieșire „schimbare direcție”, deci controlul rămâne 39/42.
- Durata `/api/tranzactii`: 0,91 → 0,76 s, cu controlul inclus.
- Pagina CRO / CFO / Audit pe copia de azi: 7/7 elemente, DB = API 8/8, UI = API 6/6, equity CFO 9.698,57 USD (−3,01%), controale 8/13 eficiente, 93 de avertismente și 1 eroare (8 feluri).

**Verificări.**
- `tests/test_radar_18.py` (6 verificări; pică pe codul vechi, unde ia bara 30 h în loc de 29 h). Verifică:
  - bara deciziei, cu capcane (rândul scris după intrare și unul mai vechi);
  - intrarea din mijlocul barei fără rând vizibil: vocile din motiv;
  - stabilitatea: vocile nu se rescriu când apar barele de după;
  - controlul cifră cu cifră: 4/4 voci, 1/2 semnal, 3 rânduri ulterioare excluse, singura abatere prinsă exact; fără modul „real” și fără intrările de după acum;
  - „schimbare direcție” în pagina pozițiilor, cu capcane în ambele sensuri;
  - numai citire; ruta fără chei; ancorele.
- `test_radar_16`: fixture-ul C6 / C7 avea rândul barei ieșirii, scris după ea. L-am mutat pe bara ieșire − 1 bară (aceleași cifre așteptate). Trece și pe codul vechi, și pe cel nou.
- Testele cu cp1252 (pandas 3.0.5), pe 00ac8daa543e + pachetul rularea 19 + schimbare: **117 suite.** 116 au trecut din prima. `test_ai_32` a picat doar pentru că `academy.py` al [AI] (15:47:07) nu era încă în copia mea. După ce l-am adăugat au trecut `test_ai_32` și toate cele 21 de suite care importă academia (`test_ai_28…32`, `test_comp_01…03`, `test_cont_09/11/12`, `test_lab_15/17/18/20`, `test_radar_11/12/13/15/17`, `test_stiri_05`).
- Browser fără ecran (motorul sintetic; `/api/tranzactii` și `/api/control` pe copia reală), la 1366×768 și 1920×1080:
  - 0 zone cu derulare orizontală, 0 erori în consolă, 0 celule tăiate, la încărcare și cu detaliile deschise;
  - antetul cardului tranzacțiilor are 17 px (un rând); insigna adaugă 16 px legendei la 1366 și 1 px la 1920;
  - abaterile ocupă 212 / 195 px; secțiunea CRO are 740 / 726 px cu controlul deschis.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea.**
- Garda a fost ocupată până la 16:12:44 UTC: 00ac8daa543e, instalat la 16:02:40, „merge bine” la 16:12:44. Am așteptat între 16:02 și 16:13.
- Re-stage la 16:13: `web.py`, `index.html`, `radar_ceo.py`, `radar_tranzactii.py`, `radar_pozitii.py` și `test_radar_16.py` aveau aceleași mtime ca baza unirii.
- La 16:13:12 UTC am încărcat cele 9 fișiere într-un singur apel: `web.py`, `index.html`, `radar_ceo.py`, `radar_tranzactii.py`, `radar_pozitii.py` și `test_radar_16.py` cu expectedMtimeMs, plus `radar_control.py`, `test_radar_17.py` și `test_radar_18.py`, noi. Toate verificate octet cu octet.
- `radar_gata\rularea19` rămâne pe calculator ca arhivă. Nu l-am șters.

**De verificat la rularea 21:**
- Instalarea (sau respingerea) codului încărcat la 16:13.
- `/api/control` și `/api/tranzactii` pe stație: durata, insigna „voci x/y · AI x/y” și pagina CRO pe tema luminoasă.

**Rularea 21, în ordine:**
1. Calibrarea beculețelor (✓/×), cu verificare în afara eșantionului, după ≥ 72 de bare cu ponderi (~11.12 seara).
2. Insigna de control „DB = API = UI” pe cardul „Direcția corectă, pe voce”: procentele refăcute din `predictions` pe alt drum.
3. Clasamentul K3 (`comp_trials`) în pagina CRO / Audit, când are verdicte.

**Rezultatul (16:33 UTC).**
- Supraveghetorul a detectat codul la 16:13:45 (521fac42ad40). L-a instalat la 16:29:27, cu toate testele trecute pe Windows, inclusiv `test_radar_17/18`. Proba ține până la 16:39:27. Nicio respingere.
- Aplicația merge după repornire: 195 de piețe la 16:29:24, prețurile la minut la 16:29:53, rețeaua la 16:30:02, o ieșire la timp (COINX) la 16:30:11. În log, după instalare: 0 avertismente, 0 erori.
- Pe copia stației de la 16:31 UTC (49 de tranzacții, una nouă):
  - controlul vocilor: voci = motivul 208/213, semnal AI 34/41, 43 de rânduri ulterioare excluse;
  - pagina CRO / CFO / Audit: DB = API 8/8, fără eroare.

## Rularea 21 — 10.12, 18:35–19:40 (ora României)

**Starea găsită.**
- Rularea 20 (vocile la intrare fără viitor + pagina CRO / CFO / Audit) a intrat în 521fac42ad40: cod nou la 16:13:45 UTC, instalat la 16:29:27 cu toate testele trecute pe Windows, „merge bine” la 16:39:32. Nicio respingere.
- Efectul pe datele de acum (copia de la 16:37 UTC, 49 de tranzacții): voci = motivul **208 / 213 (97,7%)**, semnal AI = motivul 34 / 41, 43 de rânduri scrise după intrare excluse, **0 folosite** (înainte de rularea 20: 43 folosite, 173 / 218).
- La 16:40:18 supraveghetorul a detectat alt cod (31c9ad8ca153, al altui culoar).
- MANDAT_04 (Cosmin, 18:05) cere ca primul lucru pe pagina CEO: „Cât avem acum, ce risc avem, ce a adăugat AI față de regula simplă și cât ne-a costat execuția?”, cu contul, modul, perioada și ora fiecărei valori, contul primar / contul virtual al firmei / experimentele pe cohorte separate vizual, limitele efective la clic, lipsurile de date și starea workerului (PLAN P5 [RADAR]). Calibrarea beculețelor rămâne amânată (sub 72 de bare cu ponderi).

**Schimbarea: prima vedere a paginii CEO (MANDAT_04 §6, P5, partea întâi).**
- `pariuai/radar_ceo_vedere.py` (nou), numai citire (conexiune read-only). 3 conturi × 4 întrebări; fiecare celulă are valoarea, contul, modul, perioada (de la → până la), ora și sursa; o valoare care nu există apare „lipsă” cu motivul, nu zero:
  - **contul primar** (motorul, `simulare`): capitalul din `equity`; riscul până la stopuri + expunerea; **AI față de regula simplă** = ansamblul (regula contului) față de cea mai bună regulă simplă cu ≥ 30 de tranzacții, pe aceleași bare și costuri (ultimul `radar_generatii` calculat de panou, nu se recalculează); costul execuției = comisioane + spread / alunecare, cu **estimat față de obținut** (`executii.cost_model_usd` / `cost_usd`) și ultimele 24 h, fundingul separat;
  - **contul virtual al firmei** (`companie-v1`, umbră): equity-ul CFO (`company.finance.situatie`), riscul CRO din ultimul `comp_risc`, compania față de regula simplă „top 2 + 2 după ansamblu” (`comp_cicluri`, cu intervalul pe zile), costul = comision + spread din registru;
  - **experimentele pe cohorte** (coordonatorii de birou, umbră): `coord-g1` (învățat) față de `coord-ctl-1` (regula simplă) **numai pe perechi** (aceeași bară, același birou, ambele complete), cu intervalul pe zile (metoda E1) și deciziile diferite; riscul = pozițiile nematurizate cu w_cro > 0; costul pe poziție din E1, plus E1 față de regula cost / funding și aleator.
- **Limitele aplicate** (clic pe „Ce risc avem” sau pe jeton): proprietarul (risc / tranzacție, stopurile — „scos pe demo” la 100% —, levierul, pozițiile maxime) și CRO (stopurile 3% / 10% sau mai stricte, plafoanele certificate, versiunea setului = cea scrisă la ultimul verdict).
- **Workerul academiei** (`acad_puls`): ultimul pas, durata, bara, următoarea bară, ultima eroare din 24 h.
- **Controlul DB = API** (8 cifre renumărate direct în SQL, pe alt drum) și **UI = API** (fiecare valoare citită înapoi din pagină).
- `web.py`: ruta `/api/ceo/vedere` (+24 de rânduri după `/api/ceo`; cache 60 s, 10 s cât generațiile nu sunt calculate; din setări numai limitele, nicio cheie).
- `index.html`: în „Pagina CEO”, deasupra căsuțelor vechi: rândul de antet (acoperire, DB = API · UI = API, workerul, „limitele aplicate ▾”), tabelul limitelor (ascuns) și cele 3 coloane. Numai variabilele TEMA-2.

**Cifra (copia reală de la 16:37 UTC).**
- Cele 4 întrebări × 3 conturi pe pagina CEO: **4 / 12 celule cu valoare → 12 / 12**; cu contul, modul, perioada și ora scrise: **0 / 12 → 12 / 12**. „AI față de regula simplă” nu exista pe pagina CEO pentru niciun cont (0 / 3 → 3 / 3).
- DB = API **8 / 8**, UI = API **12 / 12**. Durata: 0,8–1,2 s (o dată pe minut).
- Ce arată prima vedere:
  - primar: **9.730,94 USD** (−2,69%); execuția a costat **−141,85 USD** (comisioane −76,26, spread −65,59; estimat 64,31 → obținut 65,59), funding +55,31 separat; ansamblul **−81,4 pb / tranzacție** față de „Impuls 6 h” (−64,1 față de +17,3; ±80,3 pe 80 de bare) → mai slab;
  - firma: **9.698,57 USD** (−3,01%); costul **−201,75 USD = 67% din pierdere**; compania − „top 2 + 2” **−971,5 pb** Σ pe 79 de bare (pe zi −7,1 [−41,7; +27,6]) → nedovedit;
  - cohorte: `coord-g1` **+162,9 pb** față de `coord-ctl-1` −874,1 pb, pe 1.118 decizii pereche → **+1.037 pb**, pe zi +0,9 [−1,0; +2,9] pe 5 zile, 181 de decizii diferite → nedovedit; E1: regula cost / funding +270,2 pb bate `coord-g1`; costul `coord-g1` −63,8 pb / poziție față de −29,4 la regula simplă;
  - workerul academiei merge (pas la 7 min), ultima eroare „database is locked” la 12:52.

**Verificări.**
- `tests/test_radar_19.py` (4 verificări; pică pe codul vechi: lipsește `radar_ceo_vedere`). Verifică pe registre sintetice cifră cu cifră: cele 12 celule (capitalul, riscul (101 − 95) × 2, costul −6 − 7,5 cu modul „real” exclus, cea mai bună regulă simplă cu ≥ 30, equity-ul firmei fără rândul din viitor, ultimul `comp_risc`, Σ compania − regula simplă, perechile g1 / ctl fără decizia fără pereche, pozițiile deschise cu w_cro > 0, costul E1); DB = API 8 / 8 și o cifră stricată prinsă exact o dată; limitele și versiunea; workerul; „lipsă” ≠ zero pe o bază goală (12 / 12); numai citire; ruta fără chei și fără recalcul; ancorele altor culoare.
- Testele cu cp1252 (pandas 3.0.5): toate cele **26 de suite care importă `web.py` sau citesc `index.html`** (`test_radar_01…19`, `test_nav_01`, `test_audit`, `test_v19`, `test_cont_02/04`, `test_stiri_10/16`) trec pe 31c9ad8ca153 + schimbare (unit în prealabil cu fișierele noi ale altor culoare: `news.py`, `stiri_*`, `laborator.py`, `validare*.py`, `academy.py`, `experiment_c01.py`, `test_ai_33`, `test_lab_23`, `test_stiri_21/22`). Suita completă (126) rula încă la încărcare: 71 trecute, 0 picate; restul nu importă nimic din ce am schimbat.
- Browser fără ecran (motorul de test + `/api/ceo/vedere` pe copia reală), la 1366×768 și 1920×1080: 0 zone cu derulare orizontală, 0 valori tăiate, 12 celule, UI = API 12 / 12, 0 erori noi în consolă (aceleași 9–10 erori ale motorului de test pe ambele versiuni, din `renderState`). Prima vedere are 216 px (+18 px antetul); limitele deschise 255 px, fără derulare. La 1024 px, derularea vine numai din „Generațiile” (N1 b, existentă).
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea.**
- Garda: 31c9ad8ca153 (alt culoar) detectat la 16:40:18 UTC, instalat la 16:57:45, „merge bine” la 17:07:49. Am așteptat până atunci.
- Re-stage la 17:08:05: `web.py` și `index.html` aveau aceleași mtime ca baza (1796919193572 / 1796919193632); 31c9ad8ca153 nu le atinsese.
- La 17:08:11 UTC am încărcat `web.py` și `index.html` (cu expectedMtimeMs), `radar_ceo_vedere.py` și `test_radar_19.py` (noi). Toate verificate octet cu octet.

**Rularea 22, în ordine:**
1. P5 partea a doua: clic pe un instrument (cine a propus, de ce a fost redus / compensat, poziția înainte / după, costul așteptat față de cel obținut) și pe un birou (ultima ipoteză, martorul, zilele prospective mature, decizia).
2. N7: pe fiecare birou, ce a învățat, ce variantă conduce, avantajul net față de campion și martor, următoarea evaluare.
3. Calibrarea beculețelor (✓/×), după ≥ 72 de bare cu ponderi.

**Rezultatul (17:28 UTC).**
- Suita completă cu cp1252 s-a terminat după încărcare: **toate cele 126 de suite trec** (31c9ad8ca153 + schimbare).
- Supraveghetorul a detectat codul la 17:09:20 (8d6d15a9c592) și l-a instalat la 17:25:28, cu toate testele trecute pe Windows, inclusiv `test_radar_19`. Proba ține până la 17:35:28. Nicio respingere.
- Aplicația merge după repornire: 195 de piețe la 17:25:25, prețurile la minut la 17:26:08, rețeaua la 17:26:23, capitalul la minut la 17:27. În log, după instalare: 0 avertismente, 0 erori.
- Prima vedere pe copia stației de la 17:27 UTC: DB = API 8/8, durata 1,3 s; primar 9.736,98 USD, execuția −143,56 USD; cohorte `coord-g1` − `coord-ctl-1` +1.048,4 pb; workerul academiei merge (pas acum 2,7 min). „AI față de regula simplă” pe contul primar vine din comparația generațiilor calculată de panou (pe copie fără panou: „lipsă”, cu motivul).

## Rularea 22 — 10.12, 19:35–20:40 (ora României)

**Starea găsită.**
- Rularea 21 (prima vedere a paginii CEO) a intrat în 8d6d15a9c592: cod nou la 17:09:20 UTC, instalat la 17:25:28 cu toate testele trecute pe Windows, „merge bine” la 17:35:32. Nicio respingere.
- Efectul pe copia de la 17:38 UTC: prima vedere 12/12 celule cu valoare, DB = API 8/8 (înainte: 4/12).
- Între timp: 8687b11cb519 ([ȘTIRI], `stiri_bing.py`; detectat la 17:45:37, instalat la 18:01:47, „merge bine” la 18:11:53) și d0ceca6f2c91 (detectat la 18:13:10, alt culoar). Niciunul nu atinge `web.py` sau `index.html`.

**Schimbarea: P5 partea a doua — clic pe un instrument în pagina CEO (MANDAT_04 §6).**
- `pariuai/radar_ceo_instrument.py` (nou), numai citire (conexiune read-only, o singură fotografie a bazei pe răspuns). Trei blocuri, ca în prima vedere:
  1. **firma (`companie-v1`)**, pe bara aleasă (implicit ultima în care instrumentul a fost în portofoliu; ‹ › pe barele cu idei):
     - cine a propus: fiecare idee a birourilor (net estimat, interval, p(net > 0), incertitudine, dovezi, spread) și **soarta ei**: pe margine (net ≤ 0) / compensată (sens opus) / dublură (același sens, alt birou) / neales (plafon epuizat) / aleasă / redusă de CIO (Kelly → pondere și **plafonul care a legat**) / redusă sau blocată de CRO (cu motivul CRO);
     - regula CIO refăcută pas cu pas (`aloca_explicat`) și verificată cu `portfolio.aloca` pe TOATE ideile barei = registrul;
     - **poziția firmei înainte și după** decizie (cele 6 tranșe vii, semnat, USD), tranșa care iese și cea care intră, **rotația v1** (fiecare tranșă intră și iese separat) față de diferența netă, tranșele opuse = compensare;
     - **costul așteptat la decizie** (`desks.cost_estimat_pb`: comision 10 + alunecare 6 + spreadul cotat, ieșirea presupusă la spreadul de acum) față de **cel obținut** (`comp_registru`: comision + spread), cu diferența desfăcută pe cauze: spreadul la ieșire, spreadul la intrare, comisionul pe valoarea ieșirii, termenii încrucișați;
  2. **contul primar**: poziția de acum, tranzacțiile pe instrument (7 zile) cu motivul și vocile, execuțiile (`executii`, `jurnal_contabil`): costul așteptat (comision + alunecare + ½ spread pe fiecare latură) față de cel obținut, aceeași desfacere, plus **abaterea fiecărei execuții de la formula brokerului** (pb);
  3. **cohortele**: ultima decizie `coord-g1` / `coord-ctl-1` care a cuprins instrumentul (ales sau refuzat, net așteptat, cost, funding, CIO / CRO), câte alese / refuzate.
- Lista de clic: pozițiile primare deschise, tranșele vii ale firmei, pozițiile `coord-g1` vii, apoi activitatea din 48 h (max. 30), plus toate cele 191 de instrumente într-o listă; costul așteptat față de obținut pe cauze, pentru firmă și primar.
- **Controlul DB = API** pe alt drum: CIO refăcut = registrul; după − înainte = tranșa nouă − tranșa ieșită; poziția după renumărată în SQL; costul obținut renumărat în SQL; Σ cauze = obținut − așteptat (firmă și primar).
- `web.py`: rutele `/api/ceo/instrumente` (cache 60 s) și `/api/ceo/instrument?symbol=&ts=` (+38 de rânduri, după `/api/ceo/vedere`; din broker doar pozițiile; nicio cheie).
- `index.html`: în „Pagina CEO”, sub prima vedere: rândul „Instrumente (clic)” (P / F / C = primar / firmă / cohorte, literă mare = viu acum) și fișa în 3 coloane. Numai variabilele TEMA-2.

**Cifra (copia reală de la 17:38 UTC).**
- Instrumente pe care se poate da clic în pagina CEO: **0 → 191** (30 în rând + lista). Fișa: 0,01–0,03 s; lista: 0,17 s.
- Ideile firmei cu soarta și motivul scrise: **0 / 3.078 → 3.078 / 3.078** (81 de bare): 2.631 pe margine, 288 reduse de CIO, 115 nealese, 44 alese, 0 compensate / reduse de CRO în istoric. CIO refăcut = registrul pe **81 / 81** bare.
- Costul așteptat față de cel obținut, explicat: **firma 0 / 332 → 332 / 332 poziții**: așteptat 198,37 → obținut 201,75 USD; diferența **+3,38 USD = spreadul la ieșire +3,75**, termenii încrucișați −0,24, comisionul pe valoarea ieșirii −0,13. **Primar 0 / 40 → 40 / 40 tranzacții**: așteptat 94,17 → obținut 90,52 USD; −3,65 = spreadul la ieșire +3,95, valoarea ieșirii +0,10, restul −7,70. Restul vine din **23 / 80 de execuții abătute de la formula brokerului** (> 0,5 pb; umplerile de dinainte de reparația [CONT]).
- Poziția înainte / după, pe tot istoricul firmei: rotația v1 **102.836,94 USD** față de diferența netă **94.636,48 USD**. Compensarea tranșelor ar fi economisit **8.200,46 USD de rulaj (8,0%)**. 5 perechi bară × instrument au avut tranșe opuse vii. Exemplu BRENTOIL la 7.12 11:00: înainte +1.000 → după +1.000 USD, rotația v1 333,33 USD față de 0 netă.
- DB = API: **742 / 742** pe cele 191 de fișe (bara implicită) și **1.807 / 1.807** pe toate cele 332 de poziții, la bara lor.
- Încercarea care a picat întâi: PENGU, 7.12 06:00. CIO refăcut ≠ registrul (FIL ales în registru, DOT în refacere): două idei C02 cu avantaj / risc **identic**. Baza le întorcea în ordinea cheii primare, nu în ordinea scrierii. Reparat (`ORDER BY rowid`) → 81 / 81. Fișa scrie acum la DOT „egal cu FIL: a decis ordinea în care au fost scrise ideile”.

**Verificări.**
- `tests/test_radar_20.py` (4 verificări; pică pe codul vechi: lipsește `radar_ceo_instrument`). Verifică cifră cu cifră, pe registre sintetice scrise de codul real al CFO:
  - soarta fiecărei idei: Kelly 4,0 → 0,10 la plafonul pe poziție, CRO 0,10 → 0,06, compensată, dublură, pe margine;
  - poziția 100,00 → 116,67 USD, Δ 16,67 = 100,00 − 83,33, rotația 183,33 față de 16,67;
  - costul 26 pb așteptat față de obținut, spreadul la ieșire +10,00 pb, Σ cauze = diferența;
  - primar: așteptat 0,40 USD, spreadul la ieșire 0,0603 USD, abaterea 0 / +5 pb, intrarea deschisă 0,20 USD;
  - cohortele (g1 ales, ctl refuzat); lista (poziția primară prima);
  - o cifră stricată prinsă exact o dată;
  - numai citire: baza identică octet cu octet; baza goală = „lipsă” fără tabele; nicio bază creată;
  - rutele fără chei; CSS-ul nou fără culori fixe.
- Testele cu cp1252 (pandas 3.0.5): **toate cele 27 de suite care importă `web.py` sau citesc `index.html`** trec (`test_radar_01…20`, `test_nav_01`, `test_audit`, `test_v19`, `test_cont_02/04`, `test_stiri_10/16`). Restul suitei (101 + 27) rula încă la scriere: 101 trecute; `test_ai_03` / `test_ai_15` (prea lente la încărcarea de 13 pe 2 nuclee) și `test_stiri_01` (pragul de viteză 3 s, 3,37 s sub aceeași încărcare) se reiau singure; niciunul nu importă ce am schimbat.
- Browser fără ecran (aplicația cu motorul de test pe o copie a bazei reale; NATGAS, COINX, BRENTOIL și o bară mai veche), la 1366×768, 1920×1080 și 1024×768:
  - 0 zone cu derulare orizontală, înainte și după clic;
  - **0 erori noi** în consolă. Aceleași 500 ale motorului de test pe ambele versiuni; cele 2 în plus sunt încă un apel `/api/stare`, cât au durat clicurile;
  - rândul de instrumente are 36 px la 1366 (54 la 1024), fișa 110 px;
  - textele lungi au „…” și tot textul la trecerea mouse-ului.
  - Prima variantă ascundea butoanele ‹ › × la 1024 px (antetul nowrap le împingea afară). Le-am mutat într-un antet flex: acum se pot apăsa la toate lățimile.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea: NU, din cauza gărzii.**
- 8687b11cb519 a fost în probă până la 18:11:47 UTC. Între timp au trecut `test_audit` și `test_v19` (633 s / 606 s pe 2 nuclee).
- La 18:12:49 garda era liberă și baza neschimbată. Dar la 18:13:10 a intrat d0ceca6f2c91 (alt culoar), iar testele lui au rulat pe Windows toată fereastra mea de 15 minute (18:18:25–18:33).
- Pachetul complet e în `radar_gata\rularea22\`, scris la 18:19 UTC: fișierele întregi, `schimbare.patch` (diff -u față de bază) și `CITESTE.txt`.
  - Baza: `web.py` mtime 1796922530307, `index.html` 1796922530816. La 18:18 UTC erau neschimbate de alții.

**Rularea 23, în ordine:**
1. **Încarc fișa instrumentului** din `radar_gata\rularea22`:
   - re-stage `web.py` și `index.html`;
   - dacă au aceleași mtime, copiez fișierele întregi; altfel aplic `schimbare.patch`;
   - adaug `radar_ceo_instrument.py` și `test_radar_20.py` (noi), rulez suitele care importă `web.py` / citesc `index.html`, apoi trec prin gardă.
2. P5, restul: clic pe un birou (ultima ipoteză, martorul, zilele prospective mature, decizia de promovare / respingere: `comp_trials`, `comp_trial_evaluari`, `acad_trials`), împreună cu N7.
3. Calibrarea beculețelor (✓/×), după ≥ 72 de bare cu ponderi.

## Rularea 23 — 10.12, 20:35–21:30 (ora României)

**Starea găsită.**
- Rularea 22 (fișa instrumentului) nu era încărcată (garda). Pachetul din `radar_gata\rularea22` era pe aceeași bază: `web.py` și `index.html` neschimbate (mtime 1796922530307 / 1796922530816).
- d0ceca6f2c91 (alt culoar) a fost instalat la 18:35:00 UTC și declarat „merge bine” la 18:45:06.

**Prima treabă: încărcarea fișei instrumentului (rularea 22).**
- Patch-ul se aplică curat; fișierele rezultate sunt identice octet cu octet cu cele din pachet.
- Testele cu cp1252 (pandas 3.0.5), pe baza de acum (d0ceca6f2c91 + pachet): **toate cele 27 de suite care importă `web.py` sau citesc `index.html` trec** (`test_radar_01` 431 s, `test_audit` 495 s, `test_radar_20` 4/4).
- Garda s-a eliberat la 18:45:06. La **18:45:38 UTC** am încărcat cele 4 fișiere într-un singur apel: `web.py` și `index.html` cu expectedMtimeMs, plus `radar_ceo_instrument.py` și `test_radar_20.py` (noi). Toate verificate octet cu octet.
- În același minut au încărcat și [LAB] (`validare_atributie.py`, `test_lab_24/25`, la 18:45:15) și [ȘTIRI] (`stiri_surse.py`, `test_stiri_02/24`, la 18:45:43).
  - Supraveghetorul a detectat d66ecb74533e la 18:45:36, adică setul [LAB]. Testele lui rulează pe directorul viu, deci și pe fișierele mele și pe cele [ȘTIRI]. După instalare va vedea un cod nou (al meu + [ȘTIRI]) și va mai rula un ciclu.
  - Testele noi ale celorlalți trec și cu pachetul meu: `test_lab_24/25`, `test_stiri_02/24`.
  - **Respinsă la 19:03:57 UTC** din cauza unui test al MEU, instabil: `test_radar_17` (rularea 19) compara `radar_control.pagina(lipsa)` cu `{"exista": False, "as_of": radar_control.pagina(lipsa)["as_of"]}`. Sunt două apeluri cu ceasul de acum: când cad în milisecunde diferite, testul pică.
    - Pe Linux, 20.000 de repetări: **108 căderi (0,54%)**; pe Windows, sub încărcarea testelor, mai des.
    - Revenirea a șters și fișierele noi ale [LAB] r27 și [ȘTIRI] r28, încărcate în același minut. Copiile lor sunt în `lab_gata\rularea27` și `stiri_gata\rularea28`. Nu le-am atins: le reîncarcă culoarele lor.
  - **Reparația:** testul folosește ceasul fix al testului (`acum_ms=ACUM` → `as_of == ACUM`). 0 căderi din 20.000. `test_radar_17` trece (6/6). Este singura modificare din `test_radar_17`.
- Efectul pe copia de azi (18:38 UTC; aceleași funcții ca în rularea 22):
  - instrumente cu clic **0 → 191**;
  - costul explicat: firma 332/332 de poziții (așteptat 198,37 → obținut 201,75 USD), primar 41/41 de tranzacții (97,23 → 92,82 USD), cu 23/82 de execuții abătute de la formula brokerului;
  - DB = API **746/746** pe cele 191 de fișe; fișa durează cel mult 0,08 s, lista 0,37 s.

**Schimbarea rulării 23: P5 partea a treia + N7 — clic pe un birou în pagina CEO (MANDAT_04 §6).**
- `pariuai/radar_ceo_birou.py` (nou), numai citire (conexiune read-only, o singură fotografie a bazei pe răspuns). Fișa are două blocuri.
- **Academia biroului**, pe fiecare din cele 10 roluri:
  - martorul (reperul examenului) și marja;
  - varianta care conduce: cea mai bună diferență față de martor dintre candidații în examen. Dacă există un campion promovat, conduce candidatul care îl bate pe aceleași bare; altfel, campionul;
  - pe câte bare și zile mature: numai scorurile `complete`, aceleași bare pentru candidat și martor, fără scorurile de după „acum”;
  - avantajul față de martor și față de campion;
  - incertitudinea: eroarea standard pe zile, ±95%, jumătățile;
  - ultima modificare reală de model (`acad_modele`: ultima reantrenare, câte reantrenări, câte rânduri);
  - ultima ipoteză, cu eroarea măsurată care a pornit-o, și ultima decizie (retras / respins / promovat / regresie);
  - ce a învățat (variantele retrase și diferența lor);
  - ce lipsește: bare până la verdictul provizoriu (48) și zile mature până la promovare (14); următoarea evaluare = următoarea bară a academiei.
- R10 (Specialist SHORT): reperul e `ctl-prev` (prevalența), ca în `academy.examineaza`. Fără scoruri mature ale reperului, fișa scrie „lipsă” cu motivul. Nu pune zero și nu folosește inversarea LONG.
- **Specialistul biroului** (examenul firmei: `comp_trials` + `comp_trial_evaluari`):
  - campionul și candidații, cu ultima zi evaluată: netul pe idee după costuri, costul, diferența față de regula simplă (limita de jos, p Holm), față de aleator și față de CASH;
  - verdictul, zilele lipsă din 14 și următoarea evaluare;
  - avantajul candidatului față de campion = diferența lor față de aceeași regulă simplă, cu „perioade diferite” când startul nu coincide.
- **Controlul DB = API:**
  - încercările numărate pe alt drum (`desk` + `rol` față de `analyst_id`);
  - diferența scrisă la examinare, refăcută direct din `acad_scor` pe intervalul ei (medie și număr de bare);
  - ultima zi a specialistului = `MAX(zi)` în SQL.
- `web.py`: rutele `/api/ceo/birouri` (cache 60 s) și `/api/ceo/birou?desk=` (+27 de rânduri, după `/api/ceo/instrument`; nicio cheie).
- `index.html`: în „Pagina CEO”, sub instrumente, rândul „Birouri (clic)” (n↑ = candidați peste martor, z = zile mature) și fișa: academia (10 rânduri, 2 coloane) + specialistul. Detaliile complete apar la trecerea mouse-ului. Numai variabilele TEMA-2.

**Cifra (copia reală de la 18:38 UTC).**
- Birouri cu clic în pagina CEO: **0 → 20**.
- Roluri cu ultima ipoteză, martorul, zilele mature, ce lipsește și următoarea evaluare scrise: **0/200 → 200/200**.
- Roluri cu varianta care conduce și diferența măsurată acum: **113/200**. Restul de 87:
  - 70 la cele 7 birouri fără scoruri (E04, E05, E06, E08, R04, I02, S02: „niciun contract listat pe Kraken Futures”);
  - 13 roluri R10 fără scoruri mature ale reperului `ctl-prev` (26 de scoruri, 0 mature);
  - 4 candidați creați de curând.
- Cum stau cei 113: 82 conduc peste martor, 63 peste marjă, **0 campioni promovați**. Cele mai multe zile mature: **4 din 14**, deci prima promovare posibilă e peste ≥ 10 zile.
- R10 (Specialist SHORT): **0/20 rezultate scrise de academie**. Reperul schimbat pe `ctl-prev` n-are încă scoruri mature. E de semnalat la [AI].
- Specialistul firmei (10 birouri × 4 încercări): toate „insuficient 4/14 zile”. 15/27 candidați sunt peste campion pe diferența față de aceeași regulă simplă, dar 0/27 pe aceeași perioadă (startul diferă): nedovedit.
- DB = API **353/353** pe cele 20 de fișe: 200 de numărători, 113 diferențe refăcute din `acad_scor`, 40 de zile ale specialistului.
- Durata: fișa cel mult 0,16 s (medie 0,01 s), lista 0,003 s.

**Verificări.**
- `tests/test_radar_21.py` (8 verificări; pică pe codul vechi: lipsește `radar_ceo_birou`). Pe registre sintetice, cifră cu cifră:
  - conduce g2 cu +11,33 pb pe 12 bare / 3 zile; scorul în așteptare și cel de după „acum” sunt excluse; eroarea standard pe zile 4,667, ±95%, jumătățile 14,0 / 8,67; lipsesc 36 b / 11 z; ultima ipoteză, ultima decizie, reantrenarea (2, 700 de rânduri);
  - candidatul +3 bate campionul +1 → conduce, +2 față de campion;
  - R10 fără `ctl-prev` matur = „lipsă”;
  - specialistul: ultima zi (nu prima), lipsesc 10 zile, +25 pb față de campion;
  - lista: 20 de birouri;
  - DB = API 13/13, iar o diferență scrisă stricată e prinsă exact o dată;
  - numai citire: baza identică octet cu octet, baza goală = „lipsă” fără tabele, nicio bază creată;
  - rutele fără chei; CSS-ul nou fără culori fixe.
- Testele cu cp1252 pe d0ceca6f2c91 + fișa instrumentului + schimbare: **27 din cele 28 de suite care importă `web.py` sau citesc `index.html` trec** (inclusiv `test_v19` și `test_radar_01`, 486 s). `test_audit` (folosește numai `web.clean`) a trecut pe pachetul instrumentului și rula încă pe acesta la încărcare. Restul suitei: 0 căderi până la scriere.
- Browser fără ecran (aplicația cu motorul de test pe copia bazei reale; C01, E01, R03, E04), la 1366×768, 1920×1080 și 1024×768:
  - 0 zone cu derulare orizontală, la încărcare și după fiecare clic;
  - aceleași 20 de erori la încărcare ca versiunea veche (rutele motorului de test). Cele 2 în plus după clicuri sunt reîmprospătări `/api/stare` / `/api/capital` ale motorului de test, nu erori ale fișei;
  - rândul de birouri are 16 px la 1920 și 34 px la 1366 / 1024; fișa are 197 px (10 roluri); butonul × închide fișa.
- Nu schimbă nicio decizie, tranzacție, mărime, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea (a doua, după respingere): fișa instrumentului + fișa biroului + reparația `test_radar_17`, într-un singur apel.**
- După revenire, `web.py`, `index.html` și `test_radar_17.py` erau identice octet cu octet cu baza (mtime 1796922530307 / 1796922530816 / 1796919192921), iar garda era liberă (fără probă, fără cod nou detectat).
- La **19:05:17 UTC** am încărcat 7 fișiere: `web.py`, `index.html` și `test_radar_17.py` cu expectedMtimeMs, plus `radar_ceo_instrument.py`, `radar_ceo_birou.py`, `test_radar_20.py` și `test_radar_21.py` (noi). Toate verificate octet cu octet.
- Pachetul fișei biroului rămâne și în `radar_gata\rularea23\` (scris la 18:52), ca arhivă. `schimbare.patch` din el e față de baza de după rularea 22.

**A doua respingere (19:20:49 UTC), de data asta nu din codul meu.**
- 42687cf0e2fd (încărcarea mea de la 19:05:17, detectată la 19:05:44) a fost respinsă pe `test_lab_24`: aserțiunea pe textul sursei din `laborator.py` (`"self._p4_pas(ts)"`).
- În versiunea bună (d0ceca6f2c91) `test_lab_24` și `laborator.py` trec împreună. Cele două fișiere au rămas identice cu ea, dar [LAB] r28 și-a scris pachetul la 19:19:32 (`lab_gata\rularea28`: `laborator.py`, `validare_atributie.py`, `validare_n3.py`, `test_lab_24/25/26`). Cel mai probabil fișierele lor au intrat în director în timpul ciclului meu și testul a citit o stare amestecată. La revenire au dispărut din nou și fișierele mele.
- Imediat după, [ȘTIRI] a reîncărcat (19:21:34): ciclul 01b8b27ff671 a pornit la 19:21:51.
- **Defect de proces, pentru toate culoarele:** pe Windows, ciclurile de teste durează mai mult decât fereastra gărzii de 15 minute:
  - d0ceca6f2c91: 21,8 min;
  - d66ecb74533e: 18,4 min;
  - 42687cf0e2fd: 15,1 min.
  O încărcare făcută după 15 minute de la „Cod nou detectat”, fără „instalată” sau „respinsă” după el, intră în ciclul care rulează. Propun ca garda să considere ocupat orice „Cod nou detectat” fără rezultat, indiferent de vârstă.
- Pachetul complet e acum în `radar_gata\rularea23\`, rescris la 19:28 UTC: fișierele întregi (fișa instrumentului, fișa biroului, `test_radar_17` reparat, `test_radar_20/21`), `schimbare.patch` față de versiunea bună (verificat: se aplică curat și dă exact fișierele) și `CITESTE.txt`. Nu l-am reîncărcat: garda e ocupată de 01b8b27ff671 ([ȘTIRI]) până după ~19:40 + 10 min de probă.
- `test_radar_17` instabil e încă pe stație. Poate pica orice ciclu cu ~0,5% (mai mult sub încărcare), până intră reparația.

**Rularea 24, în ordine:**
1. **Încarc pachetul complet din `radar_gata\rularea23`**: re-stage `web.py`, `index.html` și `test_radar_17.py`; dacă au mtime-urile bazei, copiez fișierele întregi, altfel aplic `schimbare.patch`. Rulez cele 28 de suite web, trec prin gardă (ocupat = orice „Cod nou detectat” fără rezultat). Apoi verific pe stație `/api/ceo/instrumente`, `/api/ceo/birouri`, `/api/ceo/birou` și DB = API.
2. Caut în testele mele (`test_radar_*`) și alte comparații cu ceasul de acum apelat de două ori (`test_radar_06` ia ora de acum la limita de 6 h).
3. MANDATELE 05 / 06 (PLAN, 10.12 20:56 / 21:04): U4 [RADAR] (pagina legăturii dintre două piețe, `/api/urmeaza/relatie`, și DB = API = UI pentru „Cine urmează?”) și S6 [RADAR] („Ce învață acum”, fișa poziției dominante cu riscul în USD), de îndată ce rutele sesiunii principale sunt pe stație. La 19:17 UTC `web.py` / `index.html` de pe stație erau încă ale mele (19:05:17).
4. Calibrarea beculețelor (✓/×), după ≥ 72 de bare cu ponderi.
5. P5, restul: verificarea pe stație și intrarea în COMPANY_PROGRESS.md (hash, oră, verdict).

## Rularea 24 — 10.12, 21:35– (ora României)

**Starea găsită (19:35 UTC).**
- Pachetul rulării 23 (fișa instrumentului + fișa biroului + `test_radar_17` reparat) nu era pe stație. `web.py`, `index.html` și `test_radar_17.py` erau identice cu baza d0ceca6f2c91 (mtime 1796922530307 / 1796922530816 / 1796919192921). `tests\test_v19.py` există (panoul v1.9 e pe stație).
- Supraveghetorul rula ciclul 01b8b27ff671 ([ȘTIRI] r28, detectat la 19:21:51 UTC). Instalat la 19:41:16, după 19,4 minute de teste.
- La 19:37:10 [AI] a încărcat `brain.py`, `tranzactii_minte.py` (nou) și `test_ai_34.py`, în timpul ciclului [ȘTIRI]. Supraveghetorul i-a văzut la 19:41:47 (291e82726d70), în timpul probei [ȘTIRI].
  - **Respinsă la 19:49:57** pe `test_ai_31` (`tempfile ... _os.unlink(path)`: pe Windows, un fișier temporar încă deschis nu se poate șterge).
  - Revenirea s-a făcut la d0ceca6f2c91 și a șters și fișierele [ȘTIRI] r28, care erau încă în probă (`stiri_surse.py` și `test_stiri_02.py` au revenit la versiunea veche, `test_stiri_24.py` a dispărut).
  - **Lecție pentru toate culoarele:** o încărcare făcută în proba altcuiva leagă soarta celor două: dacă a doua pică, se pierde și prima.

**Prima treabă: încărcarea pachetului din `radar_gata\rularea23`.**
- `schimbare.patch` se aplică curat pe bază. Fișierele rezultate sunt identice octet cu octet cu cele din pachet.
- Testele cu cp1252 (pandas 3.0.5): **toate cele 29 de suite care importă `web.py` sau citesc `index.html` trec** pe 01b8b27ff671 + pachet (`test_radar_20` 4/4, `test_radar_21` 8/8, `test_radar_17` 6/6, `test_radar_01` 406 s, `test_v19` 440 s, `test_audit` 45 s).
- Garda: liberă după respingerea de la 19:49:57 (fără probă, fără cod nou detectat). Re-stage la 19:51:5x: cele 3 fișiere existente aveau mtime-urile bazei și erau identice octet cu octet cu ea.
- **Încărcat la 19:52:12 UTC**, într-un singur apel: `web.py`, `index.html`, `test_radar_17.py` (cu expectedMtimeMs) și `radar_ceo_instrument.py`, `radar_ceo_birou.py`, `test_radar_20.py`, `test_radar_21.py` (noi). Toate 7 verificate octet cu octet pe stație.
- La 19:52:31 supraveghetorul a detectat **42687cf0e2fd**. Este exact amprenta încărcării mele de la 19:05:17 (d0ceca6f2c91 + pachetul), deci starea de pe stație e cea testată.

**Cifra (copia stației de la 19:40 UTC, aceleași funcții ca în rulările 22–23).**
- Instrumente pe care se poate da clic în pagina CEO: **0 → 191** (30 în rând + lista completă). Fișa durează cel mult 0,043 s, lista 0,2 s. DB = API **747/747** pe cele 191 de fișe.
- Costul explicat:
  - firma: **332/332** de poziții (așteptat 198,37 → obținut 201,75 USD);
  - contul primar: **42/42** de tranzacții (98,63 → 94,14 USD); 23 din 84 de execuții sunt abătute de la formula brokerului.
- Birouri pe care se poate da clic: **0 → 20**. Roluri cu martorul, ultima ipoteză, zilele mature, ce lipsește și următoarea evaluare: **200/200**. Roluri cu varianta care conduce: **126/200** (113 la 18:38). DB = API **366/366**.
- Firma e pe CASH din 10.12 08:00 UTC: 11 cicluri la rând cu „nicio idee cu avantaj net estimat pozitiv”. Ultima poziție din `comp_registru` e de la 07:00. E un rezultat valid (MANDAT_04), nu o eroare.
- Browser fără ecran (aplicația cu motor-stub pe copia bazei), la 1366×768 și 1920×1080:
  - 0 zone cu derulare orizontală, la încărcare, după clic pe instrument și după clic pe birou;
  - fișa instrumentului are 210 px, fișa biroului 197 px;
  - controlul din pagină: DB = API 7/7 (IOTX) și 24/24 (C01).
- La 1024 px, derularea vine numai din „Generațiile” (`tGen`), la fel pe versiunea veche (N1 b).
- Erorile din consolă sunt aceleași cereri 500 pe ambele versiuni (`/api/stare` ×3 și `/api/miscari`; stub-ul nu are motor). **0 erori noi.**

**Studiu: alte teste instabile în culoarul meu.**
- În `test_radar_*` nu mai există comparații între două apeluri cu ceasul de acum.
- `test_radar_06` ia ora o singură dată, iar toate barele lui sunt ≤ acum, deci e robust la trecerea orei.
- Niciun `test_radar_*` nu citește sursa cu `inspect.getsource`. Nu e nevoie de altă reparație.

**Rezultatul (20:21 UTC).**
- 42687cf0e2fd a fost **instalat la 20:11:03 UTC**, cu toate cele 132 de suite trecute pe Windows (18,5 minute), inclusiv `test_radar_17` reparat, `test_radar_20` și `test_radar_21`. **„Merge bine” la 20:21:07**: este noua versiune bună. Nicio respingere.
- Nimeni nu a încărcat în timpul ciclului: [ȘTIRI] r29, [AI] r38 și [CONT] r21 au așteptat garda.
- Aplicația merge după repornire:
  - 195 de piețe la 20:11:00, 4 știri noi la 20:11:19;
  - prețurile la minut la 20:11:30 (60 de piețe, 0 erori);
  - rețeaua la 20:11:48, rețeaua de levier la 20:11:58, apoi știri la 20:13 și 20:15.
  - În `log`, de la repornire până la 20:16: **0 avertismente, 0 erori**.
- Fișele pe copia stației de la 20:16 UTC (codul instalat): 191 de instrumente, DB = API **746/746**, fișa ≤ 0,042 s; 20 de birouri, 200 de roluri, DB = API **366/366**.
- Testele în cloud pe starea exactă (d0ceca6f2c91 + pachet): 29/29 de suite web și `test_ai`, `test_ai_01`–`05`, `_07`–`_10` au trecut (`test_ai_03`: 1.462 s, `test_ai_04`: 1.400 s, pe 2 nuclee). Restul l-am oprit după „merge bine”: suita completă a trecut deja pe Windows, 132/132.
- **P5 [RADAR] e bifat în PLAN** (toate cele trei părți sunt pe stație) și are intrare în COMPANY_PROGRESS.md.

**Ce am învățat.**
- Încărcarea care a reușit a venit imediat după o respingere. Atunci nu rulează niciun ciclu și nu e nicio probă, deci fereastra e cea mai curată.
- Ciclurile pe Windows au durat 18,5–19,4 minute: 01b8b27ff671 19,4 min, 42687cf0e2fd 18,5 min.

**Rularea 25, în ordine:**
1. U4 [RADAR] și S6 [RADAR] (MANDATELE 05 / 06), de îndată ce `company/urmeaza.py` și `company/statie.py` (sesiunea principală) sunt pe stație. La 19:52 UTC nu erau.
   - U4: pagina legăturii dintre două piețe (`/api/urmeaza/relatie`) și DB = API = UI pentru „Cine urmează?”.
   - S6: „Ce învață acum” și fișa poziției dominante: recomandare → țintă CIO → reducere CRO → execuție → poziție, riscul în USD.
2. Dacă nu sunt încă pe stație, S6 partea care nu depinde de ele: fișa poziției dominante din `pm_*` / `comp_registru` / `trades`, cu pierderea la stop după costuri și ponderea în noționalul brut.
3. N1 b: derularea de la 1024 px din „Generațiile” (`tGen`), singura rămasă.
4. Calibrarea beculețelor (✓/×), după ≥ 72 de bare cu ponderi.

## Rularea 25 — 10.12, 22:35– (ora României)

**Starea găsită (20:35 UTC).**
- Versiunea bună era 42687cf0e2fd (rularea 24). 9e05e6ba2982 (sesiunea principală + [AI] r39 + [LAB] r29) a fost respins la 20:31:23 pe `test_comp_02` (WinError 32 la `tempfile`, nu cod). Revenirea a șters iar `company/urmeaza.py` și `company/statie.py` (pe calculator rămăseseră doar .pyc).
- 231e00c5b1ad ([CONT] r21) era în teste de la 20:32:40. Instalat la 20:51:54, „merge bine” la 21:01:58.
- Fără `urmeaza.py` / `statie.py`, U4 și „Ce învață acum” (S6 §6) nu se puteau face. Am făcut partea din S6 care nu depinde de ele (planul rulării 24, punctul 2).

**Schimbarea: S6 [RADAR], partea întâi — fișa poziției dominante (MANDATUL 06 §5).**
- `pariuai/radar_dominanta.py` (nou), numai citire (conexiune read-only). Pe fiecare cont, separat, poziția cu cel mai mare noțional marcat la piață (resturile de rotunjire sub 1 USD nu contează):
  - **contul primar** (pozițiile brokerului): traseul recomandare (motivul și vocile scrise la intrare) → țintă (nu există CIO: formula fixă) → reducere (riscul de învățare scris în motiv) → execuție (`executii`: mijloc, preț, spread, cost) → poziție. Riscul = **pierderea la stop cu costuri**, cu exact formula `broker.risc_la_stop` (mișcarea până la stop + spreadul și alunecarea ieșirii + comisioanele), desfăcută pe componente, de la intrare și de la prețul de acum;
  - **conturile firmei** (`pm_*`: candidatul coord-g1 și regula simplă coord-ctl-1): ideile vii ale birourilor cu soarta lor (`pm_idei` + `pm_propuneri`) → ținta CIO (`pm_tinte.tinta_cio`) → reducerea CRO (`tinta_cro`, verdict, motiv, în USD) → ordinele și execuțiile ultimei mișcări (spread + comision) → poziția, marcată la cotația marcajului (aceeași cu `pm_marcaje`). Contul firmei nu are stop pe poziție, deci scrie „fără stop”: costul ieșirii de acum și un **scenariu** de 2σ până la termenul ideii (σ orar din 7 zile de cotații de dinaintea marcajului), etichetat ca scenariu, nu ca stop;
  - ponderea în noționalul brut și în capital, plafonul CRO (10% din capital).
- Controlul DB = API pe alt drum: brutul refăcut = `pm_marcaje.brut`; poziția = Σ execuții; poziția înainte + execuțiile marcajului = poziția; delta = ținta CRO − poziția − ordinele; dominanta renumărată în SQL; pozițiile brokerului = tranzacțiile deschise; mărimea = `trades.size`.
- `web.py`: ruta `/api/ceo/dominanta` (cache 30 s; din broker doar pozițiile și prețurile; nicio cheie).
- `index.html`: în „Pagina CEO”, sub birouri, blocul „Poziția dominantă”: 3 carduri (primar / firma: candidatul / firma: regula simplă), fiecare cu noțional, pondere, P&L, risc și cei 5 pași. Butonul „fișa ›” deschide fișa instrumentului. Numai variabilele TEMA-2.

**Cifra (copia stației de la 20:36 UTC).**
- Conturi cu poziția dominantă explicată până la bani (traseu + risc în USD): **0/3 → 3/3**. DB = API **12/12**, UI = API **12/12**, durata 0,013 s.
  - **Primar:** BRENTOIL LONG 1.864,13 USD = **31,9% din brut** (5.845,02), 19,1% din capital. **La stop −25,72 USD** = mișcarea 21,24 + spread / alunecare 2,62 + comisioane 0,93 + 0,92. De la prețul de acum până la stop: −27,00 USD.
  - **Firma, candidatul:** IOTX LONG 1.079,08 USD = **50,0% din brut**, 10,0% din capital (plafonul). CIO 2.200,83 USD → CRO 1.079,08 (**−1.121,74 USD**, plafonul de 10%). 2 idei C02 vii, 1 respinsă la bară. Fără stop: ieșirea acum 2,17 USD; σ orar 5,92% → **scenariul 2σ până la termen (3 h): −200,11 USD**.
  - **Firma, regula simplă:** DOGE LONG 969,14 USD = 50,4% din brut. Scenariul 2σ (6 h): −65,60 USD.
- Pierderea la stop pe toate cele 5 poziții primare, cu formula brokerului: Σ 121,75 USD scris de broker → **123,87 USD** refăcut cu spreadul de acum (+2,12). Cea mai mare abatere: BRENTOIL +1,39 (spread 22,5 pb acum).
- **Pentru [CONT] (P2b c):** conturile firmei n-au stop pe poziție. Scenariul de 2σ al dominantei IOTX (−200 USD) e de **8 ori** riscul la stop al unei poziții primare (~25 USD).
- Constatare: plafonul CRO taie poziția la fiecare bară când ținta CIO e peste plafon. **313 din 597** execuții `pm_*` sunt tăieri sub 10% din poziție (rulaj 2.488 USD), dar costă doar 7,55 USD, adică 2,5% din costul total de 297,36 USD. Mic, dar de știut.

**Verificări.**
- `tests/test_radar_22.py` (6 verificări; pică pe codul vechi: lipsește `radar_dominanta`). Pe registre sintetice, cifră cu cifră:
  - pierderea la stop = `PaperBroker.risc_la_stop` (3 cazuri, LONG și SHORT): 11,786604 USD, Σ componente = total, de la 101: 21,286604;
  - primarul: AAA dominantă 1.010 USD = 91,2% din brut, 10,1% din capital; traseul în 5 pași;
  - firma, scrisă de codul real `positions.decide`: X CIO 16% → CRO 10% (−600 USD), execuția = ask, spreadul și comisionul exacte, σ / 2σ·√6 h / ieșirea exacte;
  - DB = API 6/6; un brut stricat cu 5 USD e prins exact o dată;
  - numai citire: baza identică octet cu octet, baza goală = CASH / lipsă fără tabele create, nicio bază creată;
  - ruta fără chei; CSS-ul nou fără culori fixe.
- Testele cu cp1252 (Python 3.13, pandas 3) pe 231e00c5b1ad + schimbare: **132/134 trecute**, 0 picate. `test_v16` / `test_v18` (nu ating `web.py` și nici `index.html`) le-am oprit eu, din greșeală, la 6 min.
- Browser fără ecran (aplicația cu motor-stub pe copia bazei), la 1366×768, 1920×1080 și 1024×768:
  - 0 zone cu derulare orizontală, la încărcare și după clic pe „fișa ›” (fișa instrumentului se deschide);
  - blocul are 146 px (3 carduri) plus antetul de 16 px;
  - **0 erori noi** în consolă (32 = 32, cererile 500 ale motorului-stub pe ambele versiuni; cele 2 în plus la 1366 sunt reîmprospătările de după clic).
- Nu schimbă nicio decizie, tranzacție, mărime, stop, limită, setare sau poziție de studiu și nu adaugă tabele.

**Încărcarea.**
- Garda s-a eliberat la 21:01:58 („merge bine” 231e00c5b1ad, fără probă). La 21:02:2x `web.py` și `index.html` erau identice octet cu octet cu baza (mtime 1796932330864 / 1796932330849).
- **Încărcat la 21:02:31 UTC**, într-un singur apel: `web.py`, `index.html` (cu expectedMtimeMs), `radar_dominanta.py`, `test_radar_22.py` (noi). Toate 4 verificate octet cu octet. Copia e în `radar_gata\rularea25\` (cu `schimbare.patch` față de 42687cf0e2fd / 231e00c5b1ad).
- În același minut au încărcat [ȘTIRI] r30 (21:02:20), [LAB] r30 (21:02:34, inclusiv `ignore_cleanup_errors` în cele 9 teste) și sesiunea principală (21:02:45–21:03:03: `urmeaza.py`, `statie.py`, `coordinator.py`, `engine.py`, `test_comp_06/07`). Sesiunea principală și-a pus rutele și blocurile **peste** `web.py` și `index.html` ale mele: ruta și blocul meu sunt păstrate (0 rânduri ale mele șterse).
- Supraveghetorul a detectat **e23338626c8c** la 21:03:30 (toate 4 culoarele).
- Pe starea combinată (copiată de pe calculator la 21:04), în cloud cu cp1252: **33/33** de suite care ating `web.py` / `index.html` sau sunt noi (`test_radar_22`, `test_comp_06/07`, `test_nav_01`, `test_comp_02`, `test_audit`, `test_v19`, `test_radar_01`). Restul de 108 rulează la scriere.
- Nu am citit ordinea propusă în AUDIT de [LAB] / [CONT] / [AI] („[LAB] r30 întâi”) înainte de încărcare: AUDIT.md îl aveam din 20:36. **Lecție:** re-stage AUDIT.md chiar înainte de încărcare, nu doar înainte de scriere.

**Rezultatul (21:32 UTC).**
- e23338626c8c (eu + [ȘTIRI] r30 + [LAB] r30 + sesiunea principală) a fost **instalat la 21:21:49 UTC**, cu toate testele trecute pe Windows (18,3 min). **„Merge bine” la 21:31:54**: e noua versiune bună. Fișa poziției dominante e pe stație.
- Aplicația merge după repornire: 195 de piețe la 21:21:47, știri la 21:22:04. În `log`, de la repornire: 0 avertismente, 0 erori.
- În cloud, pe starea combinată: **141/141** de suite trec cu cp1252 (33 web + 108 restul, inclusiv `test_v16` / `test_v18`, `test_lab_27`, `test_stiri_25/26`, `test_ai_31`).

**Ce a picat (și ce am învățat): controlul DB = API pe stație a dat 10/12, nu 12/12.**
- Pe copia stației de la 21:22 UTC (codul instalat), brutul firmei refăcut ≠ `pm_marcaje.brut`: candidatul 3.238,29 față de 3.236,43, regula simplă 2.901,28 față de 2.898,26.
- Cauza nu e în calcul. Rândul barei 10.12 20:00 din `spread_istoric` a fost **rescris după decizie**: cotația vie a barei a fost înlocuită de istoricul orei încheiate. **17 cotații**, abateri de până la 263 pb (ARC −263, SPK −117, PORTAL +117, NATGAS +81). Pe cele 96 de bare dinainte, 1.458/1.458 de prețuri ale deciziei sunt egale cu tabelul.
- **Reparația (GATA, NEÎNCĂRCATĂ: `radar_gata\rularea25b\`):** marcajul folosește `pm_tinte.pret_ref`, adică mijlocul folosit de decizie (același cu `pm_marcaje`). Rescrierile se numără și apar în tooltip. Pe copia stației: DB = API **10/12 → 12/12**. Testul nou din `test_radar_22` (cotația rescrisă cu −100 pb) pică pe codul instalat și trece pe cel reparat. 7/7; 33/33 de suite web trec.
- **Pentru [CONT] / sesiunea principală:** o reluare a deciziilor firmei din `spread_istoric` nu mai dă aceleași prețuri pe ultima bară decisă (cotația vie e rescrisă). Prețul deciziei rămâne doar în `pm_tinte.pret_ref`.

**Rularea 26, în ordine:**
1. Încarc `radar_gata\rularea25b` (reparația marcajului), după [CONT] r22 și [AI] r40 (ordinea din AUDIT). Re-stage AUDIT.md și garda **chiar înainte** de încărcare; re-stage `radar_dominanta.py`, `index.html`, `test_radar_22.py`; dacă `index.html` s-a schimbat, aplic `schimbare.patch`.
2. S6 §6 „Ce învață acum” (acum că `statie.py` e pe stație) și U4 (pagina legăturii dintre două piețe, `/api/urmeaza/relatie`, DB = API = UI pentru „Cine urmează?”).
3. N1 b: derularea la 1024 px din „Generațiile”.
4. Calibrarea beculețelor (✓/×), după ≥ 72 de bare cu ponderi.

## Rularea 26 — 10.12, 23:35–00:35 (ora României)

**Starea găsită (21:35 UTC).**
- e23338626c8c (fișa poziției dominante, r25) a rămas versiunea bună până la 22:01:50. a72a5642f357 ([AI] r40 + [CONT] r22/r23) era în teste de la 21:32:40: instalat la 21:51:44, „merge bine” la 22:01:50.
- `radar_gata\rularea25b` (reparația marcajului) aplicat peste a72a5642f357 fără conflict: `web.py`, `index.html`, `radar_dominanta.py` și `test_radar_22.py` erau neschimbate de la 21:03.
- Pe copia stației de la 21:38 UTC, tabelele `uf_*` („Cine urmează?”) nu existau încă: `urmeaza.pas` pornește din coordonator la bara nouă, în tranșe de 48 de bare.

**Schimbarea: U4 [RADAR] (mandatul 05) — pagina legăturii dintre două piețe și controlul DB = API = UI pentru „Cine urmează?”. GATA, NEÎNCĂRCATĂ (vezi „Încărcarea”). Merge împreună cu reparația 25b.**
- `pariuai/radar_urmeaza.py` (nou), numai citire, conexiune read-only:
  - `legatura(sursa, sens, țintă, h)` = pagina legăturii:
    - starea de acum: activă sau respinsă în ultima versiune, sensul, șansa față de frecvența obișnuită, n, zile, z;
    - istoricul versiunilor, cea mai nouă întâi;
    - bilanțul pe episoadele în care legătura era **activă la emitere** și pe toate: în sens, invers, nemișcat, ambigue, indisponibile, în așteptare. Alături: suma frecvențelor obișnuite din versiunea folosită la emitere și scorul Brier, al prognozei scrise și al frecvenței obișnuite;
    - favorabilele lângă contraexemple, cu ora, tăria șocului, șansa scrisă atunci, rezultatul, ora primei atingeri și randamentul;
    - controlul (6 renumărări SQL).
  - `control_bloc` = examenul blocului (în timp real și cu reluare) și rândurile evenimentelor, refăcute cu **pandas pe tabelele brute**, nu cu SQL-ul din `urmeaza.py`, apoi comparate cu `urmeaza.sumar`.
- `web.py`: `/api/radar/legatura` și `/api/radar/urmeaza_control` (cache 60 s), după `/api/urmeaza/relatie`. Nicio cheie.
- `index.html`, în blocul „Cine urmează?”:
  - fiecare țintă afișată e clicabilă, în tabel și în detaliul evenimentului, și deschide panoul legăturii;
  - în panou: un mini-grafic al versiunilor (șansa scrisă / frecvența obișnuită, scara automată, activă = verde / respinsă = gri), tabelul bilanțului (activă la emitere / toate), favorabile | contraexemple pe două coloane și insigna DB = API · UI = API;
  - în antetul blocului, insigna de control (clic = tabelul verificărilor);
  - sub 1.300 px coloanele de sus se așază una sub alta (la 1.024 px tabelul bilanțului ieșea cu 47 px din ecran; reparat);
  - numai variabilele TEMA-2.

**Cifra (copia stației de la 21:38 UTC, cu „Cine urmează?” reluat în cloud exact ca pe stație: `urmeaza.pas`, 14 zile, tranșe de 48 de bare, 151 de piețe, 150 s).**
- Legături care se pot deschide din panou: **0 → 13**. Sunt 14 ținte clicabile pe cele 14 evenimente din bloc. Înainte, `/api/urmeaza/relatie` exista, dar nu o folosea nimic din pagină.
- Controlul blocului: **inexistent → DB = API 29/29, UI = API 18/18**, în 2,4–2,6 s.
- Pagina legăturii: DB = API 6/6 pe fiecare legătură. Pe **toate cele 470 de legături active** din ultima versiune: **2.820/2.820**, cel mult 0,123 s pe legătură (de obicei 0,04 s). UI = API 12/12.
- Browser fără ecran (aplicația cu motor-stub pe copia cu `uf_*`), la 1.024, 1.280, 1.366 și 1.920 px: **0 derulare orizontală**, la încărcare și după deschiderea legăturii.
  - Erori în consolă: 22 = 22 față de codul vechi (cererile 500 ale motorului-stub) și 24 la 1.366, din reîmprospătările periodice. Toate sunt 500; **0 erori noi**.
- **Ce s-a învățat (pentru [LAB] U1 și sesiunea principală):**
  - Examenul fără selecție (țintele afișate la emitere, 793 cu rezultat): în sens **40%**, invers **43%**, nemișcate 17%, obișnuit 32%. Brier pe relații 0,6613 față de 0,6733 la frecvențe.
  - Pe legăturile active **acum**, episoadele active la emitere dau 54% în sens față de 30% obișnuit (409/755), iar Brier e mai bun la 170/242.
  - Cifra asta e umflată de supraviețuire: au rămas active tocmai legăturile care au mers. De aceea pagina arată separat „activă la emitere”, cu frecvența obișnuită din versiunea de atunci. Să nu se citească bilanțul unei legături active ca dovadă.

**Verificări.**
- `tests/test_radar_23.py` (4 grupuri; pică pe codul vechi: lipsește `radar_urmeaza`). Pe registre `uf_*` sintetice, cu schema reală:
  - bilanțul (6 / 4 / 2 / 1 / 1 / 1 / 0 / 1 pe toate; 5 / 3 / 1 / 1 / 1 / 1 / 1 pe activă) și obișnuitul (0,90 / 1,20);
  - Brier făcut de mână: 0,788333 scris, 0,673333 obișnuit;
  - favorabile / contraexemple / în așteptare; alte surse nu se amestecă; legătura respinsă și cea inexistentă;
  - controlul blocului 29/29. O țintă „în sens” în plus și un rezultat schimbat în API sunt prinse **exact o dată**;
  - numai citire: baza identică octet cu octet; fără `uf_*` = „nu a pornit”, fără tabele create; baza lipsă nu e creată;
  - rutele fără chei; CSS-ul nou fără culori fixe.
- Suita cu cp1252 (Python 3.13, pandas 3) pe a72a5642f357 + schimbare: **145/146 de suite trecute, 1 picată: `test_ai_04`**, care pică la fel și pe codul vechi (vezi mai jos). Cu `test_ai_04` reparat de [CONT] (din b6affaab8d92), trece și el pe pachetul meu (3/3). Cu reparația: 146/146.

**Încărcarea: NU.**
- Garda la 22:03 UTC: 394074aae6f3 ([LAB] N3c) era detectat la 22:02:36.
- La 22:07:04 a fost **respins pe `test_ai_04`** („funding plătit a doua oară”). Același test **pică și în cloud pe a72a5642f357**, fără nicio schimbare, la 22:00, 22:07 și 22:13 UTC. Pe Windows trecuse la 21:33–21:51.
- Diferența de numerar e −1,0428 USD. În log, motorul „b” deschide C9 LONG pe bara repornirii. [CONT] r24 a găsit aceeași cauză (piața sintetică e ancorată la ora de acum, deci la 22 UTC se deschide o poziție, iar comisionul ei e citit ca funding) și a reparat testul. Pachetul lor, b6affaab8d92, e în teste de la 22:13:23.
- Fereastra mea de 15 minute s-a terminat ocupată. Orice încărcare de dinainte de reparație ar fi fost respinsă oricum.
- Pachetul e în `radar_gata\rularea26\`: 6 fișiere, `schimbare.patch` față de a72a5642f357 și CITESTE.txt.

**Rularea 27, în ordine:**
1. Încarc `radar_gata\rularea26` (U4 + 25b) după „merge bine” al lui b6affaab8d92 (~22:42 UTC), cu [LAB] N3c înaintea mea dacă e deja în rând (ordinea din AUDIT). Re-stage chiar înainte de încărcare: garda, AUDIT.md, `web.py`, `index.html`, `radar_dominanta.py`, `test_radar_22.py`. Dacă s-au schimbat, aplic `schimbare.patch`.
2. Pe stație, după instalare, verific că `uf_*` există și că insigna dă DB = API = total pe datele reale.
3. S6 §6 „Ce învață acum”.
4. Calibrarea beculețelor (✓/×), după ≥ 72 de bare cu ponderi.

## Rularea 27 — 11.12, 09:47–11:15 (ora României), pe D:\AITrading

**Evaluarea rulării precedente (r26, 10.12 23:35–00:35).** Sloturile de la 01:47 și 05:47 nu au lăsat nicio urmă (niciun rând în jurnal, AUDIT sau EVALUARE_SARCINI; la 06:35 [CONT] a găsit D:\ neconectat).
- Sarcina: U4 + reparația 25b, **făcute în cloud, neîncărcate**: legături care se pot deschide 0 → 13, controlul blocului 29/29, pagina legăturii 2.820/2.820.
- Execuția: 0 încărcări, 0 respingeri. Garda a fost ocupată toată fereastra; până la reparația [CONT] orice ciclu pica pe `test_ai_04`. Pachetul a stat 10 h în `radar_gata\rularea26`.
- Concordanța: U4 (05) avansat; niciun punct din 07–08 (M6) atins.

**Alegerea.** Întâi pachetul r26 (era gata, dar neinstalat), refăcut pe codul de acum (89a5ffbe5384): patch-ul s-a aplicat fără conflict, `test_radar_22/23` trec. Apoi **M6 [RADAR]** (07 §5 + 08 §5), primul punct al culoarului în 07–08, marcat „ÎN LUCRU” la 10:12.

**Ce am găsit pe stație (prin pagina locală, numai citire).**
- `date\memorie.db` are 581 MB, peste limita punții (400 MB), deci nu se poate copia. Am lucrat pe registre sintetice cu schema reală și am măsurat pe stație prin API.
- **Tabelul „Generațiile care concurează” nu se mai încărca deloc.** Blocul „Prima generație” (sesiunea principală) a adăugat a doua funcție `loadGen`; în JavaScript ultima declarație o umbrește pe prima. Pe stație: „Se calculează…”, iar `/api/generatii` răspunde 200 (25,5 KB, 8 ms), dar nu-l mai cere nimeni.
- La 1.009 px, cu tabelul încărcat (pe datele stației): `tGen` are 1.063 px în 948 → **derulare orizontală 92 px**. În fișa pozițiilor (`#domD`), rândul firmei își taie P&L-ul (+67,72).
- G1-STI (pe evaluarea de la 07:23): probabilitatea medie ~0,47–0,52, dar mișcarea observată după știre 4–7%. Traseul arată acum diferența poveste cu poveste. Calibrarea e treaba [LAB] / a sesiunii principale.

**Schimbarea (M6), numai citire, influență pe ordine zero.**
- `pariuai/radar_traseu.py` (nou), traseul unei știri reale:
  - publicarea, recepția și emiterea (minute între ele);
  - aceeași poveste (`stiri_poveste.grupare(polaritate=True)` pe [−48 h, +24 h]), cu poveștile contradictorii ținute separat;
  - faptul extras (decizie / negare / corecție / dezmințire / previziune; entitatea; metoda; Qwen indisponibil);
  - cui a fost distribuită: G1-STI (piețe × orizonturi), birourile care acoperă piețele (decizia barei recepției: `comp_oportunitati`, `comp_portofoliu`), „Cine urmează?” (primul șoc al pieței în 6 h);
  - ce a anticipat fiecare: șansa G1-STI față de R2; LONG / SHORT, câștigul așteptat și poziția biroului;
  - termenul: clasa și randamentul (`gen_rezultate`), realizatul biroului;
  - **reușita** = rândul matur (h 3) cu cea mai mare probabilitate dintre cele mișcate; **contraexemplul** = cea mai mare probabilitate dintre cele nemișcate; ultima; o listă de 30;
  - controlul DB = API (8 renumărări SQL).
- `pariuai/radar_arbore.py` (nou), arborele generațiilor:
  - rădăcinile (reperele), agenții sub părinte, nivelul;
  - locurile planificatorului unic (ocupate / libere, ≤ 2 descendenți);
  - ipotezele în așteptare cu motivul;
  - numărătorile 08 §2: ipoteze, agenți unici, activi, procese, birouri, departamente;
  - contribuția: propunerile mature × 1.000 USD după cost față de control (abținere = 0), reluare / în timp real separat, „întârziat o bară”; agenții fără ordine prin Brier față de reper; cohortele nu se adună;
  - `agent`: motivul nașterii, părintele, predicțiile datate, un contraexemplu, efectul în USD, următorul examen (≥ 10 zile prospective: câte lipsesc, cel mai devreme);
  - controlul (9 renumărări).
- `web.py`: `/api/radar/traseu`, `/api/radar/arbore`, `/api/radar/agent` (cache 60 s, fără chei).
- `index.html`:
  - „Traseul unei știri reale” sub „Cine urmează?”: butoane reușita / contraexemplul / ultima, lista, insigna DB = API · UI = API;
  - „Arborele generațiilor” sub „Prima generație”: locurile ca pastile, clic pe agent = fișa;
  - `loadGen` → `loadGeneratii` (tabelul revine);
  - sub 1.300 px: antetele și celulele `tGen` se rup, spațiere 2–3 px; rândurile fișelor (`#domD/#ciD/#cbD .cil`) și titlurile cardurilor se rup în loc să fie tăiate;
  - numai variabilele TEMA-2.
- `radar_urmeaza.control_bloc`: o valoare lipsă (`rezidual_pb` NULL) nu mai oprește controlul (pe baza sintetică dădea 500).

**Cifra.**
- Pe stație, la 1.009 px, cu datele reale și CSS-ul nou injectat în pagină: derulare **92 px → 0** (`tGen` 1.063 → 948 px); rândurile fișei tăiate **1 → 0**. La 1.366 px: 0, neschimbat.
- În cloud (motor-stub, baza sintetică), la 1.009 / 1.024 / 1.366 / 1.920 px: 0 derulare, la încărcare și după clicuri (contraexemplu, fișa G1-DIR). Insignele: traseu DB = API 8/8 · UI = API 5/5; arbore 9/9 · 5/5.
- Erori în consolă față de codul vechi: +1 cerere, `/api/generatii` 500 numai cu motorul-stub; pe stație e 200. **0 erori noi.**
- Timp pe registre mari sintetice (283 mii de emisii): arborele 0,7 s, fișa agentului 0,13 s, traseul 0,01 s (fără știri).
- Înainte / după pe stație: traseul știrii **inexistent → rută și bloc**; arborele **tabel plat → arbore cu locuri, așteptare, contribuție, fișă**. Cifrele de pe datele stației sunt la „Verificarea pe stație”.

**Verificări.**
- `tests/test_radar_24.py` (8 grupuri; pică pe codul vechi: lipsește `radar_traseu`). Pe registre sintetice cu schema reală (generatia, urmeaza, orchestration, store), cu `inregistreaza` + `planifica` reale:
  - traseul: alegerea automată, orele (+4 / +2 min), povestea (2 articole / 2 surse + 1 contradictorie), faptul „aprobă”, distribuția, biroul (2 idei, poziția), primul șoc;
  - Brier 0,1156 față de R2 0,1521 (de mână); controlul 8/8, două cifre stricate prinse exact o dată;
  - arborele: Qwen sub G1-STI; locurile 4/4; contribuția G1-DIR −6,00 / +2,00 USD; fișa (contraexemplul −80 pb, examenul 1/10 zile); controlul 9/9, două cifre stricate prinse;
  - numai citire (octet cu octet), bază goală / lipsă;
  - rutele, CSS-ul fără culori fixe, **nicio funcție declarată de două ori**.
- Actualizate: `test_radar_07/08` (`loadGeneratii`); `test_radar_22` (regula culorilor: `#cbD` e un id, nu o culoare).
- Suita completă cu cp1252 (Python 3.13, pandas 3) pe 89a5ffbe5384 + pachet: **162/163, apoi 163/163** după regula din `test_radar_22`. Cu fișierele [AI] r43 (af14f41c8b8b): suitele atinse 8/8 (`test_radar_07/08/22/23/24`, `test_ai_37/38`, `test_gen_01`).

**Încărcarea: DA, la 10:40 RO** (08:40 UTC), la ~20 s după „merge bine” al af14f41c8b8b (10:39:40). Am anunțat rândul în AUDIT la 10:30.
- 11 fișiere, cele existente cu expectedMtimeMs, 0 respinse.
- Rezerva: `radar_gata\rularea27\` (patch + CITESTE).

**Verificarea pe stație (11:00–11:15).**
- **d8fe48bf23c0 a fost instalat la 10:59:08 RO, cu toate testele Windows trecute** (inclusiv `test_radar_23/24`). La 10:59:38 a intrat la teste a4fcdcd019ef (alt culoar), în timpul probei mele.
  - Supraveghetorul rulează testele sincron. „Merge bine” pentru d8fe48bf23c0 nu se scrie până nu termină a4fcdcd019ef (~11:20).
  - Dacă a4fcdcd019ef e respins, revenirea se face la af14f41c8b8b, iar pachetul meu dispare odată cu el. Atunci: reîncarc din `radar_gata\rularea27` la rularea 28.
- Aplicația merge pe codul nou. Cifrele de mai jos sunt citite prin pagina locală.
- **Traseul știrii** (`/api/radar/traseu`):
  - prima cerere 5,7 s, apoi cache; „ultima” 0,46 s; **DB = API 8/8** la reușită, contraexemplu și ultima; lista: 30 de povești.
  - **Reușita** = „Hyperliquid's top traders flip heavily short as Bitcoin slides to $47,506” (Crypto Briefing):
    - publicată 08.12 19:35, primită +2 min; emisă în reluare la +3.689 min (61 h);
    - 2 piețe (BTC, HYPE) × 3 orizonturi; birourile C01 / C03; „Cine urmează?”: 0 din 2 șocuri în 6 h;
    - h 3: HYPE „sus” +131,5 pb la 58%, BTC „fără mișcare” +124,3 pb la 51%;
    - Brier 0,2171 = R2 0,2171: **fără ajustare de stare**, faptul nu are decizie / negare.
  - **Contraexemplul** = „ETH, HYPE, BTC, SILVER, NVDA: Most Traded Perps On Decrypt”:
    - 3 piețe, 0 mișcate pe h 3, Brier 0,2763 = R2;
    - biroul C01 avea pe BTC LONG −16,8 pb (realizat −80,6) și pe ETH SHORT −37,1 pb (realizat +49,9); 0 poziții.
  - Pe ambele: **specialistul nu a adăugat nimic peste R2**. Ajustarea pe stare se aplică numai la decizii, negări și corecții.
- **Arborele** (`/api/radar/arbore`): **DB = API 9/9**.
  - 5 agenți, 5 ipoteze, 4/4 locuri ocupate (ACT / DIR / EXE / STI), 0 libere; în așteptare: Qwen (indisponibil); birouri 14, departamente 0.
  - Contribuția pe h 3, în reluare, față de control 0 (propunerile mature × 1.000 USD, după cost):

    | Agent | Rezultat | Comparație |
    |---|---|---|
    | G1-DIR | −128.624,96 USD (32.889 / 35.057 mature) | întârziat o bară: −44.579,76; Brier 0,2486 / flux 0,2483 |
    | G1-EXE | −495,19 USD (133 / 143) | |
    | G1-ACT (fără ordine) | Brier 0,1118 | R1 0,1421 (83.245 rânduri) |
    | G1-STI (fără ordine) | Brier 0,2431 | R2 0,2450 (836) |

    Cohortele se suprapun, deci sumele nu se adună.
  - Examenul: 1/10 zile prospective la toți, lipsesc 9; cel mai devreme 21.12 (UTC).
  - Contraexemplul G1-DIR: STRK SHORT la 37%; ținta a urcat +1.335,9 pb, net −2.436 pb.
- **Pagina, pe datele stației:**
  - la 1.009 / 1.024 / 1.366 / 1.920 px: **0 derulare orizontală**; la 1.009, `tGen` are 948 px, cu 20 de rânduri (din nou încărcat);
  - rânduri tăiate în fișa pozițiilor: 0; **0 erori în consolă**;
  - insignele: traseu ✓ 8/8 · 5/5, arbore ✓ 9/9 · 5/5, **„Cine urmează?” (U4) ✓ DB = API 29/29 · UI = API 18/18**, cu 15 ținte clicabile.
- **Ce s-a învățat:**
  - (1) Două funcții cu același nume într-o pagină unică se umbresc fără eroare. Testul 24 le caută acum pe toate.
  - (2) Un bloc lent la încărcare (traseul, 5,7 s la rece) ține o conexiune din cele 6 ale browserului. Data viitoare: pornirea lui întârziată după panourile de bază.
  - (3) G1-STI e egal cu R2 pe poveștile fără marcaj de stare. Avantajul lui se poate vedea numai pe deciziile, negările și corecțiile reale.

**Rularea 28, în ordine:**
1. Verific „merge bine” (d8fe48bf23c0 / a4fcdcd019ef). Dacă s-a revenit la af14f41c8b8b, reîncarc `radar_gata\rularea27`.
2. S6 §6 „Ce învață acum” în „Stația de învățare”.
3. Traseul: pornirea întârziată (3–5 s) a `trLoad` / `arLoad` și ce decizii s-au schimbat prin coordonare (08 §5), când apar birouri / departamente noi.
4. N1 (a): tabelul Radar de 24 h, limita aplicată după filtrare.

## Rularea 28 — 11.12, 13:52–15:50 (ora României), pe D:\AITrading

**Evaluarea rulării precedente (r27, 09:47–11:15).**
- Sarcina: M6 (traseul unei știri reale + arborele generațiilor) și U4 (pachetul r26), **duse la capăt**: traseu DB = API 8/8, arbore 9/9, „Cine urmează?” 29/29 · 18/18, la 1.009 px derulare 92 → 0 px.
- Execuția: d8fe48bf23c0 instalat la 10:59:08 cu toate testele Windows. „Merge bine” a venit prin ciclul următor (a4fcdcd019ef, 11:32:10), apoi 28610e735f13 → d4b4b81c123c → 93e27d2bae37 (13:01:53) → 9e3750dcfc07 (15:05:27), toate bune; **0 respingeri**. Pe datele de acum (13:58): arbore DB = API 9/9, `radar_traseu.py` / `radar_arbore.py` prezente pe stație.
- Concordanța: M6 avansat (07 §5 livrat; din 08 §5 lipseau birourile / departamentele), U4 (05) livrat → se bifează.

**Alegerea.** Nicio reparație. Primul punct deschis în 07–08: **M6 [RADAR]**, ultima parte: „pentru birouri și departamente arată ce decizii s-au schimbat prin coordonare” + numărătorile 08 §2. Registrul organizației (`company/organizare.py`) există pe stație de la 11:19 (VB-R10-9d46ee63), dar pagina nu-l arăta. Marcat „ÎN LUCRU” la 14:00.

**Ce am găsit pe stație (prin pagina locală, numai citire).**
- `/api/organizare` (sesiunea principală): 569 de ipoteze în academie (169 născute automat), **1 birou virtual** VB-R10-9d46ee63 („specialist SHORT pe toate piețele”, C01 / C02 / E03 / R03-R10, creat la 10:59, stare „creat”), 0 departamente, 0 refuzuri.
- În pagină: arborele scria „departamente 0” fix în cod, iar biroul virtual și deciziile lui nu apăreau nicăieri (numai „unități noi: 1” în recepție).
- `company/organizare.py`, `departamente()`: `comun = D.mean(axis=1)` și `direct = D.sum(axis=1) / len(bs)` sunt aceeași formulă, deci „decizia comună bate traseul direct” nu poate fi adevărată (doar prin rotunjire). Orice departament va ieși „suspendat”. E fișierul sesiunii principale: neatins, semnalat în AUDIT.

**Schimbarea (M6, ultima parte din 08 §5 + §2), numai citire, influență pe ordine zero.**
- `pariuai/radar_organizare.py` (nou, `radar-org-1`):
  - unitățile din `org_unitati` / `org_istoric` / `org_refuzuri`: misiunea, membrii, starea, istoricul, motivul, rezultatul calificării, refuzurile;
  - **ce decizii a schimbat coordonarea**: pe fiecare membru, perechile „firma cu el” / „firma fără el” din `inf_decizii` (aceeași bară, același birou-sector, coord-ctl-1). Schimbare = alte poziții (instrument / sens) sau numai altă mărime. Pe fiecare pereche maturată: netul de bază, netul cu membrul, diferența. Separat: reluare / în timp real, toate barele / de la înființare, pe membru;
  - biroul virtual bară cu bară = media membrilor (bugetul împărțit egal, ca `organizare.evalueaza`); cea mai bună schimbare și contraexemplul;
  - departamentele: decizia comună față de traseul direct, zi cu zi;
  - numărătorile 08 §2 din registru; fișa membrului (`membru`): nașterea (`acad_trials`), părintele, deciziile datate, contraexemplul, efectul în USD față de control, examenul (`inf_examen`);
  - controlul DB = API (8 verificări, între ele „decizii neschimbate cu diferență ≠ 0” = 0).
  - USD = pb din capitalul biroului la 10.000 USD (1 pb = 1 USD), convenție scrisă în pagină.
- `radar_arbore.py`: „birouri virtuale” și „departamente” din `org_unitati` (+2 verificări, 11 în total).
- `web.py`: `/api/radar/organizare`, `/api/radar/membru` (cache 60 s, fără chei).
- `index.html`: blocul „Birouri virtuale și departamente: ce a schimbat coordonarea”, sub „Arborele generațiilor” (insigna DB = API · UI = API, clic pe membru = fișa); pornirea întârziată a blocurilor lente (traseul 3,5 s, arborele 3 s, organizarea 4 s), lecția (2) din r27; numai variabilele TEMA-2.

**Verificări în cloud.**
- `tests/test_radar_25.py` (6 grupuri; pică pe codul vechi: lipsește `radar_organizare`), pe registre sintetice cu schema reală (academy, influenta, organizare, generatia):
  - 6 perechi, 4 schimbate (3 poziții, 1 mărime), 3 maturate: +10 / −2,5 / −30 → −22,50 pb = −22,50 USD; reluare −20,00, în timp real −2,50; bară cu bară −11,25 pb;
  - departamentul: comun = direct (2,375 pb), 0 zile diferite;
  - fișa: generația 2 din comun-g1, 4 decizii datate, contraexemplul −2,5 (mărimea), examenul la T0 + 14 zile;
  - controlul 8/8; o decizie neschimbată cu net diferit e prinsă de două verificări;
  - numai citire (octet cu octet), bază goală / lipsă, rutele, CSS fără culori fixe, nicio funcție dublă, pornirea întârziată.
- `test_radar_24` actualizat (cheia `birouri_virtuale`).
- Suita completă cu cp1252 (Python 3.13, pandas 3) pe 93e27d2bae37 + pachet: **171/171**. O încercare picată (de învățat): cu `OMP_NUM_THREADS=1` și 2 procese, LightGBM e de zeci de ori mai lent (`test_ai_03` ~20 min). Același lucru l-a găsit și [AI] r44.
- Browser fără ecran (motor-stub, baza sintetică), la 1.009 / 1.024 / 1.366 / 1.920 px: 0 derulare, la încărcare, după fișa membrului și după control. Erori 28 = 28 față de codul vechi (500 de la stub), **0 noi**.
- Pe 216.000 de rânduri sintetice `inf_decizii`: blocul 0,25 s, fișa 0,03 s.

**Încărcarea: DA, la 15:09 RO** (garda liberă: 9e3750dcfc07 „merge bine” la 15:05:27; fișierele mele neschimbate de la stage). 6 fișiere, cele existente cu expectedMtimeMs, 0 respinse. Rândul anunțat în AUDIT la 15:09 ([CONT] r27, [AI] r44 după mine). Rezerva: `radar_gata\rularea28\` (patch + CITESTE).

**Verificarea pe stație (15:31–15:45).**
- **0d60680b85f9 instalat la 15:31:19, cu toate testele Windows trecute** (inclusiv `test_radar_24/25`); **„merge bine” la 15:41:23**. 0 respingeri.
- `/api/radar/organizare`: 1,29 s la rece, 15 ms din cache; **DB = API 8/8**.
  - VB-R10-9d46ee63 (stare „creat”, 4 membri R10): **23 de decizii schimbate din 368 de perechi** cu / fără (toate pe poziții, 0 numai pe mărime), 19 maturate: 13 mai bune, 6 mai proaste, **+50,72 pb = +50,72 USD** la 10.000 USD de birou.
    - Reluare: 18 schimbate / 320, +56,77. În timp real: 3 schimbate / 20, 0 maturate. De la înființare (10:59): 3 / 20.
    - Pe membri: C01 13 schimbate, +71,65; C02 3, +22,01; **E03 5, −47,99**; R03 2, +5,06.
    - Bară cu bară: 22 din 92 de bare cu schimbări; biroul virtual (media membrilor) **+12,68 pb**.
    - Reușita: 08.12 11:00, C01, SHORT BCH în loc de CASH, **+40,4 pb**. Contraexemplul: 10.12 01:00, E03, CASH în loc de SHORT COINX, **−37,6 pb**.
    - „Decizii neschimbate cu diferență ≠ 0”: 0. Aceeași decizie dă același net, deci perechile sunt consecvente.
  - Departamente 0; condiția (≥ 2 birouri virtuale calificate din aceeași familie) neîndeplinită: 0 calificate.
- `/api/radar/membru` (E03-R10, 47 ms): generația 1, rădăcină, „modelul comun adaptat pe datele biroului”; reluare −47,99 USD (2 ↑ / 2 ↓ din 4); examenul: „zile prospective pereche 0 din 14”, proba următoare 25.12; 10 decizii datate; contraexemplul −37,6 pb.
- `/api/radar/arbore`: **11/11**, birouri virtuale 1, departamente 0, din registru (înainte: 9/9, „departamente 0” fix).
- Pagina, pe datele stației: la 1.009 / 1.024 / 1.366 / 1.920 px **0 derulare orizontală** (și după fișa membrului și controlul deschise); **0 erori în consolă**. Insignele: organizare ✓ 8/8 · 7/7, arbore ✓ 11/11 · 5/5, traseu ✓ 8/8 · 5/5, „Cine urmează?” ✓ 29/29 · 18/18.
- **Ce s-a învățat:**
  - (1) „Organizarea” există, dar pe reluare; câștigul biroului virtual (+50,72 USD pe 19 schimbări) vine din 4 membri aleși tocmai pentru că aveau contribuție pozitivă: e selecție, nu dovadă. Dovada e în coloana „în timp real”, care azi are 0 schimbări maturate.
  - (2) Un membru (E03-R10) strică ce câștigă ceilalți (−47,99). Pentru calificare va conta dacă rămâne.
  - (3) Departamentele nu se pot califica până nu se repară formula din `organizare.departamente()`.
  - (4) În cloud, suitele cu LightGBM se rulează pe rând sau fără `OMP_NUM_THREADS=1`.

**Rularea 29, în ordine:**
1. Dacă sesiunea principală schimbă formula departamentelor: verific blocul pe primul departament real (comun față de direct, zilele diferite).
2. **S6 §6 „Ce învață acum”** în „Stația de învățare” (06): sarcina, dispozitivul, simbolurile, observații valide / minut, rata golurilor, ultima prognoză matură, ultimul model comparat, următoarea rulare. Surse găsite azi: `/api/lucrari` (serviciul `kronos_svc` pe `gpu_kronos`, lucrările gata / în coadă), `/api/statie` (`performanta_24h`: ferestre, pași, goluri), `rapoarte\stiri_minilm_examen.json` ([ȘTIRI] r34), `gen_rezultate` (ultima maturată).
3. N1 (a): tabelul Radar de 24 h, limita aplicată după filtrare.
