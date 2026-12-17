# Electric Wall TAI · M32-E2.8

**17 decembrie 2026 · Simulare** · [Rezultate agregate](rezultate.json) · [Planul E1](../../experimente/m32_ipoteza.json) · [Planul E2](../../experimente/e2_plan.json)

## Ce include versiunea

- [Motorul](../../pariuai/engine.py) verifică pozițiile separat de antrenarea la minut și de rapoartele mari. [Controlul integrității](../../pariuai/integritate_m32.py) urmărește funcționarea simulatorului.
- [Alocarea](../../pariuai/alocare_m32.py) și [levierul](../../pariuai/levier_m32.py) folosesc costurile, lichiditatea, riscul și rezultatele pe sens. Numai intrările noi pot schimba treapta. [Studiul de calibrare](../../pariuai/calibrare_m32.py) măsoară eroarea fără drept de a emite ordine.
- [Decontarea](../../pariuai/decontare_m32.py) permite recuperarea stării după întrerupere. Corecția numerarului auxiliar din simulare a readus abaterea la zero, fără a înregistra profit și fără a modifica tranzacțiile vechi. Instrumentul de reconciliere din experimente este specific incidentului analizat.
- [Monitorul](../../pariuai/static/monitor.html) prezintă versiunea, activitatea, portofoliul și comparația dintre estimări și decontări. [Cercetarea M33](../../pariuai/company/cercetare_m33.py) este un modul din proiect. Ediția aplicației rămâne M32-E2.8.

## Cum se interpretează testele

E1 folosește exclusiv date sintetice. E2 folosește retrospectiv prețuri Kraken Futures și costuri simulate. În fișierul de rezultate, începutul intervalului este inclus, iar finalul este exclus. E2.7 analizează expunerea. E2.8 compară filtre și mărimi de poziție, apoi măsoară separat calibrarea pe intrări cu estimări disponibile. Ferestrele și grupurile diferă și se pot suprapune. Rezultatele nu se adună. Testele istorice nu dovedesc profitabilitate viitoare.

| Experiment | Model | Închideri evaluate | Câștigătoare | Net USD |
|---|---|---:|---:|---:|
| E1 sintetic | M31 | 4132 | 1696 | -829,36 |
| E1 sintetic | M32 | 0 | 0 | 0,00 |
| E2 Kraken | M31 | 999 | 314 | -928,41 |
| E2 Kraken | Fix | 54 | 8 | -114,29 |
| E2 Kraken | E2 | 26 | 5 | -44,49 |

### Prognoză și rezultat net

Pe 101 închideri pe scădere cu o estimare de intrare și o decontare comparabile, rezultatul prognozat însuma +2,59 USD, iar cel decontat −20,60 USD. Pe creștere există numai șase cazuri comparabile, cu +0,69 USD estimat și −2,35 USD decontat.

La fiecare decizie, ajustarea folosește rezultate deja cunoscute din minimum opt grupuri orare din ultimele 72 de ore, decalate cu cel puțin șapte ore. Pe 88 de închideri pe scădere din 28 de ore de intrare, eroarea medie absolută a scăzut de la 249,69 la 246,25 puncte de bază. Filtrul ar fi păstrat 24 de intrări, ar fi evitat 39 de pierderi și ar fi omis 25 de câștiguri. Netul ar fi fost −18,73 USD față de −21,29 USD. Ambele valori sunt negative. Ajustarea rămâne în studiu.

### Verificare după repornire

Într-o fereastră de 171 de cicluri, 95% dintre intervale au durat cel mult 2,047 s și cel mai lung a durat 10,375 s. Au existat două încercări nereușite. La finalul măsurătorii nu era nicio eroare activă. După o pauză, Spot trebuie să refacă minimum 45 de minute valide din ultima oră pentru fiecare instrument. La ultima observație erau șapte prognoze Spot și 194 Futures. Aceste valori descriu momentul verificării.

