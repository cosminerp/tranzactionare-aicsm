# Electric Wall TAI — scalping: raport final (TAI-SCALP-01)

20 decembrie 2026 · simulare, fără bani reali, fără ordine

## Verdict

**Pierdere după costuri** pentru scalpingul la 1 și 5 minute pe crypto.
**Avantaj nedovedit** pentru modelul pe oră și pentru Micro Nasdaq.

Din 650 de combinații (regulă × direcție × fel de execuție × scară) măsurate după reguli fixate dinainte, niciuna nu trece. Pe perioada pusă deoparte și deschisă o singură dată, cel mai bun rezultat are p = 0,072; pragul după corecția pentru încercări multiple e 0,00008.

Nicio concluzie de aici nu autorizează bani reali.

## Câți dolari au rămas și unde s-au pierdut

Contul de simulare: **10.000 $ → 9.257,71 $** (registrul contabil se închide la cent).

| Din ce e făcută pierderea de ~742 $ | USD |
|---|---|
| Tranzacțiile, înainte de comisioane (prețurile executate cuprind spreadul și alunecarea) | −421 |
| Comisioane la intrare | −96 |
| Comisioane la ieșire | −85 |
| Finanțare primită | +82 |
| Acoperirea cu Bitcoin: rezultat | −161 |
| Acoperirea cu Bitcoin: comisioane | −68 |

- **Cât au costat tranzacțiile:** comisioane 181 $ + execuție (spread și alunecare) ~247 $ + comisioanele acoperirii 68 $ ≈ **496 $, cam două treimi din pierdere.** Costul măsurat e ~24,7 pb dus-întors.
- **Direcția, fără niciun cost:** aproximativ −174 $ din tranzacții și −161 $ din acoperire. Deci nici fără costuri contul nu era pe plus.
- **Unde:** ieșirile pe stop −816 $; ieșirile la expirarea timpului +375 $; intervalul 06–12 UTC −275 $; pozițiile mediane de 27 $ fac ca 1 $ net să ceară o mișcare de ~377 pb.

## Cât explică simpla reducere a frecvenței

Înjumătățirea numărului de tranzacții ar fi economisit cam 210 $ în două săptămâni (jumătate din costul tranzacțiilor), dar nu schimbă semnul: direcția însăși a fost pe minus. Mai puține tranzacții înseamnă pierdere mai mică, nu câștig.

## Ce am măsurat

| Scară | Perioadă | LONG, net pe tranzacție | SHORT, net pe tranzacție |
|---|---|---|---|
| 1 minut | 6 zile de lucru | −20,9 pb (−2,09 $ la 1.000 $) | −20,9 pb (−2,09 $) |
| 1 minut | perioada pusă deoparte | −20,1 pb (−2,01 $) | −22,1 pb (−2,21 $) |
| 5 minute | perioada pusă deoparte | −8,3 pb | −30,2 pb |
| 1 oră | perioada pusă deoparte | −51,5 pb | +3,8 pb |
| Micro Nasdaq 5 min | perioada pusă deoparte | −1,2 pb | +2,1 pb |

- La 1 minut regulile mișcă brut între −3 și +6 pb; costul e 21 pb. Regula și regula pe dos pierd la fel.
- Ordinele limită economisesc 8,5 pb din comision și pierd 6–12 pb pentru că se execută mai ales când prețul vine împotrivă.
- Modelul care calculează direcția nimerește 52–54% la 1 minut; ar trebui 82% ca să acopere costul.
- Pe Micro Nasdaq prețul se mișcă la fel de mult, dar costul e ~1 pb (estimat) în loc de 21: diferența față de clipurile cu Nasdaq e costul pieței, nu regula. Nici acolo avantajul nu e dovedit.

## Registrul de predicții, primele rezultate reale (20.12, 08:08–09:00)

41 de predicții scrise înainte de rezultat, 12 ajunse la scadență: net −229 pb, adică −19 pb pe tranzacție. Toate fuseseră refuzate dinainte (costul nu era acoperit) — refuzul a fost corect. E puțin; registrul continuă.

## Ce probă ar schimba verdictul

1. **Cele mai clare 1% din prognozele modelului pe oră** (303 cazuri, 72,9% corecte, +91,6 pb net, aproape toate LONG). E o pistă văzută după rulare. Ar deveni dovadă dacă, anunțată dinainte, rămâne pe plus pe date noi: cel puțin 20 de zile, t ≥ 2, după cost +25%.
2. **Cotații la secundă.** Colectorul strânge din 20.12. După 2–3 săptămâni se pot măsura regulile de carte și flux și execuția reală a ordinelor limită.
3. **O piață cu cost de câțiva pb**, nu 21–25. La costul de acum, o regulă ar trebui să aducă peste 25 pb brut pe tranzacție; niciuna din cele 13 nu trece de 6.
4. **Registrul de predicții**: dacă o regulă sau o treaptă adună câteva sute de predicții cu net pozitiv după cost, devine candidat.

## Ce e făcut, pe trepte de dovadă

| Treaptă | Ce |
|---|---|
| Cod scris | `scalp_reguli` (13 reguli), `scalp_redare` (motor de redare, 4 feluri de execuție), `scalp_decizie` (LONG/SHORT/așteptare cu cifre), `scalp_registru` (predicții cu rezultate întârziate), `scalp_colector` (cotații la secundă), pagina „Scalping”, puntea care repară „Rețeaua vie” |
| Test local | 32 de teste noi trec în cele patru module (redare 12, reguli 7, decizie 6, registru 7), plus testele colectorului și ale paginilor |
| Date istorice | 554.588 de bare de 1 minut, 170.360 de bare de o oră, 40 de piețe; Micro Nasdaq public; 2 ani de poziționare Kraken |
| Rulare pe stație | studiile rulate numai-citire (55 s și 98 s); codul a trecut toate testele supraveghetorului; colectorul și registrul scriu |
| Rezultat economic | pierdere după costuri la 1–5 minute; nimic dovedit în rest |

## Ce a rămas nefăcut

- Lectura completă a 10 din cele 24 de cărți și cursuri (B02–B05, S02–S04, S08, S10, S11): am citit paginile-cheie, nu tot. Catalogul are 39 de reguli; 8 sunt în cod și măsurate (plus 5 din mandat și din clip), 6 sunt aplicate ca metodă, restul așteaptă cotații la secundă sau carte de ordine.
- Regulile de carte de ordine și flux: neevaluabile până strânge colectorul date.
- Corectarea nepotrivirii de cost (21 față de 16 pb când lipsește spreadul): găsită și fixată într-un test, necorectată.
- Rețelele neuronale rulează tot „în umbră”: prognoza lor nu intră în decizie.
- Costul Micro Nasdaq e estimat, neverificat la un broker.
- Ultima reparație a paginii „Rețeaua vie” se instalează după testele în curs.

## Unde sunt toate

GitHub `cosminerp/tranzactionare-aicsm`, ramura `audit/invatare`, dosarul `cercetare/scalp/`: `audit.md`, `experimente.csv` (E01–E12), `config.json`, `manifest.json`, `comparatie.csv` (7.100 de rânduri, cu tot ce a fost respins), `REPRODUCERE.md`, rapoartele sesiunilor 1–6 și cele două preînregistrări.
