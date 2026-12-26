# Compania Pariu AI — progres (cifre, nu intenții)

## 10.12.2026 — generația 1 a companiei (specialist-ridge-v1), reluare pe istoricul real

Date: 78 de bare orare de decizie (6.12 19:00 – 10.12 00:00 UTC), ~193 de piețe, orizont 6 h, rezultat net după costuri pe
mijlocul cotației (motorul de scenarii M3). Walk-forward: la fiecare bară, specialiștii au văzut doar scenarii deja maturizate.
65 de bare evaluate, 39 cu poziții, expunere medie 44% din capital.

| Net pe bară (pb din capital) | Rezultat |
|---|---|
| Compania (birouri → CIO → CRO) | **−25,9** (t = −2,8) |
| Generația existentă (top 2 LONG + 2 SHORT după ansamblu, aceeași expunere) | −14,1 |
| Aleator (aceeași expunere) | −16,3 |
| Poziția companiei între tragerile aleatoare | percentila 51 |

**Verdict: generația 1 a companiei NU are avantaj și e mai slabă decât generația existentă și decât aleatorul.** Ideile pe care
specialiștii le-au socotit „cu avantaj” au pierdut mai mult decât media ideilor (ex. C01: −124 pb față de −30 pb), adică
tiparul învățat pe primele zile s-a inversat în următoarele (piața s-a întors pe 7–8.12), iar 3 zile de date sunt prea puține.
Costul dus-întors (≈ 20–50 pb) depășește orice semnal măsurat. Nicio ajustare nu a fost făcută după vederea acestor cifre.

Pe birou (toate ideile, net mediu în pb / idee): C01 −30, C02 +1, C03 −54, C04 −38, E01 −21, E02 −33, E03 −30, R01 −17, R03 −41, I01 −20.
SHORT pe C02 +55 și LONG pe E03 +28 sunt singurele celule pozitive; eșantioane mici, nevalidate.

Ce înseamnă pentru pașii următori (Academia): (1) baseline-ul de bătut e „aleator” și „generația existentă”, pe aceleași bare;
(2) specialistul trebuie să prezică și CÂND să nu intre (cash a bătut tot: 0 pb); (3) trebuie context/regim în intrări (M5) și
factorul comun separat de selecție (M4); (4) mai mult istoric înainte de orice concluzie.

Statut: IMPLEMENTAT ÎN COD ✔ · TESTAT SINTETIC ✔ (tests/test_comp_01.py, 6 verificări) · TESTAT PE REPLAY REAL ✔ (cifrele de mai sus) ·
VERIFICAT PE STAȚIE ✔ (10.12 09:39: instalat cu toate testele trecute pe calculatorul lui Cosmin; primul ciclu a reluat singur istoricul: 78 de bare, 73 evaluate, 2.470 de idei, 1.560 de bătăi de inimă pe birouri) · VALIDAT STATISTIC ✘ (negativ deocamdată).


Problemă găsită la verificarea pe stație (10.12 09:50): `lab_scenarii_decizie` are ultima bară la 10.12 00:00 UTC, deși e 07:50 UTC — fotografia deciziei din motorul de scenarii (M3) a rămas în urmă cu ~8 ore, deci compania lucrează pe bare vechi (CRO le-ar bloca în timp real: decizie mai veche de 2 h). De reparat de [LAB] înainte de orice altceva la K3.

## 10.12, 11:30 — Academia: 20 de birouri × 10 roluri (mandatul „zece analiști pe birou”)

Cod: `pariuai/company/academy.py` (lucrul), `academy_read.py` (citirea panoului, read-only), `baseline.py` (starea inițială),
`tests/test_comp_02.py` (23 de verificări), rutele `/api/academie*`, secțiunea „Compania AI” din panou, pasul la 5 minute din motor.

Ce face, la fiecare bară: fotografia la T → fiecare analist activ scrie prognoza înainte de rezultat (`acad_prognoze`, cheia
conține mediul, bara, analistul, versiunea modelului, instrumentul, sensul, orizontul) → scor la maturizare (`acad_scor`:
pending / partial / complete / expired_missing, cu revizie la eticheta întârziată) → examen candidat − martor pe aceleași bare
(`acad_trials`, regulile înghețate `examen-1`) → candidatul sub martor e retras și pornește singură ipoteza următoare.

Reluarea cauzală pe copia bazei reale de la 10.12 10:54 (84 de bare, 6.12 19:00 → 10.12 06:00 UTC; 5 zile calendaristice):

| | |
|---|---|
| Posturi definite | 200 |
| Analiști care au emis prognoze din intrările lor | 130 (13 birouri × 10 roluri) |
| În așteptare, cu motivul scris | 70: 6 birouri fără niciun contract pe Kraken Futures (E04, E05, E06, E08, R04, S02), I02 fără lumânări orare suficiente |
| Prognoze scrise | 185.603 |
| Modele cu parametri învățați (rol × versiune × orizont) | 93 |
| Încercări | 554: 154 retrase (sub martor după ≥ 48 de bare), 0 promovate, restul în examinare |
| Durata reluării / a unui pas fără noutăți | 44 s / 0,01 s (în cloud; de măsurat pe stație) |
| Creșterea bazei | ~20 MB pentru 84 de bare (~6 MB pe zi) |

Candidați în examinare peste martorul rolului (media pe aceleași bare; NU e dovadă statistică — 4–5 zile, minimum cerut 14):
trend 17 din 22 · revenire 13 din 17 · breakout 9 din 17 · microstructură 11 din 17 · funding 20 din 22 · știri 5 din 17 ·
factori 5 din 15 · regim 10 din 13 · LONG 14 din 17 · SHORT 25 din 25.

Verdict: dovezi insuficiente pentru orice promovare. Nimeni nu are influență asupra portofoliului. Rolurile de selecție pierd
net în medie și ele, și martorii lor (costul de ~20–40 pb pe idee domină); cash rămâne reperul de bătut.

Statut: IMPLEMENTAT ÎN COD ✔ · TESTAT SINTETIC ✔ (23/23, inclusiv „nimic din viitor” și eticheta întârziată) · TESTAT PE REPLAY
REAL ✔ · VERIFICAT PE STAȚIE — vezi mai jos · VALIDAT STATISTIC ✘ (deschis până există ≥ 14 zile).

Ce NU este încă făcut din mandatul 10.12 10:51 (trecut în PLAN_CERCETARE.md, secțiunea ACADEMIA):
coordonatorul de birou și contribuția cu/fără analist; registrul financiar al companiei (K2) și ceasul/pierderile reale la CRO;
manifestul de maturizare pentru compania v1 (K3, `orchestration._evalueaza`); martorii separați selecție / direcție / intrare cu
traiectorii întregi; intervalul final sigilat; costuri adverse 1,5× / 2×; managerul de poziții (K6) și OMS (K7); numărătorul din
`Engine._gate_real`; worker separat de motor pentru antrenări grele (acum: fir al motorului, modele ușoare).

**Verificat pe stație, 10.12 11:44 (ora României):** actualizarea `c80cccfd5758` instalată de supraveghetor la 11:41 cu toate testele
trecute pe Windows. În aplicația reală (`/api/academie` și pagina „Compania AI”): 86 de bare, 130 din 200 de analiști au emis la
ultima bară (10:00), 191.271 de prognoze din care 2.842 scrise înainte de rezultat (mediul shadow), 94 de modele învățate,
154 de încercări retrase, 0 promovate, 0 cu influență; primul pas complet a durat 69 s; fără derulare orizontală.
Rămâne de confirmat singur, la termen: scorul barelor shadow la maturizare și reluarea după repornire.

## 10.12, 13:20 — Mandatul tehnic 02: proveniență, etichete târzii, un singur worker, coordonatorul de birou

Cod: `academy.py` (academie-2), `coordinator.py` (nou), `academy_read.decizie`, ruta `/api/academie/decizie/<birou>`, blocul
„Ultima decizie a biroului” în panou, `tests/test_comp_03.py` (26 de verificări) + `tests/_acad_sintetic.py`.

