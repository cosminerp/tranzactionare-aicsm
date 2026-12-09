# Pariu AI · De unde poate veni profitul după costuri

**Specificație de cercetare pentru Kraken Futures · 7 decembrie 2026**  
Bare de 1 oră · decizii LONG și SHORT · evaluare la nivel de cont · Python / Windows / SQLite

## A. Cinci priorități în zece rânduri

1. **Reconstruiește costul fiecărei poziții.** La spreaduri de 5–40 pb, pragul brut de rentabilitate este deja 21–56 pb dus-întors, înainte de funding.
2. Testează dacă scorul ordonează oportunitățile după bani câștigați la cotații executabile. Acesta este primul rezultat care poate justifica menținerea frecvenței.
3. **Izolează selecția relativă.** Dintre observațiile tale, aceasta are cel mai bun motiv pentru un test nou. Câștigul relativ raportat este mai mare în episodul de scădere.
4. Folosește aceleași intrări într-un experiment cu patru celule, hedge BTC activ/inactiv și ieșire actuală/24 h. Ambele s-au schimbat în rezultatul de +30,5%.
5. **Învață separat trendul comun și diferențele dintre monede.** Un clasament bun poate aduce bani chiar dacă prognoza pe BTC are precizie modestă.
6. Lasă regimul să controleze expunerea comună și combinația trend/reversie. Starea trebuie calculată din ce știai la acea oră.
7. **Adaugă poziționare și flux observabil.** Baza, fundingul, modificarea interesului deschis și tranzacțiile agresive pot distinge două scăderi de preț care arată identic în OHLC.
8. Testează separat SHORT-ul după un salt eșuat, o cascadă de lichidări și o știre negativă. Compară fiecare grup cu ore și active similare.
9. **Îngheață protocolul de validare și numără încercările.** Evaluează P&L zilnic al întregului portofoliu, cu zilele fără tranzacții și dependența temporală incluse.
10. Păstrează cele 90 de zile și 620 de tranzacții ca minime reale. Un interval de încredere încă larg înseamnă că avantajul rămâne nedemonstrat.

**Verdict la data raportului.** Toate vocile au Sharpe net negativ, iar DSR maxim raportat este 7%, față de obiectivul de 95%. Aș păstra aplicația în simulare. Observațiile și rezultatele pe cele două perioade provin din descrierea ta. Istoricul ordinelor, SQLite, versiunile modelelor și extrasele de funding nu au fost furnizate pentru reproducere. Formulele, grilele și pragurile de cercetare care urmează sunt propuneri de preregistrat, nu performanțe măsurate.

**Cum se folosește documentul.** Înaintea fișelor B se află convențiile de cost și protocolul testului de o zi. C descrie implementarea, radarul și controlul statistic, D conține exact zece experimente live în simulare, iar E identifică sursele.

---

## Diagnosticul celor două episoade

| Observația raportată | Interpretare și test care o poate infirma |
|---|---|
| AUC 0,520–0,535, Sharpe net negativ pentru fiecare voce | O pereche pozitivă/negativă este ordonată corect puțin peste hazard. AUC nu măsoară mărimea mișcării sau costul. Sortează pe decile orare și raportează P&L executabil pentru ambele direcții, cu costuri și mărimi identice. |
| Iulie–septembrie −8,6%, septembrie–decembrie +12% | Două episoade cu durate și lichidități diferite. Calculează expunerea semnată înainte de fiecare oră și grupează orele după regimul calculat atunci. Separă direcția recomandată, ordinele și pozițiile efective. |
| Alfa declarată +1,30%/tranzacție cu t=6,35, respectiv +0,46% cu t=0,95 | Cere numărătorul, numitorul și beta disponibilă la intrare. Dacă BTC cade 10% și o monedă cade 8%, longul are +2 puncte relative la beta 1 și pierde 8% înainte de costuri. Estimează din nou incertitudinea pe zile, cu întregul portofoliu. |
| Acoperit și ținut 24 h, −9,0% / +30,5%, DD 3,4% în al doilea episod | Există o pierdere chiar și cu hedge. Un randament final de −9% față de capitalul inițial implică un DD de cel puțin 9% pentru acel episod dacă pornește de la capital integral. Reconstituie traseul continuu și interacțiunea hedge × ieșire. |
| Maxime de semnal 0,15–0,24 vs prag 0,35 | Verifică dacă sunt probabilități, diferențe de probabilități, randamente sau sume ponderate cu voci absente. La ieșire loghează scor, definiție, versiune, acoperire și decilă. Un prag pe scara veche poate bloca ordine bune sau respinge corect ordine pierzătoare. |

**Unitatea de control.** Publică P&L/tranzacție în pb din noțional, P&L/zi în USD și în % din capital, rulaj, capital mediu brut și net, beta, cost pe fiecare picior și identificatorul aceluiași pariu economic. O poziție long de 1.000 USD care câștigă 1% adaugă aproximativ 0,10% într-un cont de 10.000 USD. Pentru tranșe și hedge agregat reconciliază P&L total, apoi alocă pro rata în scop analitic.

**De verificat astăzi.** Distribuția semnului LONG/SHORT înainte și după agregare, cotația inițială și finală, semnul fundingului la short, distanța stopului în USD vs procente, scalele RSI/z/probabilitate, ordinea temporală a stopului și trailing-ului, maparea instrumentului cu activul suport, conversia ms/µs și activele dispărute. Rejocarea acelorași date trunchiate la ora t trebuie să producă exact decizia salvată la t.

---

## Cum verifici dacă există alfa la frecvența cerută

**Descompune exact profitul din fiecare oră.** La începutul orei t, salvează w_i,t și β_i,t calculate numai din trecut; r_i și r_B sunt randamente aritmetice pentru ora următoare. Fără tranzacții intrabar, contribuția brută a activului este w_i,t·r_i. Componenta comună este w_i,t·β_i,t·r_B, componenta de selecție este w_i,t·(r_i−β_i,t·r_B). Cu mai mulți factori folosește produsul βᵀr_F. Cele două contribuții trebuie să însumeze profitul brut marcat la mid pentru același inventar. La fill intrabar împarte ora la schimbarea poziției, iar pentru costul de execuție folosește mid-ul contemporan. P&L factor + selecție + funding − comisioane − cost execuție + ajustări evaluate separat trebuie să reconcilieze modificarea equity în USD. Hedge-ul poate fi prezentat ca linie distinctă sau în descompunerea pe factori, o singură dată. Costul este deosebit de important când închizi simultan multe poziții.

**Două sensuri ale cuvântului „alfa”.** Reziduul calculat cu o beta înghețată măsoară selecția realizată. Pentru o verificare suplimentară regresează randamentul zilnic net al portofoliului pe randamentele zilnice ale factorilor aplicabili: R_p,d=a+b₁R_BTC,d+b₂R_QQQ,d+ε_d, cu intercept și erori HAC; pentru un coș exclusiv crypto începe cu BTC și adaugă ETH rezidualizat doar ca sensibilitate. QQQ nu are sesiune cash în weekend; folosește regresii separate pe calendarul comun sau un factor lichid și tranzacționabil documentat. Nu completa cu randament zero un feed indisponibil. Publică interceptul în pb/zi, beta, erori și număr de zile. Într-un portofoliu cu beta variabilă, regresia simplă este numai un control al atribuirii dinamice.

**Frontiera frecvență–avantaj.** Pentru fiecare prag ori K fix preregistrat, raportează: candidați eligibili/oră, semnale, poziții finanțabile, ordine, fills, episoade închise, P&L/zi, P&L/episod, net LONG și SHORT și costul marginal al ultimelor poziții intrate. Pornește cu K=1,2,3 perechi la fiecare din cele patru rebalansări zilnice. Aceste grile sunt diagnostice înregistrate. 620 episoade în 90 zile se calculează pe realizări. Dacă numai una dintre cozi e profitabilă, spune explicit care; un hedge short cu contribuție la protecție nu demonstrează că selecția de shorturi are expectanță proprie pozitivă.

**Un reper empiric în pb.** Wu și Pinsky, pe sesiuni BTC/ETH de 12 h construite din prețuri Kraken 2016–2025, estimează prin extrapolare că avantajul față de buy-and-hold s-ar consuma la aproximativ 2,1 pb pe sens pe BTC și 5,6 pb pe ETH. Diferențele pereche din eșantion nu sunt semnificative; câștigătorul ales pentru BTC în prima perioadă pierde în holdout înainte de costuri. Tariful tău taker singur este 5 pb pe sens, iar slippage-ul estimat încă 3 pb. Aceste rezultate fixează scara unui efect publicat și explică de ce un tipar măsurabil poate fi inutil economic pentru aplicație [44].

---

## Convenții de preț, funding și cost

**1 pb = 0,01% = 0,0001 din noțional.** M=(ask+bid)/2. Spreadul cotat integral S=10.000(ask−bid)/M. Pentru un dus-întors taker raportat la mid, costul aproximativ în pb este c=f_in+f_out+u_in+u_out+(S_in+S_out)/2. În ipotezele tale f=5 pb/sens și u=3 pb/sens. Pentru spread stabil de 5, 20 și 40 pb, c=21, 36 și 56 pb. Un salt al spreadului de la 5 la intrare la 40 la ieșire dă 38,5 pb. Impactul de mărime și gaps pot ridica aceste valori. Arhivează tariful pe instrument, dată și nivel de volum [1–3].

**Contabilitate executabilă.** d=+1 LONG sau −1 SHORT, q>0 contracte, m unități de bază/contract. P&L_USD = d·q·m·(P_out−P_in) − q·m·(f_in·P_in+f_out·P_out) + funding_cash − alte taxe, aici f în fracții. Pentru execuții multiple folosește fluxurile reale și cantitatea deschisă în fiecare interval. La long plătești ask la intrare și primești bid la ieșire, la short invers. Dacă prețurile de fill includ spread și impact, scazi doar comisioanele și alte costuri neincluse. Fiecare fill de hedge are propriul preț și comision. Marja blocată și noționalul sunt două mărimi diferite.

**Funding Kraken.** Pentru contractele liniare care urmează specificația SEE, rata perioadei următoare este stabilită din ora precedentă, acumularea este continuă în perioada deținerii și decontarea are loc orar sau la modificarea poziției. La rată pozitivă, long plătește, short primește. Cu rată absolută în moneda de cotare pe unitate de bază pe oră, fluxul este −d·q·m·Σ(rate_abs,j·fracție_oră_j), după verificarea unității instrumentului. Cu rată relativă, aplică valoarea de referință din specificație pentru a o transforma în rată absolută. API expune atât fundingRate, cât și relativeFundingRate. Test unitar pentru 1.000 USD noțional constant, +1 pb/oră, 15 minute: −0,025 USD long și +0,025 USD short. Următoarele rate necunoscute se prognozează, cele realizate intră doar în etichetă și contabilitate [1,4].

**Pragul economic.** Pentru câștig brut mediu G, pierdere brută medie L, cost c și funding mediu semnat F, toate în pb, E_net=pG−(1−p)L−c+F. Pragul p*=(L+c−F)/(G+L). Dacă G=L=100 pb, c=21 sau 56 pb și F=0, ai nevoie de 60,5% sau 78% tranzacții câștigătoare brute. Exemplul este ilustrativ. Un model cu puține tranzacții câștigătoare poate fi profitabil dacă distribuția câștigurilor o compensează. Verifică și contribuția primelor cinci zile.

**Stres 2×.** Păstrează traiectoria mid, dublează fiecare componentă pozitivă de fee, spread și slippage o singură dată. Cu fill-uri istorice reconstruiește diferența față de mid și aplică numai costul suplimentar. Păstrează fundingul realizat în testul de bază și testează separat o deteriorare a fundingului. Cu hedge, repetă pentru ambele picioare.

---

## Protocol comun pentru fiecare fișă B

**Ce înseamnă „într-o zi”.** Este timpul de calcul și inspecție pe datele disponibile. O zi de analiză poate elimina o idee. O zi de colectare a unei surse noi poate valida schema și măsurarea întârzierii. Pentru o serie care nu există, verdictul istoric este „nemăsurabil”. Fiecare rezultat rămâne exploratoriu până la testul prospectiv.

**Alegerea momentelor.** Folosește UTC, bare [t−1h,t), moment decizie după închiderea barei și recepția ultimului input. Fill la prima cotație executabilă după decizie + latență, în ordinea mesajelor, cu dimensiunea disponibilă. Pentru comparabilitate, scenarii de latență 1 s și 5 s; calibrare ulterioară din jurnal. Cu numai OHLCV orar, următorul open plus model de cost este un proxy orientativ. Un open cu aceeași ștampilă poate preceda calculul. Dacă există numai instantanee orare, publică sensibilitatea la întârzierea completă de o bară și marchează ce nu poți verifica. Nicio tranzacție reală inferată din mark, indice, lumânare fără volum sau simplă atingere a unei limite.

**Notație.** r_i(k)=ln(M_i,t/M_i,t−k), în fracții; randamentele de P&L pe contractul liniar sunt aritmetice. σ_i este deviația standard a randamentelor orare pe ultimele 168 h complete, cu minimum 120; pentru factori folosește bare aliniate. z_W(x)=(x−mediana trecută)/(1,4826·MAD trecut+ε), ε=10⁻⁸ în unitatea seriei. Ferestrele de referință se termină la t−1. Limitează z la [−5,5]. Lipsa variației produce valoare indisponibilă. pct_t este rangul percentilă între simbolurile eligibile la t în aceeași clasă; folosește rang mediu la egalitate.

