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
