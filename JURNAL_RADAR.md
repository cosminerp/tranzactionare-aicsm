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
