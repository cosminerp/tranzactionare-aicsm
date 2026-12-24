# Mandatul de 30 h — starea laboratorului
T_start 23.12.2026 08:05:54 UTC = 10:05:54 RO. Sfârșit 24.12.2026 16:05 RO. Copie izolată, ramura `lab30h`; aplicația instalată neschimbată.
Decizia lui Cosmin (23.12 10:06): se publică pe GitHub mereu; instalarea se face la final.

- H01 făcut: instantaneu coerent 10:08 RO (quick_check ok); 263 de fișiere instalate identice cu 45dad28.
- H02 făcut: martor.json. 24 h: 58 închise, 44,8% pe plus, −46,38 USD. 72 h: 655, −610,07. 14 zile: 2.165 eligibile, −904,94. 24 + 48 = 72 pe ID-uri.
- H03 făcut în copie: 4/4 teste; pe ultima bară reală 140 autori, cu candidat 112 → 108 (4 aveau numai ctl-prev), 32 numai martori; interogare 4,5 ms.
- H04 făcut: test_h04_prima_cotatie.py; problema e reală (bucla de 20 s vede ultima cotație); corecția numai în laborator (jurnal_cotatii.py), P+V rămâne înghețat.
- H05 făcut: 149 legături exacte, 1.959 reconstruite, 266 absente, 0 din viitor.
- H06 făcut: 2.178 de episoade, brut refăcut din execuții cu diferență 0; mijloc −74,00, spread −377,97, alunecare −223,89, comisioane −385,98, finanțare +74,64 → −987,20 USD.
- H13 făcut: experiment_01.json înghețat înainte de orice scor.
- H14–H18 făcut: filtrul e **Respins** (rezultate/filtru_verdict.md); principala „insuficient” (77 de episoade).
- H07–H08 făcut: 200 de analiști definiți, 140 au emis, 140 folosiți (32 numai cu regula martor), 37 au schimbat o decizie în 24 h; 14 din 20 de birouri au decis. Lanț complet: o intrare și un refuz, în rezultate/organigrama.json.
- H09–H12 făcut în copie: pagina „Decizii și dovezi” (/api/decizii, /fisa, /relatii, /prognoze); proba în Chrome la 390/1366/1920 px fără erori; stările api vechi, oprit, vechi, oră în viitor, nule.
- H19 făcut: refuzul pe estimare negativă evită mai mult decât ratează numai pentru că reduce volumul; pe caz, acceptatele nu sunt mai bune decât refuzatele. La birouri: acceptate −47,2 pb din poziție (592), refuzate −35,1 (3.499), 1.232 necunoscute.
- H20 făcut: contributii.csv. R04 și R05 fără efect decizional observat; R09/R10 reduc pierderile (interval peste zero), restul nedemonstrat.
- H21 făcut: 1.375 de pierderi clasificate, 1.193 „direcție greșită”; reluarea lotului: 0 dubluri. R06, R03, R07: candidații stau sub martor în 14–17 din 17 zile.
- H22 făcut: laboratorul din bucla motorului ocupă 213 din 1.440 de minute; de la închiderea barei la decizie p95 ≈ 186 s.
- H25 făcut: registrul v3, 598 de perechi, limita +38,1 pb pe oportunitate, dar numai 14 momente → **Insuficient**.
- H26 făcut: stres.json. H27 făcut: al doilea calcul în numpy, 0 decizii diferite din 4.713.
- H29 făcut: poarta e închisă; 0 din 10 condiții îndeplinite (citit 23.12 10:35 RO).
- Cererea lui Cosmin din 23.12 10:26 (direcția calculată + M26 față de poziții): audit în rezultate/directie_audit.json și pagina „Prognoze și poziții”.
- În curs: H23–H24 (viteză + 30 min de sarcină), H28 (jurnalul de umbră).
- H23 făcut: 1 / 2 / 4 / 6 lucrători → 9.077 / 18.469 / 21.068 / 32.004 exemple pe secundă, rezultate identice în toate repetările.
- H24, prima probă (6 lucrători, 30 min): 9.169 de lucrări, 0 pierdute, 0 dublate, 12/12 reproduse după lucrător mort, scriere blocată și reluare. **Proba NU trece:** p99 al observatorului 1.226 ms față de 542 ms (+126%). Martorul de 10 min nu prindea schimbarea de oră, deci comparația nu e echilibrată; se reia cu 2 lucrători și ferestre egale de 60 min.
- H28 pornit: jurnal separat, 406 decizii scrise înainte de rezultat (38 acceptate, 368 refuzate), toate în așteptare. Cele 228 „replay” sunt pe date pe care modelul s-a antrenat parțial: nu sunt dovadă.
- Testele atinse de schimbări: toate trec (al doilea lot 33 din 33). H30: manifest.json, lab30h.patch, REVENIRE.md pregătite.
- H24, proba a doua (2 lucrători, 60 min martor + 60 min sarcină, fiecare cu o schimbare de oră): 9.761 de lucrări, 0 pierdute, 0 dublate, 12/12 reproduse; p99 496 → 730 ms (+47%). **Nu trece.** Decizie: încărcarea de laborator rămâne la 1 lucrător; nu se mai încearcă alte configurații. Configurația cu 1 lucrător nu a fost măsurată la prag.
- H28: 579 de decizii prospective, 174 mature în 3–4 momente: acceptate −12,9 pb (22), refuzate −62,1 pb (152). Prea puține momente pentru orice concluzie.
- H30: schița raportului în RAPORT.md.
- 23.12 18:43 RO: Cosmin a cerut instalarea imediată a ce a ieșit mai bun. Instalat 18:44: cele 11 fișiere din manifest (pagina „Decizii și dovezi”, prognoze față de poziții, reparația Academiei). NU se instalează: filtrul de refuz (respins), intrarea cu limită (insuficient). Regulile de intrare, limitele, PLAN_PV și poarta au rămas neschimbate. Teste în curs la supraveghetor (cod a9e66b6a6cf0).
- 23.12 19:59 RO: instalarea 1 (a9e66b6a6cf0) „merge bine”, toate testele trecute. Verificat pe aplicația pornită: relațiile 1,8 s, dar listele grele 26–36 s și comparația prognozelor peste 90 s (așteptau după motor; în afara lui 1,1 s). Reparat: proces separat (pariuai/citire_separata.py).
- 23.12 20:15 RO: instalarea 2: trendul săptămânal (steagul DIRECTIA_LENTA), graficul zilelor cu puține tranzacții, citirile în proces separat.
- H28, 23.12 20:16 RO: 936 de decizii prospective în 16 momente, 522 mature: acceptate +32,7 pb (38), refuzate −29,7 pb (484). Semnul e favorabil, dar sunt 38 de cazuri din câteva momente suprapuse; verdictul „Respins” nu se schimbă, urmărirea continuă.
- Înaintea ferestrei P+V (numai citire, 20:17 RO): T0 02:00 RO, amprenta modelului e807090e2ab6b43c neschimbată, steagul PLAN_PV prezent, rezumat scris la 20:17, 0 momente (corect înainte de T0); colectorul conectat, 195 de piețe, fără erori; ceasul corect. Instalarea 2 e în teste (be7cfb0d3515).
- 23.12 21:16 RO: instalarea 2 (be7cfb0d3515) „merge bine”, toate testele trecute. Pe aplicația pornită: listele 0,9–1,1 s (erau 26–36 s), prognozele 1,35 s (erau peste 90 s), relațiile 0,8 s. Trendul săptămânal așteaptă închiderea de la 02:00 RO.
- 24.12 00:28 RO: Cosmin nu vedea nimic nou; Trendul săptămânal era ascuns în „Decizii și dovezi”. Mutat pe prima pagină (cartonaș cu toate pozițiile) și în meniu. Instalarea 3, numai fișiere de afișare.
- De reparat la următoarea instalare (nu cât rulează testele): pe ferestre sub ~1280 px, tabelul .vtab din Ansamblu împinge pagina în lateral (1280 px la 1024).
- 24.12 01:31 RO: instalarea 3 (54898e42ea6a, commit 04e5aa1) „merge bine”.
- 24.12 02:22 RO: prima alegere a trendului săptămânal: 34 de poziții (3 LONG, 31 SHORT), expunere 60%. Calcul scris separat pe lumânări proaspete: aceleași 34, ponderi și trenduri identice; prețurile de intrare la cel mult 0,57% de deschiderea săptămânii.
