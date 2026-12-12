# Mandatul 17 — ce s-a făcut, ce s-a măsurat, ce rămâne (documentație pentru agenți)

Baza auditată: `2a703e3` (instalată pe stație ca `c8b8f394d580`, acceptată 13.12 00:18). Totul rulează numai în simulare.

## 1. Măsura înainte de schimbare (pe copia consistentă `D:\AITrading_lucru\backup\m17_20261212T222030Z.db`, SQLite Backup API, `quick_check = ok`)

Reper: ultimul eveniment contabil `jurnal_contabil.rowid = 2153`, executabilul `c8b8f394d580`, module `reevaluare-m16-1`,
`m15-portofoliu-1`, `reanaliza-2`; parametrii din `setari.json` fără chei. Profilul M15 activat la `1797078233763` (12.12 ~14:23).

Corectură: nota din `COMPANY_PROGRESS.md` (12.12) atribuia −392 USD „de la pornirea profilului”. Greșit: −398,24 USD e de la
pornirea APLICAȚIEI (6.12, capital 10.000). De la instalarea M15 (14:06) capitalul s-a schimbat cu −2,24 USD (registru + evaluare)
/ −1,92 USD (instantaneele motorului); diferența 0,32 USD = prețurile pozițiilor deschise la minut vs la capetele orare.

Unde s-au pierdut cei 398,24 USD (descompunerea exactă din registru, rest 0,00):
| componentă | USD |
| --- | ---: |
| rezultatul realizat al tranzacțiilor (brut la execuție) | −279,17 |
| comisioane (intrare −42,52, ieșire −42,01) | −84,53 |
| finanțare încasată | +80,28 |
| acoperirea BTC: rezultat −78,61, comisioane −36,04, finanțare −0,07 | −114,72 |
| pozițiile încă deschise | −0,10 |

Pe tranzacțiile închise cu execuții reconciliate și cotații (59 din 85): brutul la MIJLOCUL cotației −11,86 USD, spreadul și
alunecarea −65,27 USD → costul execuției, nu direcția, a dus netul la −58,36. Cele 5 ordine „normale” (calea veche, 1% risc pe
ordin, în afara bugetului portofoliului) au pierdut 105,72 USD (pierdere medie 40,15 USD). Pe ferestre: M15 0 închideri;
M16 inițial 3 închideri +8,21; M16 corectat 7 închideri −1,41; ultimele 24 h 13 închideri −41,63 (din care 4 „exerciții” SHORT −40,31).

## 2. Corecțiile (A, B, C) — verificate pe probele sintetice (`probe_m17.py --verifica` trece) și în `tests/test_m17.py`

- A. `reevaluare_m16.scenarii_din_scor` recuperează mișcarea pieței din scorul orientat (`mu = s·(E+cost)/1e4 + f·H`), centrează
  scenariile după exponențiere; finanțarea prospectivă (rata de acum) se aplică o singură dată în `evalueaza`. Rata și orele din
  fotografia scorului (`funding_scor_ora`, `ore_scor`); orizontul în timp fizic (bare × durata barei) și în `cost.scor_economic`.
  Probe: LONG/SHORT simetric ±40; +1 pb/h → +34 / +46; −1 pb/h → +46 / +34; rata 1→2 pb/h → +28 / +52; bare de 15 min → 1,5 h.
- B. `portofoliu_m15.risc_tinta` = decizia unică a riscului (învățare impusă = lot minim; explorare = baza; avantaj = 0,5 + 0,5·scor/medie,
  plafonat la 2 × baza); lotul se reduce până la limita fezabilă (grup, risc pe ordin, buget) și se refuză numai sub lotul minim.
  Bugetul global cuprinde TOATE pozițiile contului și intențiile rezervate; suplimentările (M16 „mărește”) sunt plafonate din același
  buget și din plafonul pe poziție (`max_adaugare_risc`). În profilul de simulare, ordinele peste prag trec și ele prin coordonator
  (o singură cale de intrare). Acțiunile / indicii tokenizați intră numai cu tot orizontul în sesiunea bursei.