Convenția de timp, urmărită pe BTC și SOL în baza reală: bara etichetată T se deschide la T; fotografia ei
(`lab_scenarii_decizie`) apare la T + 1 h; prețul de intrare al etichetei (`mid0` = cotația barei T) e la ~5 pb de închiderea
barei T și la ~30 pb de deschidere, deci se formează DUPĂ T. Trăsăturile academiei folosesc numai lumânări închise până la T.
Consecințe: (1) academia emite acum la deschiderea barei (ultima fotografie + 1 h, universul ultimei fotografii), nu mai
așteaptă fotografia barei; (2) spreadul „de la decizie” era cotația barei T (aceeași cu a etichetei) — acum e a barei T − 1 h
(trăsături `tr-2`); (3) proveniența se dă din momentul emiterii: `shadow_prospectiv` (scrisă în prima jumătate de oră a barei și
fără niciun rezultat existent), `tardiv`, `replay`; rândurile vechi marcate „shadow” după vârsta barei devin
`provenienta_neconfirmata` (cele 2.842 raportate la 11:44 NU erau dovedite prospective).

Închise: eticheta sosită după expirare sau corectată de sursă produce o revizie (scorul de la prima închidere rămâne în
`valoare_0`); rezervarea e atomică, cu proprietar și generație, iar al doilea worker nu o mai eliberează; candidatul promovat
rămâne urmărit și e retras la regresie; „cu influență” se numără din registru; reperul SHORT e prevalența din antrenare
(inversarea LONG rămâne diagnostic; „25 din 25” a fost anulat ca verdict).

Coordonatorul (umbră, 6 h, capital virtual pe birou și versiune): `coord-ctl-1` (voturi ≥ 2 ale rolurilor de selecție, șansă
≥ 50% de la specialistul de sens, mărime înjumătățită la stres) și `coord-g1` (net așteptat calibrat, țintă netă — costul nu
se scade a doua oară). CRO cu ceasul modului (replay: bara; prospectiv: ceasul real — o decizie veche de peste 2 h e blocată)
și cu pierderile registrului virtual. Pe fiecare snapshot: echipa fără fiecare rol + control cu rol duplicat.

Reluarea pe copia bazei reale (85 de bare, 13 birouri, 1.105 decizii pe versiune; pb din capitalul biroului, scor pe cohortă):
regula simplă 121 de intrări, Σ −856 pb; candidatul învățat 121 de intrări, Σ +113 pb; cash 0. NU e dovadă: 5 zile, reluare,
iar pierderea regulii simple vine mai ales din birourile de acțiuni tokenizate (E07 −516, E01 −228, E03 −122), unde ieșirea
după 6 h prinde spreaduri foarte mari. C01: regula simplă 11 intrări din 79 de decizii, Σ +5 pb; candidatul 15 intrări, Σ −198 pb.

K3 pentru portofoliul v1 (contribuția ADA de +2,05 pb) a fost închis de culoarul LAB (`test_lab_17.py`).

Rămas din mandatul 02 (în PLAN, secțiunea ACADEMIA): registrul contabil cu
capital unic (equity); martorii aleatori de selecție / direcție și costurile 1,5× / 2×; fereastra finală sigilată și intervalele
pe blocuri; reancorarea intrării pentru deciziile tardive; worker separat de motor; salvarea completă a modelului (scalări,
coeficienți locali); experimentul E1; latența p50 / p95 pe stație.


## 10.12, 17:30 — Mandatul 03, §1: de la fiecare cifră de sus la banii care o explică; graficul poziției; tema nouă

Cod: `pariuai/istoric.py`, `pariuai/static/istoric.js`, rutele `/api/istoric`, `/api/istoric/pozitie/<id>`, `/api/istoric/sursa`,
`tests/test_nav_01.py` (24 de verificări), tema `TEMA-2` în `index.html`. Patch-ul `navigare.patch` nu se mai aplica pe HEAD
(`index.html` s-a schimbat între timp); comportamentul lui a fost implementat direct și extins. Proba de browser a auditorului
(`proba_navigare.py`: Azi 2, De la start 230, Deschise 1, Închise 229, Enter pe carduri, extras pe ID, paginare) trece.

Ce face: cele patru carduri sunt butoane; „De la start” = toate pozițiile, cele mai noi primele; „Poziții deschise” = preț de intrare,
marcaj, mărime, P&L latent, reconciliere cu brokerul; „Tranzacții închise” = tot istoricul, cu rezultat, costuri, motiv; „Azi” =
ziua contabilă UTC (cu ora României), puntea în USD de la referința RiskGuard la capitalul de acum, pe componente, cu clic până la
rândurile din registru (inclusiv cele fără poziție). Clic pe ID = fișa poziției: extras contabil, execuții, motivul deciziei și
GRAFICUL (lumânări de o oră, intrarea, stopul, ieșirea planificată la 6 ore sau ieșirea reală). Filtrare și paginare în SQL.

Pe copia bazei reale (10.12 17:17): „De la start” — 48 de poziții, punte închisă la cent (10.000,00 → P&L realizat −208,81, comisioane
−55,00, finanțare +53,62, acoperiri −96,81, variația evaluării −11,65). „Azi” — 22 de poziții atinse; rămâne o diferență
neatribuită de ~0,3 USD, pentru că motorul nu scrie ora exactă a referinței zilei și nici evaluarea acoperirii la reper (N2 în plan).

Reproducerea cifrelor din reluarea publicată (−856 / +113 pb; C01 +5 / −198; E07/E01/E03 −516 / −228 / −122): NEREFĂCUTĂ în acest
pas. Starea curentă pe stație la 17:17, din registre: regula simplă pe C01 85 de decizii, 15 intrări, Σ −48,7 pb; candidatul 15
intrări, Σ −197,6 pb; 0 decizii prospective maturizate încă (prima se închide în seara de 10.12). Barele reluării se exclud din
examenul final (N5).

Nefăcut din mandatul 03 (împărțit pe culoare în PLAN, N1–N7): experimentele E07/E01/E03 și C01, examenul cu 1.000 de traiectorii
aleatoare și blocuri temporale, registrul cu capital comun, workerul separat, panoul „ce a învățat fiecare birou”.


**Mandatul 03 §1 — verificat pe stație, 10.12 18:05 (ora României):** versiunea `00ac8daa543e`, instalată la 18:02 de supraveghetor cu toate testele trecute pe Windows.
Clicuri automate în aplicația instalată: „Azi” 22 de poziții, punte 9.703,10 → 9.731,61 USD (realizat −11,73, comisioane −15,51,
finanțare +20,75, acoperiri −7,17, variația evaluării +41,84, neatribuit +0,33 — motorul nu scrie ora și evaluarea acoperirii la
reper, N2); „De la start” 48 de poziții, punte 10.000,00 → 9.731,60 USD reconciliată la cent (neatribuit −0,00); „Poziții
deschise” 3 = 3 la broker, cu graficul poziției #48 (20 de lumânări, intrare, stop, ieșire planificată); „Tranzacții închise” 45,
fișa #44 cu ieșirea reală pe grafic. Tema nouă activă; fără derulare orizontală. Captură salvată: nu (verificarea e din DOM-ul aplicației).

## 10.12, 18:30 — Mandatul 04, §3 (prima felie): integritatea riscului la CRO

`risk_control.evalueaza(stare_necunoscuta)`, `orchestration._stare_risc`, `versiune_limite(efective)`; `tests/test_comp_04.py`
(10 verificări): starea necunoscută blochează orice creștere de expunere; pierdere zilnică de 2% → pragul de 1% blochează, cel de
3% aprobă, cu VERSIUNI DIFERITE ale limitelor (înainte: aceeași versiune 1603007b5c); stopurile largi ale contului demo nu lărgesc
limitele companiei. Restul mandatului 04 (poziția țintă, contul virtual marcat la piață, costul execuției, atribuția, pagina CEO)
e împărțit pe culoare în PLAN (P1–P5); nu e făcut.


## 10.12, 18:50 — Mandatul 04, §3: o singură poziție economică pe instrument, pe un cont virtual marcat la piață

Cod: `pariuai/company/positions.py` (administratorul de poziții al firmei), tabelele `pm_*`, ruta `/api/firma`, blocul „Contul virtual
al firmei” în panou, `tests/test_comp_05.py` (27 de verificări). Legat în pasul coordonatorilor (umbră; nu trimite ordine).

