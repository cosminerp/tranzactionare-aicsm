# Ciclul orar de cercetare (din 22.12.2026)

O ipoteză pe trecere, pe instantaneul imuabil, numai citire, cost 21 pb dus-întors. Numai agregate. Nimic de aici nu se activează pe cont.
Prag pentru „merită confirmare”: t pe zile ≥ 3,1 (corecție pentru 48 de încercări din scanarea pieței + cele de aici) și rezultat pozitiv în afara dezvoltării.

| # | Ipoteza | Date | Rezultat | Verdict |
|---|---------|------|----------|---------|
| 1 | Estimarea proprie a motorului (m19) prezice mișcarea pe 6 h | 4.103 decizii, 9 zile | corelație de ranguri −0,04; pe zile −0,006 (t −0,12); estimare pozitivă (204): brut −81,7 pb, net −102,7 pb; estimare negativă (3.899): brut +2,1 pb | insuficient (sub 10 zile); descriptiv: estimarea nu ordonează rezultatele |
| 2 | După o oră cu BTC ≥ 1%, piețele cu beta mare continuă (sau se întorc), 1 h și 3 h | 225 evenimente, 152 piețe, 6,5 luni | toate 4 variantele negative pe dezvoltare (−15…−27 pb pe eveniment); niciuna pozitivă pe toate perioadele | respins |
| 3 | După o oră extremă pe o piață (interval ≥ 3× și volum ≥ 3×): întoarcere sau continuare, 1 h și 6 h | 18.113 evenimente, 153 piețe, 6,5 luni | toate 4 variantele negative pe dezvoltare (−4…−38 pb pe bară); întoarcerea pe 6 h: −3,9 / +23,7 / −52,4 pb pe cele trei perioade | respins |

## Contraauditul din 22.12 seara — corecții

- **H3 (ora extremă), v2**: volumul lipsă nu mai e tratat ca zero (fereastra cere 20 de volume observate; un 0 observat rămâne valid). În aceste date nu există niciun volum NULL: 0 detecții afectate, rezultatele celor 4 variante sunt identice cu v1, verdictul rămâne „respins”. Cele 582 de detecții neincluse din v1 (18.113 − 17.531) sunt toate dinaintea începutului evaluării (primele 200 de ore, perioada de încălzire); 0 fără preț de ieșire. v2 urmărește și cele 15 detecții din ultimele 8 ore (după capătul evaluării), numărate separat. Fișiere: `h3_extrem_v2.py`, `h3_v1_contabil.py` și rezultatele lor.
- **QQQX SHORT (H1V Nasdaq)**: descrierea corectată în `cercetare/rev2/h1v_nasdaq_rezultat.json` și în cele trei copii `TAI_rezultat_20261222.json`: netul +20,71 pb este PESTE mediana netă a martorilor aleatori (+4,11 pb la același cost; diferență +16,60), dar în intervalul lor central [−30,21; +37,01] → avantaj nedovedit. Cifrele nu s-au schimbat.
- **R07: 111 față de 112 semnale pe dezvoltare — reconciliat după ID.** Pe același instantaneu și același univers (40 de piețe), aceleași 113 semnale generate; regula studiului (ora intrării + 34 h ≤ graniță) păstrează 111, regula H-V1 (ora semnalului < graniță − 32 h) păstrează 112. Cele 111 sunt comune. Singurul semnal în plus la H-V1: `CRV/USD:USD`, semnal cu 34 h (intrare cu 33 h) înainte de 1 octombrie, ținut 3 bare, net −501,27 pb. Cu el media trece de la −2,76 la −7,21 pb — exact cifrele publicate. Nicio diferență de univers sau de date. Protocolul H-V1 înregistrat rămâne neschimbat. Fișiere: `reconciliere_r07.py`, `reconciliere_r07_rezultat.json`.
- **Scanarea pieței, v2 (fără scurgeri din viitor).** Universul se alege la fiecare reechilibrare numai din trecut (≥ 90% din ultimele 720 de bare): 166 de piețe posibile în loc de 153 filtrate după tot instantaneul. Clasamentul nu mai cere prețul viitor; toate pozițiile sunt urmărite (0 fără intrare, 0 cu ieșire lipsă din 520.280 pe dezvoltare). Nicio poziție nu trece granița perioadei: la 72 h ultima reechilibrare e acum 3024→3096 (sfârșit 3100), 3964→4036 (4092), 4596→4668 (4688); în v1 erau 2864→2936 peste 2892 și 3972→4044 peste 4014. t pe zile de reechilibrare, zilele calendaristice raportate separat. **Rezultat:** 4 din 48 pozitive pe dezvoltare, cel mai mare t = 0,88 (prag 3,1); nicio variantă pozitivă în toate cele trei perioade; primele trei sunt toate la 72 h și au numai 8 zile de reechilibrare în perioada finală → „insuficient”, niciun candidat. Concluzia v1 (niciun tipar simplu de clasament nu bate costul) rămâne. Fișiere: `scan_piata_v2.py`, `scan_piata_v2_rezultat.json`; v1 rămâne în `cercetare/rev2/` ca martor.

