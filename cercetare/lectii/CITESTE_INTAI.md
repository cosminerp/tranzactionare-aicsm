# Pascal învață din piețele urmărite

**Exclusiv simulare.** Modulul învață și clasează ipoteze în paralel cu simulatorul. Nu ia deciziile contului. Închiderile pozițiilor, dimensiunile, riscul și rezultatele contabile rămân la Pascal. Pachetul se bazează pe versiunea publică `cbd641a2c1f5ac2ad24f22e761d71ddf0f48860d` din ramura `main`.

Dacă folosești Claude pe calculator, dă-i arhiva și textul din **Prompt_Claude_Pascal.txt**. Nu trebuie să calculezi sau să etichetezi nimic. Modulul începe să strângă observații la următoarea pornire a procesului Curajos după instalare.

## Ce verifici pe ecran

Deschide **Cum_invata_Pascal.html** din subdosarul **lectii** al datelor Pascal. Se actualizează local la 60 de secunde. Ora este UTC. Poți închide pagina fără să oprești învățarea.

- **Câte piețe vede?** Prima cifră arată câte au date valide din câte au ajuns în flux. La 200 de piețe valide rezultă 5.200 de estimări pe minut, adică 200 de piețe în două sensuri pe 13 durate. Nu sunt 5.200 de tranzacții sau ocazii independente.
- **Învață mai bine?** Înaintea primei actualizări din ziua UTC, programul păstrează o copie a modelului. Acea copie rămâne fixă până în ziua următoare. Ambele estimează aceleași cazuri. O eroare mai mică la versiunea care învață înseamnă că actualizările au ajutat estimarea direcției în acea probă. Scorurile pe perioade mai lungi includ copiile fixate în zile diferite. Un scor similar sau mai slab este vizibil.
- **O observa dinainte?** La fiecare minut se poate reține o singură primă alegere, cu net estimat pozitiv, dintre ipotezele eligibile. Se păstrează inclusiv pierderile și cazurile neverificabile. Media folosește doar cazurile verificabile. Compară separat numărul lor cu toate cele ajunse la termen.
- **A refuzat bine?** Exemplele extreme arată și refuzuri care ar fi evitat o pierdere. „Fără urmă” indică lipsa evenimentului în datele capturate. Poate să fi analizat piața fără să emită o cerere. În secțiunea de exemple, „intrare” descrie evenimentul din Curajos. Netul se calculează în scenariul standard, cu o altă oră de intrare și o ieșire fixă.
- **Cât de des apar sume mari?** Panoul numără separat scenariile cu cel puțin +20, +50 sau +100 USD și cele cu cel mult −20, −50 sau −100 USD. Sumele sunt calculate individual la 1.500 USD virtuali expunere, o alegere de cercetare. Pragurile sunt cumulative. Pentru rezultatul obținut pe o poziție efectiv închisă în simulare rămâne valabil registrul contului.

## Cum se desfășoară o lecție

La 10.00 Pascal vede informațiile disponibile și scrie predicția. La 10.01 observă prima cotație de intrare. Pentru orizontul de un minut verifică prețul de la 10.02. Pentru o oră verifică la 11.01. Întâi verifică predicția veche, apoi integrează rezultatul în următoarea. Face același lucru pe 1, 3, 5, 15, 30 de minute, 1, 2, 4, 8, 12 ore, 1, 3 și 7 zile.

