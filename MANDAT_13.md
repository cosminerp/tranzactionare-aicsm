# Mandatul 13 — audit economic și probă prospectivă automată (11.12.2026)

Bază: commit 9ea5cdf. Totul în simulare; modul, limitele lui Cosmin și seiful nu au fost atinse. Datele: numai citire
(jurnal_contabil și executii rămân append-only). Cerința de 90 de zile și 620 de tranzacții înaintea oricărei evaluări pentru
bani reali rămâne; trecerea la bani reali e decizia explicită a proprietarului.

## Prima concluzie (date reale ale stației, 11.12 18:11, raport `astazi-1`)

> În ultimele 24 h capitalul a variat cu −95,43 USD. Primele trei contribuții au fost IOTX −40,91 USD, BRENTOIL −31,44 USD,
> RAY −29,71 USD. Față de moneda cu același risc am obținut −32,97 USD (percentila 35,9 din 1.000 de semințe). Datele acoperă
> 5 zile independente de tranzacționare (din 4,8 calendaristice observate; autocorelația zilnică −0,79) și verdictul prospectiv
> este „în evaluare: 0 zile prospective din 14”.

Zilele: 5 zile cu închideri din 4,8 zile calendaristice. Autocorelația netului zilnic (−0,79 pe 5 puncte) NU e folosită ca să
umfle eșantionul: zilele efective = 5. Verdictul e nematur; următoarea evaluare automată e zilnică (examenul zilnic + raportul
orar). Criteriul care îl poate schimba: cel puțin 14 zile fără etichete suprapuse și limita de jos a intervalului de încredere 95%
(bootstrap pe zile) peste 0 pb după costuri.

## §1 Reconcilierea (`pariuai/raport_astazi.py`, `/api/astazi`, secțiunea „Astăzi” de pe Start)

Două surse independente: A = instantaneele de capital ale motorului (`equity`, la minut, prețuri live); B = registrul
(`jurnal_contabil`, numerarul) + evaluarea pozițiilor deschise la capete (reconstituite din `executii` și `acoperire`, marcate la
`inregistrari.mark` ≤ capăt, altfel închiderea orară; sursa și vechimea fiecărui preț se publică).

| Fereastră | B (registru) | A (motor) | A − B | realizat | comisioane | finanțare | acoperire | Δ poziții deschise |
|---|---|---|---|---|---|---|---|---|
| Azi (00:00–18:11) | −106,91 | −100,25 | +6,66 | −118,43 | −18,01 | +17,05 | −15,95 | +28,42 |
| 24 h | −95,43 | −88,55 | +6,88 | −67,38 | −22,59 | +24,06 | −23,03 | −6,49 |
| 7 zile (de la start) | −360,92 | — | — | −275,64 | −77,95 | +79,39 | −119,07 | +32,35 |
| De la build (17:55) | +0,13 | −3,90 | −4,03 | 0 | 0 | +0,13 | 0 | 0 |

Restul descompunerii (suma componentelor − diferența B) = 0,00 USD în toate ferestrele. Componentele sunt sume exacte din
registru (6 zecimale), rotunjite la cent numai la afișare. Abaterea A − B (câțiva dolari) vine din momentul instantaneului
(minut) și din prețul live față de marcajul orar pe pozițiile deschise; e publicată, nu ascunsă. Spreadul și alunecarea
(24 h: 42,79 USD; 7 zile: 106,44 USD) sunt deja în prețurile de execuție: informative, nu se scad a doua oară. Multiplicatorul:
comision / (preț × cantitate × 0,05%) = 1,0 pe toate cele 66 de intrări ⇒ contracte liniare în USD. Fără prețuri lipsă
(nimic provizoriu). Fluxuri externe: numai capitalul inițial 10.000 USD.

IOTX / NATGAS / ZIG separat: 24 h −40,91 / 0 / 0; 7 zile −24,35 / −0,55 / 0.

Conturi (24 h): exercițiile de învățare 23 închise, 52,2% câștigătoare, câștig mediu +11,51, pierdere medie −17,78, PF 0,71,
net −57,46 USD (−23,8 pb), cele mai mari 5 pierderi = 63% din pierderi; risc inițial mediu 22,6 USD (0,23% din capital).
Ordine normale în lot (7 zile): 5 închise, net −105,72, PF 0,34. Acoperirea BTC: −23,03 USD în 24 h, −119,07 USD în 7 zile —
cea mai mare sursă de pierdere după realizat. Firma virtuală (pm_*) și umbrele m11 au conturi separate în raport.