- C. `raport_astazi.moneda` compară exact aceleași ID-uri; fiecare execuție (intrare, adăugare, reducere, ieșire) e reconstruită
  individual în ambele sensuri; tranzacțiile fără execuții sau nereconciliate ies din comparație (numărul și motivul publicate),
  o abatere neexplicată blochează verdictul; fără nicio tranzacție reconstruibilă comparația e „indisponibilă”. `selectie` folosește
  setul admisibil al fotografiei de decizie (bara intenției).
- §4.7 `masoara_efecte` măsoară efectul ajustării pe cantitatea și prețul EFECTIV executate; o intenție neexecutată = efect 0,
  marcată „…:neexecutat”.

## 3. Portofoliile paralele (`pariuai/politici_m17.py`, tabelele `m17_*`) — prospective de la instalare

Pe fiecare bară închisă, aceleași decizii, aceleași cotații bid / ask, aceeași finanțare; registre separate (10.000 USD fiecare):
`m16_inghetat`, `corectat`, `selectiv` (10 loturi minime, peste 10 numai avantaj care acoperă și costul +50%), `economic` (0–100,
numai cu modelul economic valid; altfel se abține), `aleator_risc_egal` (aceleași piețe ca „corectat”, risc egal, sens aleator),
plus reperul `numerar` (0). Stopurile de siguranță rulează și între bare (o dată pe minut). Contul principal rămâne contul de
învățare cu 10–100 de poziții. Verdictul (`m17_verdict`, la 6 ore): net > 0 după toate costurile ȘI peste referința veche, peste
martorul aleator și peste numerar, bootstrap pe zile, Holm 5%, minimum 7 zile și 30 de închideri; altfel „fără avantaj confirmat”.

## 4. Modelul economic (`pariuai/model_economic.py`, tabelul `m17_model`)

Ținta: direcția fără costuri din `lab_scenarii` (h = 6); costul estimat la decizie = 16 pb + spreadul de la decizie (nu se scad
costurile de două ori). Referința: Ridge (ansamblu + spread); candidatul: LightGBM (voci, spread, finanțare, randamente 6/24 h,
volatilitate 24 h). Walk-forward pe zile cu purjarea orizontului; intrare numai la |prognoză| > 1,5 × cost. Valid numai cu ≥ 3 zile,
≥ 50 de intrări, net mediu > 0, limita inferioară 95% pe zile > 0 și decila de sus peste cea de jos. Reantrenare zilnică într-un
fir separat; un antrenament nou invalid retrage modelul (contul economic se abține).

Reluarea pe datele disponibile (6.12 19:00 → 12.12 16:00, 26.110 momente, 5 zile de test):
- Ridge: IC −0,058; 74 de intrări în 2 zile, −129,74 pb în medie → invalid;
- LightGBM: IC −0,080; 8.227 de intrări, −47,45 pb în medie, IC95 pe zile [−65,1; −26,6] pb → invalid;
- decila de sus pierde mai puțin decât cea de jos (−38,8 vs −75,4 pb), dar toate pierd: costul mediu dus-întors e ~39 pb
  (median 32 pb), iar nicio prognoză nu-l acoperă pe date nevăzute.
Verdict: **fără avantaj confirmat**. Contul economic se abține; căutarea se reia automat zilnic, pe datele noi.

Testele suplimentare pe date (cercetare, nu promovare): vocea „știri” are corelație pozitivă cu direcția la 6–24 h (0,11–0,28 pe
piețele lichide), iar trend / revenire / relații au corelație negativă; pe 5 zile niciun model construit pe ele nu rămâne pozitiv
după costuri. De urmărit când se adună mai multe zile.

## 5. Ce rămâne neconfirmat

- Niciun avantaj economic confirmat; nicio afirmație de profit.
- Pragul proporțional al suplimentării (§4.6): nu există încă nicio mărire executată în date; pragul fix rămâne până la date.
- Ordinul pasiv vs imediat vs abținere în contul candidat (§4.4): agentul de execuție măsoară, nu modifică ordinele (decizie veche,
  neschimbată); de conectat numai după dovadă.
- Ieșirile anticipative pe pragul de sens (§4.7) față de păstrarea până la orizont: comparația pe aceleași stopuri se face în
  portofoliile paralele (ele ies numai la stop / orizont / reevaluare); verdictul vine cu zilele.