**Testul comparabil T.** Reconstruiește universul existent în fiecare oră. Prima fereastră 60 zile de fit, 14 de calibrare, următoarele 14 test; avansezi câte 14. Aplică purjarea descrisă în C. Raportează fiecare fereastră și cele două episoade indicate. Când seria scurtă permite o singură fereastră, etichetează exploratoriu. Benchmarkurile sunt modelul curent înghețat, scor simplu de preț și un control aleator cu aceeași oră, direcție, clasă de lichiditate, buget de risc și număr de intrări. Pentru teste de selecție, aceleași K intrări executabile, la cel mult ±5% rulaj și expunere brută medie; dacă potrivirea e imposibilă, publică diferența.

**Criteriul T pentru încă o rundă de cercetare.** Calculează diferența de P&L net zilnic la aceeași expunere, pozitivă în medie și în cel puțin două treimi din ferestrele disponibile, cu net total propriu pozitiv și fără a înrăutăți DD peste 7%. Raportează și intervalul bootstrap de 95%, rezultatul la cost dublu, numărul de episoade și ambele direcții separat. Dacă ai mai puțin de trei ferestre, arată numai diagnostic. Cerința de ≥620 și validarea statistică finală se aplică strategiei de portofoliu, nu fiecărui tip rar de știre. În testele pereche resamplează aceleași zile cu toate simbolurile și modelele împreună. Pragurile și intervalele din fișe definesc ipoteze alternative înregistrate; nu se caută produsul cartezian al tuturor parametrilor.

---

## B01. Execuție și cost condiționat de lichiditate

**Nume**  
Execuție și cost condiționat de lichiditate

**Probleme rezolvate**  
2, 5, 6, 9, 10.

**Dovada și gradul de încredere**  
Ridicat pentru mecanica bid/ask, comisioane și adâncime [1,2,5,12]. Nesigur pentru economia realizabilă local.

**Formula sau regula și parametrii**  
Pentru cantitatea Q, calculează VWAP consumând nivelurile disponibile până la Q. Costul unui sens în pb este 10.000·d_ordin·(VWAP/M−1)+fee_pb. Cu numai instantanee, estimează separat costul intrării și percentila 75 a costului ieșirii în grupul clasă × oră × quintilă spread, ultimele 28 zile (14–56). Micșorează grupurile rare către mediana clasei cu n/(n+30).

**Date necesare și sursa gratuită**  
Kraken instruments, tickers, orderbook, WebSocket book și trade [5,6]. Depozitul existent de spread; adâncimea și secvențele se colectează prospectiv.

**Cum se evită informațiile din viitor**  
Îngheață cotația la decizie, folosește carnetul de după latență pentru fill. Deduplică mesajele și reconstruiește snapshot după gol de secvență. Nicio extrapolare a prețului dincolo de profunzimea observată.

**Mărimea realistă a efectului net la 1–24 h**  
O reducere de spread integral de la 40 la 5 pb economisește 35 pb pe rundă la același slippage. Este diferență aritmetică de cost; alfa înlocuitorului poate fi diferită.

**Regim favorabil și regim nefavorabil**  
Aplicabil în toate regimurile. În stres, adâncimea dispare și percentila istorică poate subestima costul.

**LONG / SHORT**  
Ambele, inclusiv închiderea și hedge-ul.

**Test pe datele tale în mai puțin de o zi**  
Reevaluează aceleași ordine cu cost constant, cost pe simbol/oră și cost dublu. Criteriu tehnic: reconciliere la cel mult un cent per fill după rotunjirea documentată, pentru cazuri cu execuții cunoscute; pentru ipoteza de selecție aplică T, schimbând numai clasamentul după cost.

**Riscuri și capcane**  
Zero volum poate fi unitate greșită sau lipsă de trades. Separă cotație executabilă, piață de referință și piață suspendată. Un bid singur la o oră nu dovedește lichiditatea următoarei ieșiri.

---

## B02. Selecție relativă și portofoliu beta-neutru

**Nume**  
Selecție relativă și portofoliu beta-neutru

**Probleme rezolvate**  
1, 2, 6, 7.

**Dovada și gradul de încredere**  
Mediu pentru factori comuni crypto, Liu, Tsyvinski și Wu [8]. Nesigur pentru performanța la 6 h. Cele două episoade locale justifică testul.

**Formula sau regula și parametrii**  
Cu 336 h trecute (168–672), beta_i=Cov(r_i,r_BTC)/Var(r_BTC), min. 168 observații, contracție 25% către 1 pentru altcoins. e_i,t=r_i,t−beta_i,t−1·r_BTC,t. Prezice Σe viitor pe 6 h. La fiecare 6 h (3–12), cumpără cele trei instrumente cu rangul cel mai mare și vinde cele trei cu rangul cel mai mic (interval de test 2–6 per sens); ponderi inițiale ~1/σ, normalizate egal ca noțional total pe cele două sensuri. Corectează beta conform C.

**Date necesare și sursa gratuită**  
OHLCV și cotații Kraken Futures pe instrument și BTC, contractSpecs, funding, costul hedge-ului [1,4,5].

**Cum se evită informațiile din viitor**  
Toate beta și rangurile sunt calculate din universul disponibil atunci. Îngheață beta la decizie pentru etichetă și atribuire pe intervalul ales.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. +1,30% raportat nu este o estimare prospectivă. P&L rezidual se poate evapora când adaugi hedge, costuri, corelația și capacitatea.

**Regim favorabil și regim nefavorabil**  
Util dacă dispersia între monede persistă. Fragil când toate prețurile se mișcă împreună sau beta se schimbă brusc.

**LONG / SHORT**  
Ambele simultan; contribuțiile fiecărei părți publicate separat.

**Test pe datele tale în mai puțin de o zi**  
T pe rang rezidual vs rang de randament brut. Măsoară IC Spearman pe oră, rezultat long/short, beta ex ante și realizată, expunere, cost. Succes exploratoriu dacă îndeplinește T și |beta ex ante|≤0,10 pe cel puțin 95% din orele investite.

**Riscuri și capcane**  
Neutralitatea în dolari nu anulează automat beta sau factorul de lichiditate. Active sectoriale, stablecoins, metal și xStocks au alte benchmarkuri.

---

## B03. Regim observabil și control al direcției comune

**Nume**  
Regim observabil și control al direcției comune

**Probleme rezolvate**  
1, 5, 6, 7.

**Dovada și gradul de încredere**  
Mediu pentru dependența intraday de lichiditate, salturi și regim [10,14]. Scăzut pentru pragurile propuse.

**Formula sau regula și parametrii**  
T_B=r_BTC(72)/(σ_B·√72), B=proporția monedelor crypto lichide cu M>EMA72. Bull dacă T_B>1 și B>0,60; bear dacă T_B<−1 și B<0,40; altfel mixt. Stres dacă volatilitatea BTC pe 24 h sau spreadul median al universului trece de percentila 90 din 60 zile anterioare. Intră/ieși după două bare consecutive; stresul se activează imediat. Compară ferestre 48,72,120 h; pentru filtrul principal păstrează 72.

**Date necesare și sursa gratuită**  
Cotații și OHLCV Kraken, univers istoric; lichiditate definită prin volum noțional median anterior [5].

**Cum se evită informațiile din viitor**  
Praguri istorice disponibile la t, percentile doar din trecut. Un GMM alternativ folosește doar transformarea ajustată în trecut și starea filtrată. Fără netezire bidirecțională sau redenumirea regimurilor după P&L.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur în pb. Rezultatul căutat este reducerea pierderilor comune; testează dacă avantajul de selecție supraviețuiește.

**Regim favorabil și regim nefavorabil**  
Tendințe difuze de mai multe ore, dificil la întoarceri violente și intervale agitate.

**LONG / SHORT**  
Ambele. Ca bază fixează beta țintă zero în toate regimurile. Test separat pentru buget direcțional doar când acesta are avantaj propriu.

**Test pe datele tale în mai puțin de o zi**  
Calculează pentru fiecare regim frecvența LONG, beta efectivă, P&L rezidual și de factor. Compară regula simplă, GMM și lipsa filtrului la același buget. Reușită dacă îndeplinește T și reduce pierderea contribuției de factor în regimul cel mai slab.

**Riscuri și capcane**  
Nu calibra după data de 6 septembrie. Page-Hinkley poate detecta schimbarea unei medii cu întârziere; o alarmă nu indică semnul următoarei ore.

---

## B04. Momentum rezidual în secțiune transversală

**Nume**  
Momentum rezidual în secțiune transversală

**Probleme rezolvate**  
1, 2, 6, 8.

**Dovada și gradul de încredere**  
Mediu pentru momentum crypto la alte frecvențe și diferențe de lichiditate [8,9]; mediu pentru existența unor tipare intraday [10]; scăzut pentru parametrii noi.

**Formula sau regula și parametrii**  
x_i=Σ(e_i,t−j, j=1..24)/(σ_e,i·√24). Omite ultima oră pentru a reduce influența reculului bid/ask. Compară 12,24,48 h și skip 0 sau 1, câte o modificare odată. Rang între altcoins eligibile; rebalansare la 6 h, clasament în ambele sensuri.

**Date necesare și sursa gratuită**  
Prețuri mid Kraken sau trade OHLC ca proxy cu sensibilitate; BTC pentru reziduu [5].

**Cum se evită informațiile din viitor**  
Fiecare reziduu folosește beta cunoscută la începutul barei. Winsorizarea și lichiditatea folosesc doar universul contemporan.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Studiile de frecvență zilnică/săptămânală nu furnizează pb executabili pe perpetue Kraken.

**Regim favorabil și regim nefavorabil**  
Dispersie persistentă, participare spot și spread stabil. Semnal vulnerabil la reveniri rapide și rotații de lideri.

**LONG / SHORT**  
LONG câștigători relativi, SHORT perdanți relativi.

**Test pe datele tale în mai puțin de o zi**  
T versus momentum brut și rang aleator. Construiește decile orare și curba brut/fee/spread/funding. Acceptă la cercetare dacă îndeplinește T și diferența de decile extreme are semnul corect în majoritatea ferestrelor.

**Riscuri și capcane**  
Rulaj mare la granița rangurilor. Efectul poate reflecta exclusiv monede mici și imposibil de executat.

---

## B05. Reversie după șoc idiosincratic

**Nume**  
Reversie după șoc idiosincratic

**Probleme rezolvate**  
1, 2, 3, 7.

**Dovada și gradul de încredere**  
Mediu. Zaremba și colab. găsesc efecte zilnice care depind de lichiditate; Wen și colab. documentează și reversie intraday [9,10].

**Formula sau regula și parametrii**  
u=Σe_ultimele_3h/(σ_e·√3). x=−u când |u|≥1,5, spreadul curent este sub percentila proprie 75 din 28 zile, iar regimul nu e stres; altfel x=0. Praguri de control 1,0/2,0; orizont 3/6 h. Scorul rămâne relativ în interiorul clasei.

**Date necesare și sursa gratuită**  
Kraken OHLCV, bid/ask, BTC [5].

**Cum se evită informațiile din viitor**  
Mișcare măsurată pe bare închise; condiția de lichiditate este observată la intrare. Nu presupune că știrea explicativă găsită ulterior era cunoscută.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Bounce-ul între ultimul bid și ultimul ask poate produce efect brut fictiv; testul mid-to-mid și cel executabil sunt ambele necesare.

**Regim favorabil și regim nefavorabil**  
Șoc izolat în piață laterală, spread care se normalizează. Risc în repricing fundamental și în lichidări persistente.

**LONG / SHORT**  
Ambele. Evaluează separat reversia unui salt pozitiv pentru SHORT.

**Test pe datele tale în mai puțin de o zi**  
T încrucișat pe treimi de lichiditate; compară reversia reziduului cu reversia randamentului brut și menține aceleași ferestre de intrare. Cere T și rezultat pozitiv pe cotații executabile în grupurile tranzacționabile.

**Riscuri și capcane**  
Pe active fără mid istoric verdict provizoriu. RSI și randamentul inversat sunt adesea același factor.

---

## B06. Funding și bază spot–perpetuu

**Nume**  
Funding și bază spot–perpetuu

**Probleme rezolvate**  
2, 3, 6, 7.

**Dovada și gradul de încredere**  
Ridicat pentru semnul fluxului contractual [1,4]. Mediu pentru legătura carry–tensiuni de piață în BTC/ETH [11]. Scăzut pentru direcția unui short neacoperit la 6 h.

**Formula sau regula și parametrii**  
b=10.000·ln(M_perp/M_spot); f=10.000·relativeFundingRate în pb/oră. Calculează z_168(b), z_168(f) și Δb pe 3 h. Short candidat dacă z(f)>1,5, z(b)>1 și Δb<0. Long simetric. Estimează separat E(funding cash): prima rată deja stabilită plus ultimele rate cunoscute mediate EWMA, timp de înjumătățire 12 h (6–24).

**Date necesare și sursa gratuită**  
Kraken funding istoric, tickers cu index/mark și sursă spot contemporană, trades sau quotes spot [1,4,5,7]. Etichetează index și spot tranzacționabil distinct.

**Cum se evită informațiile din viitor**  
Folosește rata publicată și valabilă atunci; jurnalizează predicted vs current. Numai finanțarea efectiv încasată/plătită intră în rezultat. Aliniază spot și perp și elimină diferența USD/USDT.

