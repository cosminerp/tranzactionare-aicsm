# MANDAT EXECUTABIL DE DEZVOLTARE
# PARIU AI - AUTONOMOUS TRADING COMPANY

Data: 10 decembrie 2026 | Destinatar: Claude, agent de dezvoltare software
Repository: https://github.com/cosminerp/tranzactionare-aicsm
Referinta auditata: f3352b7e8d17b0939b1fc249b6c06390fbabe954

## 0. Misiune, limite si definitia finalizarii

Transforma Pariu AI dintr-un motor unic de semnale intr-o companie digitala de trading cantitativ, autonoma operational, cu mai multe inteligente specializate, birouri de trading, cercetare, finante, risc independent, executie si audit. Nu construi o simulare de organigrama cu agenti care doar converseaza: fiecare functie trebuie sa aiba intrari, stare, algoritm, iesiri, autoritate, responsabilitate, teste si rezultate masurabile. O inteligenta poate fi un model statistic, o retea neurala, un agent de cercetare, un serviciu determinist sau o combinatie. Nu este necesar un LLM separat pentru fiecare rol.

Scop de cercetare: randament net mediu de 2% pe zi la nivelul capitalului companiei, cu frecventa substantiala si diversitate, LONG si SHORT, fara falsificarea datelor, crestere artificiala a levierului sau risc disproportionat. Nu este un rezultat garantat, nici obligatie zilnica. Maximizeaza avantajul demonstrat si robustetea, nu randamentul unei singure zile. Un rezultat de 2% pe zi capitalizat ar insemna circa 1.377 ori capitalul initial intr-un an; trateaza-l ca ipoteza de cercetare extrem de ambitioasa. Daca nu exista avantaj, raporteaza-l, nu forta ordine.

Capitalul companiei este exclusiv capitalul existent. Nu cere depuneri, credite, investitori, transferuri, mariri de buget, abonamente platite sau chei suplimentare. Nu efectua retrageri, transferuri si nu contacta persoane. Nu activa modul real si nu modifica limitele de risc aprobate de proprietar. Conturile virtuale de cercetare pot simula ipoteze in paralel, dar nu sunt capital disponibil. Pastreaza separarea dintre cercetare, DEMO de explorare, DEMO certificat si viitorul LIVE. Nu promova automat un model pe bani reali. Mandatul anterior ramane valabil; acesta il extinde.

Lucreaza efectiv in cod, in pasi verificabili. Nu raspunde numai cu plan sau cu prezentare. Daca exista o solutie tehnica mai buna decat cea propusa aici, argumenteaz-o, implementeaz-o incremental si dovedeste superioritatea in teste comparabile. Nu pretinde ca ai lucrat intre sesiuni daca nu a existat un proces real de executie.

## 1. Pornire: inventar, baseline, protectie

1. Citeste AGENTS.md daca exista, README, PLAN_CERCETARE.md, MANDAT_GENERATIA_URMATOARE.md, PROTOCOL_CERCETARE.md, AUDIT.md si jurnalele. Identifica starea actuala locala, commitul si diferentele fata de GitHub. Nu presupune ca raportul de lucru este egal cu codul publicat.
2. In auditul din 10.12, GitHub avea un singur commit nou fata de 9.12: M6a (martor la adaugarea neuronului) si M1a (eticheta la minut cu intrare la bara urmatoare). R4/R8 erau raportate in plan, dar radar_retea.py, test_radar_06.py, test_ai_22.py si implementarea precizie_context nu erau in snapshotul auditat. Verifica daca exista local; sincronizeaza fara chei, baze brute sau secrete. Nu dubla componentele existente.
3. Ingheata baseline-ul: SHA, hash configuratie, model, date, univers, comisioane, versiuni dependinte, rezultate per desk si total. Salveaza backup verificat si testeaza restaurarea. Nu sterge datele existente, contul demo sau istoricul de tranzactionare.
4. Repara criticile precedente: bid/ask bounce, preturi vechi, etichete neexecutabile, costuri neuniforme, selectie de experti validati in locul ansamblului, _last_eval_id care poate omite maturizari tarzii, stergerea istoricului comparatorului, stopuri si reconciliere reala, diferenta hedge DEMO/LIVE, ocolirea portii reale, multiplicator risc si piramidare.
5. In neuronal.py schimba versionarea etichetelor: schema curenta poate amesteca predictii dinainte si dupa modificarea orizontului. Foloseste label_version, feature_version, model_id, available_at si maturity_at. Nu evalua predictii vechi cu definitii noi. Compara modelul nou si martorul cu aceleasi date, epoci, seed-uri pereche si buget de calcul. Pastreaza campionul inghetat daca noua antrenare il degradeaza. Fereastra folosita repetat la selectie nu este test final independent.
6. In wsfeed.py ticker-ul suprascrie REST in engine._get_tickers, dar snapshot-ul WS nu pastreaza explicit bid/ask/mid. Completeaza campurile, sursa, timestamp-ul bursei si al receptiei, si nu permite unui mesaj vechi sa inlocuiasca o cotatie proaspata. Nu estima spreadul lipsa drept 5 pb ca si cum ar fi observat. Lipsa datelor trebuie marcata.

