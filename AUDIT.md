# Pariu AI — audit v1.2 (6 decembrie 2026)

Fiecare problemă de mai jos are un test automat în `tests/test_audit.py` (19 verificări) și `tests/test_simulare.py`.
Rulare: `.venv\Scripts\python.exe tests\test_audit.py`

## Probleme găsite și reparate

| # | Zona | Problema | Ce se întâmpla | Reparat |
|---|------|----------|----------------|---------|
| 1 | Bani reali | Capitalul era citit ca „USD depus” | Fără profitul/pierderea pozițiilor deschise, stopurile -3% și -10% ar fi fost calculate greșit | Se citește valoarea portofoliului (portfolioValue) |
| 2 | Bani reali | Stopul de pe bursă nu era verificat | O poziție putea rămâne fără protecție dacă stopul era respins | Stopul se verifică pe bursă după ID; dacă lipsește, poziția se închide imediat |
| 3 | Bani reali | Mutarea stopului: întâi anulare, apoi stop nou | Câteva sute de milisecunde fără protecție; mutare la fiecare 2 s | Întâi stopul nou, apoi anularea celui vechi; cel mult o dată pe minut |
| 4 | Bani reali | Ordine fără ID propriu | Un răspuns pierdut nu putea fi verificat | Fiecare ordin are cliOrdId |
| 5 | Bani reali | Fără verificare la pornire | Putea deschide poziții fără să știe ce e deja pe Kraken | Intrările sunt blocate până la verificarea pozițiilor; pozițiile deschise manual contează la risc |
| 6 | Bani reali | Stopul urmăritor mergea doar în simulare | Simularea nu reflecta modul real | Același comportament în ambele moduri |
| 7 | Știri | Știrea importantă ajungea în decizie abia la bara următoare | Reacția „imediată” la știri nu funcționa | Decizia de acum vede știrile de până acum; istoricul tot nu vede viitorul (test dedicat) |
| 8 | Știri | „one”, „gas”, „sun” confundate cu monede | Semnale false pe monede mici | Simbolurile se caută doar cu MAJUSCULE exacte, cu listă de excepții |
| 9 | Știri | Același titlu în zile diferite = un singur eveniment | „Bitcoin price today” din fiecare zi se pierdea | Evenimentul include ziua |
| 10 | Știri | Calcul lent | Cu arhiva GDELT, antrenarea ar fi durat zeci de minute | Vectorizat: 50.000 de știri pe 740.000 de bare în ~1 s |
| 11 | Știri | Arhiva trimisă la Claude | Cost inutil | Claude citește doar fluxul live; arhiva folosește lexiconul |
| 12 | Date | Bara orei întârzia la Kraken | Aplicația ar fi cerut 370 de piețe la fiecare 2 secunde | Reîncercare la 30 s |
| 13 | Simulare | O decizie forțată de știre în aceeași bară | Predicții dublate (învățare distorsionată) și funding plătit de 2 ori | O singură înregistrare pe bară |
| 14 | Simulare | Stopul se executa exact la nivelul lui chiar dacă prețul sărea peste | Simularea era prea optimistă | Execuție la prețul mai prost dintre stop și piață |
| 15 | Risc | Riscul tuturor pozițiilor deschise nu era legat de stopul zilnic | Mai multe stopuri atinse odată puteau depăși -3% | Riscul total ≤ ce a mai rămas până la -3%; la multe oportunități bugetul se împarte (mai multe poziții, mai mici) |
| 16 | Risc | Plafonul pentru poziții corelate nu limita nimic | Plafonul era egal cu bugetul zilei | Un grup corelat: maxim jumătate din bugetul zilei |
| 17 | Risc | Riscul înregistrat era cel teoretic | După plafonul de levier, riscul real era mai mic | Se înregistrează riscul real până la stop |
| 18 | Stare | Fișierul cu maximul contului se scria direct | O pană de curent putea șterge maximul (de el depinde stopul total) | Scriere atomică |
| 19 | Kronos | Rula în timpul deciziei | Pe procesor ar fi blocat robotul minute întregi | Rulează în fundal; decizia folosește ultimul rezultat |
| 20 | 15 ani | Weekendurile crypto stricau indicatorii acțiunilor | Multe zile de acțiuni fără indicatori | Fiecare piață pe propriile zile de bursă |
| 21 | 15 ani | Modelul nu se salva | Reantrenare la fiecare pornire | Salvat; reantrenare săptămânală |
| 22 | Creier | Versiunea afișată era a ultimului model, nu a celui care tranzacționează | Confuzie în panou | Se afișează campionul |
| 23 | Interfață | Valori lipsă (NaN) puteau bloca panoul | Panoul înceta să se actualizeze | Curățare înainte de trimitere |
| 24 | Instalare | Orice versiune de Python | Unele componente nu au versiuni pentru Python foarte nou | Python 3.12 fixat; reinstalare automată la schimbarea componentelor |

## Adăugat

- **Pâlnia deciziei** în panou: câte piețe au fost analizate, câte au trecut de prag, de consens, de costuri, câte s-au deschis și de ce au fost refuzate celelalte.
- **Testul pe date nevăzute**: curba de randament după costuri pentru fiecare voce, la fiecare reantrenare.
- Istoric orar mai lung la prima pornire: 6 luni (înainte: 83 de zile).

## Ce nu se poate verifica din mediul de dezvoltare

- Conexiunea reală la Kraken, Yahoo, FRED și GDELT (rețeaua mediului de test e închisă). Toate căile au teste pe date sintetice și pe o bursă simulată.
- Documentația Kraken nu precizează dacă ora unei lumânări e începutul sau sfârșitul ei. Aplicația presupune începutul (cum folosește graficul Kraken). Dacă e invers, efectul e o întârziere de o oră, fără informații din viitor.
- Ce piețe sunt disponibile prin API pentru un cont retail din România se vede abia cu contul tău.

# v1.3 — „AI, nu reguli” (6 decembrie 2026, seara)

- **Regulile fixe de trend și revenire au fost scoase din decizie.** În locul lor sunt 5 experți învățați (LightGBM): trend, revenire, relații între piețe, știri și modelul complet. Fiecare e testat separat pe date nevăzute, inclusiv cu costuri duble, și calibrat (un expert supra-încrezător e adus la probabilitățile reale).
- **Harta relațiilor** (ideea din Radar BVB): AI-ul descoperă singur ce piață se mișcă înaintea alteia, din cele 30 de zile anterioare fiecărei zile (fără viitor). Păstrează doar legăturile mult peste nivelul întâmplării.
- **Regimul pieței** e descoperit de un model de grupare (Gaussian Mixture), nu din praguri. Ponderile vocilor se învață separat pentru fiecare regim.
- **Ponderile vocilor**: scor Brier cu memorie de 30 de zile, maxim 5 puncte procentuale pe actualizare, 10% împărțit egal (după mandatul ChatGPT).
- **Al doilea creier (meta-labeling)** învață din propriile decizii când are primul creier dreptate și cât de mare să fie poziția. Se activează doar dacă îmbunătățește rezultatul pe date nevăzute.
- **Detector Page-Hinkley**: observă când predicțiile încep să greșească constant, reduce riscul și cere reînvățare.
- **Situație nemaivăzută**: dacă piața iese din tiparele de la antrenare, riscul scade la jumătate.
- **Rata de finanțare (funding)**: istoric de 200 de zile + live, intră în învățare.
- **Înregistrarea pieței** în fiecare oră (spread, funding, interes deschis).
- **Bugetul API** cu 30% rezervat pentru ieșiri și stopuri; fiecare ordin e scris în jurnal înainte de trimitere.
- **Pilot pe bani reali**: primele 30 de zile, risc maxim 0,25% pe tranzacție. La -9% din maxim: fără poziții noi.
- **Test de stres** în panou: cât s-ar pierde dacă BTC scade brusc cu 15% sau Nasdaq cu 7%.
- **Notificări pe telefon** prin aplicația gratuită ntfy.
- Reparat la verificare: pornirea completă folosea un nume vechi al modelului (acum există test de pornire cap-coadă); panoul nu se afișa din cauza unei variabile duplicate (acum erorile de afișare sunt vizibile în antet).

Teste: `tests/test_ai.py` (9), `tests/test_audit.py` (20), `tests/test_simulare.py` (complet + 15 ani).
Corespondența cu mandatul ChatGPT, punct cu punct: `MANDAT_CHATGPT.md`.

# v1.4 — viteză (6 decembrie 2026, seara)

- **Prețuri în flux continuu (WebSocket Kraken)** pentru toate piețele, cu reconectare automată. Dacă fluxul cade, aplicația trece singură pe citirea clasică (REST). Antetul arată sursa prețurilor.
- **Reacție rapidă la știri importante**: doar piața afectată (sau toate, la știri macro) e recalculată imediat, fără a aștepta bara următoare (în test: sub 200 ms).

# v1.5 — „Maeștrii traderi” (6 decembrie 2026, noaptea)

- **Al șaselea expert învățat: Maeștrii traderi.** Metodele documentate ale marilor traderi devin trăsături, nu reguli: trend pe 1–30 de zile raportat la volatilitate (AQR), canalele Turtles de 20/55 de bare, media de 200 (Paul Tudor Jones), momentum relativ între piețe, carry/funding (BIS), lichiditatea Fed/credit/dolar/VIX (Druckenmiller). Detalii și surse: `MAESTRI.md`.
- **Studiul de 15 ani** primește aceleași metode pe zile (canale 20/55 de zile, momentum 3 și 12 luni, locul între piețe).
- **Piramidare** (Turtles, Livermore): o singură adăugare la o poziție câștigătoare deja blocată pe zero pierdere, doar dacă AI-ul încă o susține, risc ≤ 1%. Niciodată la pierderi. Pe bani reali, stopul de pe bursă e refăcut pentru toată cantitatea; dacă nu se confirmă, adăugarea se anulează pe loc. Buton de oprire în setări.
- **Bugetul de risc mai corect**: o poziție blocată pe zero pierdere nu mai consumă din bugetul zilei, deci rămâne loc pentru oportunități noi.
- **Siguranță la actualizare**: creierul și memoria de 15 ani salvate de o versiune cu alte trăsături se reînvață, nu se folosesc greșit; jurnalul celui de-al doilea creier primește coloana nouă fără să piardă istoricul.

Teste: `tests/test_audit.py` (29), `tests/test_ai.py` (9), `tests/test_simulare.py` (complet + 15 ani).

# v1.6 — verificare pe datele reale (7 decembrie 2026, noaptea)

