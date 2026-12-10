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

**Verificat pe stație, 10.12 13:10 (ora României):** instalat de supraveghetor la 13:04 (`5fc31708e900`), toate testele trecute pe
Windows. Din aplicația reală: `academie-2`, 89 de bare, 130 din 200 de analiști la ultima bară; proveniență: 3.025 prognoze
prospective (bara 13:00, emisă la 13:05), 8.524 cu proveniență neconfirmată (rândurile vechi „shadow”), 188.429 reluare.
Prima decizie prospectivă a biroului C01 (bara 13:00): regula simplă LONG ADA (2 voturi, șansă 53%, cost estimat 22 pb), CRO
aprobat, în maturizare până după 20:00; candidatul învățat CASH (net așteptat −24 / −19 pb); v1 și v2 CASH pe același snapshot.
