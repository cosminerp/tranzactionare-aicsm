# Mandatul 15 — toate piețele Kraken, 10–100 de poziții în simulare, reanaliza autonomă (12.12.2026)

Bază auditată: f3befad (patch 14). Totul rulează NUMAI în simularea locală cu brokerul fictiv (`profil_m15`, activat pe stație
prin setările aplicației). În modul real sau ambiguu, coordonatorul, protecția câștigului și pragul de echilibru net sunt opriți
complet. Nicio cheie, nicio cerere privată, nicio activare a banilor reali. Limitele proprietarului (risc pe tranzacție, stop
zilnic, stop total, levier global, capital) nu se schimbă; soldul, istoricul, stopurile și setările lui nu se resetează.

Pachetul pomenit în mandat (`kraken_public.py`, `verifica_broker.py`, `reanaliza.py` și testele lor) nu a ajuns atașat: modulele
au fost scrise după specificația din mandat și din audit.

## §5.1 Eticheta de profit (implementat primul)

* `Engine._stop_atins`: motivul și mesajul vin din NETUL COMPLET (`net_complet.net_tranzactie`, precizie Decimal din registru);
  „Profit securizat” numai la net > 0. `PaperBroker.estimeaza_net_inchidere` dă netul înainte de închidere.
* Lipsa unui rând obligatoriu (comision de intrare, realizat, comision de ieșire) = „în reconciliere”, fără etichetă de antrenare.
* Cazul din audit (LONG 10 u, referință 100, spread 0,02%, ieșire 100,15): close +0,20, registru −0,301350 → „Stop atins”,
  eticheta „pierdere”, exact o investigație (test_m15_eticheta).

## §5.2–5.3 Reanaliza autonomă (`company/reanaliza.py`, din pasul periodic)

* Fiecare tranzacție închisă: revizie = amprenta registrului (o revizie nouă dezactivează vechea pentru antrenare; nicio dublură).
* Traseul netului REALIZABIL pe minut (bid pentru LONG, ask pentru SHORT, alunecare, ambele comisioane, finanțarea): maxim,
  trecerea pe plus, cât s-a cedat, abaterea adversă, acoperirea cu date. Fără lumânări de 1 minut: orar, „aproximativ”.
* Alternative cu o singură schimbare: abținere, sens invers, intrare cu o oră mai târziu, mărime pe jumătate, altă piață eligibilă
  din aceeași oră, protecția câștigului (0,5R sau 1R, retragere 40% din maximul net VĂZUT PÂNĂ ATUNCI, execuție la prima cotație
  de după semnal), pragul de echilibru net.
* Cauza: atribuită unui agent numai cu o diferență reproductibilă peste costuri și peste 0,25R, cu date complete; altfel
  „cauză nedeterminată”, reluată automat. Câștigurile sunt grup de control.
* Remedierea: tiparul „profit atins, apoi pierdut” → protecția câștigului, evaluată pe TOATE tranzacțiile (profitul tăiat
  câștigătorilor penalizat), pe zile, cu limita inferioară bootstrap; umbră → activă numai pe episoade NOI (≥ 10, ≥ 3 zile) →
  fiecare decizie schimbată înregistrată → la degradare retrasă automat, regula precedentă restaurată, tiparul redeschis, 7 zile
  de carantină a familiei. Toate versiunile se păstrează. Se schimbă numai parametri aprobați în simulator, nu cod sau limite.
* `_trail`: după 1R stopul trece la pragul de echilibru NET (comisioane, jumătate de spread, alunecare), cu rezervă de latență.

## §3–§4 Coordonatorul portofoliului (`portofoliu_m15.py`)

* minim 10, țintă 100, plafon 100; rulează la bară, după fiecare ieșire în tick (stop, protecție) și la reconciliere.
* Numără numai pozițiile principale; intențiile rezervate consumă risc; lista completă (cotație bilaterală proaspătă, spread < 1%,
  volum ≥ 250k USD din cotație, nu din volatilitate), o rută pe activ economic, fără trunchiere la primii cinci.
* Sub 10 cu estimări negative: lotul minim viabil, „învățare impusă”; 10–100: avantaj net întâi, apoi explorare în bugetul ei.
* Buget simultan 1,2% din capital, în limitele zilei și ale stopului total, cu riscul existent scăzut o singură dată.
* Dimensionarea: risc / (stop + cost dus-întors + rezervă de salt + finanțare adversă); plafoane de noțional, poziție, lichiditate;
  rotunjire în jos la pas; riscul recalculat. Testul mecanic: 0,5504 u, 55,04 USD, 119,99 USD pentru 100; prețul constant pe 103
  tranzacții: −10,204416 USD.
* Idempotență: intenția (simbol : bară : latură) scrisă înainte, confirmată după; la repornire reconciliată. `PaperBroker.open`
  refuză suprascrierea. După stop, aceeași predicție nu reintră. Fără rotație artificială.
* Politica veche rulează în paralel în contul V (comparatie_m11), aceleași decizii, prețuri, costuri și capital.
* Levierul: fără reguli de marjă publicate, 1× (nu 50× implicit).

## §2 Catalogul Kraken (`kraken_public.py`, `catalog_kraken.py`)

* AssetPairs pe toate combinațiile clasă × loc de execuție, filtrul RO separat, Ticker în loturi (tokenizate cu asset_class),
  Instruments + Tickers unite, contractele fără preț păstrate; perpetuu / scadență / expirat / suspendat / indice / necunoscut.
* Registru versionat, istoric de statut, starea surselor; delistare confirmată în două citiri complete; răspunsul parțial nu
  înlocuiește versiunea sănătoasă; suspendarea scoate piața din intrări imediat. Un singur colector, la pornire și la 15 minute.
* Spotul, tokenizatele și scadențele intră în STUDIU cu motiv explicit: adaptoarele lor de execuție nu sunt încă modelate în
  brokerul fictiv (de făcut). Perpetuele liniare sunt tranzacționabile în simulare.

## §7 Verificările corectate

* `raport_astazi.moneda`: fiecare sens din bid / ask (−2,10 în ambele sensuri la bid 99 / ask 101), finanțarea pe sens, abținerea
  și politica veche în comparație.
* `agent_executie.alege`: învață efectul execuției față de semnalul curent (+100 pb → acum, −100 pb → numerar).
* `valoare_creiere.purjeaza`: intervalele efective (05:00 și 06:00 cu orizont 6 h se suprapun); zile cu emisii pe voce; Kronos
  în fotografia deciziei, cu lipsa marcată.

## Ce NU e făcut (onest)

* §6 (modele separate LONG/SHORT pe 15 min / 1 h / 6 h / 24 h, levier 2–3× pe mișcări rapide, lead-lag curățat de factori comuni)
  nu e implementat în această sesiune; levier.py și experiment_levier.py rămân cum erau.
* Adaptoarele de execuție pentru spot, tokenizate și scadențe.
* Corecția pentru testare multiplă la promovarea remediilor (se folosește limita inferioară bootstrap pe zile, fără Holm).

## Revenire

Codul: supraveghetorul păstrează versiunea bună anterioară. Comportamentul: `profil_m15 = false` din setări readuce politica veche
fără a pierde nimic; tabelele noi (m15_*, rean_*, kr_*) și tabelul `lab_scenarii_kronos` sunt aditive și nu schimbă nimic din registru.
Copia de siguranță dinaintea instalării: D:\\AITrading_lucru\\backup\\m15_*.