În Chrome s-au verificat 24 de secțiuni și 156 de răspunsuri, fără erori JavaScript sau HTTP. Trei cereri anulate la navigare au răspuns separat. Sub încărcare, rapoartele clasice CEO, control și poziții au necesitat aproximativ 55, 25 și 30 s. La repetare, cu unele rezultate deja disponibile, aceleași rapoarte, portofoliul și pulsul au răspuns în 0,89–1,03 s. Întârzierile sub încărcare necesită încă investigații.

### Teste locale

Într-un mediu cu dependențele proiectului instalate, din rădăcina depozitului, se pot rula trei verificări independente de contul de tranzacționare.

~~~powershell
python -I -X utf8 tests/test_calibrare_m32.py
python -I -X utf8 tests/test_levier_m32.py
python -I -X utf8 tests/test_reparatie_e28.py
~~~

Pentru recalcularea tabelelor istorice sunt necesare exporturile locale ale simulării. Bazele de date, pozițiile individuale, copiile de siguranță, modelele antrenate și datele de acces rămân în afara depozitului.

## Unde s-a pierdut pe scădere

Am separat numerarul, costurile și rezultatul execuțiilor. În istoricul analizat au fost 1.056 de închideri, dintre care 929 pe scădere și 127 pe creștere. Rezultatul net pe creștere a fost -106,40 USD. Tabelul prezintă închiderile pe scădere în USD, inclusiv reduceri parțiale. Diferența dintre cotațiile de cumpărare și vânzare și alunecarea sunt cuprinse în prețul de execuție.

| Ieșire | Cazuri | Pozitive | Execuții | Comisioane | Finanțare | Net |
|---|---:|---:|---:|---:|---:|---:|
| Termen | 703 | 413 | 388,87 | -56,86 | 1,99 | 334,00 |
| Stop de pierdere | 208 | 1 | -561,93 | -20,62 | -0,26 | -582,81 |
| Altele | 18 | 14 | 10,83 | -0,97 | -0,06 | 9,79 |
| Toate | 929 | 428 | -162,23 | -78,45 | 1,67 | -239,01 |

Defalcarea după motivul intrării arată contribuția versiunilor mai vechi. Categoriile din al doilea tabel acoperă aceleași poziții ca primul tabel.

| Înregistrare | Cazuri | Pozitive | Execuții | Comisioane | Finanțare | Net |
|---|---:|---:|---:|---:|---:|---:|
| Fără eticheta M15 | 43 | 23 | -147,00 | -41,67 | 1,13 | -187,54 |
| Explorare | 795 | 371 | 0,74 | -33,21 | 0,24 | -32,23 |
| Învățare impusă | 12 | 2 | -1,28 | -0,13 | 0,00 | -1,41 |
| Avantaj estimat | 79 | 32 | -14,70 | -3,43 | 0,30 | -17,83 |

Un stop apare tocmai după o mișcare adversă. Diferența între grupuri nu măsoară efectul eliminării protecției. O singură mișcare comună poate afecta multe poziții pe același sens. În lotul mai recent cu estimare detaliată, cele 71 de poziții pe scădere clasificate favorabil aveau un câștig estimat de 2,19 USD în total, calculat din estimarea în puncte de bază și valoarea intrării. Au închis la −14,92 USD. La ultimele 20 dintre ele, 12 ieșiri la stop și rezultatul de −13,25 USD arată o deteriorare concentrată în timp.

## Ce s-ar fi schimbat la intrare

Dintre cele 77 de intrări favorabile cu date detaliate, 71 erau pe scădere și 6 pe creștere. Intervalul de la prima intrare până la ultima închidere este 13.12 23:07 – 17.12 13:37 UTC. Prima versiune a testului cu rezervă de cost lăsa 19 intrări cu −2,22 USD net. După penalizarea suplimentară a diferenței dintre spreadul estimat și cel mai mare observat la intrare, au rămas 16, toate pe scădere. Cele 55 pe scădere excluse însumau −15,12 USD. Criteriul a fost ales după investigarea acestor date, deci este necesar un lot nou pentru validare.