## 2. Constitutia companiei: organigrama si autoritate

Proprietarul este singurul care poate schimba capitalul, limitele majore, drepturile de acces, entitatile de tranzactionare si aprobarea LIVE. Niciun agent nu isi aproba singur experimentul, strategia si executia.

| Rol | Responsabilitate software | Autoritate si iesiri |
|---|---|---|
| CEO AI | Coordonare, obiective, alocare de resurse de calcul, rapoarte, managementul blocajelor | Decide prioritati de cercetare, nu transmite ordine si nu modifica limitele proprietarului |
| COO AI | Orchestrator operational, sarcini, cozi, dependinte, recuperare | Reia joburi, opreste componente defecte, mentine disponibilitatea |
| CIO AI | Compararea oportunitatilor si alocarea portofoliului | Propune target positions si bugete virtuale, nu ocoleste RiskGate |
| CRO AI | Control independent de risc, stres, marja, expuneri, stopuri | Veto obligatoriu, reduce riscul, blocheaza intrari; nu poate fi dezactivat de CEO sau traderi |
| CFO AI | Registru, equity, P&L, costuri, expunere, bugete | Reconciliere si certificare financiara; nicio depunere/retragere |
| CTO AI | Infrastructura, performanta, securitate, deployment | Izoleaza workerii, ruleaza CI, rollback, gestioneaza resurse aprobate |
| Chief Quant AI | Cercetare, arhitecturi, selectie de caracteristici si ipoteze | Experimente reproductibile, nu aprobare LIVE |
| Chief Data Officer AI | Ingestie, calitate, catalog, provenienta, istorice | Marcheaza datele lipsa sau stale; interzice folosirea datelor neverificate |
| Head of Execution AI | Sistem OMS/EMS, simulare, costuri, protectie | Doar brokerul autorizat poate trimite ordine aprobate, in mediul permis |
| Chief Auditor AI | Model risk, verificari independente, audit, regresii | Poate bloca promovarea, emite constatari, nu isi modifica propriile criterii |
| Chief Strategy Officer AI | Identificare familii de strategii, piete si oportunitati noi | Propune proiecte si ipoteze, fara acces la ordine sau la capital real |
| Director Academia AI | Invatare continua, examene, competitie, memorie | Coordoneaza campioni/candidati, mentine registrele incercarilor |
| Compliance & Security | Eligibilitate pe cont, limite contract, integritatea sistemului | Veto pentru piata nepermisa, date neautorizate sau comportament nesigur |

CEO si CIO nu au acces direct la broker. CRO si Audit sunt independente de P&L-ul birourilor si de algoritmul care propune o pozitie. In rularea finala, accesul la chei este limitat la serviciul de executie, nu la modele sau LLM.

## 3. Diviziile de trading - 20 de birouri initiale, extensibile

Acesta este catalogul propus, nu o lista de instrumente presupuse disponibile. Inregistreaza fiecare contract cu metadata reala. Un desk poate fi activ, shadow, research_only sau suspended. Nu crea artificial instrumente si nu folosi numele unei actiuni spot ca dovada ca derivatul este disponibil in contul SEE. FX poate fi cercetat, dar Kraken indica restrictii pentru rezidentii UE la FX perpetual futures. Verifica permanent eligibilitatea contului si specificatiile bursei. Pentru birourile cu putine instrumente valide, cerceteaza semnalele externe si foloseste shadow, nu ordine.

| ID | Birou specializat | Informatii / context de specialitate |
|---|---|---|
| C01 | Crypto majors | BTC, ETH, funding, open interest, lichidari, fluxuri, factor crypto |
| C02 | Infrastructura blockchain | L1/L2, ecosisteme, activitate, evenimente de protocol, corelatii |
| C03 | DeFi | protocoale, fluxuri, evenimente, riscuri de lichiditate |
| C04 | Altcoins si active emergente | lichiditate, listari, delistari, regimuri si evenimente |
| E01 | AI si semiconductori | cicluri hardware, rezultate, capex, lant de aprovizionare |
| E02 | Software si tehnologie | rezultate, evaluari, momentum sectorial, ghidaj |
| E03 | Financiar si fintech | dobanzi, credit, piete, rezultate, expunere crypto |
| E04 | Industrie | productie, transport, comenzi, ciclu economic |
| E05 | Energie - actiuni | petrol/gaze, costuri, marje, rezultate |
| E06 | Sanatate | rezultate, aprobari si evenimente specifice |
| E07 | Consum | rezultate, cerere, inflatie, sezonalitate |
| E08 | Comunicatii si alte sectoare | venituri, evenimente si caracteristici sectoriale |
| R01 | Metale pretioase | dolar, randamente reale, aur/argint, riscuri macro |
| R02 | Metale industriale | cerere, oferta, ciclu industrial, stocuri |
| R03 | Petrol si gaze | stocuri, productie, vreme, curbe, evenimente geopolitice |
| R04 | Agricultura | sezonalitate, oferta, vreme, rapoarte; research_only daca nu sunt contracte eligibile |
| I01 | Indici americani | factor piata, sectoare, macro, sesiuni, breadth |
| I02 | Indici internationali | sesiuni, fusuri orare, factori regionali si valutari |
| S01 | Macro si cross-asset | relatii BTC/equities/indici/marfuri/FX/dobanzi, regim global |
| S02 | Valoare relativa / arbitraj statistic | selectie relativa, baza, perechi si cosuri acoperite, costuri pe ambele picioare |

