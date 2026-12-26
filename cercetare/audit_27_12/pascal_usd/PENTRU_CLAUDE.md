# Pascal • Rezultatul net pe poziție încheiată

Cosmin vrea ca Pascal să aibă tranzacții cu o miză economică vizibilă, de ordinul zecilor de dolari net, uneori peste 100 USD. Unitatea de măsură este poziția închisă complet, oricâte execuții a avut. Un rezultat mic se înregistrează integral. Păstrează ieșirea de protecție, oprirea, expirarea și reducerea riscului chiar dacă rezultatul este aproape zero. O pierdere mai mare nu este o reușită.

## 1. Măsoară înainte să schimbi ceva

Arhiva se referă la [revizia cbd641a](https://github.com/cosminerp/tranzactionare-aicsm/tree/cbd641a2c1f5ac2ad24f22e761d71ddf0f48860d). Lucrează numai pe simulare, cu mediul Python existent. Păstrează arhiva în afara codului instalat. Din rădăcina proiectului, cu calea reală a arhivei extrase, rulează de exemplu

```sh
python ../pascal_usd/pascal_usd.py --zile 7
python ../pascal_usd/pascal_usd.py --zile 30
```

Dacă dosarul de date este diferit, indică fișierul curajos.db cu opțiunea --db. Programul deschide registrul local în modul SQLite de citire. Nu folosește rețeaua și nu instalează nimic. Dacă lipsește registrul, rezultatele efective sunt neverificabile.

Separă Direcția, Claude, Plasa și ceilalți jucători, toate reluările și, suplimentar, intervalul de după ultima modificare relevantă. Compară cu starea curentă și cu istoricul activării fiecărui jucător. Raportează câte zile sunt efectiv acoperite. Pentru contul prudent se cere analiză separată, fiind alt registru. Nu amesteca perioadele sau strategiile.

- Prezintă numărul de poziții încheiate, suma tipică intrată, durata mediană, mediana câștigurilor, mediana pierderilor, mediana valorii absolute și netul total. Separă pozițiile sub 1 USD în valoare absolută. Pentru 20, 50 și 100 USD prezintă separat numărul și procentul de câștiguri și de pierderi. Pragurile sunt cumulative.
- Identifică dacă problema este suma alocată, variația mică până la ieșire, închiderile premature, fragmentarea sau costurile. Pentru primele două folosește și defalcarea valorilor intrate pe poziție. Urmărește separat cât a cerut fiecare strategie, cât i s-a aprobat și cât s-a executat. Compară ieșirile la stop, la țintă, la termen și la schimbarea semnalului dacă motivul este înregistrat.
- Citește netul din pozitii_inchise. Comisioanele și finanțarea sunt deja incluse conform contabilității proiectului. Nu le scădea din nou. Verifică și rezultatul total al contului, incluzând pozițiile încă deschise, depunerile virtuale și resetările. Suma pozițiilor închise în interval nu este rezultatul întregului cont în acel interval.
- Folosește numai valori agregate în raport. Nu publica baza, jurnalele brute sau datele private. Programul de diagnostic afișează local agregate, fără lista simbolurilor. Numărul de execuții include și operațiuni care nu au încheiat poziția. Sumele intrate se reconstituie doar unde există execuții corelabile. La istoric incomplet sau revizie diferită validează acoperirea înainte de concluzii.

## 2. Ce trebuie verificat în cod

- pariuai/curajos/directie.py, liniile 6–24, 47–62, 333–341 și 477–502. Modul implicit folosește toate semnalele eligibile. Există deja varianta concentrată. Nu schimba global setarea cate doar pentru a obține rezultate individuale mari. Verifică mai întâi valoarea citită efectiv.
- pariuai/curajos/cont.py, liniile 215–263 și pariuai/curajos/intregi.py, liniile 44–61. Separă execuția parțială, poziția încheiată și rezultatul deschis. În ecran, pragul de 1 USD se aplică rezultatului absolut al închiderii.
- pariuai/curajos/claude.py, liniile 179–202 și pariuai/curajos/executant.py, liniile 94–134. Mai multe limite pot micșora cererea înainte de execuție. Verifică de unde provine reducerea înainte să modifici selecția.

## 3. Experiment nou pentru poziții relevante

Fără modificarea contului principal, a protocoalelor sigilate sau a examenelor existente. Înainte de o comparație de profit, verifică problemele de execuție și risc din auditul cbd641a, în special depășirea plafonului în tranziție, stopul pierdut la repornire, țintele expirate, lichiditatea consumată, finanțarea și ordinea temporală. Păstrează rezultatele experimentului provizorii cât timp aceste probleme rămân.

Pregătește două simulări independente de câte 10.000 USD virtuali, cu aceleași semnale inițiale, limitări și date. În prima păstrează regulile actuale de selecție. În cealaltă adaugă filtrul de mai jos numai la intrările noi cu țintă, stop și orizont definite. Nu inventa un stop sau o țintă pentru Direcție, care lucrează diferit. Pentru ea măsoară separat, pe baza seriilor disponibile strict până la decizie, distribuția rezultatelor nete la orizontul sursei și până la inversare. Dacă nu o poți estima credibil, marcheaz-o necunoscută.

Parametrii următori sunt ipoteze de test, fără validare pe piață. În ambele brațe aplică aceleași limite suplimentare de simulare. Expunere brută de maximum 10.000 USD, maximum 5.000 USD pe poziție, pierdere estimată de maximum 50 USD la stop și 150 USD cumulat la stopurile simultane, incluzând ordinele în așteptare. Se aplică mereu și limitele mai stricte deja existente. Estimarea la stop nu garantează pierderea maximă după un salt de preț.

Funcția filtru din pascal_usd.py este un prototip independent. Primește suma aprobată după limitele normale, sensul, costurile suplimentare estimate pe întregul ciclu în puncte de bază, riscul și expunerea încă libere. Respectă loturile prin rotunjire în jos în simulator, recalculează după execuție și nu suplimenta o execuție parțială ca să atingi pragul. Pentru referință, costul în plus trebuie să includă diferența dintre prețuri, impactul, alunecarea și finanțarea adversă, fără dublare. Dacă aceste costuri lipsesc, nu declara cazul eligibil. În ambele brațe rezervă efectiv limitele în curs de folosire.

În brațul nou cere un potențial de cel puțin 20 USD net la ținta inițială, calculat înainte de intrare. Marchează separat potențialul de 50 și 100 USD. Nu lărgi ținta sau stopul pentru a trece filtrul. Nu presupune că ținta va fi atinsă. Un raport bun între țintă și risc nu reprezintă o probabilitate de câștig. Nu forța tranzacții la lipsă de semnal și nu bloca nicio ieșire.

## 4. Verdictul

Blochează regulile înainte de test. Folosește 180 de zile viitoare necunoscute, cu un singur verdict la final, minimum 100 de poziții închise în varianta nouă. Raportează rezultatul net integral, durata și scăderea maximă, inclusiv după fiecare repornire. Publică și zilele fără tranzacții în rezumatul local. Compară diferența zilnică între conturi cu reeșantionare pe blocuri comune de 14 zile. Numără toate oportunitățile refuzate și costul celor bune ratate.

Consideră testul reușit doar dacă mediana valorii absolute pe poziție este cel puțin 20 USD, netul total este pozitiv și superior martorului, limita inferioară unilaterală de 95% a diferenței de rezultat zilnic este pozitivă și scăderea maximă nu crește. Verifică dacă avantajul rămâne la costuri de execuție mărite cu 50%. Datele insuficiente înseamnă rezultat nedovedit. O încălcare de risc invalidează experimentul. Nicio activare automată.

## Verificarea pachetului

```sh
python ../pascal_usd/pascal_usd.py --exemplu
python ../pascal_usd/test_pascal_usd.py
```

Prima comandă arată calcule ipotetice. A doua folosește codul contabil și schema originală Pascal pe date sintetice. Fișierul rezultate_test.txt păstrează rezultatele execuției de audit. Prototipul nu este conectat la procesul curent și nu a rulat pe registrul privat.
