Mandatul 10 • Electric Wall TAI învață și decide singur

Claude Code, ești inginerul aplicației. Implementează, instalează, verifică și repară software-ul pe D:\AITrading. Electric Wall TAI este sistemul care trebuie să colecteze informații, să emită prognoze, să decidă în simulare, să observe consecințele și să-și recalibreze politica pe baza rezultatelor. După instalare, închiderea sesiunii Claude nu trebuie să întrerupă niciuna dintre aceste activități. Folosește mecanismele existente din mandatele 05–09. Reper verificat: d6243ca. Nicio modificare a permisiunilor pentru bani reali.

1. Două responsabilități cu dovezi diferite

Electric Wall TAI actualizează parametrii, calibrarea probabilităților, relevanța surselor și ponderea specialiștilor în limite prestabilite. Salvează politica activă, politica propusă, datele mature de antrenare, configurația, amprenta modelului și motivul schimbării. Fiecare prognoză indică exact versiunea care a produs-o. O schimbare de ponderi trebuie să poată apărea și când hashul codului rămâne identic.

Claude folosește verificările tehnice pentru a îmbunătăți codul: reproduce incidentul, adaugă o probă de regresie, remediază cauza, rulează testele, instalează prin supraveghetor și verifică în aplicație. Folosește sarcinile de mentenanță existente la patru ore acolo unde au acces și raportează ultima rulare verificată. Dacă doar sesiunea de dezvoltare poate face o anumită reparație, păstrează incidentul deschis și vizibil. Sistemul rulează între timp cu ultima versiune sănătoasă ori se abține pentru piața afectată. Păstrează evaluarea campionului independentă de candidatul care învață.

2. Flux automat de la știre până la decizie

• Inventariază sursele deja autorizate și verifică programarea colectoarelor la pornirea Windows. Pentru fiecare sursă păstrează ultimul succes, ultima știre nouă, latența, erorile consecutive și cursorul. Distinge o sursă sănătoasă fără noutăți de una blocată. La întrerupere reia incremental cu așteptare progresivă. Cache și deduplicare înainte de inferență. Timpul primei recepții este imuabil.
• Conectează prima versiune a poveștii la gen-1. O corecție ulterioară poate schimba opinia firmei de la ora primirii. Păstrează prognoza inițială și leagă noua prognoză de ea. Testează „aprobat”, „respins” și „amânat”. Cât timp Qwen nu are validare, folosește fluxul disponibil și înregistrează explicit lipsa aportului său.
• Pentru fiecare oportunitate, inclusiv CASH, înregistrează ce știa fiecare dintre cei patru specialiști, estimarea probabilității de mișcare, probabilitatea de creștere condiționată de mișcare, orizontul, costul și momentul efectiv al emiterii. CIO produce o singură țintă, CRO păstrează dreptul de veto. O decizie sosită după schimbarea prețului se evaluează la prima cotație executabilă ulterioară. Dacă o cotație lipsește, marchează estimarea și separ-o de dovada economică.
• Verifică semnificația reperului R2 între generatia.py și validare_urmeaza.py. Un modul descrie baza din uf_baze, iar examenul definește dinamica proprie plus factorul comun. Pe un lot comun compară valorile, timestampurile și definițiile. Dacă sunt predictoare diferite, afișează-le separat și identifică exact comparatorul folosit în fiecare verdict.

3. Ce înseamnă concret „și-a îmbunătățit viziunea”

După maturizare, adaugă rezultatul într-un registru separat. Sistemul trebuie să poată formula și demonstra o lecție de tipul: „În condițiile X am estimat prea des o creștere; datele mature justifică o probabilitate mai mică”. Salvează populația, numărul de zile distincte, sursele comune, calibrarea înainte/după și exemplele contrare. Textul lecției se generează din aceste valori. Atribuie unei știri influență predictivă numai după comparația cu prognoza pe care ai fi făcut-o fără ea.

La termenul de reantrenare existent și cu suficiente rezultate noi, antrenează un candidat exclusiv pe trecutul disponibil la acel moment. Menține activ campionul. Pentru următoarele evenimente scrie înainte de rezultat deciziile ambelor versiuni și lista de dezacorduri. De exemplu, pe aceeași oportunitate campionul alege LONG și candidatul CASH, sau ambele aleg LONG cu mărime diferită. Măsoară pierderile evitate și câștigurile ratate de abținere. Dacă toate deciziile coincid, raportează zero diferențe observate; o nouă versiune de model, singură, nu dovedește o decizie mai bună.

Compară două conturi virtuale la același capital și risc. Arată P&L net absolut și diferența pe zi, drawdownul marcat la piață, costurile, expunerea, calibrarea și acoperirea. Izolează finanțarea încă nereconciliată. Reutilizează ferestrele sigilate, corecția încercărilor și criteriile deja aprobate. Doar politica simulată poate fi promovată automat după aceste probe. La regresie, revino la campion și păstrează motivul. Dacă datele sunt insuficiente, ține candidatul în evaluare și arată următorul termen.

4. Proba că firma funcționează fără sesiunea de dezvoltare

Instalează și verifică automat un ciclu pe Windows cu sesiunea interactivă de dezvoltare închisă. Stabilește un reper cu versiunea codului și a politicii. Observă minimum 24 de ore și prelungește observația până trece cel puțin un termen efectiv de reantrenare și există o predicție ulterioară evaluabilă. Pornește observația imediat. Prima livrare poate demonstra colectarea și emiterea; verdictul de învățare apare la maturizare. Cele 24 de ore probează autonomia operațională. Profitabilitatea cere examenul prospectiv mai lung.

Verifică dintr-un proces separat: două colectări distincte, o poveste recepționată, prognoză emisă înainte de rezultat, maturizare la orizontul principal de 3 h, atribuirea erorii, reantrenare sau motiv verificabil de amânare, decizie nouă după reantrenare și rezultat pereche față de campion. Rulează separat probe controlate pentru feed întrerupt, republicare, worker oprit și repornire din checkpoint fără dublarea ordinelor ori a lecțiilor. În caz de recuperare, verifică datele și marchează golurile. Un heartbeat arată numai că procesul rulează.

5. Ce vede Cosmin

În pagina existentă afișează ultima știre recepționată, ultima decizie autonomă, ultima lecție pe date mature, ultima decizie schimbată de o lecție și avantajul net observat față de campion, cu interval și efectiv. Fiecare element deschide înregistrările sursă. Distinge stările „rulează”, „a învățat”, „a schimbat decizii” și „avantaj confirmat”. Un raport automat zilnic explică ce s-a schimbat în software prin mentenanță și ce s-a schimbat în politica firmei prin învățare. Include și eșecurile. Completează COMPANY_PROGRESS.md cu buildul instalat și probele. Nu-i transfera lui Cosmin pornirea, supravegherea sau verificarea.