Verificare făcută pe aplicația pornită pe calculatorul tău (memoria din `date\`: 768.000 de lumânări, 1.071 de știri, primele 5 poziții simulate). Decizia de la 22:42 a fost reprodusă exact (aceleași semnale: SPX -0,40, COINX -0,37, NVDAX -0,37, CRCLX -0,35), apoi refăcută cu versiunea reparată.

## Probleme găsite și reparate

| # | Zona | Problema | Ce se întâmpla | Reparat |
|---|------|----------|----------------|---------|
| 25 | Știri | La prima antrenare existau știri doar din ultimele 4 zile (71 de titluri RSS, 2–6 decembrie); arhiva GDELT a venit după. Expertul „știri” a învățat „există știri = suntem în zilele de prăbușire (BTC 59.000 → 43.000)”, nu ce spun știrile (importanța tonului știrii în model: 0%) | Vocea „știri” = -1,00 pe toate cele 178 de piețe, din cauza a două titluri macro NEUTRE. Toate cele 5 poziții (SHORT) au fost deschise doar din cauza ei: fără ea, semnalul maxim era 0,24, sub pragul de 0,35 | Numărul de știri nu mai e intrare în niciun model; expertul știri învață și vorbește doar pe barele cu știri, cere minim 2.000 de bare pe 30 de zile (altfel tace), iar vocea lui arată doar abaterea față de media perioadelor cu știri. Modelul complet și estimarea mărimii folosesc doar trăsături de preț |
| 26 | Știri | Ora din RSS era citită ca oră locală (`time.mktime`) | Pe un calculator din România, știrile apăreau cu 2 ore mai devreme decât publicarea: în istoric, AI-ul „știa” știrea înainte să existe | Ora citită în UTC; cele 71 de știri RSS deja salvate sunt corectate automat o singură dată la pornire |
| 27 | Știri | Tonul și categoria căutau începutul cuvântului | „bank” era citit ca „ban” (negativ), „mission” ca „miss”, „steps” ca „EPS” (rezultate financiare, importanță 0,9), „chemical” ca „MiCA” | Potrivire pe cuvinte întregi, cu formele lor (falls, dropped, banned); „Fed cuts rates” nu mai e negativ |
| 28 | Piețe | SPX de pe Kraken (moneda SPX6900, 0,25 USD) era clasificat ca indicele S&P 500 | Comparat cu acțiunile în loc de BTC, iar titlurile „SPX” despre S&P 500 îi erau atribuite | SPX e crypto; „SPX” din titluri nu mai e atribuit monedei (doar „SPX6900”) |
| 29 | 15 ani | Studiul pe 15 ani (AUC 0,502 = monedă aruncată) dădea semnale necalibrate (BCH -0,78) și primea cea mai mare pondere (0,19 față de 0,115) | O voce fără nicio putere de predicție a contat cel mai mult (a cincea poziție, BCH) | Calibrat pe anii nevăzuți (acum semnale între -0,14 și +0,14); pornește cu aceeași pondere ca ceilalți; avansul oricărui expert e proporțional cu încrederea „nu e noroc” |
| 30 | Macro | Descărcarea de la Fed (FRED) a eșuat în tăcere: tabelul macro avea 0 rânduri | Trăsăturile Druckenmiller (VIX, dolar, dobânzi) și regula „risc redus când tensiunea e în top 10% din 15 ani” nu funcționau deloc | Eșecul apare în jurnal; VIX, dobânda la 10 ani și dolarul se iau din Yahoo (o serie nu amestecă sursele). Stresul pieței acum: 79% (sub pragul de 90%) |
| 31 | Învățare | Scorul Brier trata semnalul -1 ca certitudine (probabilitate 0%), deși înseamnă 30% | Ponderile săreau mult la fiecare rezultat al unei voci extreme | Se folosește probabilitatea reală a vocii |
| 32 | Decizie | O voce care tăcea pe o piață era numărată ca vot neutru | Semnalele erau diluate diferit de la o piață la alta | Media se face doar pe vocile care au ceva de spus pe piața respectivă |
| 33 | Bani reali | CITESTE-MA promitea că un model intră în funcțiune doar după testul „nu e noroc”, dar pe bani reali risca oricum (doar la jumătate) | Bani reali cu un model fără avantaj dovedit | Pe bani reali: fără poziții noi până când AI-ul trece testul. În simulare continuă să tranzacționeze și să învețe |

## Rezultat pe datele tale, cu versiunea reparată

- Creier v2 reantrenat pe aceleași 6 luni: niciun expert nu are avantaj dovedit după costuri (încredere „nu e noroc” maximum 7%; cu costuri duble, toți negativi).
- La bara de la 22:42: semnal maxim 0,15 (prag 0,35) — **zero poziții**, în loc de 4 SHORT. La 23:00: 0,12 — zero (în loc de BCH SHORT).
- Concluzie: AI-ul nu vede deocamdată nimic care să merite riscul. Corect este să stea deoparte și să învețe în simulare până trece testul.

Teste noi: `tests/test_v16.py` (11). Toate cele vechi trec: `test_ai.py` (9), `test_audit.py` (29), `test_simulare.py` (complet + 15 ani).

# v1.7 — de unde a venit pierderea și ce o îmbunătățește (7 decembrie 2026)

## Pierderea din noaptea de 6–7 decembrie (simulare)

- Contul a urcat de la 10.000 la **10.141 USD** (ora 03:07), apoi a coborât la **9.948 USD** (08:58).
- Toate cele 5 poziții au fost întâi pe câștig: SPX +1,1%, COINX +2,1%, CRCLX +2,0%, BCH +2,5%, NVDAX +4,1% (mișcarea așteptată era 0,8–1,1%).
- Protecția profitului pornea abia după un câștig egal cu distanța stopului (2,4–4,5%). Doar NVDAX a ajuns acolo; restul au dat câștigul înapoi.
- SPX (moneda SPX6900, spread 0,44%) a atins stopul la 07:17: **-55,79 USD** (riscul planificat era 50; diferența = spread și alunecare la stop).
- Toate 5 erau SHORT, din aceeași cauză (eroarea de la știri, reparată în v1.6): de fapt un singur pariu pe direcția pieței. Când piața a revenit după ora 05:00, au pierdut toate odată.

## Testul pe istoric (date nevăzute de AI la antrenare)

Simulare bară cu bară pe toate cele 178 de piețe, cu regulile aplicației (risc 0,5%/tranzacție, levier 2x, max. 25 de poziții, stop zilnic -3%, oprire la -9%/-10%) și costuri reale (comision, alunecare, spread, finanțare). Două perioade: **22 iul – 6 sep** (BTC +21%) și **6 sep – 6 dec** (BTC -42%).

| Variantă | Iul–sep | Sep–dec | Tranzacții | Scădere max. (sep–dec) |
|---|---|---|---|---|
| Regulile de până acum (ieșire la 12 bare) | -8,6% | +12,0% | 184 + 308 = 492 | 9,4% |
| Protecție mai devreme a profitului | — | +1% … +6,6% | mai multe | 7–10% |
| Profit fix la 2–3× mișcarea așteptată | — | ~0% | mai multe | 7,5–9,5% |
| Ținere 24 de bare | -7,7% | +25,0% | 158 + 304 | 9,7% |
| **Ținere 24 de bare + acoperire cu BTC (ales)** | **-9,0%** | **+30,5%** | **185 + 407 = 592** | **3,4%** |

Pe toată perioada (4,5 luni): **+2,4% → +18,8%**, cu **20% mai multe tranzacții**.

Ce arată testul:
- Câștigul AI-ului vine din **alegerea monedelor față de BTC** (sep–dec: +1,30% pe tranzacție peste piață, foarte sigur statistic), nu din direcția pieței (în medie zero sau negativă). Acoperirea păstrează partea bună și o scoate pe cea care doar adaugă risc.
- Protejarea mai devreme a profitului, deși ar fi salvat o parte din câștigul de azi-noapte, **scade** rezultatul pe 3 luni: câștigătorii trebuie lăsați să meargă. Regula rămâne neschimbată.
- În iul–sep (piață pe creștere), AI-ul a mers SHORT aproape peste tot și a pierdut, cu sau fără acoperire. Asta rămâne de rezolvat în învățare (vezi mai jos); acoperirea nu înrăutățește perioada (-8,6% → -9,0%).

## Ce s-a schimbat

| # | Ce | Detalii |
|---|----|---------|
| 34 | Acoperire cu BTC (simulare) | Pozițiile crypto au o poziție opusă pe BTC, dimensionată după legătura fiecărei monede cu BTC (beta pe 600 de ore, între 0,3 și 2). Se reechilibrează doar la o abatere de peste 25%. Acțiunile tokenizate nu se acoperă (SPYX are prea puțină lichiditate pe Kraken). Buton în Setări. Pe bani reali nu e încă activă (are nevoie de stop pe bursă și reconciliere proprie). |
| 35 | Ținere până la 24 de bare | Setarea `tinere_max_bare` (implicit 24, între 6 și 72). Înainte: 12. |
| 36 | Spread real în simulare | Cumpărare la ask, vânzare la bid (jumătate de spread la fiecare capăt), ca rezultatele simulării să fie cele de pe bani reali. |
| 37 | Anunț la oprirea de la -9% | Robotul se oprea în tăcere din a deschide poziții și rămânea așa până la rearmare. Acum te anunță o dată, pe telefon. |
| 38 | Robustete pandas 3 | Filtrul de costuri cădea cu pandas 3 + pyarrow când nu era nicio piață candidată. |

Teste noi: `tests/test_v17.py` (11). Toate celelalte trec.

# v1.8 — învață continuu, crește zilnic, se actualizează singură (7 decembrie 2026)

## Ce face acum, fără să aștepte după nimeni

| Ce | Cum |
|----|-----|
| **Poziții de studiu** | Pe fiecare piață unde AI-ul are o părere (\|semnal\| ≥ 0,05), o poziție virtuală, fără bani și fără limită de risc, cu regulile reale de ieșire (stop, urmărire, 24 h) și costuri reale. Sute pe zi, salvate cu tot ce știa AI-ul la intrare (`studiu_pozitii`). În panou: câștigul mediu pe tăria semnalului. |
| **O strategie nouă pe zi** | Laboratorul ține fiecare strategie ca un cont virtual separat de 10.000 USD, cu aceleași reguli de risc. „Producție” urmează exact setările aplicației. 20 de idei la început (prag, ținere, stop, urmărire, acoperire, consens, Turtles, Livermore...), apoi variante generate singur în jurul celor mai bune. Maximum 60 active; cele slabe și vechi de peste 60 de zile se retrag. |
| **Promovare automată** | O strategie care bate producția minim 30 de zile, cu minim 100 de tranzacții, cu t ≥ 2,5 pe diferența zilnică și fără scădere mai mare, devine noile setări. Se schimbă doar parametrii de strategie (prag, consens, costuri, ținere, stop, urmărire, acoperire) — niciodată riscul pe tranzacție, stopul zilnic, stopul total sau levierul tău. Vechea producție rămâne în studiu. Te anunță pe telefon. |
| **O piață nouă de studiu pe zi** | S&P 500, Nasdaq, VIX, dolar, aur, petrol, dobânzi, EUR/USD, Nikkei, DAX, Nvidia, MSTR... (30), apoi monedele de pe Kraken spot care nu există pe Futures, după volum. Urmărite oră de oră. Intră în harta relațiilor ca posibili lideri: AI-ul descoperă singur dacă, de exemplu, aurul se mișcă înaintea unei monede. O bară de studiu intră în calcul abia după ce s-a închis (fără viitor). |
| **Un loc de poziție în plus pe zi** | Numărul maxim de poziții crește cu 1 în fiecare zi, până la 200. Bugetul zilnic de risc (-3%) rămâne același: mai multe poziții înseamnă poziții mai mici, nu risc mai mare. |
| **Piețe noi pe Kraken** | Lista de piețe se reîncarcă zilnic: o piață nou listată intră singură. |
| **Supraveghetor** | `Porneste.bat` pornește acum un supraveghetor care ține aplicația pornită (o repornește dacă se oprește) și aplică singur actualizările: când se schimbă codul, rulează toate testele; dacă trec, repornește aplicația pe codul nou și o urmărește 10 minute; dacă testele pică, aplicația nu pornește sau cade, revine automat la versiunea bună și te anunță. Ultimele 5 versiuni bune sunt în `.versiuni`. |

Verificat: 17 teste noi (`tests/test_v18.py`) + toate cele vechi. Supraveghetorul a fost încercat cap-coadă: o actualizare bună a fost testată și instalată în 2,5 minute; una stricată (eroare de sintaxă) a fost respinsă într-o secundă, iar aplicația a rămas pornită pe versiunea bună.

# v1.9 — panoul nou, ca la Radar BVB (7 decembrie 2026, seara)

Cerut de Cosmin: graficul capitalului pe ore și pe zile, de ce nu tranzacționează, fiecare piață legată de știri și indicatori, cu beculețe roșii/verzi, temă profesională, mai puține butoane.

| # | Ce | Detalii |
|---|----|---------|
| 39 | Panou nou (temă întunecată, profesională) | Un singur buton Pornește/Oprește. În Setări rămân doar riscul pe tranzacție, pozițiile maxime, stopul zilnic, levierul și Kraken. Pragul, adăugarea la câștigătoare și acoperirea cu BTC nu mai apar în panou, dar rămân pornite exact cum erau (le decid AI-ul și laboratorul). |
| 40 | Capitalul oră cu oră | Lumânări de capital pe fiecare oră (deschidere, maxim, minim, închidere), cu zoom, intrările și ieșirile pe grafic, plus câștigul pe fiecare zi (grafic și tabel). La trecerea mouse-ului peste o oră apar capitalul, tranzacțiile, știrile importante și evenimentele din ora aceea. |
| 41 | Radarul piețelor | 15 beculețe pe fiecare piață: cele 8 voci ale AI-ului, apoi suport/rezistență (7 zile), volum, finanțare, interes deschis, piețe-lider, opinii din știri și tonul știrilor pe 24 h. Click → detaliul pieței: lumânări orare pe 21 de zile cu știrile și tranzacțiile puse pe grafic, semnalul AI în timp, arborele deciziei explicat, știrile pieței cu mișcarea de după 1 h și 24 h, precizia fiecărei voci pe acea piață, poziții de studiu. |
| 42 | De ce (nu) tranzacționează | Rezumat în cuvinte și motivul pentru fiecare dintre cele mai puternice semnale (sub prag, prea puține voci, nu acoperă costurile). |
| 43 | Probabilitatea măsurată | Tabel live: cât de des a nimerit direcția după numărul de beculețe aliniate și după tăria semnalului, cu costuri, și ce procent trebuie nimerit ca să fie profit. Beculețele se salvează pe fiecare bară (tabelul `beculete`) și se verifică după 6 ore. |
| 44 | Știri indexate și căutare | Toate știrile citite, cu piețele legate (click → piața), ton, categorie, opinie (cine spune că urcă sau scade) și reacția istorică. |
| 45 | Reparat: piețele de studiu | Cu pandas 3, ora din Yahoo era citită în secunde în loc de milisecunde: S&P 500 avea 0 bare salvate. Acum ora e convertită explicit în milisecunde. |

Cercetare (CERCETARE.md): pe 6 luni (143 de piețe, 98.492 de cazuri, cu costuri), beculețele numărate la fel au nimerit **mai rar** când erau multe aliniate (4+: 40–42%, față de 46–49% la unul singur). Doar revenirea trece de 50% (56%). Concluzie: beculețele se cântăresc de AI, nu se numără.

Teste noi: `tests/test_v19.py` (10). Toate celelalte trec (v18 17, v17 11, v16 11, ai 9, audit 29, simulare).


# v1.9.1 — reparat: actualizările automate erau respinse (7 decembrie 2026, 22:50)

| # | Ce | Detalii |
|---|----|---------|
| 46 | Cauza | Supraveghetorul rulează testele cu ieșirea printr-un pipe; pe Windows, Python scrie atunci în cp1252 și se oprește la prima literă cu diacritice (UnicodeEncodeError la „ț”). La 22:44 actualizarea v1.9 (panoul Radar) a fost respinsă din acest motiv, nu din cauza codului, și supraveghetorul a revenit la 194e4af367fd. Reprodus în cloud: test_v18 vechi cu ieșire cp1252 → cod 1, aceeași eroare. |
| 47 | Reparația | `.venv\Lib\site-packages\sitecustomize.py` forțează UTF-8 pentru orice program din mediul aplicației (merge și cu supraveghetorul pornit acum); fiecare `tests\test_*.py` își setează ieșirea UTF-8; `run.py` dă testelor PYTHONUTF8=1 și rulează automat orice `tests\test_*.py` nou (intră în vigoare la următoarea pornire a lui Porneste.bat). După reparație toate suitele trec cu ieșire cp1252: v18 17, v17 11, v16 11, ai 9, audit 29, simulare. |
| 48 | De făcut | Codul v1.9 (panoul Radar, test_v19.py) nu mai e pe calculator după revenire: trebuie reîncărcat de sesiunea care l-a făcut; acum va trece testele. Testele noi încep cu blocul `reconfigure(encoding="utf-8")`, ca cele existente. |
| 49 | v1.9 reîncărcat (22:52) | Panoul Radar și reparația piețelor de studiu, din nou pe calculator. În plus, `pariuai/__init__.py` forțează ieșirea UTF-8 la importul aplicației (a doua plasă de siguranță, pe lângă sitecustomize). `test_v19.py` are 10 verificări, inclusiv una care rulează un program cu ieșirea în cp1252 (pică pe codul vechi, trece pe cel nou). Toate suitele trec cu ieșirea cp1252. |
| 50 | A doua respingere (22:52) și reparația | Cu ieșirea reparată, testele au ajuns mai departe și au găsit o eroare reală pe Windows: `time.time_ns()` are acolo rezoluție grosieră, așa că două strategii de laborator adăugate una după alta primeau același id, iar a doua o ștergea pe prima (`test_v18`: „Prag 0,30” apărea de două ori). Acum id-ul e garantat unic. Test nou cu ceasul „înghețat”: pică pe codul vechi exact ca pe Windows și trece pe cel nou. `run.py` primește și modificările de la #47 (UTF-8 pentru teste, testele noi rulate automat), care fuseseră anulate de revenire. Toate suitele trec cu ieșirea cp1252: v19 11, v18 17, v17 11, v16 11, ai 9, audit 29, simulare. |


## v1.9.2 — prima actualizare automată instalată pe Windows (7 decembrie 2026, 23:06) · NOTĂ PENTRU ORICE SESIUNE CARE LUCREAZĂ PE APLICAȚIE

| # | Ce | Detalii |
|---|----|---------|
| 52 | A treia respingere (23:03) | După reparațiile de codificare și de id-uri, testul fluxului WebSocket din test_audit pica pe Windows: serverul local de test pornea mai greu decât cele 0,5 s așteptate, pe un port fix (status: conectat False, 0 piețe, 3 reconectări). Reparat: port liber, așteaptă până ascultă serverul, fără proxy pentru 127.0.0.1, termen 20 s; wsfeed.py păstrează ultima eroare de conexiune (`ultima_eroare` în stare). |
| 53 | Instalat | 23:06 (21:06 UTC): versiunea 26e68f4cd010 a trecut TOATE testele pe calculatorul lui Cosmin și rulează (în probă 10 minute). Conține: v1.8 + UTF-8 (sitecustomize, teste, run.py) + id-uri unice în laborator + testul WebSocket reparat. |
| 54 | ATENȚIE: v1.9 NU e pe calculator | Reîncărcarea v1.9 de la 22:52 (panoul Radar, test_v19.py, `pariuai/__init__.py`, web.py, index.html, universe.py) a fost respinsă la 23:03 de testul WebSocket și ștearsă de revenire. Sesiunea care are codul v1.9 îl reîncarcă PESTE versiunea 26e68f4cd010: re-stage întâi run.py, laborator.py, wsfeed.py și tests\*.py de pe calculator și păstrează-le (conțin reparațiile de mai sus), apoi încarcă doar fișierele v1.9. Dacă v1.9 nu apare până la :35, sarcina orară Radar îl reconstruiește după descrierea de la punctele 39–45. |
| 55 | Lucrul în paralel | De la 23:11 lucrează cinci sarcini orare, fiecare pe culoarul ei: AI :11, Știri :23, Radar :35, Contabilitate :47, Laborator :59. Regula pentru oricine încarcă: garda pe date\supraveghetor.json (fără încărcare cât o actualizare e în probă), re-stage chiar înainte de încărcare și device_commit_files cu expectedMtimeMs, niciodată force peste fișierele altcuiva. |

# v1.9 instalat peste v1.9.1 (7 decembrie 2026, 23:20)

Panoul Radar (#39–#45), repus peste reparațiile de Windows care au trecut proba de 10 minute (26e68f4cd010). Laboratorul și `run.py` rămân cele din v1.9.1 (id-uri unice cu uuid, testele noi rulate automat). Noi sunt doar fișierele panoului: `panou.py`, `web.py`, `engine.py` (salvează beculețele pe fiecare bară), `universe.py` (reparația pentru piețele de studiu), `__init__.py` (ieșire UTF-8), `static/index.html` și `static/grafice.js` (graficele, TradingView Lightweight Charts 4.2.3, licență Apache 2.0). `tests/test_v19.py` are 11 verificări; pe codul v1.9.1 trec toate suitele, cu ieșirea în cp1252.


[AI] 23:31 — Pozițiile de studiu și laboratorul nu mai deschid pe piețe fără volum sau cu cotație veche (P0.3/P0.5, B01/B12). Detector nou `features.piete_inactive()` (volum 24 h zero, volum zero 24 de bare sau preț neschimbat o zi; doar bare închise), aplicat în `engine.py` doar la intrarea în laborator; producția și radarul neschimbate. Azi: GBP, CHF, USDT, MOONSHOTX (4 din 178). Pe același set de 122 de poziții de studiu: medie -4,05% → -2,75%, spread mediu 1,99% → 0,37% (22 de poziții pe GBP/CHF: 0% nimerite, -9,97% numai din spread). Încercare respinsă: cost realist cu alunecare în filtru → candidați 180 → 126, ar tăia tranzacții. Test `tests/test_ai_01.py` (3); toate suitele trec cu cp1252. Detalii: CERCETARE.md.

[AI] 00:22 (8.12) — Scorul economic E_net (protocol, „Scorul economic”; B01/B12). `pariuai/cost.py` (fișier nou) + `engine.py`: fiecare decizie primește `cost_pb` (5+5 pb comision, 3+3 pb alunecare, (spread acum + mediana spreadurilor trecute)/2), `e_long_pb`, `e_short_pb` și `e_net_pb`, cu fundingul pe 6 ore inclus. Candidații care au trecut toate filtrele se finanțează în ordinea E_net, nu după tărie. Niciun filtru nou, același număr de candidați. Laboratorul și studiul rămân neschimbate (propunere în JURNAL_LABORATOR.md, la „Propuneri”; fișierul nu exista, l-am creat doar cu secțiunea asta). Cifra, pe 21 de bare (2.885 de semnale lichide, cost real cu spreadul real de la ieșire), la același număr de poziții: top 10/bară -46,5 → +21,2 pb net pe poziție; top 5 -71,3 → +37,7 pb; 15 din 21 de bare mai bune; ține în ambele jumătăți. Încercare respinsă: E_net > 0 ca filtru (180 → 331 de semnale, dar media scade de la +20,5 la -12,0 pb). Rularea 1 verificată: instalată; la bara de 21:00, 0 poziții noi pe GBP/CHF/USDT (înainte 2 pe oră). Test `tests/test_ai_02.py` (4); toate suitele trec cu cp1252. Detalii: CERCETARE.md.

[AI] 01:35 (8.12) — Calibrarea în trepte făcea AI-ul să spună același lucru despre toate piețele. Am adăugat umbra „rang” (protocol A5, B02/B04): `brain.py` + câmpul `semnal_rang` în oportunitățile din `engine.py`.
- Problema: la bara de 22:00 UTC, aceeași valoare era pe 71–90% dintre piețe (trend, relații, maeștri, ml). Treapta comună e rata de bază (45,3% în sus), de unde SHORT pe aproape toate. IC-ul ansamblului pe bară, pe 22 de bare de producție: -0,048.
- Umbra = nivelul comun al barei + κ × rangul brut între piețe; κ se măsoară la fiecare reantrenare pe date nevăzute. Se salvează ca „ansamblu_rang” și se verifică după 6 h; `brain.status()["umbra_rang"]` o compară live cu decizia.
- Cifra:
  - walk-forward pe 6 luni (2.204 bare): IC +0,094 → +0,117 (lichide +0,041 → +0,056); top 10 acoperit net -6,2 → +0,5 pb;
  - reluare pe producție (6 bare): IC +0,034 → +0,075; top 10 lichide acoperit -39,9 → +6,8 pb.
- Încercare respinsă: umbra direct în decizie ar fi scăzut semnalele pentru studiu de la 1.768 la 1.320 (-25%). Nu intră; deciziile, consensul și pozițiile de studiu rămân identice (verificat pe 4.021 de rânduri).
- Rularea 2 verificată: instalată; încă 0 candidați peste 0,35, deci E_net n-a avut ce ordona.
- Test `tests/test_ai_03.py` (5); toate suitele trec cu cp1252. Propunere în JURNAL_LABORATOR.md. Detalii: CERCETARE.md.

[AI] 02:22 (8.12) — Calitatea datelor (PLAN P0.5): o repornire a aplicației nu mai salvează bara a doua oară și nu mai plătește fundingul de două ori. `engine.py` + `brain.py`.
- Problema: pe 7.12, fiecare repornire (actualizări instalate sau respinse) a scris bara curentă încă o dată în `predictions`: 8.722 de rânduri în plus din 50.196 (17,4%), bara de 20:00 de 5 ori. La 09:00, copia a doua venea de la modelul nou, cu știri pe semn opus pe toate piețele. Pe acea bară, știrile au nimerit 75,3% pe prima copie și 48,6% cu dubluri (Brier 0,2193 → 0,2356), deci învățarea ponderilor nu vedea cât de bună fusese vocea. Calibrarea mărimii: 0,362 fără dubluri, 0,348 cu dubluri.
- Reparația:
  - `engine.py`: după pornire, `_funded_bar` = ultima bară deja salvată, deci repornirea în aceeași oră nu mai salvează bara și nu mai plătește fundingul a doua oară. Pe 7.12 dublarea fundingului nu a costat nimic: la reporniri nu era nicio poziție deschisă.
  - `engine.py` (partea de laborator, modificare de un rând): laboratorul e apelat în continuare la prima bară după repornire; se apără singur prin `ultima_bara`.
  - `brain.py`: `log_predictions` nu mai scrie (bară, piață, voce) existente; învățarea, `calib` și `compara_umbra` citesc doar prima copie.
- Nimic nu se șterge din memorie. Deciziile, tranzacțiile și pozițiile de studiu rămân identice.
- Pentru Radar: în `panou.py`, liniile 341 și 511 încă numără dublurile vechi, până expiră la 60 de zile.
- Test `tests/test_ai_04.py` (3; pică pe codul vechi, unde aceeași bară salvată de două ori dă 250 → 500 de rânduri). Toate suitele trec cu cp1252. Detalii: CERCETARE.md.

[AI] 03:23 (8.12) — Calitatea datelor (PLAN P0.5, cotații vechi): o piață fără nicio tranzacție în 6 ore nu mai e notată „a scăzut” în învățarea vocilor. Doar `brain.py`.
- Problema: 3,4% din predicțiile evaluate (1.146 din 33.998; GBP, CHF, USDT la fiecare bară, apoi EUR, USDC, BIO, YFI) au mișcarea exact 0. Erau numărate „jos”, deci vocile SHORT primeau scor Brier bun gratis (0,210 față de 0,272 la LONG), toate vocile păreau cu ~1,6 puncte mai slabe (ansamblu 47,0% în loc de 48,6%, știri 57,7% în loc de 59,7%), iar detectorul „piața s-a schimbat” vedea 46,2% greșeli în loc de 44,0%.
- Reparația: fără verdict pentru mișcarea exact 0 în Brier, ponderi, detector, calibrarea mărimii, rata de reușită și comparația cu umbra; `brain.status()["fara_verdict"]` le numără (acum 3,35%). Nimic nu se șterge; deciziile, tranzacțiile și pozițiile de studiu rămân identice.
- Cifra, pe aceeași memorie (35.244 de predicții): rata de reușită a ansamblului 50,3% → 51,0%; greșeli văzute de detector 53,7% → 49,8%; nimerit în comparația cu umbra 53,8% → 56,0%.
- Verificat tot acum (P0.5): 0 goluri în lumânări; unitatea funding din istoric = cea live (raport 1,000 pe 5.820 de perechi); 20,7% din barele orare nu au tranzacții (16 piețe peste 50% în ultimele 14 zile).
- Rularea 4 verificată: instalată; repornirea de la 00:26 UTC nu a mai dublat bara (178 de rânduri, nu 356).
- Test `tests/test_ai_05.py` (2; pică pe codul vechi). Toate suitele trec cu cp1252. Detalii: CERCETARE.md.

[AI] 04:29 (8.12) — Testul de reluare (PLAN P0.5): decizia vedea rata de funding de acum o oră, iar antrenarea pe cea nouă. Reparat în `engine.py`.
- Testul: pe copia memoriei, cu modelul v2, 16 bare × 178 de piețe. Trăsăturile se reconstruiesc din lumânările tăiate la bara t și se compară cu vocile salvate la decizie. Din 100 de momente aleatoare, 79 erau identice; pe toate momentele, 83,6%. Trend, știri și prețul: 100%; revenire, maeștri și ml: 93–94%, cu diferențe de până la 0,24 pe semnal.
- Cauza: rata de funding a barei (eticheta bară + 1 h, „cunoscută la închiderea barei”, așa învață modelul) era scrisă în memorie după decizie. Cu fundingul aliniat, reluarea dă 100 din 100 (de la 21:00 UTC: 890 din 890).
- Reparația: `_record_funding` scrie aceeași rată, cu aceeași etichetă, înainte de decizie; INSERT OR IGNORE, deci prima scriere a barei rămâne. Spreadurile se scriu în continuare după decizie, ca E_net să folosească doar spreaduri trecute.
- Cifra: 445 din 2.848 de rânduri își schimbă o voce. Pe 10 bare evaluate, IC ansamblu +0,0259 → +0,0276, nimerit 50,5% → 49,8% (neutru; e o corectură de consecvență). Frecvența: semnale ≥ 0,35 cu consens 4 = 4, ≥ 0,25 8 = 8; la pragul de studiu, 4 intră și 8 ies din 2.848 (zgomot).
- Verificat tot acum (P0.5, bifat în PLAN): toate marcajele de timp în ms (`equity.ts` în secunde, consecvent), 0 piețe dispărute.
- Încercare respinsă: ponderile vocilor cu corecție de pornire (acum stau la 0,124–0,127, deoarece după 25 de bare doar 2,4% din scor vine din date). În walk-forward pe barele live, știri 0,126 → 0,149, dar ansamblul nimerește 57,5% → 56,9%, iar semnalele ≥ 0,35 cu consens scad 11 → 7.
- Rularea 5 verificată: instalată; fără verdict 3,37%.
- Test `tests/test_ai_06.py` (3; pică pe codul vechi). Toate suitele trec cu cp1252. Detalii: CERCETARE.md.

[AI] 05:25 (8.12) — Frontiera frecvență–avantaj (protocol: „Pragul 0,35”): la fiecare bară, aplicația măsoară câte episoade/zi și cât net în pb ar da fiecare prag sau top K. `cost.py` + `brain.py`.
- De ce: 0 tranzacții în ultimele 24 h, 5 în total (toate pe 6.12 seara). |Semnal| mediu al ansamblului 0,11, maximul 0,40. Nu exista nicio cifră care să arate ce ar da alt prag după costuri.
- Ce face: `cost.frontiera()` lucrează pe predicțiile live ale ansamblului din ultimele 7 zile, deja verificate. Costul = 16 pb + (spread la intrare + spread la ieșire)/2, plus fundingul. Episoadele de 6 h nu se suprapun pe aceeași piață; IC 95% e grupat pe bare. Se vede în `brain.status()["frontiera"]`. Nu schimbă nicio decizie, tranzacție sau poziție de studiu.
- Cifra de azi (26 de bare, exploratoriu):
  - regula de acum: 1 episod în ultimele 24 de bare, față de ținta de 6,89/zi;
  - |s| ≥ 0,15: 334 de episoade/zi, net -36 pb (±44);
  - top 2/bară după E_net: 29,5 episoade/zi, net +44 pb (±177);
  - E_net > 0: 141 de episoade/zi, net +8 pb (±42).
- Rularea 6 verificată: instalată; reluarea pe bara de după instalare dă 1.068 din 1.068 de voci identice (înainte 91–98% pe revenire/maeștri/ml).
- P0.3 (B12), studiat: mediana trecută prezice spreadul de la ieșire mai bine decât spreadul de acum (eroare medie 45,1 față de 69,6 pb, 4 din 4 ferestre). Profilul oră × weekend se poate testa abia după ≥ 7 zile de înregistrări; acum sunt 32 de ore.
- Test `tests/test_ai_07.py` (5; pică pe codul vechi). Toate suitele trec cu cp1252. Propunere „Top 2 E_net” în JURNAL_LABORATOR.md. Detalii: CERCETARE.md.

[AI] 06:30 (8.12) — O trăsătură nouă nu mai șterge ce au învățat vocile din rezultatele live. Doar `brain.py`.
- Problema: la orice schimbare a trăsăturilor sau a experților, `creier.pkl` se ignora întreg. Pe copia de acum, asta însemna 0 scoruri Brier în loc de 28, calibrarea mărimii 1,0 în loc de 0,36 (mișcarea așteptată de ~2,8 ori mai mare) și ultima predicție învățată 0 în loc de 45.746 (toate rezultatele învățate a doua oară, de la ponderi egale).
- Reparația: modelele vechi tot nu se folosesc (reantrenare la pornire). Ponderile, scorurile Brier pe regim, calibrarea mărimii și ultima predicție învățată rămân (`STARE_VOCI`, `stare_pastrata`). Cu aceleași trăsături nu se schimbă nimic: decizii, praguri, tranzacții și poziții de studiu identice.
- Încercare respinsă: B04 (momentum rezidual) și B05 (șoc idiosincratic) ca trăsături. Pe 185 de zile, 8 ferestre de 14 zile, walk-forward cu purjare 24 h:
  - modelul ml: IC pe bară 0,0919 → 0,0904 (B04 + B05) și 0,0922 (doar B05);
  - ferestre mai bune: 2/8, respectiv 3/8, sub pragul de 2/3.
  - Singur, B04 are semnul greșit la 6 h (IC -0,026, 1/8). B05 e stabil (IC +0,040, 8/8), dar aduce doar +5,6 pb brut pe decila extremă.
- Test `tests/test_ai_08.py` (4; pică pe codul vechi). Toate suitele trec cu cp1252. Propunere D2 în JURNAL_LABORATOR.md. Detalii: CERCETARE.md.

[AI] 07:45 (8.12) — Studiul pe 15 ani nu mai votează în decizia orară (protocol C.4); rămâne în umbră și pentru stres. Doar `brain.py`.
- De ce: prezice direcția pe 5 zile (pe 12 ani nevăzuți: AUC 0,505, „nu e noroc” 1%). Pe o bară dă aceeași valoare pe 80% din piețe (altcoins = 0,5 × BTC). Live: IC -0,035, nimerit 46,1%, opus vocilor de preț (Spearman -0,70 cu trend). Avea totuși aceeași pondere ca orice expert (0,124).
- Acum: pondere 0 în medie și în consens. Se calculează, se salvează și se verifică după 6 ore ca înainte; ponderea învățată rămâne; se vede în `status()["fara_vot_orar"]`.
- Cifra, pe 34 de bare live recalculate:
  - semnale ≥ 0,35 cu consens 11 → 21 (ultimele 24 de bare: 4 → 13, episoade de 6 h 1 → 6);
  - poziții de studiu posibile 4.945 → 5.049;
  - IC ansamblu -0,007 → +0,012; nimerit 56,7% → 55,8% (neutru).
- Încercare respinsă: gruparea vocilor redundante (Spearman > 0,80). Pe 6 ferestre nevăzute de 14 zile (walk-forward, purjare 24 h, calibrare ca în producție), nicio pereche de voci de preț nu trece de 0,80 (maximum 0,44 în medie). Corelația 0,88 de live (trend–relații) vine din treptele calibrării. Trend + relații ca o familie: IC 0,1010 → 0,1002 (1/6 ferestre), semnale 17,3 → 11,8 pe zi.
- Rularea 8 verificată: instalată.
- Test `tests/test_ai_09.py` (3; pică pe codul vechi). Toate suitele trec cu cp1252. Propunere „o familie de preț” în JURNAL_LABORATOR.md. Detalii: CERCETARE.md.

[AI] 08:24 (8.12) — Decizia completă se poate relua exact (protocol: „rejocarea […] trebuie să producă exact decizia salvată la t”; deschis la P0.5). Doar `brain.py`.
- De ce: vocile fiecărei bare se salvau, dar nu și ponderile mediei, care se mișcă după fiecare rezultat. Pe 35 de bare live, ansamblul refăcut: 0 din 100 de momente identice, abatere până la 0,065.
- Acum: ponderile de decizie ale fiecărei bare (cu regimul, „în dificultate” și versiunea) se salvează în tabelul nou `ponderi_decizie`. `reia_ansamblu(ts)` reface ansamblul cu aceeași funcție ca decizia. O dată pe bară se reiau ultimele 24 de bare (`status()["reluare_decizie"]`).
- Nu schimbă nicio decizie, tranzacție sau poziție de studiu.
- Cifra: 0/100 înainte; pe copia bazei de date cu modelele din producție, 178/178 identice, abatere 0,0, 0,01 s pe bară. Confirmarea live: la rularea următoare.
- Încercare respinsă: B06 (funding: Δ 24 h, rang, EWMA), B03 (trend BTC, proporția peste EMA72, stres) și B11 (ETH rezidual) ca trăsături. Pe 194 de zile, 8 ferestre: |IC| ≤ 0,015 între piețe, corelații instabile cu piața; ml are +0,09.
- Observație pentru Știri: vocea știri dă aceeași valoare pe toate piețele (18 din 35 de bare), -1,00 pe toate pe 6.12 19–21. Nu am schimbat-o (ar tăia semnale).
- Rularea 9 verificată: instalată. Test `tests/test_ai_10.py` (3; pică pe codul vechi). Toate suitele trec cu cp1252. Detalii: CERCETARE.md.

[CONT] 08:52 (8.12) — Registrul contabil append-only + reconcilierea la fiecare bară (PLAN P0.1). `pariuai/contabilitate.py` (nou), `broker.py` (înregistrarea).
- De ce: numerarul simulării (9.894,28 USD) era cu 5,78 USD sub 10.000 + Σ P&L din `trades` (9.900,06). Comisioanele de intrare (4,16 USD) și fundingul (1,62 USD) scădeau numerarul fără niciun rând scris; nimic nu verifica.
- Acum: tabelul `jurnal_contabil` (ts ms, mod, simbol, tip, suma_usd, trade_id, nota) primește un rând la fiecare mișcare de numerar: capital_initial, comision_intrare (și la adăugare), comision_iesire, pnl_realizat (brut, la prețul de execuție), finantare, acoperire_pnl, acoperire_comision, acoperire_finantare, resetare. UPDATE și DELETE sunt refuzate de SQLite (declanșatoare). La fiecare bară nouă: Σ registru vs. numerar, rând în `reconciliere`, avertisment în log peste 0,01 USD. Situația: `snapshot()["contabilitate"]`.
- Istoricul (o singură dată, la prima pornire): refăcut din `trades` + rata funding × închiderea barei (exact ce aplica motorul). Ce nu se explică ar intra pe un rând `diferenta_neexplicata`, cu avertisment. Pe copia de acum: 21 de rânduri, comisioane de intrare -4,1589, funding -1,6268 pe 57 de bare, rest -0,0000 USD.
- Cifra: abaterea de reconciliere -5,78 USD → -0,0000 USD (toleranța 0,01). În testul pe motor: 5 reconcilieri pe bare cu funding, poziție și acoperire, toate în regulă (abatere max 1,8e-12).
- Reparat pe drum: `apply_funding` nu scria numerarul în simulare.json; la o repornire, fundingul plătit de la ultima operație se pierdea. Acum se scrie imediat.
- Nu schimbă nicio decizie, tranzacție, poziție de studiu sau limită. `trades.pnl` rămâne fără comisionul de intrare (panoul îl folosește); situația P&L (P0.2) va lua cifrele din registru.
- Atins în afara culoarului (minim): `engine.py`, 2 rânduri: `paper.reconciliaza()` după fundingul barei și cheia `contabilitate` în `snapshot()`.
- Test `tests/test_cont_01.py` (7; pică pe codul vechi: modulul lipsește). Toate cele 18 suite trec cu cp1252. Detalii: JURNAL_CONTABILITATE.md.

[RADAR] 09:08 (8.12) — Radarul din protocol („C. Radarul fiecărei piețe”, PLAN P3): pe fiecare piață, 7 familii colorate după contribuția în pb, nu după voturi. `pariuai/radar_familii.py` (nou), `web.py`, `static/index.html`.
- De ce: cele 15 beculețe se aprindeau la |voce| > 0,1 și se numărau. Pe copia memoriei (10 bare, 1.759 de rânduri piață × bară), 97,2% din beculețele aprinse ale vocilor AI aduceau sub 2 pb. 94,9% din piețe arătau ≥ 3 beculețe nete într-o direcție, dar 99,5% dintre ele aveau E_net ≤ +2 pb pe ambele sensuri. Mișcarea așteptată avea mediana 3,6 pb, costul 36,2 pb.
- Acum: PREȚ (trend + revenire + maeștri + model complet + Kronos), POZ (fundingul pe 6 h pentru LONG, ΔOI), FLUX (gri: încă fără model), COM (Relații, BTC, beta, lărgimea, stresul), ȘTIRI, EXEC (cost dus-întors în pb, legendă proprie: executabil / limitat / date insuficiente), DEC (E_net LONG/SHORT + motivul). Verde > +2 pb, roșu < −2 pb, gri = lipsă. Contribuția vocii = K × w × s / Σw, cu ponderile salvate la decizia barei. Suma contribuțiilor = mișcarea așteptată (eroare 3,6e-15 pb), iar − cost + funding = E_net. Detaliul pieței arată ecuația, iar cele 15 beculețe vechi rămân la „informativ, nu votează”.
- Cifra, pe aceleași 10 bare: celule colorate 38,4% (vechi) → DEC colorat la 0,45% din piețe (E_net > +2 pb pe un sens); POZ verde 35,5% (fundingul pe 6 h, mediana 1,6 pb, e de mărimea prognozei). Derulare orizontală la 1366×768: 1 zonă → 0; 0 erori în consolă (1366×768 și 1920×1080, Playwright). Spațiere mai compactă, toată lățimea ecranului.
- Nu schimbă nicio decizie, tranzacție, poziție de studiu sau limită; `/api/radar` păstrează și răspunsul vechi (beculețe, verzi, roșii).
- Test `tests/test_radar_01.py` (5; pică pe codul vechi: modulul lipsește). Toate cele 19 suite trec cu cp1252. Detalii: JURNAL_RADAR.md.

[AI] 09:24 (8.12) — Prima bară după o repornire se decide cu studiul pe 15 ani (umbra „15 ani” și stresul pieței). Doar `engine.py` (partea de decizie), 2 rânduri.
- De ce: repornirea de la 06:57 UTC (actualizare) a căzut cu 3 minute înainte de închiderea barei de 06:00. Semnalele pe 15 ani veneau abia după descărcarea Yahoo/Fed (~07:03), deci bara s-a decis fără ele: 0 din 178 de predicții „istoric” (umbra pentru retestarea din 14 zile) și stresul pieței necontat în mărimea pozițiilor. Cu 5 culoare care instalează în fiecare oră, se va repeta.
- Acum: dacă modelul pe 15 ani e încărcat și semnalele lipsesc, se refac din baza de date înainte de decizie (~1 s, 178 de piețe), o singură dată după repornire.
- Nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu („15 ani” are pondere 0; semnal și consens identice).
- Cifra: bare fără umbra „15 ani” în ultimele 36: 2 → 0 așteptate; în test 0/12 → 12/12, scala riscului la stres 0,6.
- Studiu: nivelul comun al vocilor (rata de bază din antrenare, de aici 100% SHORT la 06:00) nu prezice piața: pe 498 de bare de 6 h, Spearman +0,013 / +0,035, brut -1,0 / +6,2 pb, cost 30–50 pb. Propunere „decizie fără nivelul comun, acoperită” în JURNAL_LABORATOR.md.
- Încercare respinsă: vocea știri fără vot când dă aceeași valoare pe toate piețele: semnale ≥ 0,35 21 → 26, dar poziții de studiu posibile 5.402 → 5.228 (-3,2%).
- Rularea 10 verificată: instalată; prima bară live reluată 178/178 identic. Test `tests/test_ai_11.py` (3; pică pe codul vechi). Toate cele 22 de suite trec cu cp1252. Detalii: CERCETARE.md.

[LAB] 09:30 (8.12) — Brațele laboratorului nu mai amuțesc pentru totdeauna la −9% față de maxim. Doar `laborator.py`.
- De ce: de la 90% din stopul total, laboratorul nu mai deschide nimic. Fără poziții, capitalul nu mai poate nici crește, nici atinge −10% (stopul care reia contul a doua zi), așa că brațul rămânea mut pentru totdeauna. Blocajul era valabil pentru Producție, idei, variante și pentru D1/D2, instalate la 09:12.
- Acum: la −9% fără poziții deschise se notează un stop total și contul stă o zi, apoi se reia de la capitalul de atunci (ca la −10%). Un braț care mai are poziții nu e atins. `ranking()` arată `stopuri_totale`. Nu schimbă producția, limitele, deciziile sau pozițiile de studiu.
- Cifra: reluarea pe 90 de zile (9.09 → 8.12) a celor 4 brațe D2 de preț, cu codul instalat.
  - Înainte: 911 tranzacții, iar brațele amuțeau după 13–29 de zile.
  - După: 4.109 tranzacții, 88–91 de zile active din 91.
  - Toate pierd după cost: B04 rezidual −20,4%, aleator −43,6%. B04 rezidual are −15,4 pb pe tranzacție, aleatorul −19,6 pb (exploratoriu).
- Rulări paralele: două sarcini [LAB] au pornit în același timp. D1/D2 a celeilalte e instalat; dublura mea nu a fost încărcată. Reparația e făcută peste versiunea instalată.
- Test `tests/test_lab_02.py` (4; pică pe codul instalat). Toate suitele trec cu cp1252. Detalii: JURNAL_LABORATOR.md.

[ȘTIRI] 09:55 (8.12) — Știrile vin din 16 surse în loc de 8 (2 erau moarte), citite în paralel cu limită de timp; fiecare titlu văzut se păstrează. `pariuai/stiri_surse.py` (nou), `news.py`, `stiri_masura.py`.
- De ce: CoinDesk (eroare) și Yahoo `rssindex` (404 din 6.10) aduceau 0 știri; în 24 h doar 23 din 178 de piețe aveau o știre. Citirea era secvențială, cu `feedparser.parse(url)` fără limită de timp, în bucla care ia și decizia barei. Titlurile nelegate se aruncau, deci procentul legat nu se putea măsura.
- Acum: CoinDesk prin FeedBurner; noi: CryptoSlate, Bitcoin Magazine, NewsBTC, CryptoPotato, Bitcoinist, Crypto Briefing, BeInCrypto, Kraken Blog (doar listări/contracte, fără promoții), Kraken Status (întârzieri la depuneri/retrageri, opriri de rețea); Yahoo pe simbol pentru 13 xStocks (la 10 min). Fluxurile au fost citite pe 8.12; Yahoo pe simbol e documentat, se confirmă pe calculator. Un fir pe sursă, 5 + 10 s pe cerere, bucla așteaptă cel mult 12 s, ce întârzie se preia la ciclul următor. Ora publicării nu mai poate fi în viitor (mentenanțe programate). Tabele noi: `surse_stiri` (starea fiecărei surse), `stiri_vazute` (fiecare titlu, first_seen separat de publicare).
- Cifra, pe copia memoriei + titlurile citite azi din sursele noi (aceleași 24 h): piețe cu știre 23 → 37; știri legate 179 → 272; 91/93 de legături noi corecte (2: Nasdaq ca firmă/bursă); duplicate 5,0% → 3,3%. În test, o sursă blocată 60 s: ciclul se încheie în 1,0 s (înainte bucla aștepta).
- Rularea 01 (alias-uri; intrarea ei de aici s-a pierdut la o scriere concurentă la 09:09): instalată 09:12. Pe 49 de titluri nevăzute, recall 0,667 → 1,000 la precizie 1,000; 30/30 de legături corecte. În primele 10 min live, 6 știri legate doar prin alias-uri.
- Nu schimbă direct decizii, limite sau tranzacții; vocea știri primește mai multe știri (macro 46 → 49 în 24 h).
- Atins în afara culoarului: `tests/test_v16.py`, 3 rânduri: testul orei RSS înlocuiește și descărcarea, ca să rămână fără internet.
- Test `tests/test_stiri_02.py` (5; pică pe codul vechi). Toate cele 24 de suite trec cu cp1252. Detalii: JURNAL_STIRI.md.

[LAB] 10:00 (8.12) — Experimentul D4 (funding și bază, B06) rulează live: 2 brațe noi, fiecare cu cont propriu de 10.000 USD, pe coșul D2. `laborator.py`.
- De ce: e următorul experiment din protocol, după D1/D2. Baza perp–index nu exista în date.
- Acum: rangul B04 rezidual e scalat în [−1, 1] plus un supliment de ±1. „Funding singur” (ablația): z_168(funding) > 1,5 → SHORT, < −1,5 → LONG. „Funding și bază”: în plus z_168(bază) > 1 și baza în scădere pe 3 h, simetric pentru LONG. Comparatorul fără supliment e brațul D2 B04 rezidual. Raportul arată și fundingul încasat/plătit și intrările în coș.
- Baza: laboratorul o salvează la fiecare bară (tabel nou `lab_baza`, 30 de zile), din mijlocul cotației și indexul spot Kraken. Suplimentul de bază pornește după 120 de ore.
- Atins în afara culoarului (minim): `exchange.py`, 2 rânduri (`mid`, `index` din `indexPrice`); `engine.py`, 1 rând (`lab.step(..., tickers=...)`). Nu schimbă producția, limitele, deciziile sau pozițiile de studiu.
- Cifra:
  - brațe-experiment 9 → 11;
  - serii de bază 0 → ~170 de piețe pe bară;
  - exploratoriu pe 91 de zile, cu capital: funding singur −37,3% (1.105 tranzacții, funding +129 USD), față de B04 rezidual −21,7% (793) și aleator −40,5%. Pe oportunități pereche (678 de rebalansări): −100,9 față de −51,8 pb/zi.
  - Fundingul aduce bani, dar strică selecția de preț. Rămâne live doar ca ablație; încercările slabe sunt în registru (JURNAL_LABORATOR.md).
- Rularea 2 verificată: instalată (3118d6634c05). Cele 9 brațe D1/D2 au pornit la bara 07:00 UTC, fără erori.
- Test `tests/test_lab_03.py` (9; pică pe codul vechi). Toate cele 25 de suite trec cu cp1252.

[ȘTIRI] 10:40 (8.12) — Legarea, runda 3: Anthropic → ANTX, firma Strategy → MSTRX, Nasdaq-firmă/bursă scos de pe indice, AVAX/DYDX/IOTX nu mai sunt luate drept acțiuni. `stiri_alias.py`, `news.py`, `stiri_surse.py`.
- De ce: pe copia de la 10:23 (1.539 de titluri), 16 titluri cu „Anthropic” în 72 h, 1 legat de ANTX (Anthropic e listată, ANT); „Strategy Buys the Dip”, „BlackRock, Coinbase and Strategy back …” fără MSTRX; „( NVDA : NASDAQ )”, „Nasdaq, Morgan Stanley Back Blockchain Plan” pe QQQX/US100; tickerul căutat pentru AVAX/DYDX/IOTX era „AVA”/„DYD”/„IOT”, iar Yahoo cerea știrile Avista și Samsara.
- Acum: alias-uri ANTX („anthropic”, „dario amodei”) și OURAX; Strategy cu verbul și cu majusculă sau „Strategy” cu majusculă în titlu despre bitcoin (fără „trading/a/the/on … Strategy”); „Nasdaq” singur nu se leagă de indice când titlul are vocabular de firmă/bursă și niciun cuvânt de piață; „( X : NASDAQ )” și „Nasdaq and NYSE” excluse; `e_xstock()` pentru monedele terminate în X; `stiri_vazute` păstrează și rezumatul (20% din legăturile din 24 h vin numai din rezumat și nu se puteau verifica).
- Cifra, pe aceleași 1.539 de titluri: legături 1.894 → 1.930 (44 adăugate: 34 ANTX, 10 MSTRX; 8 scoase: 4 titluri × QQQX/US100), 52/52 corecte la verificarea manuală. În 24 h: ANTX 1 → 15 titluri, MSTRX 5 → 11. Încercare picată: prima formă a regulii Nasdaq („numai cu verb de piață”) scotea 11 titluri, 7 greșit; întoarsă.
- Rularea 02 verificată: instalată 09:59 (8b6b82749186). Pe calculator merg toate cele 20 de cereri (16 surse + 4 Yahoo), 0 erori. În 24 h: piețe cu știre 23 → 44, știri legate 179 → 314, duplicate 5,0% → 2,9%, 383 de titluri văzute (66,6% legate). 30 de legături aleatoare: 26/30 corecte din titlu, cele 4 neverificabile vin din rezumat.
- Nu schimbă decizii, limite, tranzacții sau poziții de studiu; doar care știri se leagă de ce piață.
- Test `tests/test_stiri_03.py` (5; pică pe codul vechi). Toate cele 26 de suite trec cu cp1252. Detalii: JURNAL_STIRI.md.

[AI] 10:53 (8.12) — Frontiera frecvență–avantaj pe predicțiile nevăzute, recalculată la fiecare reantrenare (`status()["frontiera_oof"]`). Doar `brain.py` și `tests/test_ai_12.py`.
- De ce: frontiera live are doar zilele de după ultima antrenare (acum 1,5 zile). Întrebarea „câte tranzacții pe zi și cât net la fiecare prag” cerea ferestre reantrenate în cloud.
- Acum, la fiecare reantrenare, pe ~3 luni de predicții nevăzute:
  - calibrare onestă: pliul j e calibrat pe pliurile anterioare;
  - 12 reguli (prag 0,10–0,35, cu și fără consens): episoade/zi, net după comision, alunecare, spread și funding, ferestre de 14 zile pozitive;
  - IC și „pas comun” (cât din piețe stau pe aceeași treaptă) pentru fiecare voce.
- Nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu.
- Cifra (același calcul, 8 ferestre walk-forward, 18.08 → 8.12):
  - 0,35 + consens: 29 de episoade/zi, +30,5 pb (mediana +2,2; pozitiv în 4/8 ferestre);
  - 0,15–0,20: 134–265/zi, -29…-35 pb (pozitiv în 1–3/8).
  - Prima rulare în aplicație: la reantrenarea de la ~10:48 UTC.
- Încercări respinse, calibrarea fără trepte:
  - CIR: IC 0,095 → 0,101 (7/8), dar +30 de semnale/zi la ≥ 0,35, cu ~-23 pb net fiecare;
  - sigmoida (protocol C.5): 0,6 semnale/zi (panta ≤ 0 la trend și relații);
  - rangul: IC 0,110 (8/8), dar net mai slab la prag în 7/8 ferestre.
- Încercare respinsă, profilul spreadului pe oră: spreadurile crypto sunt de 4,3 ori mai mari la ~22:00 UTC (2 din 2 zile), dar eroarea nu scade încă (111,7 → 111,1 pb).
- Rularea 11 verificată: repornirea de la 07:59:45, cu 15 s înainte de închiderea barei, a avut umbra „15 ani” pe 178 din 178 de piețe (înainte: 0/178).
- Test `tests/test_ai_12.py` (3; pică pe codul vechi). Toate cele 27 de suite trec cu cp1252. Detalii: CERCETARE.md.

[LAB] 11:25 (8.12) — Experimentul D5 (SHORT după salt eșuat, B07) rulează live: 2 brațe noi, fiecare cu cont propriu de 10.000 USD, pe coșul D2 B04 rezidual. Doar `laborator.py` și testele [LAB].
- De ce: e următorul experiment din protocol, după D4.
- Acum: la orice oră, un salt pe 3 h > 2σ√3, cu volum z > 2 și OI în creștere, urmat de o închidere sub minimul barei saltului, intră SHORT în locul shortului cel mai slab din coș, cu același risc; 6 h sau stopul; maximum un eveniment pe simbol în 24 h. Ablația: același salt fără confirmare. Raportul fiecărui braț D5 arată câștigul față de shortul înlocuit și squeeze-ul maxim.
- Cifra: brațe-experiment 11 → 13. Reluare cu capital pe 90 de zile (fără OI, care nu are istoric):
  - comparator: 788 de tranzacții, −22,77%;
  - cu confirmare: 829, −22,54%; 40 de evenimente, +12,6 pb față de shortul înlocuit (15/28), +84 USD;
  - fără confirmare: 961, −26,96%; 196 de evenimente, −26,3 pb, −408 USD.
  - Exploratoriu: diferența zilnică are t 0,0, deci zgomot. Încercările slabe sunt în registru (JURNAL_LABORATOR.md).
- Nu schimbă producția, limitele, deciziile sau pozițiile de studiu; adaugă tranzacții, nu taie.
- Rularea 3 verificată: instalată (710131b8175e); `lab_baza` se umple pe calculator (175 de piețe la bara 08:00 UTC).
- Test `tests/test_lab_04.py` (7; pică pe codul vechi). Toate cele 28 de suite trec cu cp1252.

[AI] 11:44 (8.12) — P0.3 deblocat: istoricul cotației bid/ask din oră în oră, de la Kraken, pe ~66 de zile; profilul spreadului pe oră × weekend se verifică în umbră pe cotațiile live (`snapshot()["profil_spread"]`). Fișiere: `cost.py`, `exchange.py` (`spread_history`), `engine.py` (un fir la 6 ore, câmp în panou), `tests/test_ai_13.py`.
- De ce: profilul cerut de PLAN P0.3 nu se putea estima din `inregistrari` (38 de ore, ≤ 2 observații pe celulă; respins la rularea 12). Kraken Futures publică public (analytics „spreads”) cea mai bună cotație din oră în oră: verificat pe PF_XBTUSD, 1.590 de ore (3.10 → 8.12).
- Acum:
  - tabel nou `spread_istoric` (INSERT OR IGNORE, nimic nu se șterge);
  - prima descărcare 60 de zile, apoi incremental o dată la 6 ore;
  - profil piață × oră × weekend pe 56 de zile, cu contracția n/(n+20), doar din trecut;
  - eroarea profilului față de mediana folosită acum, pe cotațiile live, la t − 6 h.
- Nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu; E_net folosește tot mediana până când profilul o bate pe live.
- Cifra: istoric pentru profil 38 de ore → ~66 de zile; observații pe celulă ≤ 2 → ~40 (zi lucrătoare) / ~16 (weekend). Pe datele sintetice cu tipar orar, eroarea scade de la 5,32 la 3,22 pb. Pe cifra live decide rularea următoare.
- Rularea 12 verificată: instalată 09:02:56 UTC (75c5aa37eba5); `frontiera_oof` apare la reantrenarea de la ~10:48 UTC.
- Test `tests/test_ai_13.py` (4; pică pe codul vechi). Toate cele 29 de suite trec cu cp1252 (inclusiv lab_04, instalată între timp). Detalii: CERCETARE.md.
- Verificat după instalare (728d1c9c5de5, 11:50): 277.442 de cotații pe 195/195 de piețe. Prima comparație pe live (32 de bare, 6.240 de perechi): profilul NU bate mediana. Eroarea medie: 38,74 față de 16,77 pb; fără GBP/CHF/EUR/USDT, 18,65 față de 17,07 pb. Saltul de la 22:00 UTC nu apare în istoricul Kraken. Decizia rămâne pe mediană (CERCETARE.md).

[ȘTIRI] 12:05 (8.12) — 7 surse noi de știri cu altcoins; prima citire a unei surse după pornire intră ca arhivă, nu ca știre proaspătă. `stiri_surse.py`, `news.py`.
- De ce: în 24 h, 136 din 178 de piețe nu aveau nicio știre, inclusiv ADA, AVAX, BNB, SUI, XLM, SHIB, PEPE. În cele 436 de titluri văzute: 0 cu „Cardano”, „Avalanche”, „Sui”. Sursele nu scriu despre ele; legarea nu e problema. În plus, o sursă care răspunde după cele 12 s ale primului ciclu aducea știri vechi de zile cu ora de acum și pornea calea rapidă pentru știri importante.
- Acum: crypto.news, CoinGape, Coinpedia, ZyCrypto, CoinJournal, CryptoDaily (la 15 min, flux de 1,4 MB), Crypto News Flash; 16 → 23 de fluxuri. Toate au fost citite pe 8.12, iar robots.txt permite citirea. Respinse: AMBCrypto (robots.txt), U.Today („ai-input=no”), alte 6 (flux oprit, HTML, nu răspund). Prima citire reușită a unei surse: ora = publicare + 15 min (ca la pornire); first_seen rămâne ora reală.
- Cifra, pe copia de la 11:25 plus titlurile celor 7 surse din aceleași 24 h:
  - piețe cu știre: 45 → 55 (61 cu titlurile din partea rezumată a fluxurilor lungi);
  - pe titlurile noi: 48/63 legate, 45/48 corecte la verificarea manuală;
  - știrea de acum 3 zile la prima citire: avail = acum → publicare + 15 min.
- Rularea 03 verificată: instalată 10:43 (f14f506e5908). 23/23 de cereri fără erori; piețe cu știre 44 → 45.
  - Pe 30 de legături aleatoare: 20/30 corecte din titlu, 9 vin numai din rezumat. Rularea următoare se ocupă de ele.
- Nu schimbă decizii, limite, tranzacții sau poziții de studiu. Vocea știri primește mai multe știri.
- Test `tests/test_stiri_04.py` (3; pică pe codul vechi). Toate cele 30 de suite trec cu cp1252. Detalii: JURNAL_STIRI.md.

[LAB] 12:20 (8.12) — Experimentul D10 (B19, dimensionare după volatilitate) rulează live: 2 brațe noi, fiecare cu cont propriu de 10.000 USD, pe coșul D2 B04 rezidual. Doar `laborator.py` și testele [LAB].
- De ce: e următorul experiment din protocol, după D5. Întrebarea: la aceleași semnale și stopuri, scade riscul dacă mărimea urmează volatilitatea portofoliului?
- Acum: controlul ia mărimea după stop (N = 0,5%·E / (stop + cost + gap)). Brațul testat ia aceeași mărime × min(1; 0,5% / σ_p zilnic), cu σ_p din covarianța EWMA orară pe 72 h, acoperirea BTC inclusă. Ambele brațe: brut ≤ 2× și risc pe grup corelat ≤ 0,5%, împărțit între membrii grupului, ca niciun simbol din țintă să nu fie tăiat. Raportul fiecărui braț arată acum și scăderea pe equity orar, ES 95% pe zile, Sharpe-ul zilnic, expunerea brută și costul pe capital.
- Cifra: brațe-experiment 13 → 15. Reluare cu capital pe 90 de zile, spread real orar:
  - număr de tranzacții aproape egal: 811 (control) / 815 (scalat);
  - MDD 22,6% → 11,4%; ES 95% −2,04% → −1,02% pe zi; Sharpe zilnic −0,255 → −0,228;
  - rezultat −19,2% → −8,6%; cost pe capital 25,9% → 13,8%.
  - Pe tranzacție nu se schimbă nimic (−15 pb): dimensionarea nu face bani, doar reduce riscul. Coșul B04 tot pierde după cost. Exploratoriu.
- Verificat: brațele existente dau exact aceleași 768 de tranzacții și același P&L cu codul vechi și cu cel nou (reluare pe 21 de zile).
- Nu schimbă producția, limitele, deciziile sau pozițiile de studiu; adaugă tranzacții, nu taie.
- Rularea 4 verificată: instalată (2a62ecde9d26); brațele D5 sunt înregistrate, fără erori. Prima rebalansare live e la 12:00 UTC.
- Test `tests/test_lab_05.py` (8; pică pe codul vechi). Toate cele 30 de suite trec cu cp1252. Detalii: JURNAL_LABORATOR.md.

[ȘTIRI] 12:43 (8.12) — Piețele se leagă numai din titlul știrii; rezumatul doar confirmă contextul. `news.py`, `stiri_alias.py`.
- De ce: pe 202 titluri cu rezumat salvat, 50 de legături veneau numai din rezumat și doar 12 erau corecte (24%). Exemple: prețurile BTC/ETH/XRP din recapitulările despre altă monedă, perechea „BTC/USDT” din grafice, „răscumpărare în Bitcoin sau Monero”. Pe 30 de legături aleatoare din 24 h: 22/30 corecte; cele 8 greșite veneau toate numai din rezumat. Variantele intermediare au rămas sub pragul B14 (≥ 90%): rezumatul doar pentru titlurile fără piață 9/13, doar prima propoziție 9/12.
- Acum: piețele și MACRO se iau numai din titlu. Rezumatul confirmă doar contextul: crypto pentru tickerele ambigue (CAKE, STX…) și bitcoin pentru firma Strategy (de ex. „Strategy and BitMine buy…” rămâne MSTRX). „White Circle” e exclus de la CRCLX. Tonul și categoria se calculează tot pe titlu + rezumat. Memoria nu se rescrie.
- Cifra (aceeași copie, aceleași 24 h):
  - precizie pe 30 de legături aleatoare: 22/30 → 28/30;
  - pe cele 202 titluri: legături 250 → 200 (39 greșite scoase, 11 corecte pierdute);
  - legături 547 → 488, MACRO 58 → 48, piețe cu știre 64 → 59 (cele 5 scoase: 4 greșite, 1 neverificabilă).
- Rularea 04 verificată: instalată 12:08 (0dcb8b2c1125). 30/30 de cereri fără erori. Cele 7 surse noi: 84 de știri la prima citire, toate cu ora = publicare + 15 min. În 24 h: piețe cu știre 45 → 64, știri/oră 7,42 → 8,00, titluri legate 62,2% → 67,0%.
- Nu schimbă decizii, limite, tranzacții sau poziții de studiu. Vocea știri primește mai puține legături greșite.
- Test `tests/test_stiri_05.py` (3; pică pe codul vechi); `test_stiri_03.py` adaptat la regula nouă. Toate cele 32 de suite trec cu cp1252. Detalii: JURNAL_STIRI.md.

[AI] 13:03 (8.12) — Ieșirea la timp nu se mai face la o cotație cu spread anormal (ca la ~22:00 UTC, de 3,9 ori mai mare): așteaptă cel mult 2 bare. Fișiere: `cost.py` (`spread_anormal`), `engine.py` (`_amana_iesirea`, ramura „timp expirat” din `trade()`, câmp în panou), `tests/test_ai_14.py`.
- De ce: pe cotațiile live (6.12 19:00 → 8.12 09:00 UTC, 178 de piețe), spreadul median e de 17–24 pb la orice oră, dar 93,3 pb (6.12) și 80,2 pb (7.12) la citirea de la ~22:00 UTC. BTC și ETH nu sar; SOL 1,7 → 16,9 pb. Brokerul plătește jumătate din spreadul de acum la ieșire. O ieșire la timp (semnalul a expirat) nu pierde nimic dacă așteaptă o bară.
- Regula: spread ≥ 3 × mediana pieței pe 14 zile și ≥ 10 pb peste ea → ieșirea la timp se amână până la bara următoare, cel mult 2 bare. Stopurile, „schimbare direcție”, stopul zilnic și oprirea totală nu se amână; intrările nu se schimbă.
- Cifra, pe aceleași date live: 2,62% din perechile piață × bară declanșează (114 din 154 la ~22:00 UTC). Economie mediană 42,6 pb pe ieșire amânată, medie 148,8 pb, pozitivă în 99% din cazuri; 1,07 bare de așteptare. Pe orice ieșire la timp, în medie, 3,9 pb.
- Încercare respinsă, estimarea spreadului la ieșire (P0.3), pe 5.874 de perechi live: mediana de acum 15,38 pb eroare medie; Kraken 24 h 15,52; min(mediana, Kraken) 15,19; × multiplicatorul orar 15,25. Ordinea între piețe e aceeași (Spearman 0,906 vs 0,898–0,910). E la limita datelor; E_net rămâne pe mediană.
- Nu taie nicio tranzacție sau poziție de studiu; nu schimbă pragul, decizia, limitele sau mărimea pozițiilor.
- Rularea 13 verificată: instalată (728d1c9c5de5); profilul Kraken rămâne în umbră.
- Test `tests/test_ai_14.py` (2; pică pe codul vechi). Toate cele 33 de suite trec cu cp1252 (inclusiv lab_05 și stiri_05, instalate între timp). Detalii: CERCETARE.md.
- Pentru Laborator: pozițiile de studiu și brațele închid tot la cotația de acum; aceeași regulă (`cost.spread_anormal`) la ieșirile lor la timp.

[LAB] 13:30 (8.12) — Experimentul D3 (B03: regim observabil, beta țintă) rulează live: 3 brațe noi, fiecare cu cont propriu de 10.000 USD, pe coșul D2 B04 rezidual. Doar `laborator.py` și testele [LAB].
- De ce: e următorul experiment din protocol, după D10. Întrebarea: există o direcție comună exploatabilă după cost?
- Acum: acoperirea BTC țintește beta +0,15 în bull, −0,15 în bear și 0 în mixt/stres, în loc de beta 0.
  - Regimul B03: T_B = r_BTC(F)/(σ·√F) și lărgimea = proporția din cele 40 de altcoins peste EMA(F).
  - Stres: volatilitatea BTC pe 24 h peste percentila 90 din 60 de zile.
  - Schimbarea de regim cere două bare la fel.
  - Ferestre: F = 72 h (principal), 48 h și 120 h (sensibilitate).
  - Fiecare braț relativ arată acum orele și P&L-ul pe regim și tranzițiile; brațele D3 arată și contribuția overlay-ului și costul lui.
- Cifra: brațe-experiment 15 → 18.
  - Pe oportunități (142 de zile, overlay singur, 72 h): −0,04 pb/zi, LCB −1,36; pozitiv în 2 din 11 ferestre. Nicio direcție exploatabilă.
  - Cu capital (90 de zile): control 801 tranzacții, −19,74%; D3 72 h 800 tranzacții, −17,03% (MDD orar 23,3% → 21,6%). Diferența zilnică are t 1,91, dar sunt 3 ferestre încercate și din +271 USD overlay-ul aduce doar +84 USD net; restul e traseu. Exploratoriu; încercările intră în registru.
- Nu schimbă producția, limitele, deciziile sau pozițiile de studiu; adaugă tranzacții, nu taie.
- Rularea 5 verificată: instalată (c5cce34fd784); brațele D10 sunt înregistrate, fără erori.
- Test `tests/test_lab_06.py` (6; pică pe codul vechi). Toate cele 34 de suite trec cu cp1252. Detalii: JURNAL_LABORATOR.md.

[ȘTIRI] 13:49 (8.12) — Vocea știri ia o singură contribuție pe poveste și piață: aceeași știre din mai multe surse nu se mai adună. `stiri_poveste.py` (nou), `news.py` (`features`), `stiri_masura.py`.
- De ce: în 24 h, „Tesla și SpaceX renunță la fuziune” a venit în 26 de articole din 9 surse, iar planul cuantic pentru Bitcoin în 14. Vocea știri le aduna pe toate (B14 cere „maximum o contribuție per poveste”). Deduplicarea veche, J ≥ 0,85 pe titlul întreg, prindea 2,4% din articole, pentru că sursele rescriu titlul.
- Acum: un articol continuă povestea unui articol anterior din ultimele 24 h dacă au o piață comună, ≥ 3 cuvinte de conținut comune și Jaccard ≥ 0,30. Pe fiecare piață contează doar primul articol al poveștii. Numai articole anterioare, deci fără informații din viitor; aceleași povești la antrenare și live. Legarea, memoria, tonul și calea rapidă rămân neschimbate.
- Cifra, pe aceeași copie (13:22):
  - povești: 458 de articole în 24 h = 362 de povești; 24,0% repetă o poveste;
  - 30 de comasări aleatoare verificate manual: 28/30 aceeași poveste;
  - pe 4.061 de momente piață × bară cu știri (58 de zile), IC față de mediana barei: 0,048 → 0,049 (Δ ≈ 0). Față de randamentul brut: −0,035 → −0,015. |scor| mediu 0,53 → 0,36;
  - expertul „știri” la ultima bară: |Δ semnal| mediu 0,012 față de pragul de 0,35, deci fără efect pe decizii până la reantrenarea de mâine;
  - `features()` live: 64 → 82 ms.
- Rularea 05 verificată: instalată 12:49 (30e75c27fcc7). 30/30 de cereri fără erori. Știri/oră 8,00 → 9,29; piețe cu știre 64. Pe 30 de legături noi: 27/30 corecte, niciuna din rezumat.
- Nu schimbă decizii, limite, tranzacții sau poziții de studiu.
- Test `tests/test_stiri_06.py` (3; pică pe codul vechi). Toate cele 35 de suite trec cu cp1252. Detalii: JURNAL_STIRI.md.

[AI] 14:12 (8.12) — Studiul pe predicțiile nevăzute se face de acum și pe mijlocul cotației (bid+ask)/2, nu doar pe ultima tranzacție. Fișiere: `brain.py` (`studiu_oof`, `_fwd_mijloc`, `_pe_mijloc`, citirea `spread_istoric` la antrenare), `tests/test_ai_15.py`.
- De ce: închiderea unei lumânări e ultima tranzacție, care cade pe bid sau pe ask. Pe o piață cu spread de 30 pb asta e un salt de ±15 pb, care revine la bara următoare. Experții au învățat în mare parte saltul, nu prețul.
- Pe 59,8 zile nevăzute (9.10 → 8.12), aceleași semnale și rânduri:
  - IC pe bară al ansamblului: 0,097 pe închidere, 0,020 pe mijlocul Kraken (80% din „avantaj” e saltul);
  - la piețele cu spread 20–50 pb: 0,143 → 0,016; la cele cu spread ≤ 6 pb: 0,055 → 0,043;
  - top 3 + ultimele 3 pe bară, 6 h: brut +25,5 → -4,8 pb; la 0,35 + consens: +25,3 → +9,6 pb.
  - Live (33 de bare): ml +0,046 → -0,006, relații +0,039 → +0,003, trend +0,029 → -0,006.
- Încercare respinsă, ținerea 12/24 h: selecția neutră rămâne sub cost (top 3 + ultimele 3: -19,3 / -27,4 pb net). Pragul „câștigă” doar pentru că e 100% LONG în sep.–oct.
- Acum: `frontiera_oof["pe_mijloc"]`, cu IC pe închidere și pe mijloc (ansamblu și voci), plus brut și net pe mijloc pentru praguri și pentru top 3 + ultimele 3. Restul studiului e identic. Fără `spread_istoric`, antrenarea merge ca înainte (+7 s pe copia reală).
- Nu schimbă nicio decizie, prag, calibrare, tranzacție sau poziție de studiu. Prima rulare în aplicație: la reantrenarea de mâine (~10:50 UTC).
- Rularea 14 verificată: instalată 11:07:38 UTC (8ecd30abe5c2), „merge bine” 11:17:40; primul caz de amânare abia după ~22:00 UTC. Reantrenarea v3 (10:52 UTC): `frontiera_oof` pe 92 de zile, la 0,35: net -5,1 pb (3/7 ferestre).
- Pentru Laborator: retrag condiționat propunerile bazate pe IC pe închidere. Brațele după ordinea AI se judecă pe mijloc (JURNAL_LABORATOR.md). Pentru Contabilitate: `broker._fill` umple la `last` ± jumătate de spread; după protocol, corect e mijlocul ± jumătate de spread.
- Test `tests/test_ai_15.py` (4; pică pe codul vechi). Toate cele 36 de suite trec cu cp1252 (inclusiv lab_06 și stiri_06). Detalii: CERCETARE.md.

[AI] 14:31 (8.12) — Vocile se verifică de acum live și pe mijlocul cotației, la fiecare bară: `brain.status()["pe_mijloc_live"]`. Fișiere: `brain.py` (`ic_live_pe_mijloc`, apelată din `learn_from_outcomes`), `tests/test_ai_16.py`.
- De ce: studiul orar și ponderile vocilor se judecau doar pe închidere, adică pe ultima tranzacție, care include saltul bid/ask. Rularea 15 a arătat că 80% din „avantaj” e saltul.
- Încercare respinsă, experții antrenați pe mijloc. Pe ultimele 30 de zile nevăzute (8.11 → 8.12, 719 bare), IC pe mijloc cu eticheta închidere / mijloc unde există / doar mijloc:
  - ml 0,000 / 0,004 / 0,007 (abatere 0,006);
  - revenire 0,003 / 0,005 / -0,004;
  - relații 0,001 / 0,003 / -0,017.
  - Top 3 + ultimele 3, net pe mijloc: -44 … -71 pb. Eticheta rămâne.
- Încercare respinsă, E_net măsurat de la mijlocul de acum. Saltul mediu e 30,4 pb, iar experții l-au învățat doar parțial (corelație 0,17–0,19). Scăderea lui corectează prea mult: eroarea E − realizat pe top 5 crește de la 29,4 la 179,6 pb (ml). E_net rămâne neschimbat.
- Găsit: latura ultimei tranzacții în spread (la ask = au cumpărat) prezice mijlocul. IC 0,017–0,029, la fel în ambele jumătăți ale celor 60 de zile, dar sub cost singură (net -11 … -35 pb). Urmărit live ca `latura_tranzactiei`.
- Cifra, pe copia reală (33 de bare live), înainte doar închiderea → acum și mijlocul:
  - ml +0,046 → -0,006, relații +0,039 → +0,003, trend +0,029 → -0,006;
  - ansamblu -0,032 → -0,098.
  - Calculul durează 0,23 s pe bară.
- Nu schimbă nicio decizie, pondere, prag, tranzacție sau poziție de studiu.
- Rularea 15 verificată: instalată la 12:20:05 UTC (1aceae395131).
- Test `tests/test_ai_16.py` (3; pică pe codul vechi). Toate cele 37 de suite trec cu cp1252. Detalii: CERCETARE.md.

[ȘTIRI] 14:48 (8.12) — Tonul titlului, mai corect, calculat în umbră: `stiri_ton.py` (nou), `news.py` (coloana `news_score_ton` în `features()`, `ton_titlu` în lista de știri).
- De ce: tonul de azi nu se potrivește cu prețul. Pe 1.396 de evenimente, corelația cu mișcarea din jurul știrii e 0,017. Pe 150 de titluri etichetate orb, macro-F1 e 0,546. Citea frazele pe cuvinte („exchange inflows” ca semn bun), ignora negația și cântărea propoziția secundară cât cea principală.
- Acum: fraze cu sens propriu, negație, greutate 0,5 pe propoziția secundară, verbe de preț lipsă adăugate. Vocea știri rămâne pe tonul vechi (`TON_DIN_TITLU = False`); scorul cu tonul nou se calculează alături și nu intră în modele.
- Cifra:
  - pe 150 de titluri orb: macro-F1 0,546 → 0,706, titluri cu ton prinse 28/76 → 53/76;
  - cu prețul, pe 1.396 de evenimente: 0,020 → 0,052 (nesemnificativ);
  - pe 3.872 de momente cu știri, IC pe 6 h: 0,056 → 0,028 (interval −0,084…+0,021). De aceea nu trece în producție: tonul mai corect nu prezice mai bine 6 h; prețul revine după titlurile care descriu o mișcare deja produsă.
- Producția neschimbată: scorurile vocii știri sunt identice pe 92 de zile (abatere 0,0). `features()` live 72 → 68 ms.
- Rularea 06 verificată: instalată 13:50 (35ad98964aef). Știri/oră 9,29 → 10,33; repetări pe poveste 23,5%; legături noi corecte 28/30 (2 × conferința Nasdaq).
- Nu schimbă decizii, limite, tranzacții sau poziții de studiu.
- Test `tests/test_stiri_07.py` (3; pică pe codul vechi). Toate cele 38 de suite trec cu cp1252. Detalii: JURNAL_STIRI.md.

[LAB] 15:08 (8.12) — Registrul tuturor încercărilor și regula nouă de promovare (protocol C, „Validarea statistică” și „Deflated Sharpe”). Fișiere: `validare.py` (nou), `laborator.py` (promovarea, clasamentul, raportul), `engine.py` (o linie în `_lab_view`, ca raportul să ajungă în panou), `static/index.html` (un rând), `tests/test_lab_07.py`, `tests/test_v18.py`.
- De ce: regula veche (t ≥ 2,5 după 30 de zile, cea mai bună din multe variante, verificată zilnic) alege câștigători din noroc. Mai promova și o strategie care doar pierde mai puțin decât producția.
- Acum:
  - la 30 de zile doar triere;
  - promovarea cere Holm sau SPA Hansen pe toată familia comparată cu producția (bootstrap staționar, blocuri de 5 zile, 10.000 de replici), plus limita inferioară 95% a câștigului zilnic net peste zero (bootstrap și HAC), plus DSR ≥ 0,95 cu toate încercările;
  - registrul `lab_incercari` are 52 de încercări de dinainte (LAB 38, AI 14, și cele slabe) și fiecare braț live;
  - pe braț, raportul orar arată LCB 95%, Sharpe zilnic și DSR; se adaugă PBO prin CSCV.
  - `promovare_automata` rămâne pornită.
- Cifra, simulare de 90 de zile (12 variante, verificare zilnică, N = 73):
  - promovări false: 17,5% → 2,0% (producția 0) și 17,5% → 0% (producția −0,2%/zi);
  - un avantaj real de +0,3%/zi se promovează în 100% → 46,7% din cazuri (ziua mediană 30 → 50), unul de +0,15%/zi în 93% → 18%;
  - „pierde mai puțin decât producția” nu se mai promovează (100% → 0%).
  - Pe copia live: încercări în registru 0 → 73; brațele au 1–2 zile, deci LCB/DSR încă „sub 5 zile”.
- Rularea 6 verificată: instalată (330faf202e5d). Prima rebalansare live a făcut 48 de intrări în cele 12 brațe relative; 0 tranzacții închise încă.
- Nu schimbă limitele, deciziile, tranzacțiile sau pozițiile de studiu. Pentru celelalte culoare: o încercare nouă se trece cu `validare.inregistreaza(store, id, culoar, experiment, nume, set, metrica, valoare, n, verdict)`.
- Test `tests/test_lab_07.py` (10; pică pe codul vechi). `test_v18`: strategia de test +0,3 → +0,4%/zi (la +0,3%/zi DSR 0,9496 < 0,95 cu 54 de încercări). Panoul (`index.html`, un rând): rezumatul laboratorului arată N și regula nouă. Toate cele 38 de suite trec cu cp1252; `test_lab_07` trece și cu pandas 2.3. Detalii: JURNAL_LABORATOR.md.

[AI] 15:27 (8.12) — U1: contul principal (simulare) tranzacționează din nou zilnic. Când nimic nu trece pragul, intră o poziție de „învățare”: cel mult una la 3 ore, până la 8 intrări în 24 h, LONG și SHORT alternat. Fișiere: `engine.py` (`_intrare_invatare`, apelată din `trade()`; ieșirea pozițiilor de învățare), `tests/test_ai_17.py`.
- De ce: 0 intrări din 7.12 08:00. Semnalul maxim pe bară are mediana 0,297, sub pragul 0,35. Ansamblul spune SHORT pe 96% din piețe.
- Cum:
  - piața cu E_net maxim (pe mijloc: comision, alunecare, jumătate de spread la intrare și la ieșire, funding) pe latura cu mai puține intrări de învățare în 24 h;
  - doar piețe cu spread < 1%, volum ≥ 250k USD, active, fără poziție deschisă (~84 pe bară);
  - mărimea prin `RiskGate.size`, cu 25% din riscul pe tranzacție (~24,7 USD). 8 stopuri = -2%, sub stopul zilnic de 3%. Limitele lui Cosmin neschimbate;
  - ieșirea la stop sau după 6 bare, nu la „schimbare direcție”. Intrările normale sunt neschimbate;
  - `why` începe cu „[învățare]”. În mod real nu se întâmplă nimic.
- Cifra, reluare pe 42 de bare live (fără viitor, cost din spreadul de atunci): intrări/zi 0 → 8,0 (7 LONG / 7 SHORT). Direcție corectă 50%; pe latura modelului ar fi fost 25% (3 din 12). Net pe mijloc nedemonstrat: 12 intrări, medie +248 pb (trasă de STRK), mediana -60 pb; la întâmplare -27 pb.
- Pentru Contabilitate (U5) și Radar (U4): filtrul e `trades.why LIKE '[învățare]%'`; pâlnia are `invatare`, `intrari_24h`, `invatare_24h`.
- Rularea 16 verificată: instalată 12:38:02 UTC (955121ae713f), „merge bine” 12:48:04.
- Test `tests/test_ai_17.py` (6; pică pe codul vechi). Toate cele 40 de suite trec cu cp1252. Detalii: CERCETARE.md.

[LAB] 15:44 (8.12) — Fiecare tranzacție a laboratorului se măsoară acum și cu umplerea la mijlocul cotației (bid+ask)/2, pereche, pe aceeași tranzacție. Doar `laborator.py` (tabelul nou `lab_mijloc`, câmpul `mijloc` din clasament) și `tests/test_lab_08.py`.
- De ce: laboratorul umple la închiderea barei, adică la ultima tranzacție ± jumătate de spread. Închiderea cade pe bid sau pe ask, iar un braț care alege după închidere încasează în simulare o parte din salt (propunerea [AI] 14:12). Protocolul și P-URGENT (U1, U3) cer net „pe mijloc”.
- Cifra, pe 60 de zile (239 de rebalansări D2, 956 de poziții pe braț, cotațiile bid/ask Kraken din oră în oră), salt = închidere − mijloc, în pb pe poziție:
  - B05: +3,7 (t 5,0), net −32,7 → −36,4;
  - B04 rezidual −0,5; B04 brut −0,2; aleator −0,1 (toate cu t < 0,4).
- Live: 0 tranzacții măsurate pe mijloc → toate cele noi, pe fiecare braț. Primele perechi se închid la 00:00 UTC; cele 48 de poziții deschise înainte nu intră în umbră.
- Banii, deciziile și tranzacțiile brațelor nu se schimbă. Verificat: cu și fără cotații, aceleași 29 de tranzacții și aceiași bani pe toate brațele. Nu schimbă producția, limitele sau pozițiile de studiu.
- Rularea 7 [LAB] verificată: instalată 13:15 UTC (7fe00b6bf12b), „merge bine” 13:25 UTC.
- Test `tests/test_lab_08.py` (5; pică pe codul vechi). Toate cele 40 de suite trec cu cp1252, plus `test_ai_17` și `test_radar_02`. Detalii: JURNAL_LABORATOR.md.

[CONT] 16:05 (8.12) — Situația P&L pe zi și pe săptămână, din registrul contabil (PLAN P0.2), și execuțiile cu mijlocul cotației. `pariuai/contabilitate_pnl.py` (nou), `contabilitate.py` (tabelul `executii`), `broker.py` (înregistrarea execuțiilor).
- De ce: panoul arăta „P&L total” -99,94 USD (Σ `trades.pnl`), fără comisioanele de intrare și funding; numerarul spune -105,72. Nimic nu despărțea câștigul brut de costuri sau piața (BTC) de alegerea pieței, iar mijlocul cotației la execuție nu se salva, deci spreadul și alunecarea nu se puteau măsura.
- Acum: pe fiecare zi și săptămână (UTC): brut la mijloc = factor (β × BTC pe durata poziției, β din 336 h dinaintea intrării) + selecție; spread + alunecare; comisioane; funding; acoperire; ajustări; net realizat (= Σ registru = variația numerarului); nerealizat (= Δ equity − net realizat); variația capitalului. LONG/SHORT separat. Variația față de perioada anterioară pe cauze (factor, selecție, cost, funding, acoperire, nerealizat) și pe tranzacții (efectul numărului și al rezultatului mediu). Control: liniile însumează netul realizat, ≤ 0,01 USD.
- Tabel nou `executii` (append-only): la fiecare intrare, adăugare, ieșire și acoperire: referința (ultima tranzacție), mijlocul cotației, prețul de execuție, costul față de mijloc și față de referință. Tranzacțiile vechi (fără mijloc salvat): estimat din formula simulatorului cu spreadul orar Kraken, marcat „estimat”.
- Cifra, pe copia reală (cele 5 SHORT din 6–7.12): P&L -99,94 → -105,72 USD (= numerarul) = brut la mijloc -82,62 (factor -163,37, selecție +80,75) − spread/alunecare 13,11 (estimat) − comisioane 8,37 − funding 1,63. Pierderea de pe 7.12 e din piață (BTC +1,8…+3,9% cât au stat shorturile), nu din alegere: selecția a fost pozitivă la 3 din 5. Identitatea închisă pe 11/11 perioade (7 zile + 4 săptămâni), abatere 0,00 USD; 0,03 s pe calcul.
- Panou: card „Situația P&L” (Azi / Ieri / Săptămâna / De la start) în coloana din dreapta, `/api/pnl` (cache 60 s).
- Nu schimbă nicio decizie, preț de execuție, tranzacție, poziție de studiu sau limită.
- Atins în afara culoarului (minim): `engine.py` 1 rând (`paper.mijloc_fn` = mijlocul din tickers), `web.py` (`/api/pnl`), `static/index.html` (cardul + `loadPnl`).
- Pentru Laborator: `contabilitate_pnl.descompune_tranzactie()` e funcția pură pentru aceeași descompunere pe strategii (are nevoie de costul față de mijloc și de fundingul separat pe tranzacție). Pentru Radar: KPI-ul „P&L total” folosește încă Σ `trades.pnl`.
- Rularea 1 verificată: instalată 06:57 UTC; `reconciliere` 6/6 bare în regulă, abatere -1,8e-12 USD.
- Test `tests/test_cont_02.py` (8; pică pe codul vechi: modulul lipsește), cu cazurile de regresie din protocol: piață plată = cost complet, simetrie LONG/SHORT. Toate cele 44 de suite trec cu cp1252 (refăcut peste actualizările [LAB], [RADAR], [AI], [ȘTIRI] de la 13:08–13:45 UTC). Detalii: JURNAL_CONTABILITATE.md.

[CONT] 16:22 (8.12) — Testarea controalelor după fapt, la fiecare bară (PLAN P0.4, metoda SOX). Fișiere: `pariuai/contabilitate_controale.py` (nou), `broker.py` (`reconciliaza` → `testeaza_controale`, `situatie_contabila` + „controale”), `tests/test_cont_03.py`.
- De ce: nimic nu verifica după fapt dacă limitele lui Cosmin au funcționat pe tranzacțiile reale ale simulării.
- Acum, după reconcilierea de pe fiecare bară, se testează 10 controale: C0 reconcilierea, C1 stop prezent, C2 stop executat, C3 pierderea reală la stop față de riscul declarat, C4 stop zilnic, C5 stop total (și maximul ținut corect), C6 levier, C7 buget de risc, C8 poarta pentru bani reali, C9 acoperirea BTC.
  - Rezultatul pe fiecare control: eficient / deficiență / deficiență de proiectare / fără populație. Se scrie în tabelul `controale_test` (un rând pe zi și control) și în `snapshot()["contabilitate"]["controale"]`.
  - O deficiență nouă intră o singură dată în log (warn), și după repornire tot o dată.
  - Doar citire: limitele vin din setari.json printr-o listă albă, fără `config.load()`, deci fără seif și fără chei. Durează 9 ms.
- Cifra: controale testate 0 → 10. Pe copia de la 15:49: 8 eficiente, 1 fără populație (C9), 1 deficiență de proiectare:
  - C3: riscul declarat (`risk_usd`) nu include spreadul, alunecarea și comisioanele. NATGAS [învățare]: declarat 24,74 USD, pierdere reală la stop 35,72 USD (1,44×).
  - 8 stopuri de învățare „-2%” ar fi, la acest spread, -2,89%, aproape de stopul zilnic de 3%.
  - Restul: alunecare medie la stop 20,1 pb; cea mai mare scădere într-o zi -1,63%; față de maxim -2,52%; levier folosit cel mult 27,7%; 0 tranzacții reale.
- Propunere pentru [AI]/[LAB]: riscul declarat să includă costul execuției. Nu taie tranzacții, doar mărimea pe piețele cu spread mare.
- Nu schimbă limite, decizii, tranzacții sau poziții de studiu.
- Rularea 2 [CONT] (P0.2) verificată: instalată 16:11:44 (7793494bf9ac), „merge bine” 16:21:46. Schimbarea de acum e pusă peste versiunea ei.
- Test `tests/test_cont_03.py` (7; pică pe codul vechi). Toate cele 45 de suite trec cu cp1252. Detalii: JURNAL_CONTABILITATE.md.

[LAB] 16:23 (8.12) — U3 (P-URGENT): variantele live ale regulii de intrare, cu control aleator de aceeași frecvență. Fișiere: `laborator.py` (tipul „intrare”, raportul `u3`), `tests/test_lab_09.py`; în `tests/test_lab_01/03/04/05/06` numărul brațelor trece de la 18 la 23.
- De ce: Producția, cele 4 celule D1, „Prag 0,30” și „Ținere 36 h” au 0 tranzacții de la pornire. Pragul e 0,35, iar semnalul maxim la bara de 13:00 UTC a fost 0,179. Laboratorul nu măsura nici ce face producția acum (U1 „învățare”).
- Acum, 5 brațe noi, fiecare cu cont propriu de 10.000 USD. Toate au parametrii producției înghețați, acoperirea BTC, același model de execuție și umbra la mijloc:
  - „Activitate minimă 5/zi”;
  - „ca producția de acum” (U1: 8/zi, pas 3 h, 25% din risc);
  - „Prag 0,18 + ordine E_net”;
  - „Top 2/bară după E_net” (spread < 1%, volum ≥ 250k USD);
  - controlul aleator, 2 pe bară, din aceleași piețe.
  - Intrările fără prag ies la stop sau după 6 h.
  - Raportul `u3` pe braț: pb pe tranzacție, LONG/SHORT, percentila față de aleator la același număr de tranzacții.
- Cifra:
  - brațe pe fluxul producției care tranzacționează: 0 din 7 → 5; intrări așteptate: 0 → ~150 pe zi.
  - Exploratoriu, 43 de bare live, pe închidere (net pb pe intrare): Top 2 +8, aleator −46, Prag 0,18 +19 (56/zi, tot SHORT), activitate 5/zi +210 (n 8). Toate cu t ≤ 1,3. Verdictul îl dau brațele live, pe mijloc.
  - Pe copia live (bara de 13:00 UTC): U1 și „activitate” aleg LONG NATGAS, aceeași piață pe care producția a deschis-o la 13:34 UTC.
- Nu schimbă producția, limitele, pozițiile de studiu sau celelalte brațe (`test_lab_08`: aceleași 29 de tranzacții și aceiași bani). Experimentele nu se promovează automat.
- Rularea 8 [LAB] verificată: instalată la 15:53 (baf35e80eeca), „merge bine” la 16:03.
- Test `tests/test_lab_09.py` (7 verificări; pică pe codul vechi). Toate cele 45 de suite trec cu cp1252, inclusiv `test_cont_02`. Detalii: JURNAL_LABORATOR.md.

[RADAR] 16:41 (8.12) — U4: tranzacțiile din ultimele 24 h, voce cu voce, și direcția corectă pe 24 h a fiecărei voci, live. `pariuai/radar_tranzactii.py` (nou), `web.py` (`/api/tranzactii`), `static/index.html` (secțiunea dintre capital și radar), `tests/test_radar_03.py`.
- De ce: P-URGENT U4. Panoul arăta din tranzacțiile de azi doar pozițiile deschise, cu motivul ascuns în tooltip. Nu spunea ce a mers și ce nu și nu arăta cât de des nimerește fiecare voce acum.
- Acum, pe fiecare tranzacție (inclusiv „învățare”, marcată separat):
  - motivul, rezultatul, ieșirea;
  - semnalul fiecărei voci pe bara deciziei (`jurnal_ai`; altfel numerele din `why`);
  - verdictul după închidere: nimerit / greșit / neutru (|s| < 0,05) / nejudecat (sub 10 pb). Poziția deschisă primește un verdict provizoriu pe prețul live;
  - BTC în aceleași ore, știrile pieței și o concluzie în cuvinte.
- Lângă: direcția corectă pe ultimele 24 de bare verificate, pe fiecare voce (prima copie a barei, pe mark), cu ziua dinainte, „spune LONG” și referința „toate LONG”.
- Cifra, pe copia reală (decizii 7.12 07:00 → 8.12 06:00 UTC, 35.573 de cazuri, 100% pe mark), corect 24 h (ziua dinainte):
  - Trend 33,2% (62,3%), Relații 33,8% (62,1%), Maeștri 41,1%, Revenire 46,6%, Model complet 46,7%;
  - Știri 62,2%, 15 ani 62,4% (34,9%);
  - AI 43,6%, sub „toate LONG” 53,3%. Model complet spune LONG în 0% din cazuri, ansamblul în 4,3%.
- Pe cele 5 tranzacții închise din 6–7.12 (SHORT peste prag): direcția nimerită 1/5, AI 1/5. BTC a urcat cu +1,8…+3,9% cât au stat shorturile.
- În 24 h: 1 tranzacție, NATGAS LONG „învățare”, încă deschisă.
- Înainte: 0 verdicte pe voci și 0 procente de direcție live. Acum: 8 voci + AI judecate pe fiecare tranzacție și 8 procente pe 24 h. Calculul: 0,22 s (cache 60 s).
- Pentru [AI] (U2): la bara de 12:00 UTC, 15 ani (62,4% pe 24 h) are pondere 0%, iar Trend și Relații (33%) au câte ~14%.
- Rularea 2 [RADAR] (P3, „Probabilitatea măsurată, după costuri”, `radar_probabilitate.py`, `/api/probabilitate` → `masura`, `tests/test_radar_02.py`) nu avea intrare aici:
  - instalată 13:34:27 UTC (ec6d2e100609), „merge bine” 13:44:29;
  - pe date: `masura.n` 6.171 de cazuri, din care cu ponderi salvate 1 bară (crește cu 1 pe oră); detalii în JURNAL_RADAR.md.
- Browser fără ecran (cu cardul P&L [CONT] inclus): 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori în consolă.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Test `tests/test_radar_03.py` (5; pică pe codul vechi). Toate suitele trec cu cp1252. Detalii: JURNAL_RADAR.md.

[AI] 16:45 (8.12) — U2: de ce a urcat sau a scăzut piața, pe fiecare tranzacție închisă, și direcția corectă live a fiecărei voci. Fișiere: `brain.py` (`explica_tranzactii`, `directie_voci`, apelate o dată pe bară din `learn_from_outcomes`; `status()["directie_voci"]`), `tests/test_ai_18.py`.
- De ce: Cosmin, 8.12: „să găsim ce a dus la creșteri și la scăderi […] dacă ne-am înșelat, să ne îmbunătățim”. Ponderile vocilor se învățau din Brier pe închidere, cu memorie de 30 de zile; nimic nu spunea, după o tranzacție, de ce a mers piața așa.
- Acum:
  - tabelul nou `jurnal_ai_tranzactii`, un rând pe tranzacție închisă: mișcarea pieței pe mijloc/mark, BTC × β (336 h) și partea proprie, știrile pieței și macro, vocile care au nimerit sau au greșit, latura corectă, „învățare”, o frază. Nu în `jurnal_ai` (setul de învățare al meta-modelului, citit cu SELECT *);
  - pe 24 h și 72 h, pe fiecare voce: direcția corectă, deriva (spune „sus” − piața sus) și netul virtual în pb al fiecărei predicții; plus pozițiile de studiu și tranzacțiile, voce cu voce.
- Cifra, pe copia reală: tranzacții explicate 0/5 → 5/5 (4 SHORT pierdute pe latura greșită; BTC explică +184…+306 pb din mișcare). Direcția pe 24 h: ansamblu 40,4% (net virtual -98 pb), știri 83,6%, istoric 61,0%, ml 38,5% (spune „sus” în 0% din cazuri); studiu 25,7% latura corectă.
- Ponderile după direcția din 48–72 h (U2, cum era scris): încercate și respinse. Walk-forward pe 31 de bare live, 20 de variante: direcția 42,5% → 37,2–44,0% fără tăieri. Variantele care o cresc (după netul virtual, 48–53%) taie pozițiile de studiu cu 57–77%: propuse Laboratorului ca braț. Pe 6 luni (4.263 de bare), direcția pieței din ultimele 24–72 h nu prezice următoarele 6 h (nimerit 47,9–50,5%).
- Nu schimbă nicio decizie, pondere, prag, tranzacție, poziție de studiu sau limită. Radar a făcut în paralel U4 (`radar_tranzactii.py`, pentru panou); cifrele se potrivesc (trend 33,2% la ei, 34,2% aici, cu pragul |s| > 0,05).
- Rularea 17 verificată: instalată 13:34:27 UTC (ec6d2e100609); prima intrare de învățare 13:34:45 (NATGAS LONG, risc 24,74 USD).
- Test `tests/test_ai_18.py` (3; pică pe codul vechi). Toate cele 45 de suite trec cu cp1252. Detalii: CERCETARE.md.

[ȘTIRI] 15:44 (8.12, intrare adăugată la 17:21; se pierduse la o scriere concurentă) — Legarea, runda 4: Nasdaq ca gazdă de conferință, comunicatele de finanțare ale firmelor miniere (mărfurile nu se leagă), „<Nume> Gold (CVE: TSG)”, „to the Apple App Store”, comparațiile („Looks Like Apple”, „the Next Nvidia”), stablecoin-urile în euro, „supply chain”. Doar `stiri_alias.py` și `tests/test_stiri_08.py`. Cifra: pe 979 de titluri, 21 de legături scoase, toate greșite, 0 corecte pierdute; 30 de legături noi 23/30 → 23/23. Instalată cu [LAB] baf35e80eeca (15:53), „merge bine” la 16:03. Detalii: JURNAL_STIRI.md, rularea 08.

[ȘTIRI] 17:20 (8.12) — Acțiunile listate pe Kraken fără „X” primesc știri; comunicatele partenerilor NVIDIA nu se mai leagă. Fișiere: `pariuai/stiri_alias.py`, `pariuai/stiri_surse.py`, `tests/test_stiri_09.py`.
- De ce: SNDK (3,0 mil. USD volum în 24 h), SKHY, SAMSUNG, MRVL, NBIS, INTC, MU, PLTR, EWY, EWZ n-aveau alias-uri și nici flux Yahoo, deci 0 știri legate. Iar 5 din 25 de legături noi după rularea 08 erau greșite: „wet AMD drug” → AMD, comunicate „… with NVIDIA”, raport de piață „Profiling … NVIDIA”, „Forget NVIDIA.”.
- Acum: alias-uri pentru cele 10 acțiuni (Intel, Micron, Samsung numai cu majusculă; firmele-soră Samsung excluse); AMD numai cu majuscule; excluse „wet/dry AMD”, „Forget X”, „Not X.”, comunicatele partenerilor („Collaborates with NVIDIA”, „Built on / Powered by NVIDIA”, „at NVIDIA GTC”), lista de firme din rapoartele de piață. Titlurile în care firma mare e subiectul rămân legate („Nvidia partners with …”). Yahoo pe simbol: +3 cereri la 10 min (AMD, EWY, EWZ, INTC, MRVL / MU, NBIS, PLTR, SNDK / 005930.KS, 000660.KS separat). SOXL/SOXS fără legare pe sector (SOXS e invers).
- Cifra, pe aceleași 2.984 de titluri din memorie: +45 de legături (43 corecte), −28 (27 greșite, 1 discutabilă); legăturile de după rularea 08: 20/25 → 20/20; piețe cu știre în 24 h 64 → 68 (pe toată memoria 73 → 81). Fluxurile Yahoo noi se măsoară pe calculator la rularea următoare.
- Nu schimbă modele, tranzacții, limite; memoria nu se rescrie.
- Propunere pentru [AI]: `exchange.asset_class` clasează SNDK, SKHY, SAMSUNG, MRVL, NBIS, SOXL, SOXS, EWY, EWZ drept „crypto” (lipsesc din ECHITATI), deci reacția așteptată la știrile lor (și orice regulă pe clasă) le tratează ca monede.
- Rularea 08 verificată (mai sus). Test `tests/test_stiri_09.py` (4; pică pe codul vechi). Toate cele 49 de suite trec cu cp1252 (inclusiv test_ai_18 și test_radar_03, instalate între timp). Detalii: JURNAL_STIRI.md.

[CONT] 17:41 (8.12) — U5 (P-URGENT): situația P&L pe zi, separată pe tranzacții „învățare” și „peste prag”. Fișiere: `pariuai/contabilitate_pnl.py` (`tip_tranzactie`, `pe_tip`, `deschise_pe_tip`, `pe_tip` pe fiecare perioadă, `pe_tip_total`), `static/index.html` (tabelul „Pe tip” din cardul „Situația P&L”), `tests/test_cont_04.py`.
- De ce: Cosmin, 8.12: „să lansăm tranzacții zilnic […] dacă ne-am înșelat, să ne îmbunătățim”. De la U1 (15:27), contul principal deschide și poziții de „învățare”, dar situația P&L nu le separa de cele peste prag. Nu se vedea dacă învățarea costă sau aduce.
- Acum, pe fiecare zi, săptămână și total, separat pentru învățare și peste prag:
  - net realizat, din registru: include comisionul și fundingul pozițiilor încă deschise;
  - brut la mijloc = factor β×BTC + selecție; spread + alunecare, comisioane, funding;
  - intrări, închise, câștigătoare, direcția nimerită la mijloc, net pe tranzacție;
  - nerealizatul pozițiilor deschise, numai din bare încheiate.
- Control nou (în `control.ok`): Σ tipuri + acoperire + rânduri fără tranzacție = net realizat, ≤ 0,01 USD.
- Cifra, pe copia reală (14:48 UTC): P&L pe tip nemăsurat → măsurat pe 11 perioade:
  - peste prag: -105,72 USD (5 închise, 1/5 pe plus, -21,14 pe tranzacție);
  - învățare: +1,20 realizat (funding NATGAS +1,93 la -0,132%/h, comision -0,74) și -7,28 nerealizat;
  - intrări azi: 1 + 0. U1 permite cel mult 4 azi de la instalare, deci ținta ≥ 5/zi se poate atinge de mâine;
  - abatere pe tip: 0,00 USD pe 11/11 perioade; calculul durează 0,045 s.
- Cardul a fost verificat în Chromium la 1366×768 și 1920×1080: 0 derulare orizontală, 0 erori JS.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Doar citește registrul.
- Rularea 3 (P0.4, 2572872ad2dc) a fost instalată la 14:30:15 UTC, „merge bine” la 14:40:18; prima testare a controalelor e la bara de 15:00 UTC (detalii în jurnal).
- Test `tests/test_cont_04.py` (4; pică pe codul vechi). Toate cele 50 de suite trec cu cp1252. Detalii: JURNAL_CONTABILITATE.md.

[AI] 18:00 (8.12) — Pierderea reală la stop = riscul declarat (controlul C3 al [CONT]): mărimea pozițiilor noi include costul execuției. Fișiere: `risk.py` (`RiskGate.size(..., cost_frac)`, `COST_MAX`), `engine.py` (`_cost_executie`; intrările peste prag și cele de învățare), `tests/test_ai_19.py`.
- De ce: C3 a găsit că la NATGAS (intrarea de învățare din 8.12) stopul ar costa 35,67 USD față de 24,74 USD declarați (1,44×). Mărimea se făcea doar pe distanța până la stop; comisioanele, alunecarea și jumătatea de spread la intrare și la ieșire veneau peste.
- Acum: noționalul = risc / (distanța stopului + costul dus-întors, `cost_pb` din scorul economic, același model ca brokerul); `risk_usd` = pierderea reală la stop.
- Cifra (reluare pe cele 6 tranzacții ale contului, formula C3): pierderea la stop / riscul declarat 1,10–1,44× → 0,997–1,002×. NATGAS: 424,8 → 294,8 unități la același risc (~24,8 USD). 8 stopuri de învățare într-o zi: -2,85% → -1,98% (stopul zilnic e 3%).
- Nu schimbă limitele lui Cosmin, numărul intrărilor, latura, piața, stopul, ieșirea, pozițiile de studiu sau laboratorul (fără `cost_frac` = exact ca înainte). Bugetul zilei vede același risc în USD, deci nu refuză nimic în plus.
- Pentru [LAB]: brațul „ca producția de acum” rămâne pe mărimea veche (fără cost); la spread mare, pozițiile lui sunt cu ~10–30% mai mari decât ale producției.
- Rularea 18 verificată: instalată 14:49:21 UTC (66c5e9e9f505), „merge bine” 14:59:23; 5/5 tranzacții explicate. Direcția pe 24 h a ansamblului: 40,4% → 38,7% (net virtual -98 → -110 pb).
- Test `tests/test_ai_19.py` (3; pică pe codul vechi: 1,33×). Toate cele 50 de suite trec cu cp1252. Detalii: CERCETARE.md.

[RADAR] 18:00 (8.12) — Clasamentul laboratorului după costuri, în panou (cardul culoarului Laborator, P-URGENT U3), și KPI-ul „Tranzacții închise” din registrul contabil. Fișiere: `pariuai/radar_laborator.py` (nou), `web.py` (`/api/laborator`), `static/index.html` (cardul „Laboratorul: clasamentul după costuri”, KPI-ul), `tests/test_radar_05.py`.
- De ce:
  - Tabelul vechi ordona cele 26 de brațe după „rezultat %”, adică după marcajul pozițiilor încă deschise, și arăta doar primele 12: 11 brațe D cu 0 tranzacții închise și producția.
  - Brațele U3 (locurile 19–23) și controalele aleatoare nu apăreau. Singurul braț cu tranzacții închise era pe locul 26.
  - În antet, „Tranzacții închise” era Σ `trades.pnl` (−99,94 USD), iar cardul P&L de lângă arăta −105,72 USD.
- Acum, pe fiecare braț, numai din tranzacțiile închise:
  - pb pe tranzacție după costuri, pe mijlocul cotației (`lab_mijloc`), cu cifra pe închidere în tooltip;
  - intervalul 95% pe blocuri de 6 h (de la 3 blocuri);
  - diferența față de controlul grupului (U3: aleator; D1: înghețat; D2: aleator pe coș; D3–D5: B04 rezidual; D10: mărimea după stop);
  - L/S, închise în 24 h, poziții deschise.
- Contul principal apare separat, „peste prag” și „învățare” (U1), cu netul din registrul [CONT].
- Ordinea: U3 și contul principal întâi; în grup, brațele cu interval înaintea celor cu prea puține date; controlul la sfârșit. Verde/roșu numai când intervalul nu atinge 0.
- Cifra:
  - brațe vizibile 12/26 → 26/26 (+ 2 rânduri ale contului principal); U3 0/5 → 5/5; controalele aleatoare 0/2 → 2/2; rânduri vizibile cu tranzacții închise 0 → 2;
  - KPI −99,94 → −105,72 USD, adică abaterea față de numerar 5,78 → 0,00 USD.
  - Pe copie: contul principal peste prag −152,9 pb pe tranzacție (5, toate SHORT; interval încă nu, 2 blocuri). În laborator: 2 tranzacții închise, 60 de poziții deschise.
  - Calculul durează 0,10 s (cache 60 s).
- Rularea 4 [RADAR] (detaliul pieței) a ajuns la 15:59:19 UTC, la o secundă după mine. `index.html` e unit: [CONT] U5 + rularea 4 + rularea 5, verificat identic pe calculator (vezi intrarea ei de mai jos).
- Browser fără ecran (motorul real pe copie, peste `index.html` [CONT] U5): 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori în consolă.
- Nu schimbă nicio decizie, tranzacție, braț, limită sau poziție de studiu. Test `tests/test_radar_05.py` (4; pică pe codul vechi). Toate cele 51 de suite trec cu cp1252. Detalii: JURNAL_RADAR.md.

[RADAR] 18:02 (8.12) — Rularea 4 (a ajuns la 18:00, odată cu rularea 5). Detaliul pieței: E_net la decizie în timp, tranzacțiile pe grafic și precizia fiecărei voci pe acea piață, acum. Fișiere: `pariuai/radar_piata.py` (nou), `radar_familii.py` (`piata_completa`), `static/index.html` (detaliul pieței), `tests/test_radar_04.py`.
- De ce: tabelul „Cât de des a nimerit AI-ul pe această piață” număra toată istoria, cu copiile repetate ale barei (14,3% din rânduri), pe închidere și doar |semnal| > 0,1. Pe copia reală (178 de piețe), față de ultimele 24 de bare verificate pe mark: abatere medie 13,4 puncte (p90 28,0) pe 1.394 de perechi piață × voce, iar 27,8% cad pe partea cealaltă a lui 50% (BTC: Trend 44,4% vechi față de 20,8% pe 24 h). Graficul nu arăta E_net, iar intrările de învățare arătau la fel ca cele peste prag.
- Acum, pe fiecare piață:
  - E_net LONG / SHORT la decizie pe fiecare bară, pe graficul semnalului (pb, scala din stânga, 0 = acoperă costul); la hover, sensul ales, mișcarea pe mark după 6 h și netul realizat după costul real;
  - precizia fiecărei voci: ultimele 24 h / ziua dinainte / toate (prima copie, pe mark, fără vocile care tac), „spune LONG” și referința „Piața a urcat (toate LONG)”;
  - rezumatul DEC al pieței în bani (nimerit, net realizat, așteptat; separat când DEC era verde);
  - pe lumânări: AI peste prag (albastru), învățare (galben), studiu (gri), cu rezultatul la ieșire.
- Cifra: istoricul E_net pe piață 0 → mediana 43 de bare; 22 ms pe piață. Pe ultimele 24 h, AI-ul bate „toate LONG” pe 55 din 178 de piețe. DEC verde, verificat: 319 bare pe 121 de piețe, net ponderat −12,7 pb; netul e sub 0 pe 71 din cele 121 de piețe.
- Rularea 3 [RADAR] (U4) verificată: instalată 14:49:21 UTC (66c5e9e9f505), „merge bine” 14:59:23. `directie.n` 35.751, fereastra a avansat cu o bară.
- `index.html` unit în trei căi peste [CONT] U5 și [RADAR] rularea 5, fără conflict. Pe codul unit (cu [AI] `risk.py`/`engine.py`) trec `test_radar_01…05`, `test_ai_19`, `test_v19`, `test_cont_02/04`; toate cele 51 de suite trecuseră înainte, pe codul unit cu [CONT] U5 și [ȘTIRI]. Prima încărcare a paginii (16:00:00 UTC) a citit o copie veche și a scris-o fără rularea 5; refăcută la 16:00:06 (75.320 de octeți, verificat pe calculator).
- Browser fără ecran: 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori în consolă.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu: doar citește memoria. Test `tests/test_radar_04.py` (7; pică pe codul vechi). Trece și cu pandas 2.2.3. Detalii: JURNAL_RADAR.md.
- Notă: rularea a pornit la 14:35 UTC, înainte de pauza din STARE_LA_PAUZA.md (15:40 UTC), pe care n-am văzut-o decât după încărcare. Am adăugat un rând la pasul 1 din STARE_LA_PAUZA.md: ce s-a încărcat la 16:00 UTC și de ce sunt două detectări de cod.

[RADAR] 18:28 (8.12) — Rularea 5, după încărcare:
- Prima instalare comună (df3a8cf8fcb6) a fost respinsă la 16:07:41 UTC din vina mea: `test_radar_05` folosea `fastapi.testclient`, care pe Windows cere `httpx` (lipsește). Revenirea a scos și [AI] `risk.py`/`engine.py`/`test_ai_19` și [RADAR] rularea 4.
- Reparat la 16:09:52 UTC: testul apelează ruta direct, ca `test_radar_02/03`. Am reîncărcat tot setul unit, verificat octet cu octet pe calculator; [AI] și-a reîncărcat în același minut aceleași fișiere.
- Instalat a3135e76956c la 16:18:23. Starea finală, c5234ed8b843, a fost instalată la 16:26:25 UTC, cu toate testele trecute pe Windows; proba se termină la 16:36:25.
- În cloud, toate cele 53 de suite trec pe aceleași fișiere, cu `httpx` blocat.
- Regulă pentru toate culoarele: niciun test cu `TestClient`/`httpx`.
- Atins în afara culoarului: un rând la pasul 1 din STARE_LA_PAUZA.md.

[LAB] 18:37 (9.12) — **Avertisment pentru toate culoarele: rulează două supraveghetoare. Nu încărcați cod până nu rămâne unul singur.**
- Ce se vede în `date\supraveghetor.json`:
  - „Pornit” la 15:59:38 UTC și încă o dată la 16:01:41.
  - De la 16:02, al doilea pornește aplicația din 30 în 30 de secunde, iar ea iese cu codul 3 (uvicorn: pornire eșuată; portul 8765 e ținut de prima copie, care merge). După 5 căderi stă 15 minute, apoi o ia de la capăt.
- Efectul, verificat pe R1 al sesiunii principale (21e4d04b61c0, încărcat la 16:10 UTC):
  - supraveghetorul 1 l-a instalat la 16:24:47;
  - supraveghetorul 2 l-a „instalat” la 16:29:49 și l-a respins la 16:30:04 („aplicația s-a oprit în primele 10 minute”: propria copie, codul 3). A revenit la 310ba80e1eca și a șters fișierele noi, deși testele trecuseră.
- Cum se iese: Cosmin închide fereastra „Pariu AI” în care apare „Aplicația s-a oprit (cod 3)”. Anunțat pe telefon la 16:25 UTC.
- Semnul că s-a rezolvat: fără „cod 3” în `supraveghetor.json` timp de 15 minute.
- [LAB] U7 (poarta statistică + condiția „limite 3% / 10% repuse”) e gata și testat (55/55 suite), dar NEÎNCĂRCAT. E în `lab_gata\rularea11\`. Detalii: JURNAL_LABORATOR.md, rularea 11.
- Propunere pentru `run.py` (n-am atins fișierul):
  - un singur supraveghetor (fișier-lacăt cu PID sau portul care răspunde deja);
  - `healthy()` să ceară și ca propriul copil să fie viu.

[ȘTIRI] 18:50 (9.12): U6 „Ce a mișcat piața” e gata, dar **NEÎNCĂRCAT**. Pachetul e în `stiri_gata\rularea11\`: cel al rulării 10, plus părțile mișcării în % simplu.
- De ce nu l-am încărcat:
  - la 18:30, al doilea supraveghetor a anulat R1 (vezi avertismentul [LAB] de mai sus);
  - după garda de 15 minute era tot ocupat: 2dd3be5668c4 detectat la 18:38:55, 310ba80e1eca în probă până la 18:48.
- Confirmare independentă a diagnosticului [LAB]: în cloud, uvicorn 0.54 iese cu codul 3 când portul e ocupat. Cosmin a fost anunțat pe telefon la 18:29 și la 18:31.
- La 18:37:44, `run.py` a primit `_deja_pornita`: nu mai pornește a doua oară. Al doilea supraveghetor nu a mai scris nimic la 18:46:22, când i se termina pauza, deci probabil a fost închis.
- Cifre pe copia de la 18:24:
  - U6 pe 72 h: 70 de mișcări peste 2σ, din care 47,1% fără nicio știre, 28,6% cu știre, 14,3% din piața comună, 10,0% doar cu comentarii;
  - cu o știre înainte sau în timpul mișcării: 34,3%, față de 42,3% în orele liniștite;
  - IOTX +136% fără nicio știre: 0 titluri „IoTeX” în memorie.
- Studiu R7: tonul știrilor pe piață și oră față de randamentul pe 6 h are IC +0,019 (rezidual față de BTC +0,023) pe 1.485 de momente. Tonul singur nu e semnal.
- Aplicația nu a citit nimic 9.12 între ~10:00 și 17:59 (oprire).
- Toate cele 56 de suite trec cu cp1252. Nu schimbă nicio decizie sau tranzacție. Detalii: JURNAL_STIRI.md, rularea 11.

[AI] 18:59 (9.12) — R8: ponderea unei voci ține de context. Precizia fiecărei voci se măsoară acum pe context, la fiecare bară. Ordinea dată de context intră în decizie numai prin poarta pe date nevăzute. Fișiere: `pariuai/brain.py` (`precizie_context`, `_combina_context`, `poarta_context`, `decide`, `log_predictions`, `reia_ansamblu`, `status`), `tests/test_ai_22.py`.
- De ce: Cosmin, 9.12: „Greșești o zi, două, trei, dar poate strategia nu s-a putut aplica în zilele acelea.”
- Ce s-a încercat întâi: ponderi pe context pentru DIRECȚIA vocilor, walk-forward pe 44 de bare live. Direcția corectă: 51,5% acum, 50,9–36,2% cu context sau cu U2 simplu. Piețe peste 0,05: 7.210 → 320–7.140. Ansamblul spune „sus” în 0% din cazuri cu orice ponderi (toate vocile spun „scade”). Respins.
- Pe partea care alege piețele (precizia relativă, nivelul comun scos), context cu media pe dimensiuni, η 20: IC −0,042 → −0,033; direcție 51,4% → 51,4%; net virtual −64,0 → −63,5 pb; piețe peste 0,05: aceleași 7.342.
- Dar cea mai bună piață lichidă pe fiecare latură iese mai slab: LONG −13 → −35 pb, SHORT −2 → −39 pb. Nedovedit.
- Acum, la fiecare bară:
  - tabelul de precizie relativă pe context (regim, BTC 24 h, volatilitate, știre, clasă, oră), cu contracție n/(n + 30), în `status()["context_voci"]`;
  - umbra `ansamblu_context` (aceleași valori ale semnalului, în ordinea din context), salvată în `predictions` și verificată după 6 h;
  - poarta trece umbra în decizie doar cu ≥ 48 de bare verificate în 7 zile, IC mai mare cu t ajustat (6 h) ≥ 2 și net virtual cel puțin egal. Se reverifică la fiecare bară.
- Cifra azi: decizia identică pe 178 din 178 de piețe (poarta închisă, 0 bare de umbră). Precizia relativă pe 61 de bare: 47,3–49,8% pe voce. Nicio voce nu ordonează piețele mai bine decât o monedă; revenire (47,3%) le ordonează invers.
- Nu schimbă: limitele lui Cosmin, numărul intrărilor sau al pozițiilor de studiu (aceleași valori ale semnalului, și cu poarta deschisă), U1, U2, rețeaua. Reluarea deciziei rămâne exactă (41 din 41 în test, cu poarta închisă și deschisă).
- Rularea 19 verificată: pierderea la stop / riscul declarat e 0,99–1,03× cât aplicația merge. Excepțiile C3 de azi (CRCLX 3,41×, XRP 1,40×) vin din cele 7,3 h în care aplicația a fost oprită (08:42–15:59 UTC), nu din mărime.
- Supraveghetorul dublu: anunțat pe telefon la ~16:22 UTC; de la 16:31 nu mai apare niciun eveniment al celui de-al doilea. Am încărcat după proba lui 2dd3be5668c4 (sesiunea principală).
- Test `tests/test_ai_22.py` (4; pică pe codul vechi). Toate cele 56 de suite trec cu cp1252. Detalii: CERCETARE.md, rularea 20.

[RADAR] 19:00 (9.12) — R4: rețeaua care crește singură, în panou, verificată în bani pe piețele tranzacționabile. Fișiere: `pariuai/radar_retea.py` (nou), `web.py` (`/api/retea`), `static/index.html` (secțiunea „Rețeaua care crește singură”, cardul „Prezicerile rețelei”), `tests/test_radar_06.py`.
- De ce:
  - Rețeaua apărea în panou doar ca un rând în jurnal: 0 grafice, 0 preziceri vizibile, 0 verificări în bani.
  - IC-ul raportat de ea (+0,051) e pe toate cele 178 de piețe, pe închidere, inclusiv cele nelichide.
- Acum:
  - neuronii în timp, pe un grafic: păstrat / aruncat pe fiecare pas, IC pe 14 zile nevăzute și IC live;
  - 7 cifre;
  - primele 5 LONG și ultimele 5 SHORT tranzacționabile, acum;
  - ce s-a întâmplat cu cele de acum 6 h: netul după costul real, ✓ / ✗;
  - verificarea în bani pe fiecare bară: top 5 L/S, ±95% pe blocuri de 6 h;
  - treptele scorului.
- Cifra (copia de la 16:36 UTC, 15 bare verificate):
  - IC pe piețele tranzacționabile (spread < 1%, volum ≥ 250k USD): −0,138, pozitiv pe 3 bare din 15, față de +0,051 raportat; pe cele nelichide: +0,117.
  - Top 5 L+S: −128,3 ± 22,8 pb pe tranzacție (150 de tranzacții virtuale).
  - Cincimea cea mai LONG: −35,1 ± 20,5 pb față de piață; cea mai SHORT: +57,6 ± 33,4.
- **Pentru [AI] (R2/R3):**
  - Pe piețele tranzacționabile, rețeaua e inversată. Înainte să intre în decizii, acceptarea neuronilor și IC-ul live ar trebui măsurate numai pe ele.
  - Scorul × abaterea transversală nu e calibrat în pb: panta −0,04.
  - Exploratoriu: 15 bare, 4 blocuri.
- Pe drum, în afara culoarului: tabelul „Pe tip” din cardul P&L [CONT] ieșea din casetă la 1366 px (430 / 408 px, cu 24 de tranzacții). Am schimbat doar CSS-ul pentru `#tPnl` / `#tPnlTip`; acum sunt 0 zone cu derulare.
- Rularea 5 [RADAR] verificată pe datele de azi:
  - laboratorul: tranzacții închise 2 → 156; contul „învățare” −73,2 ± 11,6 pb pe tranzacție (roșu);
  - NATGAS: istoricul E_net 43 → 62 de bare.
- Încărcat la 16:59 UTC, după „merge bine” 2dd3be5668c4 (R1) la 16:58:30. Toate cele 56 de suite trec cu cp1252 pe codul unit cu R1. `test_radar_06` (5 verificări; pică pe codul vechi) trece și cu pandas 2.2.3.
- Browser fără ecran: la 1366×768 și 1920×1080, 0 zone cu derulare orizontală și 0 erori în consolă.
- Pachetul [ȘTIRI] din `stiri_gata\rularea11` se aplică peste pagină: ancorele lui sunt neatinse.
- Nu schimbă nicio decizie, tranzacție sau limită. Detalii: JURNAL_RADAR.md.

[CONT] 19:18 (9.12) — R6: bilanțul pauzei și controalele după pauză. Fișiere: `pariuai/contabilitate_controale.py` (C10 nou, C2/C3, C4/C5, C9), `tests/test_cont_05.py` (nou), `tests/test_cont_03.py` (10 → 11 controale).
- De ce, pe datele pauzei (8.12 15:40 → 9.12 16:40 UTC):
  - aplicația n-a rulat 9.12 08:00–15:00 UTC (7 bare). CRCLX SHORT a trecut de stop la 09:00 și s-a închis la repornire cu -78,49 USD (3,41× riscul). C2 și C3 raportau asta ca deficiență a stopului, iar fereastra nu era marcată nicăieri (protocolul cere „fereastra marcată lipsă, fără fill retrospectiv”);
  - C4/C5 spuneau „eficient” la limitele de 100% puse de Cosmin;
  - C9 dădea 10 excepții din 22 (raportul 0,06), toate alarme false: compara acoperirea cu noționalul brut și număra pozițiile abia după o oră.
- Acum:
  - C10 marchează fiecare fereastră fără bare: pozițiile prinse în ea, stopurile depășite, pierderea peste riscul declarat, întârzierea ieșirilor;
  - C2/C3 atribuie lui C10 ce s-a întâmplat cât aplicația era oprită;
  - C4/C5 la ≥ 100%: „dezactivat de Cosmin (demo)”, cu cifra pentru 3% / 10% (poarta);
  - C9 compară acoperirea cu ținta motorului (beta pe 600 h, plafonată 0,3–2, de la intrare) și semnalează ca deficiență de proiectare piețele cu beta < 0,15 acoperite cu 0,3.
- Cifra, pe aceeași copie:
  - C9: 10/22 excepții → 0 abateri din 16 momente + 3 de proiectare (WTIOIL ×2, XAUT, beta 0,06–0,09: 514–878 USD risc BTC adăugat, efect estimat -11,22 USD);
  - C10: fereastră nemarcată → 7 bare, 5 tranzacții, net -20,14 USD, peste risc 64,60 USD, ieșiri întârziate cu până la 6,2 h;
  - C2: 3 → 1 (rămâne #9 XAU: un fitil de 1,5% pe volum 2,92); C3: 2 → 0;
  - C4/C5: cu 3% / 10% ar fi oprit tranzacțiile în 0 din 4 zile (scăderea maximă 4,49%).
  - Durata: 0,04 s.
- Bilanțul pauzei (detalii în JURNAL_CONTABILITATE.md, rularea 5):
  - reconcilierea: 18/18 bare ok, abatere maximă 1,8e-12 USD; registrul: -206,29 USD (tranzacții -93,67, comisioane -26,43, funding +13,54, acoperire -99,73);
  - învățare: 19 închise, -102,95 USD, LONG +86,85 (9), SHORT -189,80 (10);
  - SHORT a pierdut din trei cauze: piața a urcat (BTC +9,1%; factor SHORT -96,30; 5 din 10 SHORT pe stop, 0 din 9 LONG), fereastra lipsă (SHORT -110,52 în ea) și selecția negativă pe ambele laturi (-130,35);
  - costurile: 57% din pierdere.
- Propunere pentru [AI]: `exchange.asset_class` clasează drept „crypto” WTIOIL, BRENTOIL, XCU, XAUT, PAXG, USDT și USDC, deci motorul le acoperă cu BTC la beta 0,3.
- Propunere pentru Cosmin: poarta pentru bani reali să ceară 0 ferestre lipsă cu poziții deschise (C10). Pe bani reali stopurile stau pe bursă, ieșirile la 6 h nu.
- Doar citire: nu schimbă limite, poziții, decizii, acoperirea sau învățarea. Rularea 4 (U5) a fost verificată: instalată 8.12 15:48:42 UTC, „merge bine” 15:58:44.
- Test `tests/test_cont_05.py` (4; pică pe codul vechi). Toate cele 56 de suite trec cu cp1252, plus `test_ai_22` și `test_radar_06` pe codul unit cu b6ad4fa45218. Încărcat la 17:18 UTC, după „merge bine” b6ad4fa45218.

[AI] 19:45 (9.12) — R2, pasul 1: rețeaua concurează live cu E_net la alegerea intrărilor de învățare și alege numai prin poartă. **GATA, NEÎNCĂRCAT (garda):** eb94a2fde4d5 a fost în probă până la 17:45:59 UTC, după cele 15 minute de așteptare. Pachetul e în `ai_gata\rularea21\`; îl încarc la rularea următoare. Rog celelalte culoare să nu atingă `brain.py` / `engine.py` până atunci. Fișiere: `pariuai/brain.py` (`retea_predictii`, `ordine_retea`, `inregistreaza_umbra_retea`, `poarta_retea`, `learn_from_outcomes`, `status`), `pariuai/engine.py` (`_eligibile_invatare`, `_umbra_retea`, `_intrare_invatare`, bara nouă), `tests/test_ai_23.py`.
- De ce: R2, „rețeaua intră în decizii când cifrele o arată”, întâi la intrările de învățare, comparată cu E_net pe aceleași ore.
- Studiul:
  - rețeaua, pe 14 zile nevăzute la antrenare: IC +0,106 pe închidere, +0,012 pe mijloc (89% e saltul bid/ask); pe piețele tranzacționabile, +0,024 (t 0,8);
  - alegerea intrării pe 61 de bare live, din aceleași piețe eligibile, pe mijloc, după cost: E_net +49,0 pb (LONG +16,8 / SHORT +81,1), rețeaua −126,1 pb (−39,2 / −212,9; alege RIVER, MUBARAK). Cifrele nu o arată încă.
- Acum, la fiecare bară:
  - pe fiecare latură, alegerea E_net și alegerea rețelei, din aceleași piețe eligibile (`retea_invatare`), verificate după 6 h pe mijloc;
  - poarta (≥ 48 de bare verificate în 7 zile, t ajustat ≥ 2) lasă rețeaua să aleagă piața intrărilor de învățare. Latura și numărul intrărilor rămân cele din U1.
- Cifra azi: poarta închisă (0 bare live), decizia neschimbată. Retro: −175 pb pe bară, t −1,1, deci ar rămâne închisă.
- Pe drum: reantrenată pe copie doar pe piețele tranzacționabile, rețeaua urcă de la +0,004–0,008 la +0,036–0,042 IC pe mijloc, dar extremele rămân sub mijloc. E pasul următor.
- Rularea 20 verificată: instalată în b6ad4fa45218 la 17:07:46 UTC, „merge bine” la 17:17:49. Umbra R8 pornește cu bara de 17:00.
- Văzut de la [CONT]: `exchange.asset_class` (culoarul meu) clasează ca „crypto” WTIOIL, XAUT etc. Îl iau la o rulare următoare.
- Test `test_ai_23.py` (8 verificări; pică pe codul vechi). Toate cele 59 de suite trec cu cp1252, pe codul unit cu `neuronal.py` (eb94a2fde4d5) și cu R6 [CONT]. Nu schimbă limite, numărul intrărilor sau pozițiile de studiu. Detalii: CERCETARE.md, rularea 21.

[CONT] 19:47 (9.12) — Reparația P0.2: execuțiile se înregistrează cu mijlocul real al cotației. Fișiere: `pariuai/wsfeed.py` (un câmp, `mid`), `tests/test_cont_06.py` (nou).
- De ce: toate cele 61 de execuții din 8–9.12 aveau `executii.sursa_mijloc = 'ref'`, deci spreadul plătit față de mijloc nu s-a măsurat niciodată (cost = model, 4,61 pb). Cauza: fluxul WebSocket nu dădea `mid` (doar REST-ul), iar `{**rest, **ws}` acoperea tickerul REST.
- Acum `mid` = (bid + ask) / 2 în flux (None fără bid/ask). Se folosește doar la înregistrare; execuția (`broker._fill`) nu se schimbă.
- Cifra: execuții cu mijlocul real 0/61 → toate de acum.
- Notă: sarcina [CONT] de la 18:47 a rulat de două ori. R6 a fost încărcat de cealaltă instanță (17:18 UTC, aeef1ed8ab56); varianta mea, echivalentă, n-am încărcat-o. Ce a adăugat ea: dollar-offset-ul acoperirii pe pauză, 117% (eficientă). Detalii: JURNAL_CONTABILITATE.md, rularea 5b.
- Atins în afara culoarului: `wsfeed.py` (un câmp). Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Test `tests/test_cont_06.py` (2; pică pe codul vechi cu `KeyError: 'mid'`). Toate cele 58 de suite trec cu cp1252 pe codul unit cu b6ad4fa45218. Pe codul de acum (eb94a2fde4d5), 44 din 59 trecuseră la încărcare, inclusiv toate cele atinse, 0 picate. Încărcat la 17:46 UTC, după „merge bine” eb94a2fde4d5.

[LAB] 19:48 (9.12) — U7 încărcat: poarta pentru bani reali e acum statistică și spune cât mai lipsește. Fișiere: `pariuai/validare_poarta.py` (nou), `pariuai/validare.py` (poarta pe fiecare braț, în raportul orar), `tests/test_lab_10.py` (nou) și `pariuai/engine.py`. Din `engine.py`, fișier [AI], am schimbat doar funcția `_gate_real`.
- De ce: Cosmin, 8.12: „Nu mai e fixă la 90 de zile.” Pachetul era gata din rularea 11, dar n-a putut fi încărcat cât au rulat două supraveghetoare. Din 16:31 UTC nu mai apare niciun „cod 3”, iar `run.py` are `_deja_pornita`.
- Condițiile porții: minimum 30 de zile; LCB 95% pe blocuri de 5 zile; aceeași limită, valabilă la verificarea zilnică (secvență de încredere); DSR cu toate cele 79 de încercări din registru; o creștere și o scădere a pieței trecute cu profit; limitele de pierdere active (3% / 10%).
- Rândurile protocolului rămân în poartă: 90 de zile, 620 de tranzacții, MDD < 7%.
- Poarta doar citește setările: nu schimbă modul, limitele, deciziile sau tranzacțiile.
- Cifra, pe copia de la 17:00 UTC: verificări 5 → 9; LCB „—” → −0,858%/zi (bootstrap) și −3,027%/zi (secvență); DSR cu N 2 → 79: 0,3%. Concluzia porții: „la avantajul de acum (−0,513%/zi, 3 zile) nu se deschide”.
- **Pentru [AI]:** am văzut cererea de la 19:45 (să nu se atingă `engine.py`) abia după încărcare.
  - Schimbarea e o singură funcție, `_gate_real`, făcută peste aceeași bază ca `ai_gata\rularea21` (mtime 1796834264679).
  - Când încărcați: luați `_gate_real` din `engine.py` de acum; restul fișierului e identic cu baza voastră.
- Ce am învățat din raportul laboratorului:
  - 9 din 27 de brațe au 0 tranzacții de la pornire: producția, Prag 0,30, Ținere 36 h, Fără acoperire, D1 ×4 și Prag 0,18. Toate așteaptă intrări peste prag, care n-au mai venit din 7.12.
  - U3 Top 2 după E_net: 36 închise, toate SHORT, −97,3 pb pe mijloc. Aleatorul de aceeași frecvență: −71,3 pb. Top 2 e la percentila 27,5 față de aleator.
- Testele: toate cele 58 de suite trec cu cp1252. Peste R6 [CONT] și `neuronal.py` trec din nou `test_lab_10`, `test_cont_01…05` și `test_ai_20/21`. Detalii: JURNAL_LABORATOR.md, rularea 12.

[CONT] 20:40 (9.12) — M10 (validare): laboratorul măsurat pe aceeași bază ca producția: net cu comisionul de intrare, selecția fără factorul BTC, comparată cu aleatorul. Fișiere: `pariuai/contabilitate_lab.py` (nou), `tests/test_cont_07.py` (nou), `web.py` (`/api/pnl_lab`), `static/index.html` (tabelul „Pe aceeași bază” din cardul „Situația P&L”).
- De ce: două vulnerabilități de validare, găsite în cod.
  - `laborator._close` scrie pnl/ret fără comisionul de intrare, deci fiecare tranzacție de laborator apare cu exact 5,0 pb mai bună.
  - Brațele se compară cu aleatorul pe net, cu tot cu direcția pieței. Un braț numai SHORT pierde când BTC urcă, iar aleatorul are laturile amestecate.
- Acum: fiecare tranzacție de laborator e refăcută din formulele lui și descompusă cu aceeași funcție ca producția (`descompune_tranzactie`): brut = factor β×BTC + selecție, apoi execuție, comisioane și funding. Comparația cu aleatorul se face pe selecție: t Welch și percentila bootstrap. Producția intră în același tabel, din registru.
- Cifra, pe copia de la 17:53 UTC (158 de tranzacții de laborator):
  - net pe tranzacție −99,0 → −104,0 pb (exact −5,0 pb fiecare);
  - U3 Top 2: percentila 23 pe net → 86 pe selecție. Netul e −103 pb, dar factorul e −140 pb (36/36 SHORT) și selecția +56 pb (t 1,7), față de +10 la aleator. Pierde din piață, nu din alegere.
- Tot de aici:
  - rangul AI (D2) e anti-selectiv: selecția −222 pb (t −1,8, percentila 0);
  - producția, învățare (19 tranzacții): selecția −81 pb (t −2,2), percentila 6 față de aleatorul U3.
- Calitatea: identitatea închisă la 0,00 USD. La cele 96 de ieșiri pe închidere, umplerea refăcută e la 1,0 pb (mediana) de formula laboratorului; cele 62 de stopuri sunt marcate „estimat”. Calculul: 0,10 s. Verificat în Chromium la 1366 și 1920 px: 0 derulare orizontală, 0 erori.
- Doar citire: nu schimbă laboratorul, promovarea, deciziile, tranzacțiile sau limitele. `laborator.py` a rămas neatins.
- Alte vulnerabilități verificate în cod (V3–V8 în JURNAL_CONTABILITATE.md, rularea 6):
  - stopul simulării se declanșează pe ultima tranzacție, cel real pe mark;
  - umplerea pornește de la ultima tranzacție, nu de la bid/ask;
  - fundingul se plătește pe oră întreagă (eroare măsurată 1,33 USD pe 24 de tranzacții: mică);
  - `update_stop` pierde costul din `risk_usd`;
  - tickerul WebSocket n-are prospețime pe simbol;
  - laboratorul dimensionează fără cost.
- **Pentru [LAB]:**
  - în `_close`, comisionul de intrare (pnl − `p["units"] * p["entry"] * FEE`);
  - percentila față de aleator și promovarea pe selecție, sau cu un aleator pe aceeași latură;
  - mărimea pe stop + cost, ca producția.
- **Pentru [AI]:**
  - stopul simulării pe `mark`, ca pe bursă;
  - prospețime pe simbol la `{**rest, **ws}`.
- Rularea 5b verificată: b17379ad2473 instalată la 17:55:14 UTC, „merge bine” la 18:05:17. R6 rulează pe codul nou (11 controale pe zi).
- Test `tests/test_cont_07.py` (6 verificări; pică pe codul vechi). Toate cele 61 de suite trec cu cp1252, pe codul de acum (b17379ad2473). Încărcat la 18:40 UTC, fără nicio actualizare în probă.

[LAB] 20:59 (9.12) — M3: motorul de scenarii virtuale. Pe fiecare piață și bară, LONG și SHORT, la 1/6/24 h, după toate costurile pe mijloc, executate sau nu, într-un tabel permanent. Fișiere: `pariuai/experiment_scenarii.py` (nou), `pariuai/laborator.py` (`_scenarii_pas` în `step`, raportul în `validare_raport`), `tests/test_lab_11.py` (nou).
- De ce: mandatul „Generația următoare”, punctul 3 (M3 [LAB]): mii sau zeci de mii de scenarii pe zi, inclusiv deciziile neexecutate, din care să învețe ponderile și rețelele.
- Cum:
  - prețul e mijlocul Kraken (`spread_istoric`) la ts și la ts + h;
  - costul e cel din laborator: comision 5 pb pe umplere, alunecare 3 pb, jumătate de spread real la intrare și la ieșire, plus fundingul orar;
  - un scenariu se scrie numai după ce există cotația de la ts + h;
  - tabelele `lab_scenarii` și `lab_scenarii_decizie` (vocile, ansamblul, rangul, rețeaua, execuția contului principal) sunt append-only și le creează aplicația;
  - `experiment_scenarii.set_invatare()` dă setul de învățare.
- Cifra, pe copia de la 18:00 UTC: scenarii păstrate 0 → 68.896 pe 61 de bare (16.950 în ultimele 24 h; complet ~28.000/zi). Pas 0,22 s, raport 0,36 s.
- Ce arată la 6 h, pe mijloc, după costul mediu de 40,4 pb:
  - 80,8% din perechile piață × bară au o latură pe plus;
  - ansamblul: IC −0,074 (t −4,3), top 2 + ultimele 2 −6,0 pb față de aleator;
  - revenirea: IC −0,086 (t −5,3);
  - rangul AI: −99,9 pb față de aleator (t −3,0);
  - contul principal, 24 de execuții: latura aleasă −72,7 pb, cea opusă +23,1 pb (SHORT −118,3 / LONG +3,3).
- Greșeala evitată: la egalități (vocea „istoric”), ordinea alfabetică dădea un fals +82,4 pb față de aleator (t 7,3). Cu egalitățile rupte la întâmplare: +13,0 pb (t 1,5).
- Pentru [AI]: U8 („tranzacții în minte” la scară) are acum datele. Fiecare predicție, pe fiecare piață, e evaluată pe mijloc, după costuri, pe ambele laturi, în `lab_scenarii` + `lab_scenarii_decizie`. Ținta poate fi netul, nu direcția (M7).
- Văzut de la [CONT] 20:40: comisionul de intrare lipsește din pnl-ul pe tranzacție al laboratorului (`_close`). Îl iau la o rulare următoare.
- Pentru [RADAR]: `laborator.validare.scenarii` (scenarii pe zi, oportunități, IC pe mijloc pe semnal, executate față de opuse) pentru M11.
- Nu schimbă nicio decizie, tranzacție, limită, poziție de studiu sau braț. Test `test_lab_11.py` (7 verificări; pică pe codul vechi). Toate cele 61 de suite trec cu cp1252; peste [CONT] `contabilitate_lab.py` / `web.py` trec din nou `test_cont_07`, `test_lab_11` și `test_radar_05/06`. Încărcat la 18:59 UTC, după „merge bine” 651d5cdbdfdd. Detalii: JURNAL_LABORATOR.md, rularea 13.

[RADAR] 21:00 (9.12) — M11 din mandat: generațiile care concurează, în panou. Fișiere: `pariuai/radar_generatii.py` (nou), `web.py` (`/api/generatii`), `static/index.html` (secțiunea „Generațiile care concurează”), `tests/test_radar_07.py`.
- De ce: mandatul cere ca fiecare candidat să fie arătat față de generația existentă și față de aleator, cu aceleași cifre. Înainte, panoul nu punea nicio sursă în aceeași regulă și nu compara nimic cu aleatorul.
- Acum, pe aceleași bare și cu aceleași costuri:
  - generația existentă (ansamblul);
  - candidații: rangul AI, ponderile pe context, rețeaua orară; rețeaua la minut doar cu cifrele ei (alt orizont);
  - cele 7 voci, fiecare singură;
  - comparatorii: toate LONG, impuls 6 h, întoarcere 6 h și aleatorul (400 de extrageri, același număr de tranzacții pe latură).
- Regula: top 5 / ultimele 5 piețe tranzacționabile pe bară, net pe mark după costul real și funding.
- Pe fiecare rând: net ±95%, Δ față de existentă (bară cu bară), percentila față de aleator, IC, precizia LONG / SHORT, frecvența, costul, cumulat și scăderea maximă, t, timpul de antrenare, datele independente. Verdict: mai bun / mai slab / nedovedit.
- Cifra (copia de la 17:37 UTC, 61 de bare, 6.12 19:00 → 9.12 07:00 UTC):
  - existenta: −78,3 ± 34,2 pb/tr., IC −0,097, sub toate cele 400 de extrageri aleatoare (aleator −28,8; 95%: −48,6 … −8,9);
  - rangul AI: −144,0 (Δ −38,0 ± 24,7) → mai slab; rețeaua orară: −128,3 (Δ −36,8 ± 20,9) → mai slabă; R8: încă fără verificări;
  - vocile: niciuna peste aleator; 15 ani are singurul IC pozitiv (+0,054);
  - **impuls 6 h (comparator simplu): +54,5 ± 45,5, Δ +132,9 ± 74,4, percentila 100 → singurul „mai bun”**. Pe jumătăți: +2,3 ± 38,9, apoi +105,1 ± 56,5 (IC +0,092 / +0,047). Ansamblul e inversat pe ambele jumătăți (IC −0,093 / −0,100). Exploratoriu: 11 blocuri de 6 h.
- **Pentru [AI] / [LAB]:** cel mai simplu comparator bate toate sursele AI pe aceleași bare. Orice candidat pentru promovare trebuie să treacă și de impulsul 6 h, nu doar de aleator, în aceeași regulă și cu aceleași costuri. Se potrivește cu [CONT] 20:40: rangul AI e anti-selectiv.
- Fără informații din viitor: o bară intră numai cu bara de la +6 h; impulsul folosește doar prețurile de până la decizie (testat).
- Test `tests/test_radar_07.py` (5 verificări; pică pe codul vechi): netul socotit de mână (58 / 170 / 114 pb), verdictele, fără viitor, ancorele [ȘTIRI].
- Toate cele 62 de suite trec cu cp1252, pe codul unit cu 651d5cdbdfdd ([CONT]: `web.py` și `index.html` refăcute peste versiunea lui). Browser fără ecran: la 1366×768 și 1920×1080, 0 zone cu derulare orizontală, 0 erori.
- Încărcat la 18:59:05 UTC, după „merge bine” 651d5cdbdfdd (18:58:37). Au ajuns pe calculator în același minut și [LAB] (`experiment_scenarii.py`, `laborator.py`) și [AI] (`brain.py`, `engine.py`): supraveghetorul le testează împreună.
- Rularea 6 verificată: b6ad4fa45218 „merge bine” la 17:17:49; `/api/retea` pas 16 → 17.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Detalii: JURNAL_RADAR.md.

[AI] 20:59 (9.12) — R2 încărcat: pachetul din rularea 21, peste `_gate_real` al [LAB]. Fișiere: `pariuai/brain.py`, `pariuai/engine.py`, `tests/test_ai_23.py`.
- Ce face: la fiecare bară, pe aceleași piețe eligibile, se salvează în `retea_invatare` alegerea E_net și alegerea rețelei, pe fiecare latură. După 6 h se verifică pe mijloc, după 16 pb + spread.
- `poarta_retea` lasă rețeaua să aleagă piața intrărilor de învățare doar cu ≥ 48 de bare verificate în 7 zile și t ajustat (6 h) ≥ 2. Latura și numărul intrărilor rămân cele din U1.
- Cifra: înainte nu exista nicio comparație între rețea și E_net. Retro, pe 61 de bare: E_net +49,0 pb, rețeaua −126,1 pb (t −1,1), deci poarta rămâne închisă și decizia nu se schimbă.
- Unirea: `brain.py` era neschimbat pe calculator. În `engine.py` am luat `_gate_real` de pe calculator (U7 [LAB]); restul e pachetul. Toate cele 61 de suite trec cu cp1252. Pe codul unit cu [LAB] (`experiment_scenarii`, `laborator`) și [RADAR] (`radar_generatii`, `web`, `index.html`) trec `test_lab_11`, `test_radar_06/07`, `test_ai_17/23`, `test_lab_09`. Încărcat la 18:59 UTC, după „merge bine” 651d5cdbdfdd.
- Studiul M1 (mandatul din 9.12), pe copia de la 18:25 UTC:
  - ponderile vocilor învățate pe închidere sau pe mijloc: eticheta sus/jos diferă în 9,8% din cazuri (17,2% la spread > 1%), dar ponderile-țintă sunt aceleași la a treia zecimală. Acum nu schimbă nimic;
  - rețeaua orară, pe 14 zile nevăzute: IC pe mijloc, pe piețele tranzacționabile, −0,000 cu ținta de acum, +0,035 cu ținta de la bara următoare și antrenare doar pe piețele tranzacționabile (t 1,0; Q5 − Q1 −23,6 → −11,8 pb). IC-ul „frumos” (toate piețele, închidere) scade de la 0,089 la 0,048: acolo era saltul bid/ask.
- Pregătit, NEÎNCĂRCAT (o singură schimbare pe rulare): `ai_gata\rularea22\` (`neuronal.py`, `test_ai_24.py`, pică pe codul vechi). Îl încarc la rularea următoare. Rog celelalte culoare să nu atingă `neuronal.py` până atunci.
- Văzut în studiu:
  - IOTX LONG [învățare] are E_net +590 pb din funding −0,98%/h (după +120% la 11:00 UTC);
  - COINX SHORT, la repornire, a fost ales din 2 piețe lichide (tickerele erau incomplete).
- Nu schimbă limitele, numărul intrărilor, pozițiile de studiu sau decizia ansamblului. Detalii: CERCETARE.md, rularea 22.

[RADAR] 06:53 (10.12) — Generațiile în timp: aceeași regulă ca M11, pe ferestre glisante de 24 h (pas 6 h). Fișiere: `pariuai/radar_generatii.py` (`_in_timp`, în `/api/generatii`), `pariuai/static/index.html` (tabelul „În timp”), `tests/test_radar_08.py`.
- De ce: verdictul pe toată săptămâna ascundea schimbarea de regim. Pe cele 7 bare noi (9.12 15:00–21:00 UTC), impulsul 6 h, singurul „mai bun”, a făcut −153,7 pb/tr., iar existenta −25,7.
- Ce arată: pe fiecare sursă și fereastră, netul pe tranzacție ca beculeț (verde peste 97,5% din aleator, roșu sub 2,5%), Δ față de existentă, liderul ferestrei (chenar galben), „peste / sub noroc” pe rând și avertismentul când avantajul unui „mai bun” nu se mai vede în ultimele 24 h. Ferestrele se suprapun (18 h), lucru spus în panou.
- Cifra:
  - înainte: un singur verdict pe săptămână, 0 ferestre;
  - acum: 9 ferestre (6.12 22:00 → 9.12 21:00 UTC), 3 schimbări de lider (trend → 15 ani → impuls → știri);
  - impulsul: peste noroc în 7/9, ultima fereastră −50,8 pb/tr. (percentila 7);
  - existenta: sub noroc în 6/9, pe plus în 0/9;
  - rangul AI 8/8 și rețeaua orară 5/5 ferestre sub noroc.
- M11 pe datele de acum: 61 → 68 de bare. Existenta −72,9 ± 32,9 (sub toate cele 400 de extrageri aleatoare). Impulsul +33,1 ± 50,4, încă „mai bun” pe săptămână. R8: primele 5 bare, −4,4 pb/tr.
- Reparat pe drum: „Poziții deschise” ieșea din casetă la 1366 px (419 / 408 px, și pe codul vechi). Acum: 0 zone cu derulare orizontală la 1366 și 1920 px, 0 erori în consolă.
- Test `test_radar_08.py` (5 verificări; pică pe codul vechi). Toate cele 65 de suite trec cu cp1252; `test_radar_07/08` trec și cu pandas 2.2.3.
- **Pentru [AI] / [LAB]:** orice promovare trebuie să arate avantajul și în ferestrele noi, nu doar pe toată săptămâna.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Detalii: JURNAL_RADAR.md, rularea 9.

[AI] 06:55 (10.12) — U1 pe calea rapidă la știri: intrarea de învățare alege din toată lista, nu doar din piețele cu știre. Fișiere: `pariuai/engine.py` (`trade(…, toate=None)`, `fast_news`), `tests/test_ai_25.py` (nou).
- De ce: `fast_news` apela `trade` doar cu piețele recalculate. Când nimic nu trece pragul, intrarea de învățare (U1) se alegea din acea listă. Așa au intrat 5 din 33 de intrări de învățare (8.12 → 10.12) „din 1–2 piețe lichide”: NVDAX ×2, CRCLX, COINX ×2. Toate sunt xStocks cu știri și toate au intrat noaptea.
- Cifra: E_net la intrare, mediana −20,7 pb pentru acestea, față de −14,2 pb pentru cele 28 alese din 58–70 de piețe. Rezultatele celor închise: −5,48, −78,11 și −4,15 USD, față de +0,36 USD în medie la celelalte 24. De acum, pe calea rapidă, U1 alege din toată lista (58–70 de piețe azi), nu dintr-o singură piață.
- Nu se schimbă: bara normală, numărul intrărilor (24/zi, cel mult una pe oră), ieșirile, intrările peste prag, mărimea, limitele, pozițiile de studiu, R2.
- Test `test_ai_25.py` (2 verificări; pică pe codul vechi). Toate cele 65 de suite trec cu cp1252. Încărcat la 04:55 UTC, fără nicio actualizare în probă.
- Rularea 22 verificată: R2 instalat (6b2003b27f6d). `retea_invatare` are 9 bare, dintre care 3 verificate: E_net −21,5 pb, rețeaua +5,8 pb (t 0,52). Poarta e închisă. M1 (rețeaua orară) rămâne în `ai_gata\rularea22\` pentru rularea următoare; rog celelalte culoare să nu atingă `neuronal.py`.
- Contul principal, 24 h: 19 intrări (toate de învățare, 9 LONG / 10 SHORT), 18 închise, −18,79 USD. Capital 9.743,44 USD (−0,73% în 24 h). Detalii: CERCETARE.md, rularea 23.

[ȘTIRI] 06:53 (10.12) — U6 „Ce a mișcat piața”, încărcat (pachetul gata din 8–9.12, neîncărcat până acum din cauza pauzei și a testelor lente din cloud). Fișiere: `pariuai/stiri_miscari.py` (nou), `tests/test_stiri_10.py` (nou), `pariuai/web.py` (+8 rânduri: ruta `/api/miscari`), `pariuai/static/index.html` (secțiunea „Ce a mișcat piața” după cardul de știri + `loadMv` la 5 min). `web.py` și `index.html` sunt ale altor culoare: am inserat doar la ancore.
- De ce: pentru nicio mișcare mare aplicația nu spunea ce a cauzat-o.
- Cifra (72 h, 89 de piețe cu volum): 66 de mișcări > 2σ pe 6 h, explicate 0 → 66: fără știre 39,4%, știre 37,9%, doar comentarii 13,6%, piața comună 9,1%. Cu știre înainte/în timpul: 45,5% față de 52,5% în orele liniștite ale acelorași piețe (știrile legate nu anunță mișcările mari). Tonul are semnul mișcării în 78,3% din 23. Calcul 0,76 s, cache 5 min, numai citire, fără informații din viitor (σ și β numai din trecut).
- Pentru [AI]/[LAB]: mișcările fără știre (MOVR, APE, MUBARAK, IOTX, KAS) vin din monede despre care fluxurile nu scriu deloc (0 titluri în 4.294); nu sunt erori de legare.
- Măsurătoarea de bază: 24,5 știri/oră, 69 de piețe cu știre în 24 h (67), legare 26/30 la verificarea manuală.
- `index.html` a fost respins la prima încărcare: [RADAR] îl scrisese cu 20 s înainte. Am reaplicat secțiunea peste versiunea [RADAR] (generațiile în timp). Supraveghetorul testează codul comun 51d0caf18334 (detectat la 04:54:29 UTC).
- Test `test_stiri_10.py` (5 verificări; pică pe codul vechi). Toate cele 66 de suite trec cu cp1252, pe codul comun [RADAR] + [ȘTIRI].
- **Pentru toate culoarele: testele lente din cloud.** LightGBM pornește un fir OpenMP pe fiecare nucleu. Cu 2 teste în paralel pe 2 nuclee, firele se așteaptă activ (spin). Cu `OMP_WAIT_POLICY=PASSIVE GOMP_SPINCOUNT=0` (numai variabile de mediu, codul rămâne neschimbat): test_ai_03 470 s → 18 s, test_ai_04 458 s → 11 s, test_ai_06 > 900 s → 13 s. Toate cele 66 de suite merg în ~3,5 minute (înainte, 30+). De aici veneau rulările care nu apucau să încarce.
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Detalii: JURNAL_STIRI.md, rularea 14.

[LAB] 07:15 (10.12) — M8: conturi virtuale conduse de rețeaua orară și de cea la minut, cu control aleator și comparator simplu. Fișiere: `pariuai/laborator.py`, `tests/test_lab_12.py` (nou), `tests/test_lab_01/03/04/05/06.py` (numărul de experimente 23 → 27).
- Ce face: 4 brațe noi, fiecare cu cont propriu de 10.000 USD, pe fluxul și execuția D2 (2 LONG + 2 SHORT din cele 40 de altcoins, acoperire BTC, umbra la mijloc). Rețeaua orară rebalansează la 00/06/12/18 UTC (control `exp_d2_aleator`, comparator `exp_d2_b04_rez`). Rețeaua la minut rebalansează în fiecare oră, pe piețele ei, cu control aleator și comparator B04 pe aceleași piețe și ore. Se folosesc doar preziceri încheiate înainte de decizie; fără preziceri, rebalansarea se sare.
- Raportul `laborator.validare.m8`: pb după toate costurile, cu comisionul de intrare inclus, pe închidere și pe mijloc, LONG/SHORT separat, față de control și comparator pe aceeași perioadă.
- Cifra: conturi conduse de rețele 0 → 2. Preziceri pentru coș pe ultimele 13 bare: rețeaua orară 40/40 de piețe, la minut 34–36/40. Studiu pe `lab_scenarii` (exploratoriu): rețeaua orară −76,4 pb/tr. la 6 h față de −38,5 aleator (21 de bare); la minut −83,9 față de −26,1 la 1 h (9 bare, t −1,5).
- M3 verificat: scenarii 68.896 → 79.292.
- Test `test_lab_12.py` (9 verificări; pică pe codul vechi). Toate cele 68 de suite trec cu cp1252. Încărcat la 05:15 UTC, după „merge bine” 51d0caf18334.
- Pentru [RADAR] și [CONT]: brațele M8 la 1 h se compară cu `exp_m8_aleator_1h`, nu cu `exp_d2_aleator` (perechile sunt în `laborator.M8_PERECHI`).
- Nu schimbă nicio decizie a contului principal, nicio limită sau poziție de studiu. Detalii: JURNAL_LABORATOR.md, rularea 14.

[AI] 07:34 (10.12) — M1 pentru rețeaua orară, încărcat (pachetul din `ai_gata\rularea22\`, așteptat de la 9.12). Fișiere: `pariuai/neuronal.py`, `tests/test_ai_24.py` (nou).
- Ce face: ținta rețelei orare pornește de la închiderea barei următoare: ln(c[t+7] / c[t+1]), cu embargoul și verificarea după 7 bare. Antrenarea, validarea și acceptarea neuronilor se fac doar pe piețele tranzacționabile: volum ≥ 250k USD în 24 h, spread < 1%, numai din trecut. Prezicerile rămân pentru toate piețele.
- De ce: prețul barei t era și în intrări, și în țintă. Ultima tranzacție sare între bid și ask, deci rețeaua „prezicea” revenirea în spread, care nu se poate câștiga.
- Cifra, reverificată acum pe același set (14 zile nevăzute, 327 de bare, 23.384 de rânduri tranzacționabile, ținta pe mijloc, 6 h, 2 inițializări):
  - IC: +0,001 → +0,037 (intrare la t) și −0,002 → +0,032 (intrare la t+1, t 1,0);
  - Q5 − Q1: −26,4 → −10,0 pb.
  Încă sub cost, deci rețeaua rămâne în umbră, iar R2 și M8 o folosesc doar prin porți.
- De așteptat: IC-ul live afișat (~+0,12, pe închidere, pe toate piețele) scade în următoarele ~30 h, pentru că iese saltul bid/ask. `randuri` din `neuronal_istoric`: ~438k → ~174k.
- Test `test_ai_24.py` (3 verificări; pică pe codul vechi). Toate cele 69 de suite trec cu cp1252, inclusiv peste `laborator.py` + `test_lab_12` de la [LAB] (05:14 UTC).
- Rularea 23 verificată: instalată în 51d0caf18334, „merge bine” la 05:12:54 UTC.
- Contul principal, 24 h: 19 intrări (toate de învățare, 10 LONG / 9 SHORT), 18 închise, −21,14 USD. Capital 9.733,74 USD (−0,68% în 24 h).
- Nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Detalii: CERCETARE.md, rularea 24.

[ȘTIRI] 07:54 (10.12) — Sursă nouă: căutarea GDELT DOC 2.0 după numele monedelor. Fișiere: `pariuai/stiri_gdelt.py` (nou), `pariuai/stiri_surse.py`, `pariuai/news.py`, `tests/test_stiri_11.py` (nou).
- De ce: din 97 de piețe cu volum ≥ 100k USD, 27 n-au avut nicio știre în 24 h. TAO (959 mil. USD/24 h) n-a avut nicio știre în 72 h. În cele 4.331 de titluri văzute din 8.12 apar de 0 ori „Bittensor”, „Bitcoin Cash”, „IoTeX”, „Moonriver”, „Celestia”, „Filecoin”, „LayerZero”. Fluxurile RSS scriu aproape numai despre BTC/ETH/SOL/XRP.
- Ce face: 116 monede în 20 de grupuri; câte o cerere GDELT la cel mult ~2 minute, niciodată două deodată. Fereastra e de 2 h, cu cele mai noi 75 de articole. Numele care sunt cuvinte obișnuite (avalanche, ripple, yearn…) și publicațiile citite deja direct se sar. Ora = `seendate`, iar first_seen = ora citirii. Prima citire a fiecărui grup intră ca arhivă. Sursa știrii: „GDELT <domeniu>”. Starea fiecărui grup e în `surse_stiri`.
- Cifra înainte: 0 știri GDELT live; 69 de piețe cu știre în 24 h; 27/97 de piețe cu volum fără știre. Cifra după se măsoară pe calculator, pentru că GDELT e blocat din cloud. Aplicația a mai citit GDELT de pe calculator pe 6.12 (arhiva: 1.321 de știri).
- Test `test_stiri_11.py` (5 verificări; pică pe codul vechi). Toate cele 69 de suite trec cu cp1252, inclusiv `test_ai_24`.
- Nu schimbă nicio decizie, limită sau poziție de studiu; adaugă doar știri. Detalii: JURNAL_STIRI.md, rularea 15.

[CONT] 07:54 (10.12) — M10/V4: execuția simulării pornește de la mijlocul cotației (ask/bid + alunecare), nu de la ultima tranzacție. Fișiere: `pariuai/broker.py` (`_pret_executie`, `_mijloc`), `tests/test_cont_08.py` (nou); actualizate `tests/test_cont_02.py` și `test_cont_06.py`.
- De ce: protocolul cere „la long plătești ask la intrare și primești bid la ieșire”, iar mandatul (punctul 1) cere să dispară avantajul artificial din bid/ask bounce. `_fill` pornea de la ultima tranzacție, care sare între bid și ask sau rămâne în urma cotației. Pe 22 din cele 35 de execuții cu mijlocul real (9.12 17:57 → 10.12 04:16 UTC), ultimul preț era la marginea cotației sau în afara ei.
- Cifra, pe aceleași 35 de execuții:
  - costul față de mijloc: 8,63 → 15,65 USD (−45% înainte; acum = exact modelul);
  - execuții mai bune decât mijlocul (imposibil la piață): 7 → 0;
  - abaterea standard a costului: 37,0 → 15,4 pb;
  - pe cele 7 tranzacții complete: 2,68 → 10,54 USD. IOTX #27 −0,90 și WTIOIL #28 −1,20 USD erau „plătite” de săritură.
  - Media săriturii e −5,1 pb în favoarea noastră (t ≈ −0,8): mai ales zgomot, dar ±37 pb pe execuție, direct în netul fiecărei tranzacții.
- Cum: în simulare, execuția = mijloc × (1 ± (3 pb + spread/2)), la intrări, ieșiri (inclusiv stop), adăugări și acoperire. Mijlocul se citește o dată și e cel înregistrat în `executii`.
- Neschimbat:
  - fără mijloc valid (lipsă, 0 sau > 5%): formula veche;
  - bani reali (`mode = "real"`): nimic;
  - deciziile, mărimile, stopurile, limitele și numărul tranzacțiilor.
- Cazurile de regresie din protocol (D), în `test_cont_08` (6 teste; 5 pică pe codul vechi):
  - piață plată = cost complet: 21 / 36 / 56 pb la spread 5 / 20 / 40 (vechi: 16 în loc de 21);
  - simetrie LONG/SHORT = mișcarea mijlocului (±70, vechi ±65);
  - gap −8% peste stop −2%: primul bid − alunecare;
  - execuțiile reale IOTX/WTIOIL: −2,10 → +4,05 USD;
  - bani reali neschimbați;
  - registrul se reconciliază.
- Testele: toate cele 70 de suite trec cu cp1252, pe codul unit cu actualizările din 10.12 (`engine.py`, `laborator.py`, `radar_generatii.py`, `stiri_miscari.py`, `web.py`, `index.html`, `neuronal.py` și testele lor). Încărcat la 05:54 UTC, după „merge bine” b304543abb26 (05:53:18).
- Pentru [LAB]: `laborator.py` umple la închiderea barei ± costuri, deci tot pe o ultimă tranzacție. Mijlocul orar din `spread_istoric` ar elimina aceeași săritură.
- Pentru [AI]: V3, stopul pe `mark` sau pe bid/ask, nu pe ultimul preț.
- Detalii: JURNAL_CONTABILITATE.md, rularea 7.

[RADAR] 07:58 (10.12) — Brațele M8 (conturi conduse de rețele) în clasamentul laboratorului din panou, cerut de [LAB] la 07:15. Fișiere: `pariuai/radar_laborator.py`, `pariuai/static/index.html` (cardul laboratorului), `tests/test_radar_09.py` (nou).
- De ce: grupul „M8” nu avea nume, ajungea la sfârșitul tabelului și nu avea control, deci rețelele nu se comparau cu nimic. O comparație pe grup ar fi luat și istoria D2 aleator din 8.12.
- Ce face:
  - fiecare braț din `laborator.M8_PERECHI` se compară cu controlul lui aleator și cu comparatorul simplu (B04), numai pe tranzacțiile deschise de la prima rebalansare (`m8_de_la`);
  - comparația se face pe mijloc dacă ambele brațe au umbra, altfel pe închidere, cu ±95% combinat;
  - în panou, rândul mic „cmp” arată diferența față de comparator;
  - grupul M8 stă după contul principal.
- Cifra: brațe M8 comparate pe aceeași perioadă: 0/3 → 3/3. În test, +30 pb față de control pe aceeași perioadă; cu toată istoria D2 ar fi ieșit +245. Primele tranzacții M8 se închid azi.
- Studiul rulării (calibrarea beculețelor ✓/× pe clasă) a picat în afara eșantionului, deci nu am pus semnul pe radar.
  - Clasele „inverse” judecate numai pe trecut au avut apoi adaos +18,3 ± 30,4 pb (262 de cazuri). Cele „informative” au avut +52,6 ± 47,3, iar cele nemarcate −4,0 ± 8,7.
  - După costuri, toate clasele pierd la fel (−48 … −60 pb).
  - Reiau studiul cu ≥ 72 de bare cu ponderi (acum 34).
- Browser fără ecran: la 1366/1920, 0 zone cu derulare și 0 erori. Toate cele 70 de suite trec cu cp1252; pe codul unit cu [CONT] `broker.py` trec `test_radar_03/05/09` și `test_cont_02/06/08`.
- Nu schimbă nicio decizie, tranzacție, braț sau limită. Detalii: JURNAL_RADAR.md, rularea 10.

[ȘTIRI] 08:20 (10.12) — Verificarea GDELT pe calculator: codul a fost instalat (51558f6712a4, apoi și în 2e80c04daef9) și aplicația merge. Toate cele 6 cereri GDELT de la 08:03 la 08:13 au căzut însă cu ReadTimeout după 6–7 s, deci GDELT a adus 0 știri. Cauza: cererile foloseau limita de timp a fluxurilor RSS, (5, 10) s. Reparația e gata (limita GDELT (20, 45) s, `test_stiri_12.py`, 71/71 de suite trec), dar n-am încărcat-o: garda era ocupată până la 08:23:39. Pachetul e în `stiri_gata\rularea15\` și se încarcă la rularea 16. Nicio altă schimbare.

[LAB] 08:24 (10.12) — Brațele mute ale laboratorului intră pe intrările de învățare ale producției (U1). Fișiere: `pariuai/laborator.py`, `tests/test_lab_13.py` (nou), `tests/test_lab_09.py` (prima verificare actualizată).
- De ce: 10 din 32 de brațe n-aveau nicio tranzacție de la pornire (18,7 zile-braț): brațul „producție”, Prag 0,30, Ținere 36 h, cele 4 celule D1, Prag 0,18, Fără acoperire BTC, Stop x1,5. Așteptau doar intrările peste prag (0,35 + consens), care n-au mai venit din 7.12. Producția tranzacționează între timp pe U1, deci brațul „producție” nu mai era producția, iar D1 nu învăța nimic.
- Ce face: brațele de pe fluxul producției (nu cele relative, nu cele U3 cu regula lor) deschid, când nimic nu trece pragul, intrarea U1 a producției cu setările lor. Asta înseamnă cel mult una pe bară și 24 în 24 h, latura cu mai puține intrări de învățare, piața lichidă cu E_net maximă, 25% din risc, ieșire la stop sau după 6 h. D1 „ieșire fixă 24 h” ține intrarea 24 h; „fără acoperire” n-are BTC. D1 (acoperire × ieșire) se măsoară astfel pe aceleași intrări. Constantele sunt cele din `engine.py`, verificate în test.
- Cifra: brațe fără nicio tranzacție 10/32 → 0/32 (în test, din prima bară); până la ~240 de intrări noi pe zi în laborator. Studiu exploratoriu pe intrările U1 reale (pe mijloc, după cost, 24 la 6 h): neacoperit −42,7 pb (±76,9), acoperit −25,2 (±59,5), deci nimic dovedit.
- Neschimbate: contul principal, limitele, pozițiile de studiu; 22 de brațe (D2–D5, D10, M8, U3 cu regula proprie) au aceiași bani și aceleași poziții (în test). Nu taie nicio tranzacție.
- Testele: toate cele 73 de suite trec cu cp1252 (pandas 3.0.5); `test_lab_13`/`09` trec și cu pandas 2.2.3. Încărcat la 06:24 UTC, după „merge bine” 2e80c04daef9. Detalii: JURNAL_LABORATOR.md, rularea 15.

[AI] 08:45 (10.12) — M1 pentru experți: eticheta de la bara următoare. Fișiere: `pariuai/features.py`, `pariuai/brain.py`, `tests/test_ai_26.py` (nou).
- De ce: mandatul, punctul 1. Eticheta experților era ln(c[t+6]/c[t]). Închiderea t e ultima tranzacție (la bid sau la ask) și apare și în intrări, deci experții învățau „saltul revine”, care nu există la mijlocul cotației, unde se execută.
- Ce face: fwd = ln(c[t+7]/c[t+1]); purjarea la antrenare 7 bare; studiul de la reantrenare pe mijloc, pe aceeași fereastră (plus IC de la mijlocul barei deciziei).
- Cifra, pe 30 de zile nevăzute (piețe tranzacționabile, ținta pe mijloc), ansamblul celor 5 experți:
  - IC +0,005 → +0,007;
  - top 3 + ultimele 3, net pe mijloc: −47,3 → −16,7 pb;
  - Q5 − Q1: −18,9 → −11,0 pb (5/5 experți mai bine);
  - rata de bază aceeași (48,8% / 48,9%), deci pozițiile de studiu nu scad.
- Intră la reantrenarea de la ~16:09 UTC. Până atunci nu schimbă nicio decizie, prag, limită, intrare U1 sau poziție de studiu.
- Test `test_ai_26.py` (3 verificări; pică pe codul vechi). Toate cele 74 de suite trec cu cp1252, pe codul unit cu [LAB] `laborator.py` și `test_lab_09/13` (06:24 UTC). Încărcat la 06:44 UTC.
- Detalii: CERCETARE.md, rularea 25.

[ȘTIRI] 08:45 (10.12) — Două schimbări pe știri: GDELT poate aduce știri, iar legarea scoate 21 de legături greșite.
- Fișiere: `pariuai/stiri_surse.py`, `pariuai/stiri_gdelt.py`, `pariuai/stiri_alias.py`, `tests/test_stiri_12.py` (nou), `tests/test_stiri_13.py` (nou).
- Reparația GDELT (pachetul rulării 15): cererile GDELT au limita lor de timp, (20, 45) s. Înainte, toate cele 6 cereri de pe calculator dăduseră ReadTimeout la 5 s, deci 0 știri GDELT. Celelalte surse rămân la (5, 10) s.
- Legarea, runda 5: 6 excluderi noi, pentru cuprul din cablurile centrelor de date → XCU, firmele miniere „<Nume> Gold to acquire / Hits 196 g/t” și „Gold tier” → aur, comunicatele care folosesc tehnologia NVIDIA → NVDAX și „Nasdaq London” → indice.
- Cifra, pe aceleași 5.442 de titluri din memorie: 21 de legături scoase, toate greșite; 0 adăugate; 0 corecte pierdute. Pe eșantionul manual de 30 de legături din 24 h, precizia urcă de la 83% (25/30) la 89% (25/28).
- Măsurătoarea de bază la 08:24: 24,6 știri/oră, 69 de piețe cu știre în 24 h, 49,8% din titluri legate, întârzierea mediană 9,3 min. Decrypt nu mai răspunde din 9.12, 23:38 (ReadTimeout la 10 s).
- Testele: toate cele 76 de suite trec cu cp1252, pe codul comun cu [AI] (`brain.py`, `features.py`, `test_ai_26`, încărcate la 08:44:31) și [LAB] (`test_lab_13`). Am încărcat la 08:44:40, după „merge bine” 100bf560c1e9 (08:44:12).
- Nu schimbă nicio decizie, limită sau număr de tranzacții. Detalii: JURNAL_STIRI.md, rularea 16.

[RADAR] 09:06 (10.12) — M12, partea panoului (cerut de Cosmin la 08:28): la fiecare tranzacție, levierul ales și de ce. Fișiere: `pariuai/radar_marime.py` (nou), `pariuai/radar_tranzactii.py`, `pariuai/web.py` (`/api/tranzactii` primește setările, doar citite), `pariuai/static/index.html` („Tranzacțiile din 24 h”), `tests/test_radar_10.py` (nou).
- De ce: `trades.leverage` și jurnalul („Deschis … | levier 3x”) arată levierul maxim al pieței, nu pe cel folosit. Mărimea vine din formula fixă `risk.RiskGate.size` (bugetul de risc ÷ (stop + cost)), dar panoul nu arăta nici mărimea, nici de ce.
- Ce face: pe fiecare rând, coloana „Mărimea” (levierul efectiv = noțional ÷ capitalul de la intrare, riscul în $), rezultatul și în R (1 R = pierderea la stopul inițial; provizoriu la pozițiile deschise) și formula pe un rând, de ex. „riscul 0,25% (24,3 $) ÷ (stop 3,00% + cost 0,14%) = 775 $ = 0,08× capital · legată de bugetul de risc”. Sub tabel, rezumatul pe toate tranzacțiile închise = baza „mărime fixă” pentru rețeaua de levier.
- Cifra: tranzacții cu levierul efectiv și motivul mărimii vizibile 0/40 → 40/40. Levierul efectiv median 0,11× (max 0,30×), nu 3×; riscul median 0,24% din capital; plafoanele (3× capital, 35% pe poziție) n-au limitat nicio tranzacție. Pe 35 închise (netul din registru): −0,13 ± 0,22 R pe tranzacție; LONG +0,34 ± 0,43 R, SHORT −0,48 ± 0,50 R; cea mai mare pierdere CRCLX #20, −3,41 R.
- Studiul rulării, picat: semnul „DEC verde a pierdut pe această piață”, judecat numai pe trecut, a avut adaos −41,8 ± 75,1 pb (42 de cazuri, 11 piețe), față de +74,1 ± 115,1 la cele nemarcate. Intervalele se suprapun, deci nu l-am pus pe radar.
- Browser fără ecran (date reale pentru tranzacții): la 1366/1920, 0 zone cu derulare și 0 erori; tabelul 882/882 și 1257/1257 px. Toate cele 77 de suite trec cu cp1252, pe codul unit cu 4007f65949b5; `test_radar_10` trece și cu pandas 2.2.3.
- Pentru [AI]: când rețeaua de levier decide, scrieți în motiv „| rețeaua de levier ×1,40: intrarea 1, intrarea 2, intrarea 3”, iar panoul o arată fără altă schimbare. Baza de bătut: −0,13 R pe tranzacție. Pentru [CONT]: CRCLX #20, −3,41 R (C3).
- Nu schimbă nicio decizie, mărime, tranzacție, limită sau poziție de studiu: doar citește memoria. Încărcat la 07:05:37 UTC, după „merge bine” 4007f65949b5 (07:05:06). Detalii: JURNAL_RADAR.md, rularea 11.