**Mărimea realistă a efectului net la 1–24 h**  
La +1 pb/oră constant timp de 6 h, shortul primește aproximativ 6 pb. Numai ca exemplu, ar mai lipsi 15 pb pentru o rundă de 21 pb la preț neschimbat. Predicția de preț rămâne nesigură.

**Regim favorabil și regim nefavorabil**  
Primă excesivă care începe să se comprime. Fundingul poate rămâne pozitiv în raliuri lungi.

**LONG / SHORT**  
Ambele, cu interes pentru SHORT aglomerat. Cash-and-carry ar avea încă un picior și altă contabilitate.

**Test pe datele tale în mai puțin de o zi**  
T la extreme vs aceleași ore și beta, separă P&L preț/funding/fees. Compară funding singur, bază singură și interacțiune; cere T și că rezultatul net nu provine dintr-o singură oră extremă.

**Riscuri și capcane**  
Nu număra fundingul de două ori în E_net dacă ai antrenat pe etichetă deja netă. Mark premium și rata derivată din premium sunt corelate.

---

## B07. SHORT după salt eșuat și creșterea poziționării

**Nume**  
SHORT după salt eșuat și creșterea poziționării

**Probleme rezolvate**  
2, 3, 7.

**Dovada și gradul de încredere**  
Mediu pentru documentarea episoadelor de pump [19]. Scăzut pentru a anticipa reversia executabilă folosind OI.

**Formula sau regula și parametrii**  
La t−1 cere r(3)/(σ·√3)>2, z_168(log(1+volum_USD))>2 și Δlog(OI_bază,3h)>0. La t cere close_t<low_t−1, spread sub percentila 75 proprie; short la prima ofertă executabilă. Ieșire 6 h sau stopul comun. Prag salt 1,5–3; confirmarea rămâne fixă. OI_bază=contracte·multiplicator, consecvent pentru acel produs.

**Date necesare și sursa gratuită**  
OHLCV, snapshots Kraken de OI și bid/ask [5]; informațiile despre clasificarea pump-urilor [19] sunt context.

**Cum se evită informațiile din viitor**  
Volumul și OI trebuie să fie primite până la t−1. Timestamp de recepție pentru confirmare la t. Nu folosi maximul ulterior al saltului.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur; selecția ex post a vârfurilor supraestimează puternic efectul. Înregistrează pierderea de coadă a shortului.

**Regim favorabil și regim nefavorabil**  
Eșec de continuare, dispersie mare. Defavorabil în listări, squeeze sau anunț fundamental pozitiv.

**LONG / SHORT**  
SHORT; varianta inversată este ipoteză distinctă.

**Test pe datele tale în mai puțin de o zi**  
Construiește evenimente separate cu 24 h distanță pe simbol; compară cu același salt fără confirmare și cu salturi în instrumente comparabile. Aplică T, raportează N de episoade, short net și pierderea în cea mai rea oră.

**Riscuri și capcane**  
OI în USD poate crește mecanic odată cu prețul. Fiecare contract are long și short; OI singur nu identifică tabăra vulnerabilă.

---

## B08. Lichidări forțate și persistența fluxului

**Nume**  
Lichidări forțate și persistența fluxului

**Probleme rezolvate**  
1, 2, 3.

**Dovada și gradul de încredere**  
Ridicat pentru identificarea tranzacțiilor marcate de Kraken [6]. Scăzut pentru predictibilitatea direcției la o oră.

**Formula sau regula și parametrii**  
L_s=Σnoțional al trades cu type=liquidation și taker=sell în ultima oră /Σnoțional trades din oră. Un eveniment cere L_s peste P95 din 168 h anterioare și volum lichidat>0. Short de continuare dacă fluxul agresiv total rămâne negativ în ultimele 5 minute și mid rămâne sub VWAP-ul orei. Long de absorbție doar într-o variantă separată cu ambele condiții inversate. Ieșire 1 sau 3 h.

**Date necesare și sursa gratuită**  
WebSocket public Kraken Futures feed trade, câmpurile type, side, qty, price și time [6]. Echivalent pentru buy liquidations. Istoricul local de snapshots funding/OI nu conține aceste trade-uri.

**Cum se evită informațiile din viitor**  
Agregă numai mesajele recepționate; după reconectare, marchează ferestrele incomplete. Verifică semantica side pe piață; etichetează drept vânzări forțate agresive, fără a reconstrui conturi.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. La orizont scurt, 21–56 pb și slippage de stres pot absorbi complet efectul.

**Regim favorabil și regim nefavorabil**  
Continuare în dezechilibru persistent; absorbție când cumpărătorii reapar. Aceeași lumânare OHLC poate reprezenta oricare.

**LONG / SHORT**  
SHORT la cascadă confirmată; LONG la absorbție confirmată sau în analogul buy.

**Test pe datele tale în mai puțin de o zi**  
Pe ticks istorice, evenimente vs ore comparabile după volatilitate și spread; cost la momentul evenimentului, T și intervale pe episoade. Dacă lipsesc ticks, verifică în prima zi integritatea și primele agregări; rezultatul economic rămâne nemăsurabil.

**Riscuri și capcane**  
Actualizările feed-ului în stres și impactul ordinului sunt critice; raportul devine instabil la volum mic. O cădere de OI nu dovedește lichidare.

---

## B09. Carnetul de ordine pentru execuție și risc de selecție adversă

**Nume**  
Carnetul de ordine pentru execuție și risc de selecție adversă

**Probleme rezolvate**  
2, 5, 7.

**Dovada și gradul de încredere**  
Ridicat pentru relația pe intervale scurte între evenimente din carnet și preț în acțiuni [12]. Scăzut pentru o prognoză de 6 h pe Kraken.

**Formula sau regula și parametrii**  
Din primele 5 niveluri, I=(ΣQ_bid−ΣQ_ask)/(ΣQ_bid+ΣQ_ask). Folosește mediană ponderată cu timpul pe ultimele 60 s (30–300). Microprice=(ask·Q_bid1+bid·Q_ask1)/(Q_bid1+Q_ask1). Pentru același semnal orar compară taker imediat cu așteptare cel mult 10 s dacă d·I<−0,2; la termen execută taker dacă rămâne eligibil. I este dezechilibru de stoc, distinct de OFI bazat pe evenimente.

**Date necesare și sursa gratuită**  
Kraken Futures WebSocket book și trade, snapshot + delta și ceas de recepție [5,6].

**Cum se evită informațiile din viitor**  
Decizia folosește carnetul integral reconstruit până la acel moment. În ambele brațe, execută după latență și taxează oportunitățile ratate.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Beneficiul primar este în pb de implementare la aceleași semnale. Lucrarea despre OFI măsoară inclusiv relații contemporane și nu dă un profit la șase ore.

**Regim favorabil și regim nefavorabil**  
Mai informativ pe cărți continue, adânci. Vulnerabil la retrageri de lichiditate și actualizări lipsă.

**LONG / SHORT**  
Ambele; semnul se inversează la vânzare.

**Test pe datele tale în mai puțin de o zi**  
Pe captură cu secvențe complete, replay pe aceleași ordine; comparație pereche implementation shortfall = d·(P_fill/M_decizie−1)·10.000 + fee_pb, plus pozițiile pierdute. Reține dacă economia medie>0 și P&L total crește la același număr. Doar colectare dacă ai instantanee orare.

**Riscuri și capcane**  
Nu deduce poziția în coadă din atingerea bid/ask. Calculează și markout la 1, 10, 60 s după fill pentru a detecta selecția adversă.

---

## B10. Flux agresiv de pe spot și participare independentă

**Nume**  
Flux agresiv de pe spot și participare independentă

**Probleme rezolvate**  
2, 3, 7.

**Dovada și gradul de încredere**  
Mediu pentru descoperirea prețului și fragmentare între venue-uri [14,42]. Scăzut pentru transferul spot extern → perpetuu Kraken la 6 h.

**Formula sau regula și parametrii**  
Din klines spot, A=(2V_taker_buy−V_total)/V_total, în aceeași unitate. x=EWMA(A, half-life 2 h)·min(3,max(0,z_168(log(1+V_USD)))). Condiționează scorul rezidual de alinierea semnului x; compară 1/2/4 h. Citește și diferența A_spot−A_perp dacă ambele sunt disponibile.

**Date necesare și sursa gratuită**  
Binance Public Data, spot klines sau aggTrades unde există perechi identice [7]. La aggTrades cu buyer-is-maker=true, agresorul este vânzător. P&L se execută pe Kraken.

**Cum se evită informațiile din viitor**  
Ultima bară spot trebuie să fie închisă și publicată. În live colectează feed-ul și timpul recepției; arhiva postată a doua zi nu justifică un fill istoric dacă nu exista și un flux live echivalent.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur în pb. Compară cu o voce care deja vede volum și randament pentru a izola informația incrementală.

**Regim favorabil și regim nefavorabil**  
Tranzacții cu participare spot și venue activ. Slab în depeg USD/USDT sau când fluxul se mută în altă parte.

**LONG / SHORT**  
Ambele; lipsa confirmării spot poate fi informativă pentru un short post-pump.

**Test pe datele tale în mai puțin de o zi**  
Importă 30–90 zile pe primele 10 perechi lichide și verifică agregatul A vs aggTrades pe o zi. Test T cu/fără A pe intersecția de date; când acoperirea OOS e prea scurtă, publică numai diagnosticul.

**Riscuri și capcane**  
Monede redenumite, contracte 1000TOKEN, perechi USD vs USDT, timestamps de granularitate schimbată și volum base vs quote.

---

## B11. Lead–lag cu lideri fixați și prețuri proaspete

**Nume**  
Lead–lag cu lideri fixați și prețuri proaspete

**Probleme rezolvate**  
1, 2, 7, 9.

**Dovada și gradul de încredere**  
Mediu pentru transmisie BTC→altcoins în date la minut, mai ales în active cu reacție lentă [13]. Scăzut pentru lag de 1–3 ore exploatabil după costuri.

**Formula sau regula și parametrii**  
Lideri BTC și ETH, ultimul ortogonalizat față de BTC cu beta trecută. Ridge pe features standardizate r_lider(t), r_lider(t−1), r_i(t), spread și vârstă quote. Țintă e_i(t,t+1h) sau 6 h în modele separate; ridge minimizează mean_square_error+λ·||b||² cu λ=0,1 (0,01–1). Compară cu același model fără lideri.

**Date necesare și sursa gratuită**  
OHLCV și mid sincron Kraken pe lider și urmăritor, jurnal de cotații [5]; literatura [13] are alt orizont.

**Cum se evită informațiile din viitor**  
Îmbinare as-of backward cu vârsta fiecărei cote. Elimină intervalele cu quote stale; compară și un decalaj artificial de încă o oră. Liderii nu se aleg după toate corelațiile pe setul complet.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur; apariția unui lag de o oră numai în prețul ultimei tranzacții a unui activ inactiv este motiv de respingere.

**Regim favorabil și regim nefavorabil**  
Piață fragmentată și urmărire lentă cu cotație executabilă. Slab pe active lichide cu arbitraj rapid.

**LONG / SHORT**  
Ambele.

**Test pe datele tale în mai puțin de o zi**  
T pe BTC/ETH fixați față de harta actuală; repetă pe miduri proaspete și pe active cu trades regulate. Succes exploratoriu dacă trece T și coeficienții păstrează semnul pe majoritatea ferestrelor.

**Riscuri și capcane**  
178·177·3=94.518 asocieri orientate pe fereastră înainte de alte variante. Corelațiile la lag ale prețurilor în nivel generează legături false; folosește randamente.

---

## B12. Sezonalitatea pentru spread, volum și buget de risc

**Nume**  
Sezonalitatea pentru spread, volum și buget de risc

**Probleme rezolvate**  
1, 2, 5.

**Dovada și gradul de încredere**  
Ridicat pentru periodicitatea volumului/volatilității BTC și ETH [14]. Scăzut pentru semnul randamentului pe oră sau weekend.

**Formula sau regula și parametrii**  
Modelează log(spread) și log(volum_USD+1) cu sin/cos(2πh/24), indicator weekend, sesiune US și contract. Mediane robuste pe slot UTC orar × weekend, 56 zile (28–84); contracție n/(n+20) spre mediana globală a simbolului. Deviația de la profil intră în cost și în regim.

**Date necesare și sursa gratuită**  
Snapshots și OHLCV Kraken, calendare de sesiuni cash pentru piețele de studiu [3,5,14].

**Cum se evită informațiile din viitor**  
Se folosește calendar cunoscut la t și observații precedente. Timestampurile pieței SUA se convertesc cu America/New_York, inclusiv ora de vară și închideri timpurii.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur ca alfa. În cont se măsoară economia reală de execuție și eroarea prognozei de cost.

**Regim favorabil și regim nefavorabil**  
Calendar relativ stabil; efectele se pot modifica la schimbări de lichiditate sau program de funding.

**LONG / SHORT**  
Ambele, ca input de cost/risc.

**Test pe datele tale în mai puțin de o zi**  
Compară MAE pentru predicția spreadului din următoarea oră față de mediana globală și ultimul spread; acceptare tehnică dacă MAE scade în ≥2/3 ferestre. Pentru eligibilitatea economică aplică T la aceeași frecvență.

**Riscuri și capcane**  
O celulă oră × zi are puține repetiții în șase luni. Calendarul nu primește automat vot direcțional și nu justifică eliminarea weekendului.

---

## B13. xStocks în raport cu sesiunea cash și factorul Nasdaq