Adauga un serviciu comun Microstructure & Execution Research care studiaza order flow, slippage, adverse selection si costuri pentru toate birourile; poate deveni desk distinct doar dupa demonstratie. Atribuie fiecarui instrument un desk primar pentru ownership si tag-uri secundare pentru cercetare. Evita ordinele duplicate provenite din suprapuneri. Desk-urile speciale pot propune hedges sau cosuri, dar CIO trebuie sa consolideze toate picioarele la nivel de simbol.

### 3.1. Echipa fiecarui desk

Fiecare desk are un Head Trader AI, un analist cantitativ, un analist de piata/fundamente, un analist de stiri/evenimente, un analist de microstructura, un specialist LONG, un specialist SHORT, un specialist relative-value unde este relevant, un manager de pozitii si un cercetator de strategii. Risc, CFO si Audit raman centrale, independente. Analistii pot partaja modele generale, dar trebuie sa aiba context, memorie, performanta si rezultate separate. Nu copia acelasi semnal in zece agenti si nu numara vocile corelate drept dovezi independente.

Fiecare desk are 3-5 familii de strategii ca punct de pornire (trend/momentum, reversie, evenimente, valoare relativa si microstructura unde sunt relevante), cu campion, candidati, control aleator si control simplu. Aceste familii sunt ipoteze, nu reguli obligatorii de cumparare. Desk-urile pot crea si elimina candidati pe baza dovezilor. Un Head Trader primeste de la analisti distributii si dovezi, nu doar voturi directionale.

Desk-urile au cont virtual propriu, cu jurnal si equity, plus variante experimentale independente. Conturile de test pot porni cu capital egal pentru comparabilitate, dar suma lor NU este capitalul companiei. Alocarea portofoliului integrat respecta suma capitalului disponibil o singura data.

## 4. Fluxul decizional - o companie care gandeste simultan

Flux: Date verificate -> analisti -> modele/strategii -> Head Trader -> CIO/Portfolio Allocator -> CRO -> OMS/EMS -> broker autorizat -> fills -> contabilitate -> audit -> feedback catre cercetare.

La fiecare ciclu, fiecare desk scaneaza TOATE instrumentele proprii eligibile, evalueaza LONG, SHORT si HOLD/ABSTAIN, apoi produce lista celor mai bune 1-2 idei LONG si 1-2 idei SHORT, daca exista. Pentru cosuri, listeaza toate picioarele, raporturile si riscul. Nu confunda o lista de idei cu ordine aprobate.

In conturile shadow, evalueaza continuu si top 1/top 2 pe fiecare sens, inclusiv variante cu avantaj estimat negativ, etichetate explicit EXPERIMENT. In DEMO operational, CIO poate selecta mai multe oportunitati distincte in limitele aprobate, fara plafon arbitrar de cinci pozitii, dar si fara obligatie de ordine pe fiecare desk. In LIVE viitor, numai o oportunitate cu avantaj demonstrat si aprobare de risc poate ajunge la broker. Nu forta LONG si SHORT in aceeasi proportie; evalueaza ambele sensuri, dar lasa dovezile sa decida. Nu numara scenariile virtuale drept tranzactii de executie.

### 4.1. Contracte de date obligatorii

Propunere de schema (adapteaza la repo, cu migrari compatibile):

MarketSnapshot: instrument_id, exchange_id, desk_id, event_ts, received_ts, available_at, bid, ask, mid, mark, index, book_levels, volume, open_interest, funding, source, quality_flags, session_state.

Opportunity: opportunity_id, desk_id, strategy_id, model_id, instrument_id, leg_ids, decision_ts, expiry_ts, horizon, direction, expected_gross_bps, expected_cost_bps, expected_net_bps, q05/q50/q95, probability_net_positive, expected_shortfall, uncertainty, liquidity, factor_exposure, evidence_refs, feature_version, label_version, invalidation_conditions.

PortfolioIntent: intent_id, opportunity_ids, target_position_by_instrument, delta_qty, expected_turnover, factor_exposures, margin, estimated_cost, risk_budget_id, decision_ts, expiry_ts, reason.

RiskVerdict: verdict_id, intent_id, approved_qty, status, reasons, observed_risk, risk_limits_version, as_of, expires_at.