1. Se salvează în fiecare minut datele de piață și evenimentele din Curajos. Pentru mai multe evenimente pe aceeași piață și direcție, ordinea de afișare este intrare, refuz, neexecutare, cerere și deținere. Urmele brute rămân în cadre. Ordinele anulate individual ale strategiei Plasă nu sunt toate reconstruite. Un minut fără dovadă suficientă este necunoscut.
2. Modelul folosește variații trecute pe 1, 5, 15 și 60 de minute, disponibilitatea lor, diferența dintre prețuri și starea deciziilor pe fiecare sens. Pentru fiecare durată sunt trei regresii liniare regularizate care învață direcția, netul pe creștere și netul pe scădere. Greutatea informației vechi se înjumătățește în șapte zile. Nu se reantrenează un model lingvistic. Toate cazurile cu date suficiente sunt folosite la antrenare, inclusiv cele nereținute în clasament.
3. Prognozele inițiale sunt neutre. Pentru clasament cerem 200 de rezultate evaluabile pe durata și sensul respectiv, în ansamblul piețelor, plus volum de intrare și rată cunoscută. Acesta este un prag de afișare, fără semnificație statistică. O singură piață sau mișcare poate fi numărată în mai multe ferestre.
4. Capturile cu peste 15 secunde întârziere la scrierea predicției intră la recuperări. Învață din ele în ordine, dar le exclude din scorurile anticipărilor la timp, din selecția fixată și din eroarea medie prospectivă. Pentru direcție se urmărește mijlocul dintre cele două prețuri, iar egalitățile se punctează jumătate pe fiecare sens. Martorul neutru are scor Brier 0,25. O scădere a erorii nu dovedește profit.
5. O cotație cere o carte validă de cel mult 15 secunde și marcaj acceptat în limitele fluxului. Un gol în serie oprește verificarea cazurilor afectate. Minutele lipsă complet sunt raportate separat. La lipsa ratelor sau a cantității poate rămâne doar lecția despre direcție. Pentru dolari se cere cantitate suficientă la prima treaptă de intrare și ieșire. Se folosește prețul nefavorabil pe fiecare sens, inclusiv diferența dintre bid și ask. Ipotezele sunt 0,05% comision și 0,01% alunecare pe fiecare operațiune, plus finanțare din rata orară observată și timpul scurs. Nu se verifică lotul, marja, lichidarea, coada sau impactul unei execuții. Un rezultat simulat rămâne o estimare.
6. La pornire și la schimbarea orei UTC se verifică local arhiva orară Kraken din Geometrie sau Atelier. Se acceptă și contracte ieșite din listă când există date. Sunt necesare patru închideri consecutive cu volum. Din schimbarea orei trecute, un model separat estimează scădere, stagnare sau creștere între ora următoare și cea ulterioară. Se învață numai după maturizare. Arhiva poate avea corecții ulterioare, deci rămâne o analiză provizorie. Nu produce dolari. Dacă există registrul Curajos, verifică ce intrări au fost consemnate. Nu completează piețe fără istoric și nu descarcă date.

## Instalare și revenire

Folosește Python din mediul Pascal, cu dependențele proiectului deja instalate. Pachetul nu cere servicii externe. Dezarhivează separat. Exemplele PowerShell folosesc căi ilustrative. Alege dosarul real al proiectului și dosarul care conține subdosarul de date Curajos. Rulează mai întâi pe o copie oprită.

```powershell
$proiect = "C:\Pascal_copie"
$date = "C:\Date_Pascal_copie"
python .\instaleaza.py --proiect $proiect --date $date --verifica
python .\instaleaza.py --proiect $proiect --date $date --aplica
python .\verifica_flux.py --proiect $proiect
python .\verifica_saptamana.py --proiect $proiect
```

Instalatorul validează conținutul celor cinci surse atinse din `pariuai/curajos` și fișierele pachetului. Nu certifică restul aplicației. Refuză să suprascrie versiuni diferite. Păstrează copia `.pascal-lectii-backup` la rădăcina proiectului și creează marcajul de activare `lectii/activ` în date. Nu instala de două ori pe același proiect. Dacă ai mai multe versiuni Pascal verifică pe care o pornește aplicația. Păstrează arhiva până la dezinstalare.

Cu proiectul instalat și oprit, poți verifica separat și afișarea. Aceste comenzi pornesc o demonstrație izolată și rulează testele extensiei.

```powershell
Push-Location $proiect
python -m pariuai.lectii --demo ".\exemplu_lectii"
Get-ChildItem .\tests\test_lectii*.py | ForEach-Object { python $_.FullName; if ($LASTEXITCODE -ne 0) { throw $_.Name } }
Pop-Location
```