**Nume**  
xStocks în raport cu sesiunea cash și factorul Nasdaq

**Probleme rezolvate**  
1, 2, 6, 8.

**Dovada și gradul de încredere**  
Ridicat pentru sezonalități observate în acțiuni cash americane [15,16]. Scăzut pentru transfer la xStocks perpetue Kraken.

**Formula sau regula și parametrii**  
Testează mai întâi SPY: randamentul primei jumătăți de oră definit close_10:00/close_cash_precedent−1 (include noaptea, conform [15]) ca predictor al ultimei jumătăți de oră 15:30–16:00 New York. Compară cu open_09:30→10:00 separat. Pentru bare strict orare testează separat prima/ultima oră întreagă de sesiune, cu P&L pe perp. Pentru NVDA/TSLA: e_i=r_i−beta_QQQ·r_QQQ; 20 sesiuni de beta (10–40), fit intraday pe intervale comune. COIN poate avea și beta BTC.

**Date necesare și sursa gratuită**  
Alpaca IEX gratuit cu cont, bars 1Min, alimentare IEX, SEC/EDGAR pentru filings [22,33]; Yahoo orar cu ore de publicare documentate ca alternativă. Bid/ask și produs Kraken efectiv pentru execuție [3,5].

**Cum se evită informațiile din viitor**  
Bara 09:30–10:00 există după 10:00, iar 15:30 este decizie nouă. Ajustează ziua scurtă, spliturile și datele ex-dividend cu informația disponibilă atunci. Când cash e închis, marchează vechimea; o valoare veche nu este observație nouă.

**Mărimea realistă a efectului net la 1–24 h**  
Lucrarea arată predictibilitate pe ETF, nu oferă pb net pe NVDAx. Nesigur inclusiv la spread mic. IEX este o singură bursă.

**Regim favorabil și regim nefavorabil**  
Teste distincte regular, pre/post, noapte și weekend; modele cash se aplică numai în sesiunea pentru care au date.

**LONG / SHORT**  
Ambele în principiu; teste separate pe sens, inclusiv după știri.

**Test pe datele tale în mai puțin de o zi**  
Pe 30–60 sesiuni, compară precizia și randamentul brut pe SPY, apoi net pe perp și vs un control cu aceleași ore și beta. Cu puține sesiuni publică intervalul și eticheta exploratorie; test complet după T.

**Riscuri și capcane**  
Confuzie între activ suport, token spot și contract. În weekend prețul de referință, spreadul și riscul de gap diferă. Verifică specificația și eligibilitatea instrumentului la data respectivă.

---

## B14. Știri pe entitate cu modele locale și deduplicare

**Nume**  
Știri pe entitate cu modele locale și deduplicare

**Probleme rezolvate**  
2, 3, 4, 7.

**Dovada și gradul de încredere**  
Ridicat pentru clasificarea tonului în domeniul de antrenare FinBERT/CryptoBERT; nesigur pentru P&L [20,21,23]. CryptoBERT a folosit postări sociale, FinBERT texte financiare.

**Formula sau regula și parametrii**  
Extrage companii, protocoale și simboluri prin alias + context. Potrivire explicită fără ambiguitate w=1, sector w=0,25 doar pentru voce sectorială, macro global într-un singur factor. Pentru eveniment j: s_j=P(pozitiv)−P(negativ) din id2label. La t, X_i=Σ w_ij s_j·2^(−vârsta_j/6h), maximum o contribuție per poveste și sursă originară, timp de înjumătățire 3/6/12 h. Include separat număr, vârstă și dezacord. Deduplică URL canonic sau Jaccard ≥0,85 pe seturile de cuvinte ale titlurilor, aceeași entitate în ultimele 24 h. Testează manual articolele republicate și actualizările materiale.

**Date necesare și sursa gratuită**  
RSS existente, GDELT DOC 2.0, EDGAR [22,23]. Windows CPU cu Transformers în mod eval, batch 8, max_length=128 și cache după hash/revizie; ONNX INT8 dinamic verificat contra FP32 [34]. Model card CryptoBERT indică MIT; ProsusAI/finbert indică CC BY-NC-SA 4.0 pentru greutăți. Pentru utilizarea comercială alege o versiune cu drepturi adecvate sau clasificator propriu cu date autorizate [20,21].

**Cum se evită informațiile din viitor**  
t0=prima recepție demonstrabilă + durata procesării; păstrează published_at, first_seen, fetched_at și model_ready_at. Istoricul GDELT fără dovada recepției locale este proxy; aplică lag suplimentar 15/60 min și validează prospectiv. Versiunile corectate sunt evenimente noi.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Cele ≈1.100 titluri în 90 zile înseamnă ≈12,2/zi înainte de deduplicare. Numărul de evenimente independente/activ poate fi foarte mic.

**Regim favorabil și regim nefavorabil**  
Mai plauzibil la evenimente specifice, neașteptate și corect atribuite. Slab la recapitulări, titluri clickbait și articole despre o mișcare deja produsă.

**LONG / SHORT**  
Ambele. Asocierea unei știri cu o piață nu stabilește automat sensul impactului.

**Test pe datele tale în mai puțin de o zi**  
Adnotează orb 150 titluri stratificate pe sursă/ambiguizare, cu entitate, categorie și polaritate țintă. Prag intern: precizie entitate ≥90%, raportează recall; compară macro-F1 cu lexiconul pe aceleași titluri. Aplică apoi T economic cu/fără știri pe aceleași ore.

**Riscuri și capcane**  
ONE, GAS, LINK, COIN și nume de persoane produc false matches. O știre bună pentru bursă poate fi rea pentru tokenul concurent. Lipsa știrii și sentimentul neutru sunt stări distincte.

---

## B15. Reacția anormală la eveniment și surpriza față de istoric

**Nume**  
Reacția anormală la eveniment și surpriza față de istoric

**Probleme rezolvate**  
2, 3, 4, 9.

**Dovada și gradul de încredere**  
Ridicat pentru metodologia event study, MacKinlay [24]. Scăzut pentru utilizarea reacției trecute ca predictor al următoarelor ore.

**Formula sau regula și parametrii**  
La t0 salvează categoria și piața. Estimează beta până la t0−1. CAR(a,b)=Σ(r_i−beta·r_factor) pe intervalul (a,b]. După prima oră, trăsături: s_j, CAR(0,1h), interacțiunea s_j·CAR(0,1h), ton și vârstă. Țintă disjunctă CAR(1h,7h) sau P&L executabil 6 h de la decizie. Media istorică pe categorie = (n·media_cat+20·media_clasă)/(n+20); n include numai reacții maturate; contracție 10–50.

**Date necesare și sursa gratuită**  
Evenimente B14 cu ceas first_seen, prețuri Kraken, BTC sau QQQ contemporan, anunțuri primare și EDGAR [5,22–24].

**Cum se evită informațiile din viitor**  
Modelele istorice folosesc numai evenimente închise înainte de fit. Nu folosi reacția primei ore pentru tranzacție la momentul publicării. Fiecare poveste comună este un cluster.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Un CAR semnificativ în prima oră și o intrare după acea oră pot coexista cu profit viitor zero.

**Regim favorabil și regim nefavorabil**  
Mai plauzibil la surprize materiale cu reacție persistentă; puțin credibil la titluri întârziate sau șoc de piață fără legătură cu entitatea.

**LONG / SHORT**  
Ambele. Tipuri inițiale: incident de securitate, reglementare, listare/delistare, rezultate și ghidaj, alte știri.

**Test pe datele tale în mai puțin de o zi**  
Construiește controale cu aceeași piață, oră/sesiune, regim și quintilă vol, fără eveniment în fereastră. Publică curbele −6/+24 h, reacție pre-eveniment, apoi T pentru intervalul tranzacționabil și bootstrap pe poveste/zi. Sub 30 episoade per categorie: descriptiv.

**Riscuri și capcane**  
O oră de confirmare pierde o parte din mișcare. Știrile grupate după rezultat sau ștergerea evenimentelor fără reacție generează bias.

---

## B16. Listări și deblocări de tokeni ca evenimente SHORT

**Nume**  
Listări și deblocări de tokeni ca evenimente SHORT

**Probleme rezolvate**  
2, 3, 4, 10.

**Dovada și gradul de încredere**  
Scăzut. Există calendare și surse primare pentru anumite proiecte; nesigur pentru un efect net general la 1–24 h. Calendarul public și API-ul complet pot avea regimuri de acces diferite [41].

**Formula sau regula și parametrii**  
Unlock: U=cantitate deblocată/ofertă circulantă cunoscută la anunț, prag 1% (0,5–2%). Marchează ferestrele [−24,0) și [0,+24) față de execuția programată. Candidat short post-eveniment dacă e_1h<−σ_e și spread<P75. Listare: tratează distinct prima listare spot, prima listare perp și listarea pe alt exchange; abia după 6 h tranzacționabile, testează short după breakout eșuat B07, folosind istoric extern existent sau marcând lipsa ferestrei.

**Date necesare și sursa gratuită**  
Anunțuri de bursă/proiect cu prima versiune arhivată, documentație publică de vesting și contract on-chain când e identificabil. Calendar public pentru identificare [41]. O arhivă gratuită completă, point-in-time, pentru toate cele 178 piețe este de verificat.

**Cum se evită informațiile din viitor**  
Distinge momentul publicării programului, modificarea acestuia și transferul efectiv. Păstrează snapshot de ofertă circulantă. Nu folosi retrospectiv calendarul actual sau un preț anterior listării perp.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Deblocarea poate fi anticipată, amânată ori poate să nu genereze vânzări. 1% supply nu înseamnă 1% scădere.

**Regim favorabil și regim nefavorabil**  
Mai plauzibil după surpriză și confirmare cu piață lichidă. Short foarte vulnerabil la listări cu float mic și squeeze.

**LONG / SHORT**  
Prioritar SHORT; un control LONG simetric ajută la identificarea efectului.

**Test pe datele tale în mai puțin de o zi**  
Într-o zi verifică manual primele 20 evenimente identificabile fără criteriu de rezultat și construiește controale pe lichiditate/vârstă. Criteriu tehnic: t0, versiune și contract executabil la fiecare caz inclus. Sub 30 episoade independente: fără concluzie de avantaj; apoi T.

**Riscuri și capcane**  
Delistările, migrările și eșecurile proiectelor trebuie păstrate. Cotații fără adâncime și istorii de calendare rescrise.

---

## B17. Fluxuri on-chain cu disponibilitate verificată

**Nume**  
Fluxuri on-chain cu disponibilitate verificată

**Probleme rezolvate**  
2, 3, 10.

**Dovada și gradul de încredere**  
Mediu–scăzut. Chi, Chu și Hao [17], preprint: rezultate diferite pentru ETH, BTC și intrări USDT la 1–6 h. Nesigur pentru transfer și acoperire gratuită pe 178 de piețe.

**Formula sau regula și parametrii**  
x_ETH=(inflow_exchange−outflow_exchange)/ofertă_circulantă; calculează z pe ultimele 168 valori orare disponibile. Ipoteze separate: intrări ETH mari → randament ETH mai mic; intrări USDT mari → cerere potențială BTC/ETH. Dacă datele sunt zilnice, folosește valoarea publicată ca variabilă lentă cu age_hours și deduplică observațiile zilnice pentru inferență.

**Date necesare și sursa gratuită**  
Coin Metrics Community, catalogul de metrici/frecvențe și Community Data [18]. Un istoric gratuit orar de fluxuri exchange etichetate și nerevizuite este de verificat per activ. Alternativă: contracte/adrese publice verificate și colector propriu pe o listă fixată în avans.

**Cum se evită informațiile din viitor**  
Loghează momentul de confirmare, disponibilitatea furnizorului, versiunea adreselor și reorganizările. În backtest folosește doar ce putea fi publicat atunci. Separă transferul intern al bursei când îl poți identifica.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur în pb pe Kraken. Lucrarea raportează relații pe câteva active și nu furnizează estimarea de randament executabil a acestei strategii.

**Regim favorabil și regim nefavorabil**  
Poate ajuta în perioade de intrări/ieșiri neobișnuite. Slab la mutări de custodie sau acoperire incompletă.

**LONG / SHORT**  
Ambele condiționat de activ. Nu transfera automat semnul ETH la BTC.

**Test pe datele tale în mai puțin de o zi**  
Primul test de o zi: inventar activ × metrică × frecvență × lag × vintage. Dacă există date eligibile, regresie incrementală vs preț/volum și T cu lag 1/3/6 h. Dacă nu, marchează sursa indisponibilă pentru test orar.

**Riscuri și capcane**  
Atribuirea retrospectivă a unei adrese unui exchange creează istoric artificial. Un milion de transferuri nu înseamnă un milion de pariuri independente.

---

## B18. Ieșire coerentă cu eticheta și cu traseul intrabar

**Nume**  
Ieșire coerentă cu eticheta și cu traseul intrabar

**Probleme rezolvate**  
1, 5, 9.

**Dovada și gradul de încredere**  
Ridicat pentru necesitatea alinierii etichetei cu strategia și a validării temporale [28]. Nesigur pentru cea mai bună regulă locală.

**Formula sau regula și parametrii**  
Definește TR=max(H−L,|H−C_prev|,|L−C_prev|), ATR14 cu netezire Wilder. D_frac=max(2·ATR14/P_in,1,2·σ_1h·√6). Fixează D la intrare. După +1D, stop de bază la prețul de intrare și trailing la 1,5D în urma celui mai bun preț observat, monoton în sens favorabil. Compară ieșirea originală cu timeout 6/12/24 h și o variantă 24 h cu stop inițial fără trailing. Păstrează stopul de cont în toate.

