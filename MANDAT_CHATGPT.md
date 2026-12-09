# Mandatul tehnic de la ChatGPT — ce e implementat în Pariu AI v1.3

Legendă: **DA** = implementat și testat · **PARȚIAL** = implementat în formă mai simplă · **DIFERIT** = am ales altă soluție (motivul e scris) · **URMEAZĂ** = în lucru

## 1. Arhitectura și critica

| Cerința din mandat | Stare | Unde / cum |
|---|---|---|
| Scanează toate piețele; long / short / nimic după câștigul net după costuri | DA | Toate perpetualele Kraken; intră doar dacă mișcarea așteptată acoperă de 2× comisionul + spreadul |
| Un singur serviciu aprobă riscul tuturor pozițiilor | DA | `risk.py` (RiskGate), inclusiv pozițiile deschise manual pe Kraken |
| Pornește în simulare și înregistrează datele live | DA | Simulare implicit; înregistrare orară: spread, funding, interes deschis (`inregistrari`) |
| Catalog: listate / cu date proaspete / eligibile / blocate | DA | Panoul „Creierul AI” → Catalog |
| Kronos/Chronos doar ca voci separate, fără să intre în LightGBM pe date de antrenare | DA | Kronos e voce separată, ponderea se câștigă online |
| Consiliul LLM nu poate mări riscul | DA | Claude doar clasifică știri; nu are acces la ordine |

## 2. Învățare și știri

| Cerința | Stare | Unde / cum |
|---|---|---|
| Combinare online a experților, ponderi după rezultate la scadență | DA | Experți învățați + ponderi actualizate după fiecare predicție ajunsă la scadență |
| Scor Brier, S ← λS + (1−λ)·eroare, înjumătățire la 30 de zile | DA | `brain.py`: Brier, λ = 0,5^(1/720 bare) |
| Ponderi ∝ exp(−ηS), 10% ponderi egale, maxim 5 puncte procentuale pe actualizare | DA | `_weights_from_scores` |
| Medie pe eveniment (o știre Fed pe 200 de piețe = un vot) | DA | Scorurile se mediază pe bară înainte de actualizare |
| Grupele rare împrumută ponderile familiei | DA | Ponderi pe regim = 50% regim + 50% generale |
| Scor de cuantile (pinball) | URMEAZĂ | Necesită prognoze pe cuantile de la fiecare expert |
| Predicții înregistrate înaintea ordinului, inclusiv abțineri | DA | Toate piețele, toate vocile, la fiecare bară (`predictions`, `jurnal_ai`) |
| Trei orizonturi (1 h, 24 h, 7 zile) | PARȚIAL | Orizont 6 h pentru creierul orar + 5 zile pentru studiul pe 15 ani |
| Promovare automată doar a versiunilor verificate, revenire la campion | DA | Campion / challenger; testul „nu e noroc” |
| Risc redus la deteriorarea calibrării sau date în afara distribuției | DA | Detector Page-Hinkley + „situație nemaivăzută” (risc la jumătate) |
| RL respins (simulatorul de execuție nevalidat) | DA | Aceeași concluzie și în research-ul nostru |
| Arhivă cu ore separate: publicat / primit / disponibil | DA | `ts`, `received_ts`, `avail_ts`; arhiva primește +15 min |
| CryptoVision | DA | Import automat din `date\import_stiri\` |
| GDELT | DA | 90 de zile la prima pornire |
| Alpaca/Benzinga, SEC EDGAR, Kraken Status, Fed/BLS/ALFRED (calendar + consens) | URMEAZĂ | Necesită conturi sau parsere dedicate |
| Fișă LLM structurată, surpriza față de consens, analogii prin embeddinguri | PARȚIAL | Claude: ton, categorie, importanță; analogii pe (categorie, ton, clasă) cu contracție spre medie |
| Știrea corectată ulterior nu apare în replay la prima publicare | DA | Evenimentul are ID pe zi + titlu; test că istoricul nu vede viitorul |

## 3. Date cu valoare economică

| Cerința | Stare |
|---|---|
| Spread pe fiecare piață în costuri | DA |
| Funding (istoric 200 de zile + live) ca date de învățare | DA |
| Interes deschis (OI) înregistrat | DA (înregistrat; intră în model după ce se adună istoricul) |
| Macro: Fed, dobânzi 2/10 ani, VIX, dolar, credit | DA (studiul pe 15 ani) |
| On-chain, sentiment social | URMEAZĂ (doar în simulare, cum cere mandatul) |
| Proba economică a fiecărei surse (cu / fără) | PARȚIAL: fiecare expert are propriul test pe date nevăzute |

## 4. Validare statistică

| Cerința | Stare |
|---|---|
| Separare în timp, purjare, embargo | DA |
| Deflated Sharpe ≥ 0,95 cu toate încercările numărate | DA |
| Test cu costuri dublate | DA (coloana „Sharpe cost×2”; un expert trece doar dacă rămâne pozitiv) |
| Bootstrap pe blocuri, limita de jos 95% > 0 | DA (poarta pentru bani reali) |
| ~620 de pariuri independente | DA (poarta) |
| Scădere maximă < 7% | DA (poarta) |
| 90 de zile de simulare înainte de bani reali | DA (poarta) |
| Pilot live la volum minim | DA: primele 30 de zile pe bani reali, risc maxim 0,25% pe tranzacție |

## 5. Implementare și control operațional

| Cerința | Stare | Motiv / detalii |
|---|---|---|
| C# pe .NET pentru serviciul rapid | DIFERIT | Python măsurat: decizie pentru 364 de piețe în ~1,7 s; țintele de viteză privesc calea de știri. Un al doilea limbaj ar dubla codul de întreținut. Revin dacă măsurătorile pe PC-ul tău arată nevoia |
| WebSocket pentru prețuri | URMEAZĂ | Update-ul programat |
| Bugetul API cu rezervă de 30% pentru ieșiri | DA | `TokenBucket` |
| Ordine în lot | DA | Loturi de max 40 |
| ID persistent pe fiecare ordin, scris înainte de trimitere | DA | `cliOrdId` + jurnalul `intentii` |
| „Rezultat necunoscut” la timeout, verificare înainte de retrimitere | DA | Ordinul rămâne marcat; nu se retrimite orbește |
| Blocarea intrărilor la pornire până la reconcilierea cu bursa | DA | |
| Stop de protecție pe bursă, reduce-only, confirmat; altfel închidere de urgență | DA | Declanșat pe prețul de marcaj |
| Dead man's switch evitat când anulează stopurile | DA | Nefolosit: ar anula și stopurile |
| Chei în Credential Manager, fără drept de retragere | DA | |
| Levier = plafon (global, pe piață, Kraken) | DA | |
| Levier brut efectiv afișat | DA | „Levier folosit acum” |
| Buget comun de risc, grup corelat plafonat | DA | Grup corelat ≤ jumătate din bugetul zilei |
| Stres: BTC −15%, Nasdaq −7% | DA | Afișat în panou |
| Expected Shortfall 97,5% | URMEAZĂ | |
| −3% pe zi, −10% din maxim, reducere de la −7% | DA | |
| Lichidare preventivă la −9% | DIFERIT | La −9%: fără poziții noi, doar ieșiri. −10% rămâne oprirea obligatorie |
| Rearmare manuală după −10% | DA | Butonul „Rearmează” |

## 6. Ideea originală (cât valorează fiecare secundă)

| Cerința | Stare |
|---|---|
| Copii virtuale cu întârzieri 0 s / 1 s / 5 s / 30 s / 5 min / 15 min | URMEAZĂ: are nevoie de săptămâni de flux live înregistrat, care începe acum |