Criteriile de recepție din mandat, toate în test: +40 / țintă +60 / +5 în curs → +15; țintă atinsă → zero contracte și zero cost;
două birouri cu idei identice (ambele scrise, un singur ordin net) și opuse (compensate, zero ordine); LONG → SHORT despărțit în
închidere + deschidere, comision o dată; ordin executat pe jumătate + repornire; lipsă marcaj pentru o poziție vie (capital
«necunoscut», fără creștere de expunere; reducerea trece când revine cotația); scădere mare a poziției; aceeași decizie de două
ori; termenul ideii (6 h) separat de viața poziției; numerar = capital inițial + Σ realizat − Σ comisioane.

Pe copia bazei reale de la 17:17 (92 de bare, 6.12 21:00 → 10.12 16:00, aproape toată perioada e RELUARE — nu e dovadă):

| Cont virtual (10.000 USD) | Capital | Cea mai mare scădere | Realizat | Comisioane | Spread traversat | Finanțare | Execuții |
|---|---|---|---|---|---|---|---|
| Regula simplă | 9.771,78 (−2,28%) | −352,28 | −194,70 | 50,15 | 61,44 | +20,22 | 316 |
| Candidatul care învață | 10.726,46 (+7,26%) | −157,63 | +497,71 | 34,58 | 139,61 | +258,77 | 263 |

ATENȚIE la citire: (1) +258,77 USD din rezultatul candidatului e FINANȚARE încasată pe câteva piețe cu rate orare foarte mari —
de verificat dacă ratele din tabelul `funding` sunt reale și încasabile (P2b); fără ea, candidatul e la ~+4,7%. (2) Aceeași reluare
a dat pentru candidat 10.241 cu altă regulă de alocare a ideilor reduse: diferența dintre politici pe 5 zile e în marja zgomotului.
(3) E reluare, nu examen prospectiv. Ambele registre se reconciliază (numerar = capital inițial + realizat − comisioane + finanțare).
Rămas din §3: P2b în plan (loturi reale, verificarea ratelor de funding, stopul contului, contul politicii instalate și divergența,
expunerea pe familie).


**Mandatul 04 §3 (poziția țintă) — verificat pe stație, 10.12 20:07 (ora României):** instalat de supraveghetor cu toate testele
trecute pe Windows; primul pas al contului firmei a rulat la 20:03. Din aplicația instalată (`/api/firma` și blocul „Contul virtual
al firmei”): 94 de decizii pe fiecare cont, marcaj la zi; regula simplă 9.714,48 USD (cea mai mare scădere −352,28; realizat
−208,08; comisioane 51,14; finanțare +20,07; 322 de execuții; 13 poziții); candidatul 10.757,71 USD (scădere −157,63; realizat
+497,65; comisioane 34,61; finanțare +277,50; 267 de execuții; 8 poziții). Finanțarea candidatului vine aproape toată din IOTX,
NATGAS și ZIG, cu rate orare de zeci de pb — de verificat (P2b). Perioada e aproape toată reluare: nu e dovadă.

**Mandatul 04 §6, pagina CEO (P5 [RADAR]) — verificat pe stație, 10.12 22:21 (ora României):**
- Cele trei părți sunt instalate.
  - Prima vedere: 8d6d15a9c592, rularea 21.
  - Clic pe instrument și pe birou: 42687cf0e2fd, instalat la 22:11:03 cu toate cele 132 de suite trecute pe Windows; „merge bine” la 22:21:07.
- Pe copia stației de la 22:16:
  - 191 de instrumente cu clic. Fiecare fișă arată cine a propus, soarta fiecărei idei (redusă de CIO / CRO, compensată etc.), poziția înainte și după, și costul așteptat față de cel obținut, desfăcut pe cauze.
  - Costul explicat: firmă 332/332 poziții (198,37 → 201,75 USD), primar 42/42 tranzacții (98,63 → 94,14 USD). DB = API 746/746.
  - 20 de birouri cu clic, 200 de roluri. Pe fiecare rol: martorul, varianta care conduce, zilele mature, ultima ipoteză și decizia, ce lipsește. DB = API 366/366.
  - Cel mult 4 zile mature din 14, 0 campioni promovați.
- Firma e pe CASH din 10.12 10:00 („nicio idee cu avantaj net estimat pozitiv”). E un rezultat valid, nu o eroare.
- Verdict: pagina de citire e completă și verificată. Nu e dovadă de avantaj (nedovedit).


## Mandatele 05 și 06 — livrate și verificate pe stație, 10–11.12 (ora României)

**Build:** Git `5da6f6d`; supraveghetorul a instalat `e23338626c8c` la 23:21:49 cu toate testele trecute pe Windows (o încercare
anterioară, `9e05e6ba2982`, a fost respinsă la 22:44: firul de măsurare ținea deschisă baza temporară a unui test — corectat:
firul pornește acum din motor, cu conexiuni scurte). Teste noi: `test_comp_06.py` (30 de verificări), `test_comp_07.py` (14).

**05 „Cine urmează?” (`company/urmeaza.py`, reguli `urmeaza-1`).** Verificat în cod și pe adevăr cunoscut (sintetic): A precedă
scăderea lui B cu două ore (relație activă la 3 h și 6 h, respinsă la 1 h; sensul invers nu anunță nimic), factorul comun simultan
nu e declanșator, feedul înghețat dă „indisponibil”, zece preluări = o poveste, corecția de după T nu intră în prognoza de la T,
două ținte în aceeași oră = egalitate declarată, „nimeni cu probabilitate suficientă”, repornire fără dubluri, prognozele de până
la T identice bit cu bit când lumea de după T e alta.
Reluare datată pe copia reală (cloud, 14 zile, 151 de piețe crypto): 1.302 mișcări, 866 de abțineri, 472 de relații active și
26.911 respinse; 764 de ținte anunțate cu rezultat: 42% în sens, 43% INVERS, 16% nemișcate (obișnuit 32%); scor Brier pe
prognozele cu relație 0,6577 față de 0,6735 al frecvențelor. Citire: relațiile prevăd că ținta se mișcă, nu încotro. Fără avantaj
direcțional; nicio afirmație de profit.
Pe stație (11.12 00:02–00:04): primul pas automat — 48 de bare de reluare, 91 de mișcări, 28.323 de prognoze și 28.323 de
rezultate scrise, 92,9 s, 269 de relații active / 21.829 respinse. Reluarea avansează 48 de bare pe oră; prima prognoză în timp
real apare după ce ajunge la zi (~7 ore). Acoperire: 151 de piețe (birourile C01–C04); acțiunile tokenizate sunt afară până la
calendarul de sesiune verificat. Examen în timp real: 0 zile — tot ce e mai sus e reluare.
Prima eroare explicată (reluare, emisă 27.11 03:00 UTC): BCH urcă 2,52% (1,27% propriu). Anunțat: PENDLE sus în 1 h cu 44%
(obișnuit 27%) și NIGHT sus în 1 h cu 43% (obișnuit 26%). La termen: PENDLE a atins pragul de JOS în prima oră (−0,81%), NIGHT nu
s-a mișcat. Primele care au urcat de fapt în ora următoare — WLD, ONDO, ADA, SOL, DOGE — nu aveau relație cu BCH: a fost o mișcare
a întregii piețe pe care factorul comun (mediana) a prins-o doar pe jumătate. Nedeschis încă: reperele `leadlag` / dinamică
proprie / numai știri, placebo, conturile-umbră cu și fără informație (U1–U3 în plan), știrea ca declanșator (U2).

**06 „Stația de învățare”, prima livrare — numai măsurare (`company/statie.py`).** Verificat pe stația Windows:
- Procesor Intel Xeon E5-1650 v4, 3,6 GHz, 6 nuclee / 12 fire; 63,9 GB RAM (46–50 GB liberi); Windows 11; Python 3.12.10 din `.venv`.
- Placa video: Quadro M4000, 8 GB, driver 462.96; folosită 1–10% (numai de Windows), ~1 GB VRAM. PyTorch NU e instalat în
  interpretorul aplicației → Kronos nu rulează; aplicația nu folosește placa deloc.
- Biblioteci numerice: două OpenBLAS și două OpenMP, fiecare cu 12 fire (risc de supraîncărcare când rulează în paralel).
- Primele 40 de minute: procesor total mediu 16%, p95 54%, maxim 84%; aplicația 2,4% (maxim 7%); memoria aplicației ≤ 653 MB.
  Motorul NU e cel care ține procesorul la 89–97%; de confirmat pe 24 h (S1) dacă vârfurile vin din rulările de teste ale
  supraveghetorului (≈ 20 de minute fiecare, aproape continuu azi) și din sesiunile orare.