## Autoaudit 23.12, ora 02 — rectificări

- **Scanarea v2, concluzie formulată prea tare.** „Nicio variantă pozitivă în toate cele trei perioade” e adevărat numai pentru cele 32 de variante evaluabile. Cele 16 la 72 h au 8 zile de reechilibrare în perioada finală, sub minimul de 10, deci sunt neevaluabile. Trei dintre ele sunt pozitive și pe dezvoltare, și pe evaluare, cu finalul necunoscut: `impuls_6h|h72|inversat`, `impuls_72h|h72|direct`, `volum_relativ_x_sens|h72|inversat`. Cel mai mare t pe dezvoltare este 0,88 (prag 3,1), deci nu sunt candidate; verdictul corect este „insuficient”.
- **v1 și v2 nu sunt comparabile cifră cu cifră**: evaluarea v2 începe la bara 720, nu 200, deci și granițele perioadelor s-au mutat.
- **Teste adăugate** (`test_ciclu.py`): volumul lipsă din H3 și scurgerea din viitor a scanării; ambele demonstrează greșeala pe v1 și corecția pe v2. Rerularea pe stație dă aceleași cifre.
- **Limită cunoscută a registrului v2**: o singură cotație văzută după plasare ajunge pentru „neumplută”, chiar dacă fluxul se întrerupe apoi. Se corectează în v3 (golul maxim dintre cotații).

## Mandat, punctul E — suprapunerea pe aceleași decizii (`suprapune.py` neschimbat, instantaneu 22.12 05:08:42 UTC)

Retrospectiv, pe pozițiile alese; ferestrele se suprapun și nu se adună; niciun prag nu se schimbă. Grupele sub 10 cazuri sunt omise și numărate.

- **Acoperire și reconciliere:** 2.274 episoade colectate; 261 neeligibile sau fără unități; 2.013 incluse. Net mediu −24,47 pb, R mediu −0,087, identic cu totalul M43 pe același subset.
- **Legătura exactă M19–M43** există numai pentru 49 de episoade (tabela a apărut pe 21.12 seara): în acord cu sensul maxim 20, opus 28, egalitate 1; toate cu scor negativ pe sensul folosit. Prea puține pentru o concluzie.
- **Legătură reconstruită** (ultimul M19 dinaintea intrării, raportată separat): 1.934 de episoade. Sens folosit = sensul maxim: 1.293, net −20,07 pb. Sens opus: 640 (33%), net −21,01 pb. Scor pozitiv: 83, net −65,42 pb; scor negativ: 1.851, net −18,35 pb. Descriptiv, nici sensul maxim, nici scorul pozitiv nu au adus rezultat mai bun.
- **Volum** ≥ 1,5: 482, −22,74 pb; sub 1,5: 1.531, −25,01 pb. **Spread** ≤ 5 / 5–15 / > 15 pb: −19,07 / −15,81 / −32,16 pb. Nicio grupă pe o singură dimensiune nu e pozitivă pe toată perioada.

## Mandat, punctul G — momentul sau direcția? (`protocol_PV_2x2.json`, înghețat înainte de T0 24.12.2026)