OrderIntent: client_order_id unic, risk_verdict_id, instrument_id, side, qty, order_type, limit/stop, reduce_only, deadline, idempotency_key, status.

PositionThesis: position_id, originating_desk, strategies, opened_at, initial_forecast, latest_forecast, initial_horizon, next_review, invalidation_conditions, protection_state, model_versions, capital_at_risk, explanation_refs.

ExecutionEvent: order_id, exchange_order_id, fill_id, fill_ts, qty, fill_price, fee, funding, reference_bid/ask/mid, slippage, source, event_id.

ResearchTrial: trial_id, parent_trial, model/code/data/config_hash, timestamp, hypothesis, hyperparameters, train/validation/test ranges, seed, resources, metrics, outcome, rejection_reason.

Toate mesajele au schema_version, correlation_id si timestamp UTC. Foloseste append-only pentru evenimente, deduplicare si chei de idempotenta. Mentinerea unei stari curente nu permite rescrierea istoriei.

## 5. Managementul dinamic al pozitiilor - esential, inclusiv LONG

O pozitie deschisa NU este o decizie permanenta. Agentul Position Manager raspunde de fiecare teza pe toata durata pozitiei. Nu confunda LONG cu termen lung; LONG indica sensul, nu durata. O pozitie poate fi LONG pentru minute, ore sau zile doar daca orizontul respectiv a fost cercetat si aprobat in configuratie. Aceeasi regula pentru SHORT.

Foloseste reevaluare pe evenimente (schimbare semnal, regim, stire relevanta, spread, lichiditate, funding, risc, schimbare sesiune) si periodica, cu frecventa adaptata orizontului si costului. Propuneri de cercetare: monitorizare protectie pe tick/event; reevaluare semnale scurte la 5-15 minute; revizuire orizont 1h-6h la 15-60 minute; revizuire completa la schimbarea sesiunii si zilnic pentru pozitii mai lungi. Masoara frecventa potrivita; nu impune acelasi interval tuturor strategiilor. Starea pozitiei si stopurile de protectie trebuie monitorizate separat de antrenare.

La fiecare review, recalculeaza pe baza informatiilor disponibile acum, fara bias de la intrare: distributia randamentului ramas, probabilitatea de profit, costul marginal de a mentine vs reduce vs inchide, riscul, marja, oportunitatea de inlocuire si factorii care au invalidat teza. Compara cu alternativa de cash; nu urmari recuperarea pierderii, nu folosi pretul de intrare ca argument pentru a mentine. Nu rasturna o pozitie doar pentru zgomot sau pentru ca alt model are un scor marginal mai mare. Schimbarea de sens trebuie sa aiba avantaj dupa costurile de iesire si reintrare si aprobare independenta.

Actiuni permise: HOLD, REDUCE, EXIT, REBALANCE_HEDGE, ADD doar daca politica aprobata permite si riscul total ramane in limite, REVERSE prin exit confirmat si intentie noua. Protectia si stopurile nu pot fi slabite pentru a evita recunoasterea unei pierderi. Daca teza expira, re-evalueaz-o; o prelungire nu este automata si nu reseteaza artificial durata sau riscul. Daca datele sunt vechi, blocheaza intrari, mentine protectia, declanseaza procedura de risc. Daca CRO emite veto, brokerul nu poate primi ordinul de crestere a expunerii.

Exemplu de test, date sintetice: un desk E01 deschide virtual LONG, ulterior o schimbare verificata de context reduce E_net si creste pierderea de coada. Managerul trebuie sa produca REDUCE/EXIT conform politicii validate, nu sa mentina pozitia pentru ca modelul de ieri era optimist. Testeaza simetric SHORT si cazurile de hold justificat. Nu pretinde ca o reevaluare garanteaza profit.

## 6. CIO: portofoliu, diversitate, alocarea capitalului

Compania trebuie sa invete sa selecteze oportunitatile dintre desk-uri, nu sa insumeze toate ordinele. Normalizeaza avantajul estimat pe notional si capital, orizont, cost, volatilitate si incertitudine. Estimeaza expunerile comune (BTC, piata de actiuni, sector, energie, dolar etc.), corelatiile cu regularizare, riscul de coada, lichiditate si marja. Diferite simboluri nu inseamna neaparat pariuri independente. Acoperirea trebuie verificata pe cantitate, expunere si executie, nu doar declarata.

Model de cercetare pentru alocare: maximizeaza sum(w_i * mu_net_i) - lambda * w^T Sigma w - cost_marginal(delta_w) - penalizare_incertitudine, cu restrictii hard pentru marja, gross/net exposure, factori/sectoare, corelatie, lichiditate, risc pe pozitie, stop total si stop zilnic aprobate. Evita dubla includere a costului daca mu_net include deja costul de intrare/iesire. Lambda si politica de alocare se valideaza, nu se aleg pentru a fabrica rezultatul. Compara alocare egala, risk parity si optimizare regularizata pe aceleasi oportunitati. Pentru semnale slabe se pastreaza cash.