- Latențe din `contabilitate_performanta` (24 h): bucla p50 1,9 s / p95 2,2 s / p99 2,7 s; de la bară la decizie p50 10,6 s /
  p95 35,7 s (5 bare); știri p50 12,6 s / p95 15,0 s.
- **DISC: 4,2–4,7 GB liberi** — sub rezerva de 20 GB. Acesta e blocajul real pentru descărcări de modele și arhive.
- Finanțare, din sursa oficială Kraken (publică): IOTX are și oficial 24 de ore peste 0,50%/h (maxim 1,05%/h); aplicația 26 de
  ore (maxim 1,16%/h); abatere medie 0,0004%/h. NATGAS și ZIG ating exact ±0,50%/h, GBP ±0,10%/h, ETH coincide. Contracte liniare,
  mărime 1. Concluzie: ratele mari sunt reale, nu o eroare de unitate; dacă se pot încasa la mărimea noastră rămâne nedovedit.
Neverificat încă: tabelul înainte / după (cere 24 h), PyTorch / CUDA pe placă (cere spațiu pe disc), Kronos, restul §2–§5.


## 11.12.2026 — proiectul se numește AITrading, compania Electric Wall TAI; mutat pe D

Decizia lui Cosmin (11.12, 00:12–00:17): proiectul se numește **AITrading**, compania din aplicație **Electric Wall TAI**.
Mutarea pe D, cerută de Cosmin („mută totul pe D și continuați totul acolo”), făcută la 01:14 (ora României):
- copiat în `D:\AITrading` (1.892 de fișiere, 567 MB; `memorie.db` identic la octet: 311.930.880); mediul Python refăcut pe D;
- aplicația veche oprită înainte de copiere (2 procese, portul 8765 liber), pornită de pe D la 01:14:53;
- pornirea cu Windows mutată pe D (`AITrading.bat` în Startup; cea veche păstrată în `_mutare\`);
- fișierele temporare și cache-ul de instalare stau acum pe D (`_temp`, `_pipcache`);
- `C:\Users\User\Downloads\PariuAI\PariuAI` rămâne neatins, ca rezervă (`Porneste.bat` redenumit, ca să nu pornească din greșeală;
  întoarcerea e descrisă în `MUTAT_PE_D.txt`). Jurnalul mutării: `_mutare\mutare.log`.
Verificat în aplicație după mutare: interpretorul `D:\AITrading\.venv\Scripts\python.exe`; disc liber 234,8 GB (rezerva de 20 GB
e îndeplinită); capital 9.724,65 USD, puntea reconciliată la cent, 5 poziții deschise; conturile firmei și „Cine urmează?” continuă.
Cele cinci sesiuni orare au fost puse pe pauză pe durata mutării, apoi repornite pe `D:\AITrading` cu numele AITrading.
Logo: cel dat de Cosmin (11.12, 04:25) — `brand\electric-wall-tai-logo.png` (transparent), `-logo-alb.png`, `-simbol.png`; în antetul aplicației `pariuai\static\ewt-logo.png` + `ewt-favicon.png`. Fișierele `brand\*.svg` sunt o schiță anterioară, înlocuită.
Blocajul de disc din mandatul 06 / 07 e ridicat: MiniLM, Kronos (mediu separat) și Qwen se pot descărca acum pe D.


## 11.12.2026 04:00–05:05 — o rulare la 4 ore, evaluare pe trei criterii, incidentul TEMP, logo-ul

**Cerut de Cosmin (04:01):** fiecare sarcină programată evaluează rularea precedentă din punctul de vedere al sarcinii, al execuției
și al concordanței cu direcția nouă (ce n-a fost făcut din mandatele 05–08, motivul mutării pe D); sarcinile lucrează o dată la 4 ore.
Făcut: cele cinci sarcini rulează acum la 4 ore, decalate (ora României): AI 00:11 / 04:11 / …, Știri 00:59 / 04:59 / …,
Radar 01:47 / 05:47 / …, Contabilitate 02:35 / 06:35 / …, Laborator 03:23 / 07:23 / …. Fiecare are acum punctele ei din
mandatele 05–08 înaintea listei vechi, marchează „ÎN LUCRU” punctul ales și scrie la final un rând în `EVALUARE_SARCINI.md`
(Sarcina | Execuția | Concordanța cu direcția nouă | Rămâne deschis), cu aceleași trei verdicte în mesajul de pe telefon.

**Incident (03:23–04:40), cauză și reparație:** după mutare, `Porneste.bat` punea folderul temporar ÎN proiect (`D:\AITrading\_temp`).
`test_v18.py` copiază tot proiectul în folderul temporar → copia se copia pe sine → `RecursionError` → supraveghetorul a respins
actualizarea `b6b8574bb71f` (03:23) și ar fi respins orice actualizare. Reparat: temporarul și cache-ul de instalare stau în
`D:\AITrading_lucru\` (în afara proiectului; folderele vechi mutate acolo, nimic șters), aplicația repornită cu
`_mutare\Reporneste.bat` la 04:40. Pe Windows, `python.exe` din `.venv` pornește interpretorul de bază, deci procesele aplicației
se recunosc după linia de comandă, nu după executabil (prima încercare de repornire, 04:36, a lăsat vechea aplicație pe port).
Verificat: actualizarea următoare (`7def5a108db9`, logo-ul) a trecut TOATE testele pe Windows și e instalată la 04:59.
Pierdut: modificarea de antet de la 03:2x (înlocuită oricum de logo-ul lui Cosmin). Aplicația a stat oprită ~4 minute (04:36–04:40).


## 11.12.2026 05:25 — Infrastructura pentru lucru fără proprietar la calculator (cerută 05:12)
- **Executantul de lucrări** (`pariuai/company/lucrari.py`, `lucrari-1`): aplicația rulează singură lucrările puse într-un dosar (instalări de medii, descărcări de modele, probe pe placa video), una câte una, cu prioritate scăzută, jurnal, limită de timp și oprire sub 20 GB liberi pe D:. Test `test_comp_08.py`: 11/11 în cloud; testele vecine (comp_07, v19, radar_17, nav_01) trec. Trimis supraveghetorului la 05:24; urmează testele complete pe Windows.
- **Coada mandatului 07**: mediul de text → MiniLM (revizie fixată, sume de control, viteză pe 2.000 de titluri reale, testul negației, comparația cu gruparea actuală — „provizoriu” fără lotul de 200 de perechi) → mediul Kronos (PyTorch 2.3.1+cu118, compatibil cu driverul 462.96 și placa Maxwell) → proba Kronos-small procesor vs placă.
- Influența asupra ordinelor rămâne zero. Fără bani reali, fără chei, fără schimbarea limitelor.


## 11.12.2026 05:47 — Primele lucrări rulate singure pe stație (build 3ca59d24aa19, „merge bine” 05:46:19)
- `m07_01_mediu_text`: cod 0, 3,0 min (env_text: onnxruntime 1.20.1, tokenizers 0.21.0, huggingface_hub 0.27.0, numpy 1.26.4, psutil).
- `m07_02_minilm`: cod 0, 2,0 min. Model `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, revizia `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, licență apache-2.0, sume sha256 în `manifest_modele.json`. Dispozitiv real: procesorul Xeon E5-1650 v4, onnxruntime, 4 fire.
  - Viteză: 2.000 de titluri reale în 17,5 s = **114 titluri/s**; încărcare 0,84 s; RAM ≈ 992 MB.
  - Testul negației (perechi construite, nu lotul independent): perechile „aceeași știre” au similaritatea minimă 0,743, iar perechile cu negație au maximum 0,939 („Binance lists” / „to delist”); „SEC approves” / „SEC rejects” = 0,870, aproape egal cu o parafrază reală (0,871). **Similaritatea singură NU separă negațiile** — MiniLM poate grupa, dar starea (aprobat/respins/amânat) trebuie dată de extragerea faptului (Qwen) sau de o regulă explicită.
  - Comparația cu gruparea actuală (`stiri_poveste`, 2.000 de titluri, numai articole anterioare din 24 h, prag cos 0,80): amândouă unesc 257; numai regula 277; numai MiniLM 54; niciuna 1.412. Exemplele unite numai de MiniLM sunt parafraze reale (GameStop vinde 329 mil. $ BTC; ETF-urile BTC recuperează 632 mil. $). Statut: **provizoriu** (fără cele 200 de perechi etichetate independent).
- Executantul trece la `lucrari-2` (paralel: cel mult o lucrare pe resursă, cel mult 3 simultan, dependențe „dupa”); trimis supraveghetorului la 05:47. În lucru: mediul Kronos (PyTorch 2.3.1+cu118). În coadă: proba Kronos pe placa video, Qwen3-4B (GGUF oficial, llama.cpp).
- Influența asupra ordinelor: zero.


## 11.12.2026 06:16 — Kronos-small pe placa video (mandatul 06 §1–2, 07 §2.2), rulat singur prin executant
- Mediul `env_kronos` (`m07_03`, cod 0, 7 min): PyTorch **2.3.1+cu118** (nu cu124), cu driverul existent 462.96 neschimbat. Codul Kronos: arhiva GitHub la un commit fixat, sumă în manifest. Ponderi: NeoQuasar/Kronos-small și Kronos-Tokenizer-base, la reviziile HF fixate în `manifest_modele.json`.
- Proba plăcii (dispozitiv real): Quadro M4000, capabilitate 5.2, CUDA disponibil, nicio eroare de kernel (rulează codul sm_50). Înmulțire de matrice 2048²: 27,6 ms pe placă față de 61,9 ms pe procesor.
- Prima rulare pe placă a eșuat cu „cuda:0 and cpu”. Cauza e în Kronos: `RotaryPositionalEmbedding` păstrează cos/sin în cache pe dispozitivul primei rulări. Am golit cache-ul între dispozitive și am rulat din nou (`m07_04b`, cod 0).
- Benchmark: 16 cele mai lichide piețe, context 400 de bare orare, orizont 6 bare, timpii includ pregătirea datelor (0,04–0,07 s).

| Dispozitiv | Lot | Total | Pe piață | VRAM vârf |
|---|---|---|---|---|
| procesor, 4 fire | 1 | 27,1 s | 1,70 s | — |
| placă | 1 | 2,87 s | 0,18 s (×9,5) | 150 MB |
| placă | 2 | 2,49 s | 0,156 s | 163 MB |
| placă | 4 | 1,98 s | 0,124 s | 188 MB |
| placă | 8 | 1,85 s | 0,115 s (×14,8) | 238 MB |

- Verdict viteză: placa e utilizabilă. Toate cele 16 piețe intră într-un ciclu în sub 2 s, cu VRAM sub 0,3 GB din 8 GB.
- Verdict calitate: **neevaluat**. Sensul pe ultimele 6 bare a fost nimerit în 4–7 din 16 cazuri, cu o singură mostră. Nu e examen; examenul prospectiv cere momente noi.
- `predict_batch` există. Influența asupra ordinelor rămâne zero.
- Executantul `lucrari-2` (paralel pe resurse) a trecut toate testele pe Windows; instalat 06:06:19 (build fb06c818f422), în proba de 10 minute.
- Qwen: `Qwen/Qwen3-4B-Instruct-2507-GGUF` nu există (401). Folosesc GGUF-ul oficial `Qwen/Qwen3-4B` Q4_K_M, cu suma verificată față de cea publicată, marcat substitut. Rulează pe llama.cpp b13146 (construcție oficială win-cpu-x64): încărcare 4,3 s, context 2048, 4 fire. Extragerea e în curs.


## 11.12.2026 08:10 — Mandatele 09 și 10, prima livrare (sesiunea principală). Încărcat la 08:03 ca c38447627c51 (în testele supraveghetorului)
**09 §A — jurnal / cod / stație.** Pachetul `ai_gata\rularea42` (registrul greșelilor) a stat neîncărcat din cauza gărzii supraveghetorului.
- L-am integrat întocmai și am adăugat testul prin intrarea reală `coordinator.pas`.
- Reprodus pe stație la as_of 02:13 UTC: **799 / 696 / 76 ambigue / 27 indisponibile**. Acum 897 / 787: 100 maturizate după, 2 ieșite din fereastră.
- Contrafactual −4.681 USD la 1.000 USD / afirmație. Separat, conturile virtuale ale firmei pe aceeași fereastră: +4,55 USD și 0 USD.
- Încărcările de la 06:46 și 07:05 au fost respinse de `test_comp_08`. Cauza găsită pe stație cu o lucrare de diagnostic: o cursă în
  executant (procesul termina în timpul verificării cu `tasklist`, iar o lucrare reușită era declarată „dispărută”). Reparat în
  `lucrari-3`, cu probă de regresie care pică pe codul vechi.

**09 §B — prima generație (`generatia.py`, gen-1).**
- Patru specialiști în umbră: Activitate, Direcție, Știre nouă, Execuție; plus Qwen, indisponibil până la validare.
- Planificator unic (4 locuri), emisii idempotente, antrenare fără viitor, test de duplicare a campionului (identic; a prins un
  defect în Execuție, reparat), arborele în pagină, evenimentul real cu ce știa fiecare.
- Reluare pe 15 zile (NU dovadă), h = 3, Brier:
  - Activitate 0,125 față de R1 0,151;
  - Direcție 0,251 față de flux 0,253; propunerile pierd −57 pb după cost;
  - Știre nouă 0,244 față de R1 0,246.

**10 — învățarea (`invatare.py`, inv-1).**
- Politica activă / propusă cu versiune, amprentă, date mature și motiv. Ponderile se schimbă cu același cod (test).
- CIO: o singură țintă (LONG / SHORT / CASH). CRO: veto (cotație lipsă, mișcare consumată, după orizont, plafon de expunere).
- Prima cotație executabilă după emitere. Campionul pol-0 și candidatul decid pe aceleași oportunități.
- Comparația pereche, lecțiile generate din valori mature (păstrate numai dacă scad Brier pe cazuri ținute deoparte), incidentele
  (sursă blocată, cod, Qwen = numai sesiunea de dezvoltare), raportul zilnic automat (`rapoarte\raport_<zi>.md`).
- Verificatorul de autonomie e un proces separat, programat de aplicație la 4 ore.
- Blocul „Autonomie” din pagină are stările „rulează / a învățat / a schimbat decizii / avantaj confirmat”.
- Pe copia de 15 zile (reluare): pol-0 a intrat în 2.212 din 122.587 de oportunități, +1.369 USD contrafactual pe 1.877 de rezultate
  (+74 pb/tranzacție) — **reluare, nu dovadă**. Candidatul are 8 lecții, de exemplu: „sursa jos · ținta coborâse · 16–23 UTC: estimat
  45% creștere, observat 33% pe 5.124 de cazuri din 14 zile; Brier 0,209 → 0,183 pe cazurile ținute deoparte”.
- **§2.4 R2:** ce scria generația ca „R2” era R1 (`uf_baze`). R2 din examen e `proprie_factor`. Le-am separat; lucrarea `r2_comparatie`
  compară pe un lot comun după instalare.

**Qwen (07 §2.3 / 09 §B3).** `llama-server.exe` a dispărut din dosar după prima rulare (probabil carantina antivirusului); trecut pe
`llama-completion.exe`. Model `Qwen/Qwen3-4B-GGUF` Q4_K_M, sha256 verificat cu cel publicat (pentru Instruct-2507 nu există GGUF oficial).
- Rezultat: JSON valid 40/40, referință textuală verificată 40/40, tip corect 7/10, latență p50 15,6 s, ~200 de articole/oră.
- Două erori inversau înțelesul (respins / amânat → „fapt”). Schema nouă are un câmp separat „decizie”; lucrarea `m10_q4` e în coadă.
- Până la ≥ 80% rămâne indisponibil, iar aportul lui = zero, înregistrat explicit.

**Kronos** pe placă: 0,18 s / piață (×9,5 față de procesor), VRAM ≤ 238 MB. **MiniLM**: 114 titluri/s; nu separă singur negațiile.
**Influența asupra ordinelor: zero. Nicio permisiune pentru bani reali.**

## 11.12.2026 09:20–11:45 — Mandatele 11 și 12 (sesiunea principală). Instalate: 89a5ffbe5384 (M11, 10:10), a4fcdcd019ef (M11 §4B + M12, 11:32); reparația influenței în testele supraveghetorului
**M11 §1 — de ce erau 6 poziții (instantaneul 09:18:18, bara 08:00 locală).** Toate 6 (XMR, ETH, IOTX, SUI, POL, UNI) sunt intrări
de **învățare**: una pe oră, ținută 6 h, risc 25% din normal → ~6 simultane. Pâlnia barei: 178 analizate, **0 peste pragul de semnal 0,35**
→ 0 intrări normale. Filtrul care a decis a fost pragul, nu plafonul de 30 (niciodată atins). Acoperirea BTC (LONG 1.345 USD) e separată.
Contorul cardului numără pozițiile aplicației; `risk.size` numără aplicația + externele (fără acoperiri): aceeași cifră, 6. Blocul
„De ce s-a deschis sau nu” arată acum, pe aceeași bară, prima cauză terminală pe fiecare simbol (bara 09:00 UTC: 170 sub prag, 8 date
lipsă/vechi, 0 deschise normal).
**M11 §2 — capacitatea, înainte / după.** Kronos: înainte primele 30 de piețe după lichiditate, pe procesor (1,70 s / piață); acum serviciul
de pe placă: **178 eligibile, 178 prezise în 21,6 s** (0,12 s / piață; pozițiile vii întâi, apoi urgentele), deficit publicat.
**M11 §3 — locul 61.** Corelațiile se calculează pentru toți candidații + toată cartea; corelația lipsă pe aceeași latură = același pariu
(regula conservatoare, cu motivul scris). Testul `test_corelatie_61` (13 verificări) pică pe codul vechi și trece pe cel nou.
**M11 §4.** A: portofoliu sintetic 360 × 3 = 1.080 de evaluări / ciclu, ≥ 31 de poziții simultane, #32 refuzat pentru un motiv economic
(`test_capacitate_01`, sintetic, în afara rezultatului financiar). B: trei conturi virtuale pe datele stației (`comparatie_m11`):
A configurația de acum · B scanare extinsă (Kronos pe toate) · C plafon 60 cu același risc agregat; pornite la bara 09:00 UTC, 0 poziții
(nimic peste prag) — nu se forțează tranzacții. Fiecare poziție în plus va spune dacă regula veche ar fi blocat-o și de ce.

**M12 §1 — cine lipsește din 200** (instantaneu înghețat pe fiecare bară, `rec_instantanee`). Bara 07:00 UTC: **200 = 130 au emis + 70 nu**;
bara 09:00 UTC: **200 = 140 + 60**. Cauzele (cu exemplul verificat pe alimentarea biroului): 50–60 fără instrument listat (E04, E05, E06,
E08, R04, S02 — univers de studiu), 10 sesiune închisă (I02: EWY, EWZ). O sarcină automată „fără etichete mature” (10 analiști) s-a
deschis și s-a **închis singură** („toți cei 10 emit la bara 09:00”); sarcina „sesiune închisă” are termen la deschiderea bursei + 2 h.
Antrenări încheiate cu artefact în 24 h: 759; joburi de reantrenare programate: 18 — numărate separat, din `acad_modele`.
**M12 §3 — influența.** Pe stație, traseul real: versiunea principală a fiecărui rol → coordonatorul biroului (coord-ctl-1) → CRO →
contul virtual al firmei (`pm_*`, ordine simulate). Câmpul „niciuna” din referință era greșit; acum e calculat (ordin simulat / politică
simulată / experiment virtual / cercetare). Experimentele CU / FĂRĂ fiecare candidat: 280 de candidați, ~13.000 de decizii pereche;
examenul: 257 examinați, **0 trec** (137 sunt deja versiunea principală, 120 au sub 14 zile prospective) — data probei următoare scrisă
pe fiecare. Poarta de bani reali: închisă (modul „simulare”).
**M12 §4 — generația următoare.** 169 de ipoteze născute automat (prima: R02-R08 `comun-g2-tare`, părinte, declanșator = eroarea măsurată).
**Primul birou virtual autonom**: VB-R10-9d46ee63 „specialist SHORT pe toate piețele”, din 4 candidați complementari (C01, C02, E03, R03),
creat la 11:19 fără editare manuală; urmează activ → evaluat (14 zile prospective) → calificat / suspendat.
**M12 §5 — traseul.** Știrea dd21a05f72b2d55c (BTC): 12 / 17 verigi; impulsul XLM → STRK: 12 / 17. Lipsesc, identificat: execuția și poziția
(CIO a ales CASH), lecția (nicio lecție pe celula deciziei), candidatul antrenat pe acest rezultat și decizia lui următoare (maturitate).
**M12 §6 — verdictele (11:33).** Autonom: **ÎN PROBĂ** (verificatorul 6 / 8 pe 1,2 h; segmentul curent pe aceeași versiune începe la
instalarea finală). Învățarea a schimbat decizii: **DA, ÎN UMBRĂ** — 51 de decizii prospective ale candidatului învățat diferă de campion;
politica activă se schimbă numai după examen. Avantaj economic confirmat: **NU ÎNCĂ** (1 zi prospectivă din 14). Totul continuă automat.
**Influența asupra contului motorului: zero. Nicio permisiune pentru bani reali.**

**12:30 — verificare (mandatul 10).** Verificatorul independent (10:06): **6 / 8 probe**; lipsesc maturizarea la h = 3 a emisiilor prospective
(prima emitere 09:01, orizontul nu s-a închis încă la verificare) și rezultatul pereche campion / candidat (aceeași cauză). Următoarea
verificare: blocul de 4 h de la 14:00. **R1 vs R2** (lucrarea `m10_r2_comparatie_1`, lot comun 279 de rânduri, 1 zi, 3 evenimente, h = 1):
Brier R1 0,2018 · R2 0,2022 · flux 0,2022 · G1-ACT 0,1932; corelația R1–R2 0,97 — R1 și R2 sunt predictori diferiți, iar verdictele
generației numesc acum comparatorul; un singur lot de o zi, NU dovadă. Incidente deschise: 34 surse de știri (Yahoo 73 h, Bing, GDELT 429),
1 model (Qwen nevalidat). Notă de definiție: `/api/autonomie` „a schimbat decizii” = o LECȚIE a schimbat o decizie (încă nu); recepția
numără orice decizie prospectivă a candidatului învățat diferită de campion (51) — ambele cifre sunt afișate cu definiția lor.

## 11.12.2026 15:00–16:20 — De ce s-a pierdut și ce se testează (cerut de Cosmin). Instalat: 793e07fd0589 (16:05)
**Pierderile (66 de tranzacții simulate închise, −271 USD).** 14 ieșiri pe stop au făcut −469 USD; 50 ieșite la timp, +194 USD (60%
câștigătoare). Costul e mic (36 USD); pierderea vine din direcție pe piețe foarte mișcate (IOTX ×3, CRCLX, COINX). Ținute fără stop
6 h, aceleași intrări stopate ar fi pierdut tot (−279 pb în loc de −424): stopul nu a fost greșeala. Acțiunile tokenizate deschise cu
bursa închisă: 12 intrări, −91 USD (−7,6 USD / intrare vs −3,7 pe crypto). (Corectat: SPX pe Kraken = SPX6900, crypto, nu indicele.)
**Contrafactualul (22.170 de decizii piață × oră, 6 zile, costuri reale).** Costul dus-întors median 32,4 pb. Pe 1 h nicio voce nu
prinde direcția peste 50%; pe 6 h ansamblul are direcția corectă 56,6% dar prinde +14,4 pb brut (< 32,4); pe 24 h `rang` și `stiri`
acoperă costul; `istoric` e sistematic greșit (41%, deja scos din votul orar). Semnalul mai puternic nu câștigă mai mult pentru
majoritatea vocilor → pragul 0,35 nu filtrează calitatea. Aceleași intrări: real −57 pb, ținute 24 h fără stop +35 pb (ipoteză, 6 zile).
**Schimbat (simulare):** (1) examenul zilnic al minții (`company/examen_zilnic.py`), primul rulat azi, concluziile pe prima pagină;
(2) intrările de învățare pe acțiuni / indici numai cu tot orizontul în sesiunea bursei americane (numărul intrărilor nu scade);
(3) contul virtual D: oglinda intrărilor de învățare, ținute 24 h cu stop de 2× mai larg, pereche cu rezultatul real.
**Nu**: 100 de tranzacții pe oră — contrafactualul evaluează deja toate cele 193 de piețe în fiecare oră, pe 3 orizonturi, cu costuri
reale; hârtia ar folosi aceleași prețuri și același cost, iar mai multe tranzacții într-o zi nu fac mai multe zile independente.

## 11.12.2026 18:45 — Mandatul 13: audit economic și probă prospectivă (sesiunea principală)

- „Astăzi” (`raport_astazi`, `/api/astazi`, secțiunea de pe Start): capitalul din două surse independente (instantaneele motorului și
  registrul + evaluarea pozițiilor), descompunerea la cent (rest 0,00 în toate ferestrele), moneda cu 1.000 de semințe, martorul selecției,
  conturile separate, plafoanele; arhivat orar pe versiune în `rap_astazi`, din pasul periodic (fără sesiunea Claude).
- 24 h: −95,43 USD (IOTX −40,91, BRENTOIL −31,44, RAY −29,71); față de moneda cu același risc −32,97 USD (percentila 35,9). 5 zile
  independente; verdictul prospectiv: în evaluare, 0 din 14 zile.
- Examenul `examen-zilnic-2`: bugul `acopera_costul` reparat (regresia: net −30,6 pb ⇒ False), cost necunoscut = incomplet, contrafactual pe
  ID-ul intrării și aceeași populație, arhiva verdictelor vechi pe versiune. `net_complet`: o singură definiție pe tranzacție.
- Oglinzile D: 6 variante cu o singură schimbare (6 h / 24 h × stop actual / dublu, noțional egal și risc egal).
- Valoarea creierelor (`valoare_creiere`): fără etichete suprapuse, bootstrap pe zile. La 24 h numai „știri” e pozitiv (+32,4 pb, IC95
  [−8,3; +68,7], nesemnificativ); „revenire” și „ml” greșesc identic (corelația erorilor 1,00).
- Defect reparat: plafonul brut al firmei virtuale era ocolit de pozițiile păstrate (alfabetic după creșteri): 140–150% pe 08.12,
  120% pe 11.12. Acum rezerva pozițiilor păstrate se scade înainte de creșteri (test_m13_plafon_pm: 110% → 100%).
- Detalii și cifre: MANDAT_13.md.

## 12.12.2026 04:15 — Mandatul 06 §6 / S1: tabelul „înainte” al stației, pe același volum de muncă ([CONT], rularea 30)

**Build instalat:** c9555c2acef4 (supraveghetorul: „Cod nou detectat” 03:42:39, toate testele Windows trecute, instalat 04:06:14).
Cifrele vin din `/api/statie` → `s1` (`contabilitate_statie`, `statie-s1-1`), citite pe stație la 04:08. Fereastra: ultimele 24 h
(11.12 04:06 → 12.12 04:06, ora României).

Fiecare minut din `st_masuratori` e clasat după jurnalul supraveghetorului: **normal** (aplicația singură), **teste** (supraveghetorul
rulează suita pe aceeași mașină), **pornire** (primele 10 minute după o instalare / repornire), **necunoscut** (înaintea celui mai vechi
eveniment păstrat). În 24 h: 36 de rulări ale suitei, 31 de instalări, 4 respingeri.

| Măsura | Toate minutele | Normal | Teste supraveghetor | Pornire |
|---|---|---|---|---|
| Minute măsurate (din 1.440; necunoscut 96) | 1.372 | 279 | 728 | 269 |
| Procesor total: mediu / p95 / max (%) | 17,9 / 57,6 / 100 | 11,8 / 52,7 / 91,1 | 22,9 / 61,8 / 100 | 10,7 / 38,7 / 91,7 |
| Procesor aplicație: mediu / p95 / max (% din mașină) | 3,8 / 7,8 / 31,3 | 3,7 / 7,2 / 15,3 | 4,0 / 8,0 / 31,3 | 3,8 / 6,7 / 14,9 |
| Aplicația: secunde-procesor pe oră (= pe bară decisă) | 1.642 | 1.598 | 1.728 | 1.642 |
| Bucla stopurilor: p50 / p95 / p99 (ms) | 1.878 / 2.233 / 4.467 | 1.878 / 2.656 / 4.467 | 1.878 / 2.233 / 5.312 | 1.878 / 2.233 / 4.467 |
| Descărcarea lumânărilor: p50 / p95 (s) | 25,3 / 85,0 | 8,9 / 15,0 | 25,3 / 85,0 | 35,7 / 114,9 |
| Bară → decizie: p50 / p95 (s; bare) | 15,0 / 42,5 (14) | 17,9 / 35,7 (3) | 15,0 / 42,5 (7) | 12,6 / 33,8 (4) |
| Închidere → decizie: p50 / p95 (s) | 30,0 / 85,0 | 30,0 / 46,7 | 30,0 / 85,0 | 25,3 / 42,5 |
| Colectarea știrilor: p50 / p95 (s) | 12,6 / 21,2 | 12,6 / 17,9 | 12,6 / 21,2 | 12,6 / 30,0 |

Pe toată fereastra:
- **Memorie:** aplicația maximum 2.066 MB; memorie angajată maximum 29,5 GB; RAM liber minimum 38,6 GB din 63,9; disc liber minimum 215,1 GB.
- **Placa video:** VRAM maximum 2.162 MB din 8.192; utilizare medie 1,6%.
- **Debit:** 4.439 de oportunități evaluate (185 pe oră; mediana 193 de piețe pe bară; 23 de bare). 48 de treceri `on_bar` în 24 h, pentru că fiecare repornire reface o bară; decizii pe bară nouă măsurate: 14.
- **Timp de antrenare:** rețeaua la minut, mediana 3,73 s (p95 12,5 s; 61 de pași); rețeaua orară, 11,96 s (p95 34,9 s; 11 pași).
- **Erori:** 0 în pașii motorului. 4 respingeri ale supraveghetorului; azi 2 au venit din teste dependente de oră (`test_cont_16`, reparat la r30, și `test_stiri_32`). În stație: un singur „database is locked”, pe 11.12 la 12:06.
- **Acoperirea datelor:** cotații orare în 23 din 24 de ore, 195 de simboluri (95,8%); măsurătorile stației acoperă 1.372 din 1.440 de minute (95,3%), restul s-a pierdut la reporniri.

Ce arată:
1. **Suita de teste a supraveghetorului ocupă mașina 728 de minute din 24 h (51%).** Procesorul total crește de la 11,8% la 22,9% în medie, iar vârfurile de 100% vin numai în acele minute. Aplicația rămâne la fel: 3,7% → 4,0% din mașină, maximum 31,3%. Vârfurile de 89–97% observate de Cosmin nu vin de la aplicație.
2. **Testele și repornirile încetinesc descărcarea lumânărilor de 3–4 ori:** mediana 8,9 s în minutele normale, 25,3 s în teste, 35,7 s la pornire.
3. **Un tabel „după” pe un singur build e rar măsurabil cu cadența de acum:** 25 din cele 31 de build-uri din 24 h au avut sub 10 minute normale, pentru că următoarea încărcare venea în ≤ 30 de minute. Rândul pe build din `s1.pe_build` dă cifrele când există. O intervenție de performanță se compară pe aceleași clase de minute, nu pe 24 h amestecate.

Verificat în cod: `test_cont_28` (29 de verificări, adevăr cunoscut). Benchmark sintetic: minutele pe clase și procesorul pe clase ies exact.
Pe stația Windows: blocul `s1` din `/api/statie`, citit în 390 ms. Tabelul „după” se citește din același bloc la fiecare intervenție.

## 12.12.2026 10:20 — Încheierea observației de 24 h (mandatul 10 §4, pornită 11.12 09:03)

- Build instalat: 91ed0760fabe (acceptat 12.12 10:02). Observația: 25,1 h; verificatorul autonom: 11 / 11 probe trecute, nicio probă
  lipsă, fără ore fără lumânări sau fără pas al academiei. Nicio reparație de cod necesară.
- Reantrenarea de la 00:00 UTC: pol-20799 (candidat) pe 126.270 decizii mature, 6 lecții aplicate; pol-20798 retras (înlocuit).
  După antrenare: 863 decizii prospective ale candidatului, 430 rezultate pereche campion / candidat.
- Verdictul pereche: „în evaluare: 0 zile prospective din 14” (evaluarea de la 00:00 nu avea încă oportunități comune; se reface la
  fiecare reantrenare; termenul de verdict 25.12.2026).
- Lecții (6, cu Brier mai mic pe cazurile ținute deoparte), incidente deschise numai la surse de știri (Yahoo, Bing, GDELT 429,
  CoinDesk 429) și Qwen nevalidat (aportul lui = 0, declarat). Două actualizări respinse de supraveghetor (test_comp_08), apoi rezolvate
  de versiunile următoare.
- Patch 14 + agentul de execuție: robotul repornit de Cosmin la 09:16; de atunci motorul a dat numai CASH din marjă (nicio piață cu
  marjă pozitivă la spread dublu); agentul a înregistrat 4 oportunități neluate (3 „execut acum”, 1 „numerar”; 3 ordine pasive
  executate dovedit, 1 activ). Primele rezultate maturizate: la 6 h după fiecare decizie.
- Următorul termen: reantrenarea 13.12 00:00 UTC; verdictul pereche 25.12; cerința de 90 de zile / 620 de tranzacții rămâne.

## 12.12.2026 11:47 — Mandatul 10 §4, partea contului: repornirea din checkpoint fără ordine dublate ([CONT], rularea 32)

- Build instalat: **41fc465694bc** (11:32:04, toate testele Windows; „merge bine” 11:42:10). `contabilitate_repornire.py` (`repornire-1`) + `positions.pas` cu o tranzacție per cont (`BEGIN IMMEDIATE`).
- Registrele reale `pm_*` (6.12 19:00 → 12.12 07:00 UTC, 133 de decizii pe cont, 33 de (re)porniri ale supraveghetorului): 0 ordine / execuții / finanțări dublate, 0 bare sărite, 0 ore fără coordonator, reconcilierea la cent.
- Proba controlată pe ultimele 24 de bare reale (11 opriri forțate în 5 puncte ale tranzacției, 4 livrări duble, 2 ore cu workerul oprit): **trece** pe conexiunea obișnuită și în autocommit — rezultatul identic cu rularea fără întreruperi, la cent.
- Rulează singură: un rând nou în `cont_repornire` la cel mult 6 ore de decizii (din coordonator); `/api/repornire`.

## 12.12.2026 13:55 — Mandatul 12 §6: proba de 24 h închisă (citire /api/receptie, verificare\ultima.json, recensământ, influență, organizare, m11, trasabilitate)

- Verdictul 1, autonomia: ÎN PROBĂ — 25,1 h observate, 11 / 11 probe trecute, nicio oră fără lumânări sau fără pasul academiei;
  verdictul DA cere 24 h pe aceeași versiune de cod, iar actualizările frecvente au rupt observația în 32 de segmente (cel curent 0,6 h).
- Verdictul 2, învățarea schimbă decizii: DA, ÎN UMBRĂ — candidatul pol-20799 a decis altfel decât campionul în 424 de decizii
  prospective; politica activă se schimbă numai după examenul de 14 zile.
- Verdictul 3, avantaj economic confirmat: NU ÎNCĂ — 2 zile prospective din 14; termenul 25.12.2026.
- Recensământ: 200 = 140 au emis + 60 nu (50 fără instrument listat, 10 sesiune închisă); 140 de analiști folosesc modele antrenate.
- Influență: politica activă 0, niciun candidat promovat (min. 14 zile, Holm). VB-R10-9d46ee63 (SHORT pe toate piețele): activ.
- m11: conturile A / B / C fără tranzacții în 27 de bare (nicio candidată peste prag); oglinzile D au 1 închidere fiecare.
- Trasabilitate: lanțul unei știri (ATOM) prezent de la sursă la recepție și mai departe.
- Niciun contract tehnic picat: nicio reparație. Notă: o actualizare a fost respinsă la 13:26 (test_ai_48, inserare pozițională în
  lab_scenarii_decizie); mandatul 15 a fost refăcut cu Kronos într-un tabel alăturat ca inserările existente să rămână valide.

## 12.12.2026 11:58–15:20 — Mandatele 15 și 16 (sesiunea principală). Instalat: 164dfaf878b2 (M15, 14:16), 64304cb72a95 (M16, 14:53)

- M15: profilul nou numai în simulare + broker fictiv (`profil_m15`, activat prin /api/setari); coordonatorul de portofoliu (10–100
  poziții, buget 1,2%), reanaliza fiecărei tranzacții cu net ≤ 0, catalogul public Kraken (2038 de chei, versiunea 5 completă, 0 delistări),
  eticheta „profit” numai din netul complet, contul V (politica veche) în paralel. Respins o dată (13:26, test_ai_48: inserare pozițională)
  → Kronos mutat în tabel alăturat, reinstalat.
- M16: reevaluarea continuă a fiecărei poziții deschise (inclusiv cele de învățare), reducerea parțială contabilizată pe aceeași
  tranzacție, plafonul brut DUPĂ execuție, `planifica_pozitie` idempotent. Pe stație la 15:15: 55 de poziții deschise, 47 de reevaluări
  (19 păstrează, 27 reduceri, 1 închidere), 27 de execuții „reducere” în registru.
- Defecte găsite la verificarea pe stație, reparate local (de instalat după proba supraveghetorului): (1) reducerea înjumătățea aceeași
  poziție la fiecare bară pe −5,5…−6,6 pb, în limita zgomotului → reducerea cere acum limita superioară negativă și o deteriorare nouă
  peste prag față de ultima reducere; (2) reanaliza: la short, „intrarea cu o oră mai târziu” împărțea la max(1e−12, −q) → efecte de
  +9·10¹⁴ USD în verdictele „moment”; repararea = `reanaliza-2`, versiunea intră în revizie, cazurile se refac (cele vechi rămân, inactive).
- Încă neconfirmat: contul V nu are încă nicio bară pe stație; efectele măsurate ale ajustărilor (m16_efecte) apar numai după închideri.
- Economic: −392 USD net de la pornirea profilului; nimic nu se declară profitabil (probele sunt pe date de simulare, 2 din 14 zile).

## 13.12.2026 — Mandatul 17 (sesiunea principală): profitul net, corecțiile A/B/C, portofoliile paralele, modelul economic

- Corectură la nota din 12.12: −392 USD NU e „de la pornirea profilului”; e de la pornirea aplicației (6.12). De la instalarea M15
  (12.12 14:06) capitalul s-a schimbat cu −2,24 USD. Descompunerea celor −398,24 USD de la pornire: brut realizat −279,17,
  comisioane −84,53, finanțare +80,28, acoperirea BTC −114,72 (din care comisioane −36,04), poziții deschise −0,10.
- Unde se pierde: costul execuției (spread + alunecare −65,27 USD pe 59 de închideri reconciliate, cu brutul la mijloc −11,86) și
  5 ordine „normale” cu 1% risc pe ordin, în afara bugetului portofoliului (−105,72 USD). Acoperirea BTC: −114,72 USD.
- Instalat: reevaluarea fără dublarea semnului și cu finanțarea o singură dată; lotul fezabil în loc de respingere, riscul țintă
  unic plafonat, bugetul global pe toate căile (și ordinele peste prag trec prin coordonator); moneda pe aceleași ID-uri, execuție
  cu execuție; efectul ajustărilor din cantitatea executată; portofoliile paralele (m16 înghețat, corectat, selectiv, economic,
  aleator cu risc egal, numerar); modelul economic cu validare cronologică și abținere.
- Modelul economic pe 5 zile de test: Ridge −129,74 pb/intrare (74 intrări), LightGBM −47,45 pb (8.227 intrări, IC95 pe zile
  [−65,1; −26,6]) → fără avantaj confirmat; contul economic se abține, reantrenare zilnică. Detalii: MANDAT_17.md.

## 26.12.2026 — proiectul se numește Pascal

Decizia lui Cosmin (26.12, 22:45): **Pascal** în loc de Electric Wall TAI, cu siglă nouă (triunghiul lui Pascal ca rețea în straturi, cu un drum luminat în formă de fulger; `docs/sigla/`). Dosarul de pe calculator rămâne `D:\AITrading`, ca să nu se rupă programările și supraveghetorul. În registre rămân etichetele vechi („Wall TAI voci”), fiindcă sunt chei de date.