| Scenariu | Intrări | Pozitive | Volum USD | Net USD | Stres USD | Scădere USD |
|---|---:|---:|---:|---:|---:|---:|
| Executate anterior | 77 | 29 | 2034,05 | -17,270 | -18,668 | 24,465 |
| Filtrul actual, mărimi vechi | 16 | 10 | 590,49 | 0,198 | -0,097 | 5,048 |
| 1× prudent | 16 | 10 | 304,30 | 0,092 | -0,061 | 2,642 |
| Adaptiv cu lichiditate presupusă | 16 | 10 | 304,30 | 0,092 | -0,061 | 2,642 |
| Creștere la 2× fără dovadă | 16 | 10 | 396,47 | -0,167 | -0,364 | 4,001 |
| Creștere până la 3× fără dovadă | 16 | 10 | 413,87 | -0,813 | -1,017 | 4,646 |
| Expunere triplată | 16 | 10 | 1771,46 | 0,595 | -0,291 | 15,143 |

Scăderea este maximul cumulat de la un vârf la un minim, calculat la închideri. Nu include fluctuațiile intrazilnice ale pozițiilor deschise. Coloana de stres adaugă 25% la comisioane și la costul pozitiv de execuție măsurat. În ipoteza de lichiditate suficientă, regula adaptivă a ales 1× în zece cazuri și 2× în șase. Fără cantitățile din carnet, toate cele 16 rămân la 1×. Suplimentarea riscului nu a fost validată. De aceea varianta adaptivă a folosit aceeași expunere prudentă ca varianta 1×, cu marjă mai mică la 2×. În prima jumătate cronologică, netul adaptiv a fost +0,19 USD, în a doua −0,10 USD.

Acesta este un calcul pe poziții deja executate, cu reponderarea liniară a cantității la aceleași prețuri și ore de ieșire. Respectă un prag nominal aproximativ de 10 USD în limita sumei inițiale. Loturile exacte, efectul capitalului reutilizat, impactul ordinelor mai mari și lichidarea nu pot fi reconstituite complet. Referințele istorice nu păstrează toate penalizările interne, toate actualizările finanțării la intrare sau adâncimea carnetului. Ipotezele de stres sunt locale.

## Comparația separată pe cotații Kraken

Export anonim cu 195 de instrumente Futures, 2 decembrie, ora 12 UTC – 16 decembrie, ora 12 UTC. Refolosește semnale deja studiate. Se aplică aceleași prețuri bid/ask, alunecare de 3 puncte de bază pe sens, comision de 5 puncte de bază pe sens și rate de finanțare din export. Rezultatele pot diferi de costurile unui cont real. Mărimea de referință este 90 USD. Semnalele nu sunt însumate cu registrul de mai sus.

| Strategie | Evaluate inițial | Net inițial | După filtru | Pozitive | Net la 90 USD | Net adaptiv | Net la 270 USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| M31 | 999 | -928,41 | 3 | 0 | -13,65 | -6,82 | -40,94 |
| E2 | 26 | -44,49 | 8 | 2 | -11,95 | -5,98 | -35,85 |

M31 a avut 30 de rezultate incomplete, iar E2 trei. Rezultatele nu demonstrează că semnalele E2 merită mai mult capital. Reducerea expunerii reduce și pierderea în dolari. Experimentul nu validează profitul la o expunere mai mare. E2 rămâne exclusiv în observare.

## Cum decide versiunea nouă