CIO tine evidenta bugetelor in capital si risc. Nu se deschid mai multe pozitii decat permite capitalul existent; daca sunt multe idei bune, se poate repartiza capitalul in pozitii mai mici doar daca sunt executabile si costurile nu distrug avantajul. Marirea automata a numarului de pozitii nu este indicator de progres. Desk-urile care isi dovedesc valoarea neta, diversificarea si stabilitatea pot primi mai mult buget virtual printr-o politica testata; nu confunda un desk castigatoare ieri cu unul superior statistic. Controleaza riscul concentrarii pe un singur model/semnal.

## 7. CRO, CFO, brokerii si audit independent

CRO: veto hard, fail-closed la date/cont/reconciliere nesigure, buget de risc cu toate costurile inclusiv gaps, margin/liquidation buffer, stres comun (BTC/indice/sector), pierdere simultana si lipsa lichiditatii. Verifica max leverage pe simbol si la nivel de cont, inclusiv limitele proprietarului. Limita pe pozitie este hard cap chiar daca meta-modelul emite 1.5x. Nicio crestere de risc din cauza tintei 2%. Limitele relaxate din DEMO exploratoriu nu se importa in DEMO certificat sau LIVE. Aprobarea expira si se revoca daca starea pietei se schimba. Pastreaza kill switch independent.

CFO: registru append-only cu fees, funding, fills, hedge, P&L realizat/nerealizat, spread/slippage si reconciliere cu sursa de adevar. Identitati contabile pe desk si companie, suma P&L atribuibil = total net, fara dublari. Capital extern = zero in test; orice flux de numerar extern invalideaza comparatia neta pana la reconciliere. Atribuie rezultatul factorilor comuni vs selectie, costurilor si strategiilor; marcheaza estimarile. Nu numara P&L nerealizat drept realizat si nu raporta comisioane omitand intrarea sau iesirea.

Head of Execution: un broker virtual central pentru conturile simulate si un adaptor LIVE separat, dezactivat implicit. Construieste OMS (order lifecycle) si EMS (executie) cu client_order_id persistent, idempotenta, retry sigur, rate limits, prioritate la exit, partial fills, ordine respinse, reconectare, reconciliere, protectie reduce_only. Nu anula stopurile existente inainte de confirmarea inchiderii sau a protectiei echivalente; verifica pretul, cantitatea, sensul, instrumentul si starea stopului. Nu folosi preturi fictive drept fills reale. Nu simula ordine limitate ca si cum toate s-ar umple. Nu implementa wash trading, spoofing, layering sau alte comportamente manipulative. Testeaza in simulator si, daca deja autorizat, in sandbox exchange, nu cu bani reali.

Audit: citeste evenimente si artefacte independent de generatorul modelului. Verifica leakage, selectie dupa rezultat, contabilitate, costuri, calibrare, survivorship, regimuri, robustete si respectarea veto-ului. Validarea ansamblului complet nu se reduce la faptul ca o singura voce a trecut testul. Auditul semneaza raportul cu model/code/data hashes si are putere de blocare. Nu poate rescrie ulterior un rezultat slab.

## 8. Data Office: vederea companiei si memoria permanenta

Ingestie comuna, nu 20 de desk-uri care fac aceeasi cerere. Verifica API oficial Kraken, catalog si cont SEE, sesiuni si restrictii ale instrumentelor, tick/lot, corporate actions, calendar macro. Distinge instrumentul de tranzactionat, sursa de referinta si piata de cercetare.

Colecteaza bid, ask, mid, mark, index, order book, trade flow, volume, open interest, funding, basis, date de lichidare unde exista, stiri first_seen, indicatori macro si istorice point-in-time. Datele revizuite ulterior nu pot fi considerate cunoscute anterior. Trateaza lipsa, gap-uri, duplicat, timestamp, latenta, simbol schimbat, split/dividend, listare/delistare, stale feed, inchidere sesiune, spread anormal. Nu presupune ca toate feed-urile sau toate datele sunt disponibile gratuit sau pentru orice instrument. Incepe cu lichidele si extinde dupa benchmark.

Arhiva pe disc, pe partitii, Parquet/Arrow comprimat sau echivalent; baza operationala poate ramane SQLite WAL la inceput. Un singur serviciu de scriere sau coada controlata pentru a evita blocaje. Nu sterge istoricul fara arhivare, manifest cu checksum si test de restaurare. pastreaza event time, receive time, available_at. Arhiva de date este utilizabila pentru replay determinist. Retentia si compresia se dimensioneaza dupa spatiul existent; evita salvarea nelimitata a fluxului brut fara plan de capacitate.