**Date necesare și sursa gratuită**  
Bid/ask sau ticks Kraken, cel puțin bare de 1 minut pentru sensibilitate, mark/last conform declanșatorului real [1,5,6].

**Cum se evită informațiile din viitor**  
Ordinea atingerilor se stabilește din mesaje. În OHLC, dacă trailing-ul se activează și stopul este atins în aceeași bară, arată limite pesimistă/optimistă sau execuție în bara ulterioară. La gap primul fill posibil poate depăși stopul.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur. Testul tău descurajează mutarea mai rapidă în break-even și take-profit fix. Break-even la prețul intrării lasă costurile în pierdere; ținta net-zero cere costuri și funding acoperite.

**Regim favorabil și regim nefavorabil**  
Trailing poate ajuta mișcări persistente; în range poate închide înainte de revenire. 24 h expune la mai mult funding și la alte sesiuni.

**LONG / SHORT**  
Ambele, cu preț de lichidare bid pentru long și ask pentru short.

**Test pe datele tale în mai puțin de o zi**  
Pe aceleași intrări recalculează P&L, MAE, MFE, timp până la stop, proporția atingerilor ambigue, capital blocat și ratări ulterioare. Criteriu T în replay cu capital comun; jurnalul pereche de intrări este diagnostic separat.

**Riscuri și capcane**  
Predicția de 6 ore pentru o poziție care trăiește 24 h schimbă ținta. Dacă stressul intrabar inversează rezultatul, concluzia rămâne nesigură.

---

## B19. Dimensionare după stop, risc agregat și Kelly fracționat

**Nume**  
Dimensionare după stop, risc agregat și Kelly fracționat

**Probleme rezolvate**  
1, 5, 6, 10.

**Dovada și gradul de încredere**  
Ridicat pentru cadrul Kelly cu distribuție cunoscută [27]; mediu pentru gestiunea volatilității în alte piețe [26]; scăzut pentru parametri pe aceste perpetue.

**Formula sau regula și parametrii**  
Cu equity E și plafon ρ=0,005 în simularea nevalidată, N_stop=ρE/(D_frac+c_stop_frac+gap_frac). Pentru σ_p zilnică ex ante, scalează ponderile cu min(1,0,005/σ_p); țintă 0,5%/zi, grilă 0,35–0,75%. Opțional, în aceeași unitate de orizont: w_K=0,10·max(0,μ_net)/Var(r_net), cu μ contractat spre 0 și verificat OOS; e un plafon pentru partea aleasă. Compară fracții 0/0,10/0,25, unde 0 înseamnă braț fără modul Kelly. Toate plafoanele se aplică simultan.

**Date necesare și sursa gratuită**  
OHLCV, covariance pe randamente aliniate, P&L net out-of-fold, stress de gap și execuții Kraken [1,5].

**Cum se evită informațiile din viitor**  
E și toate estimările înainte de ordin; erorile de cost și forecast numai după maturarea etichetelor. Nicio creștere după un câștig al cărui rezultat încă nu era cunoscut.

**Mărimea realistă a efectului net la 1–24 h**  
Nu creează alfa pe unitate; poate reduce drawdown și variabilitatea P&L. La 10.000 USD și risc 0,5%, bugetul este 50 USD. Cu D=2%, cost+gap=0,3%, N_stop≈2.174 USD înainte de alte plafoane.

**Regim favorabil și regim nefavorabil**  
Util în volatilitate variabilă. Kelly este fragil când dispersia erorii mediei depășește media estimată.

**LONG / SHORT**  
Ambele; restricțiile se aplică și hedge-ului.

**Test pe datele tale în mai puțin de o zi**  
Aceleași semnale cu mărime constantă, stop sizing și stop + vol targeting. Raportează distribuția capitalului, net la risc comparabil, DD și stres sincron. Succes pentru control dacă DD și pierderea de stres scad la risc/expoziție comparabile; pentru promovare economică aplică testul final.

**Riscuri și capcane**  
26×0,5%=13% risc nominal dacă pozițiile lovesc simultan stopul, înainte de gap. Limita totală de 10% poate fi depășită la execuție; un stop nu este garanție.

---

## B20. Radar de confluență și calibrare în bani

**Nume**  
Radar de confluență și calibrare în bani

**Probleme rezolvate**  
2, 4, 5, 7, 9.

**Dovada și gradul de încredere**  
Ridicat pentru distincția probabilitate/payoff și pentru nevoia de predicții de bază out-of-sample la meta-model [28]. Nesigur pentru câștigul stivuirii la șase ore.

**Formula sau regula și parametrii**  
Per familie generează o singură predicție OOF de randament brut sau două utilități nete pe sens. Combină predicțiile pe aceeași țintă cu ridge (λ=0,1 după standardizare, 0,01–1) sau ponderi nenegative cu sumă 1. Baseline: medie egală pe familii disponibile și indicatori de lipsă. Aceeași variabilă de preț duplicată apare o singură dată. E_net,d=p_d·G_d−(1−p_d)·L_d dacă p_d este probabilitatea de profit net, iar G/L sunt magnitudini deja nete.

**Date necesare și sursa gratuită**  
Predicții salvate pe toate oportunitățile, timestamp de maturare, familie, versiune model, cost, P&L simulat și risc [28].

**Cum se evită informațiile din viitor**  
Un meta-model învață din predicții ale unor modele care nu au văzut intervalul respectiv. Fit, calibrare și test sunt cronologice. Înainte de t se actualizează doar etichete care au expirat.

**Mărimea realistă a efectului net la 1–24 h**  
Nesigur; valoarea incrementală se compară cu cel mai bun model simplu la același rulaj. Un raport mai bun de clasificare nu garantează profit.

**Regim favorabil și regim nefavorabil**  
Util când erorile familiilor sunt diferite. Instabil când modelele votează toate pe același factor de preț sau lipsesc grupuri întregi.

**LONG / SHORT**  
Ambele; păstrează țintele long și short și o acțiune flat.

**Test pe datele tale în mai puțin de o zi**  
Elimină fiecare familie pe rând, recalculează scorurile în OOF, diagrama de calibrare și T. Cere câștig net incremental și verifică dacă acesta persistă după permutarea pe blocuri a unei familii redundante.

**Riscuri și capcane**  
Brier pentru P(sus) și Brier pentru P(atinge stop) sunt necomparabile. Predicțiile unei voci rare se evaluează pe momentele la care putea participa, cu baseline pe exact aceleași momente.

---

## C. Arhitectura și ordinea implementării

**1 · Date și simulator.** Creează în SQLite tabele append-only pentru instrument_version, quote/trade/bar, funding_period, news_version, prediction, order_intent, fill, position_event și daily_equity. Chei comune: UTC exchange_ts, received_ts, available_ts, venue, instrument_id, multiplicator, unitate, model_hash, feature_set, decision_id, source_version și stare de calitate. Separă event_ts de available_ts, păstrează datele brute. Unicitate pe venue/id eveniment, checkpoint după reconectare, seed și versiuni fixate. Fiecare valoare exogenă se alătură cu available_ts≤decision_ts. Testează echivalența deciziei pe 100 prefixe aleatoare și cel puțin o schimbare de oră SUA; orice diferență neexplicată blochează concluziile.

**2 · Ținte executabile și reziduale în paralel.** Pentru toți candidații eligibili, inclusiv oportunități refuzate de model, salvează y_L și y_S în pb după fills, comisioane și funding. Separat, salvează randament brut al mid, componentă de factor, reziduu și cost estimat la t. Ținta principală economică este P&L pe regula de ieșire efectivă; ca diagnostic păstrează orizonturi fixe 1, 3, 6, 12, 24 h. Marchează observațiile incomplete la finalul eșantionului. Pentru Long/Short cu stopuri asimetrice nu impune y_S=−y_L. Pozițiile de studiu oferă exemple contrafactuale cu mărime fixă. P&L de cont se formează exclusiv din ordinele simultan finanțabile ale aceleiași strategii.

**3 · Modele de bază.** Separă crypto de equity perpetual, ETF/indice, metal și FX; clasă mică = coeficienți comuni contractați sau numai referință când lipsește execuția. Prima comparație: ridge + rang simplu vs LightGBM conservator: 7 frunze, adâncime 3, learning_rate 0,03, 150 arbori max., min_child_samples 200, reg_lambda 5, early stopping 20 runde pe bloc anterior; folosește L2 pentru media condițională și cuantile 10/50/90 ca diagnostic. Aceștia sunt parametri propuși. O mediană prezisă de un model quantile nu estimează automat câștigul mediu. Pondere totală egală pentru fiecare timestamp; raportează clasele cu puține simboluri separat.

**4 · Decizii asupra vocilor.** Trend + revenire + „maeștri” + model complet împart multă informație. Păstrează trend rezidual și reversie drept submodele ale unei singure familii de preț. „Maestrul” și modelul complet devin benchmarkuri/challengeri. Relații între piețe: BTC/ETH fixați pe crypto, QQQ/SPY și eventual BTC pentru COIN, agregator separat de factor comun. Adaugă vocea de poziționare B06–B08 și fluxul spot B10. Știrile B14–B15 participă numai cu entitate și eveniment; lipsa sursei are mască. Microstructura B09 începe în execuție. Kronos este challenger înghețat, cu versiune, dată a greutăților și perioadă de pretraining documentate; dacă suprapunerea este necunoscută, judecă doar prospectiv [43]. Studiul zilnic de 15 ani poate informa stresul sau contextul; AUC 0,505 nu justifică un vot orar.

**5 · Meta-decizie.** Calibrează separat probabilitățile pe sens prin sigmoidă pe predicții OOF anterioare; compară Brier cu probabilitatea de bază și cu histograma de calibrare. Începe cu ponderi globale fixe. Dacă familia de știri sau metoda nouă are acoperire redusă, raportează performanța atât pe intersecția de date, cât și cu fallback pe universul complet. Test de adaptare: Brier EWMA half-life 28 zile pe cazuri comune, ponderi ∝exp(−4·Brier), apoi contracție regim→global cu n_zile/(n_zile+60); minim 30 zile distincte per regim, altfel global. Brier se folosește doar la aceeași țintă binară; decizia finală sortează E_net în pb. Dacă folosești model direct de P&L net, îl compari prin P&L și erori de randament. Tabelul radar și regula portofoliului urmează.

---

## C. Radarul fiecărei piețe

| Indicator afișat | Valoare, culoare și rol |
|---|---|
| Preț relativ | Rank momentum și șoc rezidual 3 h, grupate într-un scor de preț. Verde/roșu pentru contribuția prognozată la randamentul LONG, în pb. |
| Poziționare | Bază pb, funding pb/h, ΔOI în unități de bază și precipitare/compresie. Arată explicit sensul cash al fundingului. |
| Flux observat | Dezechilibru agresiv spot/perp, lichidări confirmate și acoperirea feed-ului. Verde numai dacă modelul acelei familii arată contribuție pozitivă. |
| Piață comună | Semn BTC/QQQ, beta instrument, breadth și stres. Arată separat riscul de factor rămas după hedge. |
| Știri | Entitate, sursă, titlu, oră first_seen, vârstă, categorie, ton și reacție observată. Gri pentru lipsă, neutru pentru eveniment fără orientare. |
| Execuție | Spread integral, cost estimat dus-întors în pb la mărimea propusă, depth, vârsta bid/ask. Verde aici înseamnă executabilitate, cu legendă proprie. |
| Decizie și risc | E_net LONG și SHORT cu incertitudine, volum planificat, risc la stop, expunere la factor înainte/după și motivul unui ordin respins. |

**Cum se colorează.** Pentru un meta-model liniar, contribuție familie g = b_g·(s_g−media_g de train) în pb, cu restul valorii dat de intercept, cost și interacțiunile afișate separat. La un model neliniar arată efectul marginal local la mascarea grupului față de valoarea de referință precizată; sumele nu sunt neapărat aditive. Prag vizual inițial: verde >+2 pb, roșu <−2 pb, neutru în bandă, gri dacă valoarea este absentă. Pragul este pentru afișaj. Culorile nu adună voturi. La cost publică valoarea în pb și starea separată „executabil / limitat / date insuficiente”.

**Cum se evită numărarea dublă.** Calculează corelația Spearman a predicțiilor OOF și a erorilor pe ore comune. Dacă |ρ|>0,80 și eliminarea uneia nu reduce P&L net la frecvență egală, grupează-le sau păstrează modelul simplu. Contrastează cu permutare pe zile întregi, cu toate simbolurile aceleiași zile împreună; ablația cere refit, nu doar mascarea după fit. VIX și scăderea simultană a 150 de monede nu devin 151 de dovezi.

**Exemplu ilustrativ.** Modelul estimează pentru un long +32 pb înainte de costuri și funding. Comisioanele sunt 10 pb pe rundă, slippage 6 pb, spread 10 pb și finanțarea estimată −2 pb. Rămân **+4 pb net**. Cu spread 30 pb rămân **−16 pb**. Două ecrane la fel de verzi pentru trend cer decizii diferite. Un short poate avea alt cost de ieșire sau altă durată, deci îl evaluezi separat.