Lotul istoric: 68 de închideri cu net complet −273,85 USD (definiția nouă; vechiul −271 era `trades.pnl`, care scade numai
comisionul de ieșire).

## Moneda (aceleași intrări, durată, costuri; numai direcția aleatoare; 1.000 de semințe, sămânța 20261212)

| Fereastră | Sistem | Mereu long | Media monedei | p5 / p95 | Percentila sistemului |
|---|---|---|---|---|---|
| Azi | −118,56 | −142,11 | −17,69 | −137,8 / +96,0 | 7,6 |
| 24 h | −57,46 | −180,23 | −24,49 | −158,7 / +119,8 | 35,9 |
| 7 zile | −273,85 | +64,52 | −81,50 | −388,8 / +216,0 | 14,4 |

Martorul selecției (7 zile, h = 6): piața aleasă −24,0 pb față de −41,4 pb pentru o piață eligibilă aleatoare din aceeași oră,
aceeași direcție (percentila 75,8). Deci alegerea pieței nu e mai rea decât întâmplarea, dar direcția a fost sub monedă.

## §2 Examenul economic reparat (`examen-zilnic-2`, `pariuai/net_complet.py`)

- Bugul `acopera_costul`: verdictul se ia acum pe netul acelorași observații. Testul de regresie (250 LONG corecte, brut 10 pb,
  cost 1 pb pe 150 și 100 pb pe 100) dă net −30,6 pb și False; v1 spunea True. Cost necunoscut ⇒ „incomplet”.
- Medie pe semnal, ponderată cu expunerea și verdict statistic, separat. Quintile stabile la permutare.
- Contrafactualul: pe ID-ul intrării, la primul preț executabil, aceeași populație matură; perechi incluse / lipsă / nemature publicate.
- Net complet = brut + comision intrare + comision ieșire (pe noționalul de ieșire) + finanțare pe durată. Tabelul de perechi folosește
  aceeași definiție pe ambele laturi.
- Rapoartele vechi rămân în `exz_arhiva` cu versiunea formulei.
- Oglinda D: nicio execuție înaintea intrării, gap peste stop executat la prețul disponibil, fără dublare la reluare, motivul fiecărei
  intrări omise în `m11_omise`.

## §3 Valoarea fiecărui creier (`pariuai/valoare_creiere.py`) — date reale, fără etichete suprapuse

h = 24 (965 de observații independente, 5 zile): numai „știri” are netul pozitiv urmând vocea, +32,4 pb, dar IC95 pe zile
[−8,3; +68,7] include 0. Toate celelalte voci sunt negative după costuri. h = 6: ansamblul egal −36,2 pb, IC95 [−58,8; −13,6] —
sigur sub cost.

Corelația erorilor: „revenire” și „ml” greșesc identic (1,00) — sunt practic același vot; „maestri” 0,86–0,91 cu ele; „trend” și
„relații” 0,81–0,93. Ansamblul are de fapt mai puține voci independente decât pare.

Kronos nu e înregistrat în fotografia deciziei (`lab_scenarii_decizie`), deci nu intră încă în comparația pe aceleași oportunități.

## §4 Experimentele cu o singură schimbare (oglinzi în umbră)

Șase oglinzi primesc aceeași intrare: D_6h_s1 (cea mai apropiată de real), D_6h_s2, D_24h_s1, D_invatare_24h (24 h × stop dublu),
plus stopul dublu la RISC egal (mărimea înjumătățită) la 6 h și 24 h. Raportul publică pentru fiecare: real vs oglindă (net complet),
pierderea maximă, capitalul ocupat (USD × ore).

Plafonul expunerii brute, verificat la fiecare creștere (motorul): 66 de creșteri, maxim 1,155 × capitalul față de levier_global 3 —
respectat. Firma virtuală: firma:candidat maxim 120%; firma:regula-simpla maxim 149,9% cu 2 marcaje peste toleranța de 125% —
verific dacă au fost creșteri sau numai împingere de preț.

## §5 Învățarea după sesiune

Totul rulează din pasul periodic al aplicației (fără sesiunea Claude): examenul zilnic, raportul orar „Astăzi” (arhivat pe
versiune în `rap_astazi`, cu creierele la 6 h și 24 h), oglinzile. Purjarea etichetelor suprapuse și bootstrapul pe blocuri de zile
sunt în `valoare_creiere`. Reluarea după repornire: cheia (oră × versiune) — testată pe fișier real.

## Teste noi

test_exz_02 (14), test_m13_oglinda (9), test_m13_astazi (18), test_m13_creiere (6); test_exz_01 și test_comparatie_m11 adaptate.