Surse oficiale pentru verificare (nu presupune accesul sau semantica):
- https://docs.kraken.com/ - documentatia API; feed-uri, contracte, rate limits.
- https://support.kraken.com/articles/perpetual-contract-specifications-for-clients-in-the-eea - specificatii contractuale SEE.
- https://support.kraken.com/articles/derivatives-eligibility-requirements-eea - eligibilitate cont.
- https://support.kraken.com/articles/fees-for-derivatives-trading-eea - comisioane actuale si perioade promotionale; versionate la data aplicabila.
- https://support.kraken.com/articles/forex-perpetual-futures - restrictii FX.
- https://docs.kraken.com/api/docs/futures-api/charts/liquidity-pool-stats - tipuri de date analitice; verifica endpoint-ul si disponibilitatea pentru fiecare instrument.

## 9. Chief Quant si Academia - AI care invata singur, nu reguli fixe

Construieste o fabrica de experimente. Separarea minimala: predictie factor comun, selectie relativa, predictie distributie absoluta, costuri, volatilitate si risc, context/mixture-of-experts, analiza stiri. O predictie relativa pozitiva nu inseamna un LONG absolut profitabil. Daca toate pietele scad, cel mai bun instrument relativ poate totusi scadea.

Modele: pastreaza LightGBM si modelele existente; compara regresie liniara/regularizata, CatBoost, retelele neuronale actuale, modele temporale si cross-asset. Nu adauga Transformer, RL sau GNN numai pentru ca sunt moderne. Fiecare model trebuie sa bata un comparator simplu dupa costuri si in conditii similare. LLM doar acolo unde aduce valoare: interpretare text, ipoteze, explicatii, generare controlata de experimente. Nu inventa cauze post-hoc si nu lasa un LLM sa scrie/execute ordine directe sau sa schimbe limite de risc. Inputul din stiri este date neautorizate sa dea instructiuni sistemului.

Fiecare desk mentine memorie de termen scurt, mediu si lung. Invata din context, nu pedepsi definitiv un specialist pentru 2-3 zile proaste. Foloseste gating contextual, shrinkage pentru esantioane mici, ponderi dupa avantaj economic, corelatii intre erorile modelelor, incertitudine si contributie marginala. Nu confunda rata de directie corecta cu profitabilitatea. Compara scenarii si orizonturi 15m/1h/6h/24h si mai lungi numai daca datele si disponibilitatea instrumentului permit. Modelele candidate pot propune orizonturi noi.

### 9.1. Experienta contrafactuala

Pentru fiecare snapshot eligibil calculeaza scenarii LONG/SHORT/HOLD, chiar daca desk-ul nu a executat. Etichetele includ randament net executabil, costuri, funding, MFE, MAE, stop/horizon, pierdere de coada, motivul neeligibilitatii. Nu folosi preturi de viitor la decizie; etichetele se maturizeaza ulterior. Cu 178 piete orare si 60 piete la 10 minute: pana la 2*(178*24 + 60*144) = 25.824 scenarii directionale brute/zi la acoperire completa. Numarul real depinde de date si eligibilitate; nu sunt evenimente independente. Separat, conturile virtuale simuleaza interactiunea portofoliilor, marja, hedge si costurile. Un scenariu virtual nu este tranzactie reala/demo executata.

### 9.2. Examinare si promovare

Pipeline: ipoteza -> dataset point-in-time -> antrenare -> validare purjata/embargo dupa maturizarea etichetelor -> comparator -> test separat si inghetat -> shadow live -> validare independenta -> promovare DEMO -> monitorizare -> rollback daca se degradeaza. Pastreaza toate incercarile, inclusiv esuate si toate variantele folosite pentru selectie, cu ID-uri imuabile. Foloseste bootstrap pe blocuri si HAC, corectii multiple (Holm/SPA/DSR conform metodologiei), regimuri si intervale de incredere, costuri stresate 2x, evaluare pe zile/portofoliu; verifica si frecventa/capacitatea. Nu recicla testul final in optimizare, nu repeta zilnic o poarta nominala de 95% fara a controla eroarea secventiala. Nu scurta unilateral validarea de 90 zile/620 tranzactii folosita anterior; orice schimbare a protocolului necesita aprobare explicita si metoda statistica preregistrata. Poarta LIVE ramane inchisa.

Creeaza benchmark-uri de referinta: cash, LONG-only/SHORT-only simple unde relevante, random matched-frequency/matched-risk, model simplu, campion existent, strategii fara informatia noua. Pastreaza toate rezultatele negative. Raporteaza imbunatatirea pe acelasi interval si aceleasi costuri. Nu considera numarul de neuroni, agenti sau teste drept progres.

## 10. Tehnologie: arhitectura incrementala si performanta

Nu rescrie tot proiectul si nu destabiliza aplicatia care ruleaza. Propunere de pachet `pariuai/company/` (numele se pot adapta):