**Pragul 0,35.** Publică histograme înainte/după schimbare și log de transformări pentru 20 cazuri. Dacă s=2p−1, 0,35 înseamnă p=67,5%, iar 0,15–0,24 înseamnă p=57,5–62%; dacă s este altceva, conversia nu se aplică. Testează curba frecvență–expectanță pe predicții OOF pentru K fix și pentru E_net>0. Dacă la ≥6,89 tranzacții/zi rezultatul e negativ, specificația de volum și profit nu este atinsă. Nicio ajustare de scară nu rezolvă o expectanță negativă.

---

## C. Portofoliu, hedge și limite de cont

**Trei portofolii care răspund la întrebări diferite.** (i) Direcțional: păstrează scorurile brute, măsoară contribuția r_BTC/QQQ și erorile de timing. (ii) Long/short în secțiune transversală: la fiecare 6 h clasează activele, selectează ambele cozi și formează două coșuri egale în noțional, cu ponderi inverse volatilității în interior. (iii) Hibrid: pornește de la (ii), adaugă hedge agregat și abia ulterior un buget de direcție. Experimentele inițiale sunt separate. Un portofoliu de longuri în altcoins și un short BTC conține risc sectorial și de beta rezidual.

**Calculul hedge-ului.** Cu ponderi semnate w_i=N_i/E și beta BTC estimate anterior, h_BTC=β_țintă−Σw_iβ_i, dacă beta hedge-ului este 1. Exemplu: +40% din capital în altcoins cu beta 1,5 și −40% în altele cu beta 0,8 dau beta de portofoliu +0,28. Hedge −28% din equity în BTC reduce beta țintită la zero; expunerea brută ajunge la 1,08× și expunerea netă în dolari la −0,28×. Dacă dorești simultan neutralitate dolar și beta, impune ambele constrângeri în ponderile inițiale. Separă hedge-ul comun de selecție. Reechilibrează h numai dacă abaterea de la țintă depășește 0,10 din capital (teste 0,05/0,15), la intrări/ieșiri și evaluare orară. Pentru mai mulți factori rezolvă B_hedge·h=β_țintă−B_active·w prin least squares cu limite de noțional; dacă nu există hedge executabil, publică sensibilitatea rămasă. Folosește costul net al modificării hedge-ului agregat.

**Alocare cu cost și risc.** Pentru w, rezolvă max μ_priceᵀw + F(w) − Σ c_i·|w_i−w_i_prev| − λwᵀΣw/2. Toate exprimate în fracție de capital pe același orizont; c_i este cost marginal pe un sens pentru rebalance, cu supliment pentru lichidarea finală în orizontul planificat. Dacă modelul prezice deja P&L net pe rundă, aplică numai diferența de cost pentru tranziția reală față de ipoteza inclusă în μ. Începe cu inverse-vol + scalare; optimizerul vine ca challenger. În variantă dolar/beta neutră: Σw=0, |Σβw|≤0,10, Σ|w|≤2 inclusiv hedge, |w_i|≤0,10 inițial ca plafon de cercetare pentru altcoin; hedge are plafon propriu în limita brută. Dacă problema nu are soluție executabilă, raportează motivul și gradul de utilizare.

**Expunerea comună în practică.** Pe crypto calculează corelații de randamente orare pe 336 h, grupează prin complete linkage la ρ≥0,70 și tratează pozițiile cu aceeași expunere de factor și semn drept un pariu; verifică separat anticorelații cu poziții de semne opuse. Propunere pilot: buget de pierdere stresată 0,5%/grup și 2% cumulat, plus plafonul utilizatorului pe tranzacție. Stresul aplică simultan șocurile observate în cele mai rele ore, spreaduri lărgite, funding și gap. Corelațiile în stres pot depăși istoricul. Reaplică șocul BTC de −10%/+10% cu beta estimate și cu beta mărite 50%, gap-uri reziduale la percentila istorică 99% și spread de 2×. Publică pierderea și lichiditatea necesară pentru închidere. Pragurile sunt scenarii, nu probabilități.

**Limitele cerute.** Risc/plafon de poziție 0,5% prevalidare și 1% ulterior, gross ≤2× în protocolul înghețat. Limita de 26 care crește spre 200 rămâne plafon de slots, inclusiv hedge după convenția fixată, fără drept automat la risc suplimentar; într-un univers de 178 piețe 200 de poziții distincte pe simbol nu sunt posibile. Stop zilnic la −3% față de equity start UTC, stop total la −10% față de cei 10.000 USD dacă aceasta este baza aleasă. Măsoară separat DD din maxim: DD_t=1−E_t/max(E_0,…,E_t). La −3% blochează intrările și simulează lichidarea conform regulii fixate până la următoarea zi UTC; la −10% încheie traseul. Equity inclusiv poziții deschise, cash și funding. Păstrează în paralel valoarea la mark și valoarea executabilă de lichidare. Un DD ≥7% ratează testul chiar dacă regula de −10% nu a fost atinsă. Un drawdown măsurat doar la închiderea zilei poate omite pierderi intraday. Arată rezoluția măsurării și distribuția MDD din bootstrap în blocuri ca sensibilitate, fără a interpreta un traseu de 90 zile drept garanție a pierderii maxime viitoare.

---

## C. Validarea statistică și testul înainte de bani reali

**Set de dezvoltare, set consultat, test final.** Iulie–decembrie a influențat ideile, pragurile și aprecierea hedge-ului. Păstrează-l pentru diagnostic. Îngheață apoi codul, hărțile, costurile, limitele, reantrenarea permisă și calendarul de decizie într-un manifest datat. Începe o simulare prospectivă comună pe prețurile primite efectiv. Schimbarea discreționară a semnalului sau a regulii după ce ai văzut rezultatul creează o versiune nouă; păstrează traseul vechi. Verificarea periodică la nesfârșit până când p<0,05 mărește riscul de fals succes. Fixează o dată finală, de exemplu la ziua 90; extensia planificată la 180 poate fi o verificare nouă cu alocare explicită a erorii sau pur descriptivă.

**Walk-forward și purjare.** Toate simbolurile de la o anumită oră merg în aceeași partiție. O observație i are interval informațional al etichetei [decizie_i, final_etichetă_i]; pentru orice test, elimină din train etichetele care îl intersectează. În walk-forward fit folosește exclusiv etichete maturate înainte de începutul calibrării/testului. Lasă o separare conservatoare de 24 h la granițe (până la 48 h ca sensibilitate). În CPCV elimină și train-ul din embargo de 24 h după fiecare bloc de test. Dacă date ulterioare de train își construiesc trăsături din blocul de test, mărește separarea pentru suportul trăsăturii sau elimină acele rânduri; la 720 h costul în date devine important. Normalizare, selectare lideri, beta, GMM, early stopping, NLP target encoding, calibrare și metaponderi se învață numai în foldul permis [28].

**CPCV și PBO.** Exploratoriu, CPCV cu 6 blocuri calendaristice, câte 2 de test, înseamnă 15 combinații și 5 trasee combinatorii complete, nu 15 evaluări independente. Aceste combinații pot folosi perioade ulterioare pentru fit; verdictul de implementare rămâne walk-forward + prospectiv. Pentru PBO/CSCV construiește matricea zile × toate variantele evaluate pe exact aceleași zile, inclusiv variantele slabe. Împarte în 8 blocuri contigue, ia toate cele 70 jumătăți IS de câte 4 blocuri și complementul OOS. Alege câștigătorul IS prin Sharpe identic predefinit; rang OOS crescător r între 1 și N, percentile ω=r/(N+1), λ=log(ω/(1−ω)). PBO=proporția cu λ≤0, cu convenția egalităților raportată. PBO scăzut este un diagnostic; cele 70 observații se suprapun. Când nu ai istoricul încercărilor, raportează PBO parțial [28,30].

**Profit zilnic cu încredere de 95%.** Interpretarea de lucru este media zilnică netă pozitivă, cu limită inferioară unilaterală 95% peste zero. Pentru alt obiectiv, precum 95% dintre zile pe profit, raportează proporția zilelor pozitive și limita sa pe blocuri; aceea este o cerință diferită. Pentru prima definiție, R_d=E_close,d/E_close,d−1−1 pentru fiecare zi UTC inclusiv zile zero. Staționar bootstrap pe zile cu toate piețele și variantele împreună, 10.000 replici, bloc mediu 5 zile, sensibilitate 2/10. Limita percentilă 5% a mediei bootstrap este o estimare aproximativă; verifică și HAC: LCB=mean−1,645·sqrt(Ω/T), Ω=γ0+2Σ(1−k/(L+1))γk, k=1..L, L=5 și sensibilitate 2/10. Autocovarianțe calculate pe zile. Nu umple cu zero zile lipsă din colectare. Dacă concluzia se inversează cu lungimea blocului, evidența este fragilă [31,32].

**Comparații multiple.** Metrică primară pentru challenger: diferență pereche de randament zilnic net vs benchmark înghețat pe același flux. Hansen SPA pe matricea de pierderi −R, bootstrap staționar sincron, 10.000 replici și bloc 5 zile; preferă p consistent [32]. Pentru afirmații individuale folosește Holm la α=0,05 pe familia de ipoteze sau stepdown max-t pe blocuri. Un SPA global pozitiv nu identifică singur o variantă. Pragul vechi t≥2,5 după 30 zile filtrate și alegerea celui mai bun din multe variante permite selecție pe noroc; la 30 zile se poate face triere tehnică, promovarea urmează testul final.

---

## C. Deflated Sharpe, putere și criteriul final

**Deflated Sharpe Ratio (DSR).** Pe randamente zilnice nete în exces față de reperul ales (zero pentru cash virtual neremunerat), SR=media/s, fără anualizare în formulă. Notează T zile, g3 asimetria și g4 kurtosis Pearson, normală=3. Pentru benchmark SR*, PSR=Φ((SR−SR*)·√(T−1)/√(1−g3·SR+(g4−1)·SR²/4)). DSR folosește SR* al maximului sub ipoteza nulă de selecție. Pentru N>1 încercări independente sub nul cu medie zero și deviația s_trials a Sharpe-urilor zilnice comparabile: SR*≈s_trials·[(1−γ)Φ⁻¹(1−1/N)+γΦ⁻¹(1−1/(N·e))], γ≈0,57721566. La N=1 ia SR*=0. Sunt aproximații, mai ales cu puține încercări. Folosește toate variantele și aceeași frecvență/istorie; DSR de 95% este o probabilitate calculată sub ipotezele modelului, nu șansă garantată de profit [29,31].

**Dependență între variante și în timp.** Arată N brut, corelațiile și o sensibilitate a DSR la N efectiv. (Σλ_i)²/Σλ_i² pe valorile proprii ale corelației strategiilor este doar aproximație la numărul de dimensiuni, nu număr demonstrat de încercări independente. Nu alege N pentru a trece 95%. Ca verificare separată centrează fiecare serie zilnică la zero, resamplează aceleași blocuri de zile pentru toate încercările, calculează Sharpe-ul maxim în fiecare replică și fracția maximelor ≥Sharpe observat. Exprimă separat acest p ajustat și DSR clasic; seria zilnică și bootstrapul sunt necesare chiar dacă formula clasică dă un procent frumos. Nu înlocui mecanic T cu numărul de tranzacții.

**Câte date?** Cu efect d=μ_zilnică/σ_zilnică, observații independente, test unilateral 5%, putere 80%, T≈ceil[(1,645+0,842)²/d²]. Estimare de planificare, înainte de cost statistic pentru variante, drift și autocorelație. Pentru crypto 365 zile/an, d=SR_anual/√365 dacă anualizarea iid este acceptabilă. Pentru compararea a două strategii, folosește d al diferenței pereche. Pentru un panel cu multe monede, baza rămâne seria portofoliului, nu numărul de rânduri.

| Efect adevărat presupus | Zile independente aproximative pentru putere 80% |
|---|---:|
| Media zilnică = 0,10 × deviația zilnică | 619 |
| 0,15 × deviația zilnică | 275 |
| 0,20 × deviația zilnică | 155 |
| SR anual 1 / 2 / 3, calendar 365 | ≈2.257 / 565 / 251 |

În 90 zile, sub ipotezele de mai sus, pentru a trece pur și simplu limita unilaterală trebuie SR zilnic observat ≈0,1734 (≈3,31 anual). Pentru probabilitate de detectare 80% ai nevoie de efect zilnic adevărat ≈0,262 (≈5,01 anual). Pentru 620 observații de tranzacție *independente*, minimul de efect standardizat pentru putere 80% este ≈0,100 din deviația per tranzacție; dacă deviația ar fi 100 pb, ar fi ≈10 pb net. Tranzacțiile reale sunt corelate. Factorul de inflație al varianței mediei este aproximativ 1+2Σρ_k când seria este staționară și suma converge. Puterea pentru AUC depinde de prevalență și clustering, nu se deduce din 178 monede × numărul de ore.

**Verdictul de promovare.** Un candidat înghețat trebuie să îndeplinească simultan ≥90 zile consecutive observate și ≥620 tranzacții primare închise, medie zilnică netă cu LCB unilateral 95% >0, DSR≥0,95 și MDD<7% pe equity intraperioadă; −10% sau stop total înseamnă eșec. Definește tranzacția ca episod decizional închis pe simbol, după netting; nu număra hedge, fill parțial, rollover sau poziție de studiu pentru a atinge 620. Tranzacțiile zilnice necesare sunt în medie 620/90=6,89. Publică separat long primar și short primar, P&L, risc, n, intervale și regim. Pentru afirmația „merge pe ambele sensuri” cere expectanță proprie pozitivă pentru fiecare și intervale de încredere, cu ajustare dacă revendici semnificație simultană. Costul dublu se raportează oricum; recomand o poartă suplimentară de robustețe, net ≥0 în stres, distinctă de cele cerute. Orice criteriu ratat înseamnă continuarea cercetării, fără capital real.

