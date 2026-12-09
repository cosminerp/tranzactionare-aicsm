# Starea la pauză — 8 decembrie 2026, 17:45 (ora României)

Cerut de Cosmin: oprim sarcinile programate cât nu avem credite (~2 zile). Aplicația rămâne deschisă, în simulare, și învață singură. La reluare se colectează datele, se vede ce a mers bine și ce a mers rău, apoi se îmbunătățește.

## Ce e oprit
Cele 5 sarcini orare (AI :11, Știri :23, Radar :35, Contabilitate :47, Laborator :59) sunt dezactivate din 8.12 15:40 UTC. Nimic nu mai modifică codul. Rularea Radar pornită la 15:35 UTC poate încă încărca o schimbare; supraveghetorul o testează și revine singur dacă pică.

## Ce rulează mai departe (versiunea a56660e6724b, „merge bine” la 15:37 UTC)
- Simularea pe ~178 de piețe Kraken Futures, bare de 1 h, cu limitele lui Cosmin: 1% risc, stop zilnic 3%, stop total 10%, levier 3.
- Tranzacțiile de învățare (U1): minimum 5 pe zi, marcate „[învățare]” în `why`. Prima: NATGAS LONG, 8.12 13:34 UTC.
- Învățarea rapidă a ponderilor vocilor (U2), reantrenarea zilnică (~10:50 UTC) și strategia nouă zilnică în laborator.
- Pozițiile de studiu (316 închise la pauză) și experimentele D1–D10 și U3 în laborator.
- Știrile, reconcilierea contabilă la fiecare bară, testarea controalelor.

## Cifrele la pauză
- Contul principal: numerar 9.897,47 USD, 1 poziție deschisă (NATGAS LONG, învățare).
- Pozițiile de studiu, ultimele 6 h: 84 închise, medie -0,94%, 81 SHORT / 3 LONG. Înclinarea spre SHORT persistă.
- Pe 7–8.12, piața a urcat în 80% din pozițiile de studiu. Direcția corectă pe voce: trend 13%, relații 10%, maeștri 17%, ml 20%, revenire 20%; știri 78%, istoric 95%.
- Deficiență deschisă [CONT] C3: pierderea la stop poate depăși riscul declarat (NATGAS 1,44×, din spread și costuri).

## La reluare — ce colectăm întâi (o singură trecere, apoi pornim sarcinile)
1. `date\supraveghetor.json`: actualizările din pauză, de așteptat niciuna după rularea Radar de la 15:35 UTC; repornirile; erorile.
   - [RADAR] 16:03 UTC: și rularea Radar pornită la 14:35 UTC (înainte de pauză) s-a încărcat la 16:00 UTC, odată cu cea de la 15:35 (detaliul pieței: `radar_piata.py`, `test_radar_04.py`; doar afișare, nu schimbă tranzacțiile). Sunt două detectări de cod la ~16:00 UTC, ambele de așteptat.
   - [RADAR] 16:28 UTC: încărcarea comună de la 16:00 (df3a8cf8fcb6: [AI] mărimea include costul execuției, `risk.py`/`engine.py`; [RADAR] rularea 4 și rularea 5) a fost respinsă la 16:07:41 din cauza `test_radar_05` (lipsă `httpx` pe Windows). Reparată și reîncărcată la 16:09; versiunea finală c5234ed8b843 a fost instalată la 16:26:25, cu toate testele trecute. Deci la reluare intră în bilanț și schimbarea [AI] la mărimea pozițiilor (de la 16:18 UTC).
2. Contul principal: tranzacții „[învățare]” față de cele peste prag (număr, câștig, net în pb, LONG/SHORT, motiv de ieșire, pierderea la stop față de riscul declarat).
3. Învățarea rapidă (U2): cum s-au mutat ponderile vocilor pe zile și dacă direcția corectă pe 24 h a crescut.
4. Pozițiile de studiu pe zile: înclinarea SHORT/LONG și dacă s-a corectat după schimbarea ponderilor.
5. Laboratorul: clasamentul pe net la număr comparabil de tranzacții; D2–D5, D10 și variantele U3 față de control și față de aleator.
6. Știrile: câte pe oră, câte piețe acoperite, ce a mișcat piața la mișcările mari (U6, încă nebifat).
   - [ȘTIRI] 16:40 UTC: rularea pornită la 15:23 UTC (înainte de pauză) a terminat U6 „Ce a mișcat piața” (`stiri_miscari.py`, `/api/miscari`, secțiunea din panou; toate cele 51 de suite trec), dar **nu l-a încărcat** din cauza pauzei. Pachetul e în `stiri_gata\rularea10\` (`aplica.py` îl pune peste versiunea de atunci). Cifra pe copia de la 15:21 UTC, 72 h: 175 de mișcări mari, 48% piața comună (BTC × β), 37% fără nicio știre, 10% știre, 5% doar comentarii. Detalii: JURNAL_STIRI.md, rularea 10.
7. Contabilitatea: reconcilierea pe toată pauza (abatere ≤ 0,01 USD) și controalele.
8. Puncte rămase în PLAN_CERCETARE.md: U5, U6, U7 (poarta statistică), U8 (tranzacțiile „în minte” la scară), P0.2, P0.4, P0.6 și P2.