```
company/
  registry.py             # instrumente, desk-uri, modele, ownership, drepturi
  contracts.py            # mesaje tipizate si validari
  orchestration.py        # COO/CEO: joburi, dependinte, health, bugete
  market_data.py          # adaptor peste feed/store existente
  desks/base.py           # interfata Desk, HeadTrader, analisti
  desks/crypto.py
  desks/equities.py
  desks/commodities.py
  desks/indices.py
  desks/cross_asset.py
  portfolio.py            # CIO, netting, bugete, propuneri
  positions.py            # PositionThesis si reevaluare dinamica
  risk_control.py         # adaptor la RiskGate si controale independente
  execution.py            # OMS/EMS peste broker existent
  finance.py              # adaptor la contabilitate, P&L pe desk
  research.py             # Academia, trials, promotion, rollback
  audit.py                # verificari independente
  dashboard.py            # organigrama operationala, rapoarte
```

Interfata comuna: Desk.analyze(snapshot, context) -> forecasts; Desk.propose(forecasts) -> opportunities; CIO.allocate(opportunities, portfolio) -> intents; CRO.assess(intent, risk_state) -> verdict; EMS.execute(verdict) -> execution events; PositionManager.review(position, snapshot) -> proposed action. Defineste versiuni si validari de date. Registry gestioneaza modelele, strategiile, desk-urile si starea operationala. Implementare compatibila cu Windows si Python existent. Pastreaza API-ul vechi pana la migrare. Foloseste worker pool limitat de hardware, streaming/event-driven, cozi cu backpressure, cache de trasaturi partajate, proces separat pentru antrenarea costisitoare, timere monotone si priority queue pentru risc/exit. Niciun experiment nu trebuie sa blocheze brokerul sau stopurile. Daca exista GPU local, testeaza utilitatea lui; nu cumpara resurse cloud fara acord. Daca accesul din Claude este doar la repository, ruleaza testele locale disponibile si marcheaza probele de statie ca neexecutate.

Defineste SLO-uri si masoara P50/P95/P99: data freshness, lag feed, latency inference, opportunity->risk verdict, order submit->ack/fill, recovery time. Tinta de cercetare pentru evaluare rapida: p95 sub 1s pentru decizie pe snapshot deja disponibil, pe hardware-ul actual, daca este fezabil; nu promite latenta sub 1s a bursei sau antrenamentului. Stabileste praguri din baseline; raporteaza daca nu sunt realizabile. Intreruperea feed-ului, restartul, crash-ul unui desk, saturarea CPU/disc si esecul modelului nu trebuie sa blocheze controlul pozitiilor.

CI/CD: branch-uri izolate, merge controlat, teste automate, manifest de release, date de test imuabile, checksum, migrari reversibile, rollback de cod SI compatibilitate a starii/modelului. Supervisorul existent verifica pornirea/testele si 10 minute de functionare; nu este dovada de profitabilitate sau stabilitate pe termen lung. Nu permite workerilor/LLM sa modifice direct productie. Nu modifica fisierele sursa simultan fara control de versiuni.

## 11. Panoul companiei - dovada operationala, nu doar decor

Pagina CEO: equity consolidat, P&L net azi/saptamana/luna/de la start, drawdown, costuri, numar tranzactii executate vs scenarii evaluate, expunere gross/net, risc disponibil, stare sistem, top contributori pe desk, probleme si experimente.

Pagina organigrama: directorii si birourile, status activ/shadow/research_only/suspended, model campion/candidat, date disponibile, timp ultima decizie, responsabilitate, buget de risc, rezultatul, motivele blocarilor. Fiecare nod deschide activitatea efectiva a departamentului, nu animatii fictive.

Pagina desk: toate pietele, top idei LONG/SHORT, oportunitati respinse, pozitii si teze, P&L pe strategii, costs, win rate, expectancy, IC unde relevant, drawdown, baseline, numar independent de zile/regimuri, intervale de incredere. Comparatia se face si in puncte de baza pe notional, nu numai in bani.

Pagina pozitii: de ce a intrat, ce credea atunci, ce crede acum, ce a schimbat, urmatoarea evaluare, stop/protectie, P&L si motivele HOLD/REDUCE/EXIT. Afiseaza date lipsa sau neincredere; nu inventa explicatii. Pagina Academie: generatii, incercari acceptate/respinse, cost de calcul, test final, drift, versiuni. Pagina CRO/CFO/Audit: controale, alerte, veto, reconciliere, blocaje, incidente, status validare. Toate valorile provin din registre, cu timestamp si sursa.

## 12. Plan de implementare si criterii de acceptare

Faza A - Fundatie: baseline, snapshot repo+statie, registry, contracte date, schema append-only, reparatii P0, test de replay fara leakage, date fresh si simulator cost-consistent. Dovada: acelasi snapshot produce aceeasi decizie; predictia maturizata tarziu este folosita exact o data; lipsa bid/ask nu produce un pret fals; modelul vechi nu este evaluat cu eticheta noua; suma ledger = equity in limita tolerantei aprobate. Daca o reparatie anterioara exista, demonstreaz-o cu test in versiunea exacta.