---

## C. Ce merită preluat de la traderii numiți

| Persoană / sursă | Practică documentată și traducerea pe care o poți testa |
|---|---|
| Warren Buffett [35] | Selecție și disciplină pe orizont lung. Util ca standard de motivare a unui pariu și de comparare cu alternativa de cash: salvează E_net și costul erorii. Un multiplu de evaluare zilnic sau o scrisoare anuală nu oferă o regulă SHORT pe 6 h. |
| Jesse Livermore [36] | Puncte pivot și confirmare din reacția prețului. Trăsătură adaptată: (C_t−max(H precedente 20 bare))/ATR14 și persistența peste nivel la închiderea următoare. Testează separat eșecul după străpungere. |
| Turtles, Richard Dennis și William Eckhardt, relatarea Curtis Faith [37] | Canale și risc dimensionat prin volatilitate. Folosește maxim/minim din 20 și 55 bare anterioare, minimumul de date complet, apoi estimează separat versiunea zilnică și cea orară. Exclude bara deciziei din canal. |
| Paul Tudor Jones, interviu în Market Wizards [38] | Protejarea capitalului și reducerea riscului după pierderi. Test pilot: în simularea alternativă înjumătățești riscul la DD 3% până când DD scade sub 2%. Aceste praguri aparțin experimentului. Compari la expunere și cost echivalente pe cicluri întregi. |
| Stanley Druckenmiller, The New Market Wizards [38] | Context macro și dimensionare când mai multe surse susțin o teză. Pentru xStocks: interacțiune între randamentul QQQ din sesiunea curentă și beta simbolului, cu age al fiecărui indicator; măsoară contribuția suplimentară. |
| Jim Simons / Renaissance [39] | În interviuri descrie cercetarea de tipare pe date. Replicabil: benchmark simplu, predicții salvate înainte de rezultat, degradare după cost, ablație și combinare de familii. Formula sau orizontul exact al Medallion: nesigur, fără parametri publici credibili pentru copiere. |
| Ed Thorp [27] | Mărimea unui pariu în funcție de distribuția avantajului; pentru distribuție binară cu payoff net b la 1 și probabilitate p, f*=p−(1−p)/b. Testează 0,10 Kelly în paralel numai când parametrii au măsurare OOS; impune plafoanele contului. |
| Larry Williams [40] | Abordări de breakout și volatilitate. Adaptare proprie: (C_t−O_t)/(H_prev−L_prev) și distanța de la open la 0,5×range precedent, comparație la 0,25/0,75. Alege deschiderea cash SUA sau o ancoră UTC predefinită înainte de test. |
| Linda Bradford Raschke și Laurence Connors [40] | False breakouts descrise în Street Smarts. Adaptare: H_t>max(H din 20 bare precedente) și C_t revine sub acel nivel, cu spread acceptabil. Candidat SHORT după close; simetric pentru minim și LONG. Test în cadrul familiei de preț. |

**AQR.** Moskowitz, Ooi și Pedersen documentează time-series momentum în futures pe orizonturi de ordinul lunilor [25]. Ferestrele 24/72/168/720 de ore sunt experimente proprii și trebuie judecate prin valoarea incrementală peste familia de preț. Patru medii mobile apropiate nu multiplică dovezile.

**Alarmă de schimbare.** Pentru Page-Hinkley folosește reziduuri standardizate zilnice de cost sau pierdere predictivă, calculate numai după maturare. Exemplu pentru deteriorare: S_t=S_prev+x_t−media_t−0,05, alarmă dacă S_t−min(S_1…S_t)>8; x standardizat cu train, încălzire 30 zile (praguri 5–12 calibrate pe alarme false cronologice). La alarmă înregistrezi drift, reduci bugetul doar dacă politica prestabilită o cere și examinezi datele. Compară rata alarmelor și P&L cu placebo-uri. În jurnal, alarma rămâne distinctă de decizia de direcție și de istoricul tuturor încercărilor.

---

## D. Zece experimente live în simulare

**Protocol comun.** Fiecare braț are cont virtual propriu de 10.000 USD, exact același flux de piață și același model de execuție. Start simultan după încălzire; ceas UTC. Păstrează un control cu politica actuală înghețată și un comparator simplu pe preț (B04, 24 h, skip 1). Pentru testele de selecție pe crypto, univers de lucru: primele 40 de altcoins după mediana volumului USD din ultimele 14 zile, minimum 14 zile de istoric și eligibilitate point-in-time. La fiecare dintre orele 00/06/12/18 UTC, două candidate LONG și două SHORT din ranguri distincte, până la 16 oportunități/zi. Nu închide/redeschide același simbol artificial la rebalance; execută doar schimbarea poziției țintă, în limitele de risc. 16 oportunități pot produce mai puțin de 6,89 tranzacții/zi. Raportează acest lucru. Păstrează în paralel un registru la frecvență fixă pentru comparație și unul cu politica economică E_net>0, la frecvența obținută efectiv. Variantele cu evenimente rare contribuie incremental la portofoliu și primesc controale pereche în aceleași ore. Fiecare celulă sau variantă încercată intră în registrul pentru DSR.

| # | Întrebarea și parametrii înghețați | Comparator și rezultat principal |
|---|---|---|
| 1 | Cât valorează hedge-ul separat de durată? Design 2×2 pe intrările originale: hedge BTC off/on cu beta 336 h, ieșiri actuale/timeout 24 h cu stop inițial și fără trailing. Ambele politici respectă stopurile de cont. Reproduce exact politica istorică dacă jurnalul definește altfel „ținere 24 h”. | Compară cele 4 P&L-uri zilnice și interacțiunea (H24−N24)−(Hcurent−Ncurent). Dacă regula veche la 24 h nu e documentată, numește aceasta experiment nou. |
| 2 | Ajută selecția relativă? B04 șase ore, clasament brut vs rezidual cu beta 336 h, 2+2, greutate invers vol, gross țintit 1× sau scalat în jos de limitele comune. | Aceleași ore, număr, costuri și țintă beta pentru ambele. Măsoară P&L al selecției, IC pe oră, rezultat separat LONG și SHORT. |
| 3 | Existența unei direcții exploatabile: la coșul relativ adaugă beta țintă +0,15 în bull, −0,15 în bear, zero în mixt/stres, după B03; control beta zero. | Compară contribuția separată a overlay-ului după costul său și vs portofoliu agregat la risc potrivit. Raportează fiecare regim și câte tranziții ai observat. |
| 4 | Funding + bază: praguri B06, z=1,5 și 1, Δb_3h, ținere 6 h. Folosește scor suplimentar +1 rang standardizat pentru long cu condiția îndeplinită și −1 pentru short (rang de preț scalat în [−1,1]). | Aceeași bază de preț fără supliment și funding singur ca ablație. Calculează preț, funding, cost și număr de înlocuiri în coș. |
| 5 | SHORT post-pump B07: salt 3h>2σ√3, z volum>2, Δlog OI>0, close sub minimul precedent; 6 h. Înlocuiește un short din coș în clasamentul său când apare condiția, maximum un eveniment/simbol/24 h. | Comparator short de bază la aceeași oră și același risc; urmărește câștigul incremental și cea mai mare pierdere la squeeze. |

**Citirea rezultatului.** Prima măsurătoare se face asupra oportunităților pereche pentru a izola mecanismul. A doua se face pe simularea cu capital, hedge, stopuri și un jurnal unic de fills pentru fiecare cont. O intervenție poate îmbunătăți prima măsurătoare și înrăutăți a doua dacă blochează capital sau modifică intrările ulterioare.

---

## D. Experimentele 6–10 și controlul simulatorului

| # | Întrebarea și parametrii înghețați | Comparator și rezultat principal |
|---|---|---|
| 6 | Confirmarea spot B10: adaugă 0,25·clip(x,−2,2) la rangul rezidual de preț scalat în [−1,1], half-life flux 2 h. Aceleași simboluri cu spot comparabil în ambele brațe. | B04 fără flux. Raportează net după cost, rulaj, acoperire, diferență per sens și stabilitate dacă întârzii fluxul cu o oră. |
| 7 | Microstructură B09: aceleași ordine taker, imediat vs așteptare dacă d·I<−0,2, max. 10 s; fill la prima actualizare permisă. Include costul ordinelor ratate marcate la capătul orizontului. | Implementation shortfall pereche și profit de cont, p50/p90, markout și completitudine. Date WS valide obligatorii pentru comparație. |
| 8 | Știri B14–B15: model local cu drepturi adecvate, potrivire directă, dedup 24 h, half-life 6 h, confirmare CAR de o oră, predicție următoarele 6 h; maximum un eveniment pe simbol/șase ore. | Același model fără familie știri plus placebo cu timpi amestecați în interiorul sesiunii și clasei de regim. Compară lexicon, model și mască. Măsoară contribuția după momentul efectiv de recepție. |
| 9 | xStocks: pe sesiuni complete și feed cash la minut, semnul randamentului SPY la 10:00 față de close-ul precedent stabilește direcția unui coș egal din NVDAx, TSLAx și COINx eligibile la 15:30; ieșire 16:00 NY. Dacă niciun simbol eligibil, zi fără ordin. | Comparator cu direcție aleatoare preregistrată (seed 20261207), aceleași ore, riscuri și simboluri; raportează și cash-SPY ca verificare de mecanism. P&L executabil al perp după cost pentru ambele sensuri. Este o excepție explicită cu mecanism la 30 minute; în varianta strict orară notează un experiment distinct. |
| 10 | Aceleași semnale și stopuri B18: mărime după stop cu plafon 0,5% vs aceeași mărime apoi scalată la vol portofoliu 0,5%/zi (EWMA covarianță pe bare orare, half-life 72 h, înmulțire cu 24 pt. varianța zilnică aproximativă). Gross ≤2× și risc per grup 0,5% în ambele. | Compară MDD și Expected Shortfall 95% pe zile, profit, număr, expunere, cost pe capital; adaugă raport de randament la același risc. Kelly rămâne diagnostic B19 până există μ_net suficient de stabil. |

**Cazuri de regresie ale simulatorului.** Piață perfect plată cu spread constant: pierderea este costul complet. Inversare long/short pe traseu fără cost: profiturile opuse coincid în valoare absolută la aceeași cantitate. Rată de funding pozitivă și deținere 15 minute: verifică exemplul din convenții. Un gap de −8% peste un stop la −2%: motorul folosește primul bid executabil. Bară care atinge și stop și nivelul de activare: două trasee compatibile, limite de rezultat raportate. Simbol cu zero volum și cotație veche: zero fill probat. Hedge compensat între două intrări primare: decontarea îl numără o dată. Întreruperea feed-ului: fereastra e marcată lipsă, fără fill retrospectiv.

**Ce nu aș recompensa în laborator.** O versiune cu mai puține tranzacții și același profit nu răspunde obiectivului tău de frecvență. O versiune cu mai multe tranzacții și profit brut mai mare poate pierde mai mulți bani net. Publică pentru fiecare numărul natural de tranzacții, P&L la număr egal, percentila rezultatelor controlului aleator, cost în USD/pb, procentul P&L produs de top 5 zile și contribuția pe episoade independente. Pune data următoarei decizii în manifestul variantei.

---

## Implementare rapidă în Python și surse de date

**Operația care previne accesul la viitor.** Aliniază separat per instrument/sursă, cu timpi UTC sortați; o cotație și o știre au perioade de valabilitate diferite. Un input poate intra în feature-uri numai după available_ts. O etichetă poate intra în antrenare numai după label_ready_ts.

```python
# Un singur instrument si un singur feed, pentru claritatea exemplului
x = pd.merge_asof(decisions.sort_values("decision_ts"),
                  feed.sort_values("available_ts"),
                  left_on="decision_ts", right_on="available_ts",
                  direction="backward", tolerance=pd.Timedelta("5s"))
fit = samples.loc[samples["label_ready_ts"] < calibration_start]
# Pentru L2/cote live se verifica si existenta ambelor laturi, depth si seq.
```

**Scorul economic.** Dacă modelul brut învață randamentul mid pentru aceeași ieșire fixă pe ambele sensuri, exemplul de mai jos produce scoruri comparabile. Pentru stopuri sau ieșiri diferite estimează separat mișcarea semnată și durata fiecărei părți. Pentru țintă deja netă, estimează direct valoarea și păstrează descompunerea doar pentru audit.

```python
cost_pb = fee_in_pb + fee_out_pb + slip_in_pb + slip_out_pb
cost_pb += (spread_in_pb + expected_spread_out_pb) / 2
ev_long  = mu_mid_pb - cost_pb + funding_cash_long_pb
ev_short = -mu_mid_pb - cost_pb + funding_cash_short_pb
# Compara cu flat=0; optimizerul verifica pozitiile existente si limitele.
```

**Clasificarea locală a știrilor.** Folosește un snapshot verificat cu tokenizer, config și commitul greutăților. În producție locală, Transformers poate primi o cale locală în locul ID-ului de model. Un baseline cu TF-IDF pe n-grame (1,2), logistic regression C=1, etichete atribuite manual anterior datei de test, îți dă un comparator și o alternativă pentru surse/licențe adecvate. Cu 150 etichete păstrează test separat, fără tuning pe el. În exemplele de inferență, păstrează toate clasele.