După pornirea normală a procesului Curajos, Lecții pornește separat și se oprește la ieșirea părintelui. În cazul unei întreruperi, reia coada la următoarea pornire. Un singur proces poate prelua același dosar. Schimbarea fișierelor în timpul rulării nu este necesară. Dacă o actualizare Pascal schimbă codul, compatibilitatea trebuie reverificată.

Pentru revenire, oprește aplicația și folosește aceeași arhivă și aceleași căi.

```powershell
python .\instaleaza.py --proiect $proiect --date $date --revino
```

Se restaurează sursele și se retrage activarea. Fișierele de lucru și observațiile generate se păstrează.

## Date și resurse

- Procesul scrie în dosarul local `lectii`. Baza `invatare.sqlite` păstrează modelele, 9 zile de cadre, 8 zile de exemple extreme, 31 de zile de rezumate și 40 de zile de alegeri. Perioadele se calculează de la ultimul minut procesat. Fișierul bazei poate păstra pe disc pagini libere pentru reutilizare. Modelele persistă între porniri.
- `stare.json` și `Cum_invata_Pascal.html` sunt rapoartele curente. Dosarul `ore` păstrează ultimul rezumat aferent fiecărei ore timp de aproximativ 31 de zile. `istoric.json` include modelul învățat din arhivă. Dacă arhiva lipsește, panoul anunță asta. Nu trimite aceste fișiere în afara calculatorului.
- Lucrul la minut rulează separat de simulator, cu un fir de calcul numeric pentru matricile mici. Citirea arhivei are un fir propriu. Panoul raportează durata internă de calcul a ultimului minut, memoria procesului, procesoarele logice și procentul CPU raportat la un nucleu. Placa video nu participă. Timpii din demonstrație aparțin mașinii pe care a fost generată.
- Coada pe disc ține cel mult 180 de minute nepreluate. Colectorul preferă să semnaleze un gol în loc să blocheze simulatorul dacă rămâne în urmă. Sub 512 MB liberi, motorul amână consumul. Coada poate continua până la plafon. Pentru probleme de citire verifică starea capturii, ora din panou și, dacă există, `ultima_eroare.txt`.
- Pentru verificări separate, din proiectul instalat comanda `python -m pariuai.lectii --date <dosar_date> --o-data` procesează coada o dată când lucrătorul automat este oprit. Opțiunea `--marcaje` folosește tabelul redus de prețuri din Curajos și o bază complet distinctă sub `lectii/marcaje`. Acolo nu există rezultate în dolari.

## Probe efectuate înainte de livrare

Pe Linux au trecut cele 31 de teste unitare noi pentru captură, istoric și motor, verificarea panoului, 68 de teste existente Curajos și probele conexe pentru casier, convingere, direcție și supraveghetor. Am verificat 11 cazuri de instalare și retragere, inclusiv terminații de linie Windows. Pe o copie separată au funcționat aplicarea, pornirea procesului, consumul cozii și restaurarea identică a codului Python. Rularea nativă pe Windows și configurația locală a utilizatorului rămân neverificabile aici.

| Probă | Rezultat | Ce poate spune |
|---|---|---|
| Fluxul FET și MON din proiect, 81 de minute, jucători opriți, fără rețea | 104 observații valide din 162, 294 lecții retrospective, 227 cu cel puțin un sens evaluabil după costuri | Cele 339 de alternative includ 11 la cel puțin +20 USD și 28 la −20 USD sau mai jos. Finanțarea din probă este simulată. Zero predicții la timp, deci fără scor prospectiv. |
| Preț constant, 10.082 minute artificiale, 10 reporniri | 113.539 cazuri la termen, prima lecție de 7 zile la momentul corect | Verifică întârzierea, continuitatea și maturizarea, fără informații despre pricepere. |
| Panoul demonstrativ, 200 piețe artificiale pe 150 de minute | 144.469 cazuri ajunse la termen și 33.000 în arhiva orară artificială separată | Verifică afișarea și logica. Nicio sumă din acel exemplu nu este un rezultat al calculatorului tău. |