Faza B - Compania minima functionala: initial 3-4 desk-uri pilot din clase diferite disponibile, cu pipeline complet, apoi toate cele 20 de desk-uri ca registry si activare dupa date/eligibilitate. Test: fiecare desk cu univers real disponibil, modele/intrari proprii, top idei pe ambele sensuri, cont shadow, control random, atribuire P&L, heartbeat. Nu bifa desk-uri care au doar un nume.

Faza C - CIO/CRO/Position Manager: agregare pozitii, netting, alocare capital o singura data, protectie si veto independent, review dinamic. Teste: doua desk-uri propun acelasi simbol, doua directii opuse, 20 pozitii corelate, date stale, schimbare regim, costuri duble, partial fill, stop respins, restart, reducere/reverse, deficit marja. Nicio crestere de expunere fara aprobare; exit-urile de protectie au prioritate. Suma capitalului alocat nu depaseste capitalul disponibil. Politica demo exploratoriu nu poate fi folosita ca certificare.

Faza D - Academia: scenarii contrafactuale la scara, replay, candidat/martor, versiuni, validare independenta, modele contextuale, orizonturi diferite, promotii DEMO. Dovada: trial ledger complet, comparatii pe aceleasi perioade, rezultate negative pastrate, test final nefolosit in optimizare, profit net si incertitudine raportate pe desk si total. Nicio afirmatie de avantaj daca testele nu il sustin.

Faza E - Scalare si interfata: extinde desk-uri, piete, tipuri de date si research workers doar dupa benchmark; dashboard real, rapoarte si observabilitate. Teste de incarcare cu hardware-ul real, feed intrerupt, disc aproape plin, crash worker, date out-of-order, rulare concomitenta, CI si rollback. Pastreaza stabilitatea motorului de executie.

Nu marca o faza finalizata doar pentru ca testele sintetice trec. Distinge: IMPLEMENTAT IN COD, TESTAT SINTETIC, TESTAT PE REPLAY REAL, VERIFICAT PE STATIE, VALIDAT STATISTIC. Fiecare statut are artefact sau dovada. Prioritatea: reparatii P0 si primul flux complet, nu 200 de agenti goi.

## 13. Raportare si autonomie intre sesiuni

Creeaza si mentine: COMPANY_CHARTER.md, COMPANY_ORG.md, COMPANY_ARCHITECTURE.md, COMPANY_DATA_SCHEMA.md, COMPANY_ROADMAP.md, COMPANY_PROGRESS.md, registrul de experimente si rapoarte machine-readable. Denumirile sunt propuneri; reutilizeaza documentele existente daca este mai bine. Nu publica secrete, date brute private sau conturi.

Fiecare ciclu operational emite evenimente, fiecare ora sintetizeaza activitatea desk-urilor, iar zilnic CEO produce un raport: ce a invatat, ce a mers, ce nu a mers, de ce au fost respinse idei, costuri, P&L net, risc, performanta comparativa, probleme, experimente finalizate si urmatorul pas. Un raport fara cifre verificabile nu este progres. Compania poate continua cercetarea local, daca serviciile si resursele sunt realmente pornite. Claude coordoneaza implementarea; AI-ul local trebuie sa poata invata, evalua si continua fara apeluri LLM permanente. Nu promite executie continua cand mediul sau permisiunile nu o permit.

KPI: randament net al capitalului (zilnic si compus), interval de incredere, drawdown, expected shortfall, Sharpe/Sortino (cu baza temporala declarata), DSR, turnover, profit factor, cost/net, numar executii, rata directie LONG/SHORT, predictii relative IC, calibration, contributie factor vs selectie, diversificare efectiva, frecventa actualizarii, latenta, disponibilitate, cost calcul, timp pana la experiment reproductibil. Pentru fiecare arata baseline, candidat, diferente, interval, sursa. Nu face clasament cu desk-uri pe esantioane incomparabile.

## 14. Ordinul de executie pentru Claude

Incepe ACUM prin inventar si reconcilierea cu starea reala locala, apoi livreaza primul increment testat (Faza A si scheletul functional al Fazei B). Creeaza branch de lucru daca ai acces; nu face deploy live. Imparte responsabilitatile intre componente/workerii de dezvoltare, nu modifica acelasi fisier simultan. Continua in ordinea dependintelor. Pentru fiecare increment: cod, teste, rezultate inainte/dupa, diff/commit, status si blocaje. Daca ceva nu poate fi realizat din cauza accesului, datelor sau resurselor, continua partea posibila si indica exact dovada lipsa. Nu astepta aprobarea mea pentru decizii tehnice reversibile de cercetare; cere aprobarea proprietarului numai pentru cheltuieli, acces nou, modificarea limitelor sau schimbari ireversibile. Nu modifica repository-ul public in mod care expune secrete.

Obiectivul final: o companie autonoma care vede toate pietele disponibile, are specialistii potriviti, selecteaza oportunitati reale, revizuieste continuu fiecare pozitie, invata din toate deciziile posibile si isi demonstreaza progresul prin rezultate nete, dupa costuri si risc. Nu imita organigrama unei companii: construieste functiile care o fac sa existe.
