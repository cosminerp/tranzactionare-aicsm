# Electric Wall TAI · Monitor AI

Panoul local se deschide la adresa obișnuită după pornirea aplicației din această ramură cu `Porneste.bat`. Interfața de monitorizare folosește doar cereri GET. Legătura **Panou complet** deschide interfața anterioară la `/clasic`, cu toate comenzile acesteia. **Pauză afișaj** suspendă actualizarea automată a datelor de pe ecran. Nu oprește motorul.

## Ce arată

- **Ansamblu** prezintă ultimele 60 de secunde de observații M26. Cotații înseamnă număr de piețe cu cel puțin o cotație nouă la pasul respectiv. Latența este timpul intern de lucru al observatorului pe pas, în milisecunde. Liniile sunt întrerupte la lipsa unui pas. Un proces activ poate fi în așteptare. Ora ultimului pas, ora învățării și numărul de exemple actualizate sunt distincte.
- **Resurse calculator** arată încărcarea CPU și RAM totală și partea procesului principal TAI. CPU este normalizat la capacitatea tuturor nucleelor logice. Prima citire de procesor și cea după pauze lungi nu au un interval valid. GPU și VRAM reprezintă întreaga placă raportată de serviciul existent. Un câmp indisponibil apare cu „—”.
- **Piețe** permite căutare, filtrare, ordonare și selecție. În **Ultimele** vezi ultimul lot de prognoze pe o oră. În **Verificate** vezi cel mai recent lot evaluat în sesiune, cu mișcarea brută observată după 60 de minute. Loturile au ore de emitere diferite. O direcție M26 este o alegere virtuală. Rezultatul efectiv al contului se consultă separat în Portofoliu.
- **Birouri** și **Analiști** sunt rolurile academiei. Un rol poate produce mai multe ipoteze. **Genealogie** urmărește agenții din registrul generațiilor, evaluați în lot, cu părinte, descendenți, stare și examen. **Departamente** arată membrii, coordonarea și istoricul birourilor virtuale și al departamentelor. Graficul din **Evoluție** numără înființările cumulate din registru, inclusiv unitățile ulterior retrase. Nu aduna aceste registre ca procese sau persoane distincte.
- **Modele AI** arată ce date procesează fiecare flux, comparații, ponderi, versiuni de model și exemple ratate, dacă există. **Jurnal** separă mesajele motorului de evenimentele academiei.

## Ce înseamnă explicațiile

Pentru prognozele emise în sesiune, M26 reține în memoria sa limitată la două ore parametrii de normalizare și proiecțiile cuantilelor de la emitere. Monitorul descompune proiecția liniară care a dat mediana după sortarea celor trei cuantile. Pentru fiecare intrare, contribuția este valoarea normalizată înmulțită cu ponderea din acea proiecție. Afișează până la trei contribuții după mărimea absolută, interceptul și suma celorlalte. Acestea însumează mediana înaintea rotunjirii. Dacă validarea sumei eșuează sau lotul a fost restaurat fără parametri, contribuțiile rămân indisponibile.

Aceste valori explică estimarea mediană a modelului. Alegerea finală depinde și de cost, de comparația probabilităților de salt în cele două sensuri și de calitatea datelor. Nu se atribuie o cauză mișcării reale a pieței. Parametrii modelului nu sunt publicați în răspunsul HTTP.

## Sarcină și cadență

- `/api/monitor/puls` se cere la aproximativ o secundă în Ansamblu, la trei secunde în celelalte ecrane. Un răspuns se reutilizează până la 0,8 s între clienți. Fereastra ascunsă suspendă cererile periodice. Spațiul pe disc se citește cel mult o dată la 30 s. Datele GPU vin de la serviciul stației aproximativ o dată pe minut, dacă este disponibil.
- `/api/monitor/piete` se cere numai pe ecranele relevante când identificatorul lotului se schimbă sau la prima accesare. Ambele rute citesc din memorie, fără acces SQL, rulare suplimentară de model pe piață sau apeluri la bursă.
- Rapoartele se încarcă la deschiderea secțiunii și la **Actualizează**. Pot reutiliza datele păstrate de serviciile sursă. Ora citirii unui raport poate fi mai recentă decât ultima activitate a agentului. Cererile monitorului nu declanșează încălzirea în fundal a panoului clasic.
- Interfața folosește fonturi de sistem, CSS, JavaScript și SVG local. Nu are librării grafice, servicii externe, funcții de copiere sau comenzi de tranzacționare.

## Verificare

Testele pot fi executate individual din directorul proiectului.

```sh
python tests/test_monitor.py
python tests/test_legaturi.py
python tests/test_web_cache.py
python tests/test_sintaxa_pagina.py
python tests/test_m26_sarcina.py
python tests/test_m26_ciclu.py
```

Testul rutelor folosește clientul de test FastAPI dacă e instalat. Testele folosesc date locale de probă. Pe stația Windows, verifică ora citirii GPU după primul minut și compară încărcarea CPU și RAM cu Managerul de activități pe intervale similare. Nicio comandă pe cont nu este necesară pentru această verificare.