- Coordonatorul selectiv simulat recalculează avantajul după spread, taxe, alunecare, finanțare adversă și o rezervă suplimentară de 25% pentru costurile de execuție. Nu acordă un bonus pentru finanțarea pozitivă anticipată. O oportunitate fără avantaj rămâne în studiu.
- 1× se aplică unui avantaj sub un sfert din cost, datelor insuficiente pentru majorare sau pierderilor concentrate pe sens. Frâna se aplică la minimum cinci închideri confirmate, cu cel puțin jumătate la stop de pierdere și net negativ, din ultimele 20 pe sens în șase ore.
- 2× reduce marja estimată la intrare când cotația și finanțarea sunt cunoscute, registrul este reconciliat și semnalul trece pragul. Fără dovadă statistică, riscul rămâne la jumătate din ținta inițială, cu respectarea lotului minim dacă încape în limite. Cu dovadă, la 2× se poate utiliza ținta de bază.
- 3× necesită suplimentar un avantaj după stres cel puțin egal cu costul, permisiunea instrumentului, limitele locale și rezultate confirmate. Riscul planificat poate urca până la 1,5 ori ținta inițială, în bugetul portofoliului. Nu se multiplică profitul deja calculat cu levierul. Se modifică numărul de unități și marja de rezervat.
- Pentru majorare sunt necesare minimum 100 de închideri eligibile pe sens în cel puțin 14 zile UTC din ultimele 30 complete. Se aplică un stres de cost, se elimină încasările favorabile din finanțare și se cere ca media zilnică pe unitate de risc minus două erori standard să fie pozitivă. Ultimele trei zile observate trebuie să fie pozitive. Acesta este un criteriu empiric, nu o probabilitate garantată.
- Ordinul este limitat de marja liberă estimată, riscul până la stop, bugetul pe grup corelat și, la cotații recente, 10% din partea mai mică a volumului vizibil la cele mai bune prețuri. În lipsa datelor de volum la prima cotă se păstrează restricțiile existente și se revine la 1×. Contractele cu multiplicator diferit de 1 rămân în studiu pentru această cale. Regula se aplică numai la intrări noi. Nu rescrie poziții vechi.

## Surse și limite

[Jane Street](https://www.janestreet.com/what-we-do/client-offering/?tab=etfs) descrie furnizarea de lichiditate și gestionarea riscului pentru tranzacții complexe. [Virtu](https://www.virtu.com/solutions/analytics/) descrie măsurarea execuției și reducerea impactului. Am preluat ideea de a compara estimarea cu costul observat și de a plafona volumele după lichiditate.

[LEAN de la QuantConnect](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/slippage/supported-models) și [NautilusTrader](https://nautilustrader.io/docs/latest/concepts/backtesting/fill-models/) tratează efectul cantității și al execuției. [Freqtrade](https://www.freqtrade.io/en/2026.11/bot-basics/) permite separarea calculului levierului de dimensiunea poziției. [Kraken](https://support.kraken.com/au/articles/derivatives-margin-schedule-and-maximum-leverage-eea) descrie marja inițială și de întreținere, iar [fluxul Futures](https://docs-legacy.kraken.com/api/docs/futures-api/websocket/ticker/) include cantități la cumpărare și vânzare. Aceste informații publice nu certifică profitabilitatea pragurilor locale și nu permit un clasament comparabil al strategiilor interne ale firmelor.

## Verificări și următorul experiment

15 suite în medii temporare pentru versiunea de bază și o rundă de 16 suite pentru completare, cu suprapunere între ele, plus proba separată de reconciliere pe date sintetice. S-au testat inclusiv eșecul unei scrieri, oprirea după confirmarea în bază, reîncercarea fără duplicare, finanțarea, închiderile parțiale și treptele 1×, 2×, 3×. Panoul s-a verificat pe date fictive în Chrome, la 390, 430, 1.280 și 1.600 px. Testele nu garantează rezistența la toate defecțiunile de disc sau la lipsa cotațiilor.

Prioritatea este validarea pe zile noi, comparând aceeași selecție la risc egal și la risc adaptiv. Trebuie înregistrat volumul disponibil la decizie, comparat costul estimat cu cel realizat și măsurată eroarea pe sens și pe regim. Pentru volume mai mari este necesară evaluarea adâncimii pe mai multe niveluri și a execuțiilor parțiale înainte de extinderea limitei.