```python
model.eval()
batch = tokenizer(titles, padding=True, truncation=True, max_length=128,
                  return_tensors="pt")
with torch.inference_mode():
    prob = model(**batch).logits.softmax(dim=-1).cpu().numpy()
labels = {str(v).lower(): int(k) for k, v in model.config.id2label.items()}
# Alege numele conform modelului incarcat: bullish/bearish sau positive/negative.
score = prob[:, labels[pos_label]] - prob[:, labels[neg_label]]
```

**Rute de conectare.** Kraken REST public, bază https://futures.kraken.com/derivatives/api/v3, rute GET /instruments, /tickers, /orderbook?symbol=…, /historical-funding-rates?symbol=…. Charts: /api/charts/v1/trade/{symbol}/1h pe futures.kraken.com, parametrii și rezoluțiile de verificat per produs; SDK documentează trade/mark/spot [4,5]. WS wss://futures.kraken.com/ws/v1 cu feed trade/book. Binance arhive data.binance.vision (spot klines, aggTrades) [7]. Alpaca data.alpaca.markets/v2/stocks/bars, feed=iex și timeframe=1Min [33]. SEC data.sec.gov/submissions/CIK##########.json; păstrează acceptanceDateTime și primul fetch. GDELT api.gdeltproject.org/api/v2/doc/doc, mode=artlist, format=json, intervale paginabile prin segmentare temporală și deduplicare [22,23]. Coin Metrics community-api.coinmetrics.io/v4/timeseries/asset-metrics; frecvența, metricile, accesul și istoricul de revizii se verifică prin catalog [18]. Nicio dependență de FRED; pentru macro, QQQ/SPY/VIX ori proxy-uri disponibile cu vechime păstrată. Nu înlocui valoarea lipsă a unei dobânzi cu zero.

---

## E. Bibliografie și date · sursele 1–16

Linkurile duc la specificații, autori, editori sau arhive de cercetare. Rezultatele unui studiu pe spot, cash ori futures cu scadență au fost folosite numai pentru mecanismul și orizontul descrise în fișă.

1. Kraken. [Specificații pentru contractele perpetue liniare SEE](https://support.kraken.com/gb/articles/perpetual-contract-specifications-for-clients-in-the-eea). Referință pentru perioadă, acumulare, mark și decontare.
2. Kraken. [Comisioane pentru derivate, clienți SEE](https://support.kraken.com/articles/fees-for-derivatives-trading-eea). Tariful real depinde de produs, dată și nivelul contului; salvează tabelul aplicabil în simulator.
3. Kraken. [xStocks Perps](https://support.kraken.com/articles/xstocks-perps-kraken) și [specificații contractuale MTF](https://support.mtf.kraken.com/hc/en-us/articles/25499987607837-Linear-Contract-Specifications). Verifică entitatea și produsul contului.
4. Kraken Developers. [Historical funding rates](https://docs.kraken.com/api-reference/historical-funding-rates/historical-funding-rates). Câmpuri absolute și relative.
5. Kraken Developers. [Instruments](https://docs.kraken.com/api-reference/instrument-details/get-instruments), [orderbook](https://docs.kraken.com/api-reference/market-data/get-orderbook), [tickers](https://docs-legacy.kraken.com/api/docs/futures-api/trading/get-tickers/). [Exemplu client pentru OHLC și rezoluții](https://python-kraken-sdk.readthedocs.io/en/v3.2.0/futures/rest.html).
6. Kraken. [WebSocket Futures Trade](https://docs-legacy.kraken.com/api/docs/futures-api/websocket/trade/), [client public Kraken cu fluxurile book și trade](https://github.com/krakenfx/kraken-cli). Definiții pentru agresor și tipul de tranzacție.
7. Binance. [Public Data](https://github.com/binance/binance-public-data). Arhive spot și futures, schema klines, aggTrades și modificări ale unității temporale.
8. Y. Liu, A. Tsyvinski, X. Wu. [Common Risk Factors in Cryptocurrency](https://www.nber.org/papers/w25882), NBER WP 25882, 2019. Piață, mărime și momentum.
9. A. Zaremba, M. H. Bilgin, H. Long, A. Mercik, J. J. Szczygielski. [Up or down? Short-term reversal, momentum, and liquidity effects in cryptocurrency markets](https://doi.org/10.1016/j.irfa.2021.101908), 2021.
10. Z. Wen, E. Bouri, Y. Xu, Y. Zhao. [Intraday return predictability in the cryptocurrency markets: Momentum, reversal, or both](https://doi.org/10.1016/j.najef.2022.101733), 2022.
11. M. Schmeling, A. Schrimpf, K. Todorov. [Crypto carry](https://www.bis.org/publications/working-paper-1087-crypto-carry), BIS WP 1087, 2023. Baza futures și poziția cash-and-carry.
12. R. Cont, A. Kukanov, S. Stoikov. [The Price Impact of Order Book Events](https://arxiv.org/abs/1011.6402), preprint 2010, Journal of Financial Econometrics 2014. Mecanica OFI pe date de acțiuni.
13. T. Kurihara, T. Matsumoto. [Price Transmission from Bitcoin to Altcoins](https://doi.org/10.1007/s10690-026-09589-z), 2026. Evidență cu intervale de un minut.
14. P. R. Hansen, C. Kim, W. Kimbrough. [Periodicity in Cryptocurrency Volatility and Liquidity](https://doi.org/10.1093/jjfinec/nbac034), volum publicat în 2024.
15. L. Gao, Y. Han, S. Zhengzi Li, G. Zhou. [Market Intraday Momentum](https://profiles.wustl.edu/en/publications/market-intraday-momentum/), JFE 2018. Definiția exactă a primei jumătăți de oră include mișcarea overnight.
16. S. Heston, R. Korajczyk, R. Sadka. [Intraday Patterns in the Cross-Section of Stock Returns](https://www.kellogg.northwestern.edu/academics-research/research/detail/2010/intraday-patterns-in-the-cross-section-of-stock-returns/), Journal of Finance 2010.

---

## E. Bibliografie și metode · sursele 17–34

17. Y. Chi, Q. Chu, W. Hao. [Return and Volatility Forecasting Using On-Chain Flows in Cryptocurrency Markets](https://arxiv.org/abs/2411.06327), preprint 2024. Date ETH/BTC/USDT pe 1–6 h.
18. Coin Metrics. [Community Data](https://github.com/coinmetrics/product-docs/blob/master/docs/packages/coin-metrics-community-data.md). Verifică pentru fiecare metrică frecvența, accesul și istoricul reviziilor.
19. J. Xu, B. Livshits. [The Anatomy of a Cryptocurrency Pump-and-Dump Scheme](https://www.usenix.org/conference/usenixsecurity19/presentation/xu-jiahua), USENIX Security 2019.
20. D. Araci. [FinBERT: Financial Sentiment Analysis with Pre-trained Language Models](https://arxiv.org/abs/1908.10063), 2019. [Fișa greutăților ProsusAI/finbert](https://huggingface.co/ProsusAI/finbert).
21. ElKulako. [CryptoBERT, fișa oficială](https://huggingface.co/ElKulako/cryptobert). Etichete, proveniența StockTwits și licența afișată.
22. US SEC. [EDGAR Application Programming Interfaces](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). Filings și date de publicare; identifică aplicația în User-Agent conform politicii SEC.
23. GDELT Project. [DOC 2.0 API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/amp/). Arhiva și ora primei observări trebuie distinse de disponibilitatea în sistemul local.
24. A. C. MacKinlay. [Event Studies in Economics and Finance](https://ideas.repec.org/a/aea/jeclit/v35y1997i1p13-39.html), Journal of Economic Literature 1997. Pentru tonul presei: P. Tetlock, [Giving Content to Investor Sentiment](https://doi.org/10.1111/j.1540-6261.2007.01232.x), 2007.
25. T. Moskowitz, Y. H. Ooi, L. H. Pedersen. [Time Series Momentum](https://www.aqr.com/insights/research/journal-article/time-series-momentum), JFE 2012.
26. A. Moreira, T. Muir. [Volatility-Managed Portfolios](https://www.nber.org/papers/w22208), NBER 2016, Journal of Finance 2017.
27. E. O. Thorp. [The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market](https://sites.oxy.edu/lengyel/M330/thorp/paper1.pdf). Principiul maximizării creșterii logaritmice și riscul estimării greșite a avantajului.
28. M. López de Prado. [Advances in Financial Machine Learning](https://www.wiley.com/en-us/advances-in-financial-machine-learning-p-9781119482086), Wiley 2018. Purging, embargo, CPCV și meta-labeling.
29. D. H. Bailey, M. López de Prado. [The Deflated Sharpe Ratio](https://doi.org/10.2139/ssrn.2460551), 2014. Selecție și nonnormalitate.
30. D. H. Bailey, J. Borwein, M. López de Prado, Q. J. Zhu. [The Probability of Backtest Overfitting](https://doi.org/10.21314/jcf.2016.322), Journal of Computational Finance. CSCV și rangul OOS al câștigătorului.
31. A. W. Lo. [The Statistics of Sharpe Ratios](https://ideas.repec.org/a/taf/ufajxx/v58y2002i4p36-52.html), 2002. Autocorelație, eșantionare și anualizare.
32. P. R. Hansen, testul Superior Predictive Ability (2005). [Implementare arch.bootstrap.SPA](https://arch.readthedocs.io/en/stable/multiple-comparison/generated/arch.bootstrap.SPA.html). Pentru comparații multiple și bootstrap în blocuri.
33. Alpaca. [Market Data FAQ](https://docs.alpaca.markets/us/v1.1/docs/market-data-faq) și [tipuri de feed și SDK](https://alpacahq.github.io/alpaca-trade-api-js/market-data/). IEX gratuit are acoperirea unei burse.
34. Microsoft. [ONNX Runtime, quantization](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html). Verifică local diferența de clasificare și latența înainte de schimbarea runtime-ului.

---

## E. Practicieni și instrumente · sursele 35–44

35. W. Buffett. [Berkshire Hathaway, scrisoare 1988](https://www.berkshirehathaway.com/letters/1988.html). Orizont și criterii de selecție.
36. J. Livermore. [How to Trade in Stocks](https://www.harvard.com/book/9781946963024), original 1940. Puncte pivot și observarea reacției.
37. C. Faith, [The Original Turtle Trading Rules, referință](https://www.turtletrader.com/rules/); Way of the Turtle, 2007. Canale și dimensionarea riscului.
38. J. Schwager. [Market Wizards](https://www.wiley.com/en-us/market-wizards-interviews-with-top-traders-updated-p-9781118273050), original 1989, și [The New Market Wizards](https://www.wiley.com/en-gb/the-new-market-wizards-conversations-with-america%27s-top-traders-p-9781592803378), original 1992. Interviurile documentează practica declarată.
39. J. Simons. [Interviu TED, The mathematician who cracked Wall Street](https://www.ted.com/talks/jim_simons_the_mathematician_who_cracked_wall_street?view=transcript), 2015. Context metodologic.
40. L. Williams. [Long-Term Secrets to Short-Term Trading](https://onlinelibrary.wiley.com/doi/book/10.1002/9781119200789). L. B. Raschke și L. Connors, Street Smarts, 1995, [pagina autoarei](https://lindaraschke.net/recommended-reading/).
41. DefiLlama. [Unlocks and vesting schedules](https://defillama.com/unlocks). Portal de identificare, cu acces API separat; confirmarea istorică rămâne la documentul original al proiectului.
42. [Fragmentation, Price Formation and Cross-Impact in Bitcoin Markets](https://doi.org/10.1080/1350486X.2022.2080083), publicare online 2022. Efecte la frecvență înaltă între venue-uri, cu costuri și latențe importante.
43. [Kronos: A Foundation Model for the Language of Financial Markets](https://arxiv.org/abs/2508.02739), 2025, și [model card Kronos-base](https://huggingface.co/NeoQuasar/Kronos-base). Referință pentru reproducerea modelului, fără validare economică locală.

44. Z. Wu, E. Pinsky. [On the Performance of Lagged Momentum and Reversal Strategies Across Daytime and Overnight Sessions in Bitcoin and Ethereum Cryptocurrencies](https://doi.org/10.3390/jrfm19090692), 2026. Sensibilități de cost, teste pereche și selecție cronologică.

**Ordinea de lucru pentru prima zi.** În primele 2 ore, reconstruiește costurile și semnul la 20 de poziții, inclusiv 5 shorturi și 5 poziții cu hedge dacă există. În orele 3–4, desenează decilele OOF și separă rezultatul relativ de direcția BTC. În orele 5–6, rulează cele patru celule ale experimentului 1 pe aceleași cohorte și apoi cu capital comun pe fiecare traseu. În orele 7–8, îngheață controlul, pornește capturile point-in-time și preînregistrează experimentele eligibile. În cazul în care lipsesc fill-uri/cotații pentru audit, cuantifică diferența între scenariile executabile și proxy înainte să optimizezi modele.

**Rezultatul pe care merită să îl urmărești după prima zi.** Un singur tabel pe cele două ferestre și pe traseul continuu: tranzacții, zile active, randament de cont, P&L factor, P&L de selecție, cost total, funding, hedge, beta reziduală, DD și incertitudine. Dacă nu poți reconcilia aceste coloane cu equity, explicația pentru +30,5% este încă deschisă. Dacă le poți reconcilia și selecția rămâne profitabilă la frecvența cerută, ai un candidat precis pentru testul de 90 de zile.