Modelul P+V al studiului e înghețat (`model_pv_inghetat.json`) și reproduce exact decembrie: 475 de selecții, +19,86 pb; revenirea +16,24 pb. Seria prospectivă (`pariuai/plan_pv.py`) evaluează selecție P+V / aleatoare potrivită × direcție P+V / revenire, pe cotații reale și bani virtuali. O singură evaluare, la 24.03.2027. Paritatea variabilelor cu studiul: `test_paritate_pv.py`.

## Registrul oportunităților — primele rezultate mature (23.12, 04:35 RO; semnale din 5 bare consecutive)

262 de oportunități, intrare imediată: brut −424 pb, net −440 pb, 10,7% pe plus. Estimare pozitivă (28): net −1.015 pb; cu levierul automat −360,72 USD la 1.000 USD pe caz. Verificat față de lumânări: mișcarea e reală (BTC de la 45.402 la 48.686 între 20 și 23 UTC). 243 din 262 de semnale erau SHORT (brut −503 pb), 19 LONG (brut +580 pb). **E un singur episod de piață**, cu 5 bare care se suprapun: nu e o estimare a mediei și nu dovedește că LONG e mai bun. Arată însă un risc concret: motorul poate avea aproape toate semnalele pe același sens. Rezultatele la limită din versiunea 1 nu se folosesc (umplere la atingere).

## Ipotezele 4 și 5 (23.12, 05:20 RO) — prag t 3,5, univers numai din trecut

- **4. Ora din zi / ziua săptămânii** (62 de încercări): nicio oră nu mișcă piața în medie cât costul (cel mult +15 pb brut, la 16 UTC, față de 21 pb). Primele trei pe dezvoltare sunt zile de weekend și vineri, LONG (t ≤ 1,36), toate negative pe evaluare; perioada finală are numai 3–4 zile din fiecare. Verdict: insuficient, niciun candidat.
- **5. Finanțare extremă** (12.480 de evenimente, finanțarea inclusă; 471 cu rate lipsă excluse): ambele sensuri împreună −4,2 / +7,0 / +12,4 pb pe cele trei perioade (|t| ≤ 0,42). Numai SHORT: −21 / +136 / +117; numai LONG: +42 / −84 / −63: semnele se inversează împreună, ca direcția pieței. Verdict: respins.

**Actualizare 06:43 RO:** toate cele 370 de oportunități ale versiunii 1 s-au încheiat (7 bare): net −256 pb, 31,9% pe plus; estimare pozitivă (46): −531 pb. Piața a dat înapoi o parte din urcare, deci cifra depinde puternic de momentul citirii: același episod unic, nu o medie.

## Ipotezele 6, 7 și 8 (23.12, 08:25 RO) — finanțarea inclusă, prag t 3,5

- **6. R07 pe bare de 4 h**: −156 pb pe dezvoltare (t −1,38), +82 pe evaluare, 7 zile în final. Semnul se schimbă; inversatul la fel. Insuficient, niciun candidat.
- **7. Perechi corelate** (1.140 de cazuri): convergență −31,9 / −8,0 / −7,5 pb, divergență −10,2 / −34,0 / −34,6 pb. Ambele pierd: mișcarea relativă e mai mică decât costul. Respins.
- **8. Impuls față de BTC, în zilele cu |BTC| ≥ 2%**: direct −18,2 / −29,0 / +14,9 pb, inversat −23,8 / −13,0 / −56,9 pb. Respins.

Bilanțul listei de 8: niciun candidat.

## Registrul, 08:22 RO

- **Versiunea 2 (umplere corectă la traversare), 114 mature din 3 bare:** intrare imediată +232,9 pb; limită, cu neumplutele la zero, +172,2 pb pe aceleași oportunități (26 neumplute). Aici limita a fost mai slabă: a ratat o parte din mișcările favorabile. Eșantion mic, un singur episod.
- **Versiunea 1, 370 mature:** −256,0 pb. Diferența de semn față de versiunea 2 vine din piață (urcare, apoi întoarcere), nu din reguli: intrarea imediată e identică. Grupele nu se adună într-o medie; rezultatul e dominat de direcția comună a semnalelor.
- **Estimarea pozitivă:** −531 pb (46, versiunea 1), +449 pb (10, versiunea 2): amplifică aceeași direcție, fără dovadă că prezice.
