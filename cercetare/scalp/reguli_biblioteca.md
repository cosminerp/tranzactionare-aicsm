# Catalogul regulilor din bibliotecă (TAI-SCALP-01)

Cererea lui Cosmin (19.12.2026): toate cărțile și cursurile din `Biblioteca_Scalping_24_PDF.zip`, nu numai cele 5 din pachetul AI — regulile să fie scoase, studiate și introduse în aplicație.

**Cum se citește tabelul.** Fiecare regulă e scrisă în cuvintele noastre (fără pasaje copiate), cu sursa și paginile din index, datele de care are nevoie și starea ei. O regulă dintr-o carte este o **ipoteză**: intră în decizie numai dacă trece măsurătoarea pe datele noastre, după costuri, pe perioadă nevăzută.

**Starea datelor (sesiunea 2):** avem lumânări de 1 minut (11 zile, 73–110 piețe), de o oră (196 de zile, 184 de piețe), finanțare, fotografii orare de spread; **nu avem** pe disc cotații la secundă, flux de tranzacții cu partea agresivă și carte de ordine pe niveluri. Colectorul de cotații la secundă e scris (`pariuai/scalp_colector.py`), oprit implicit.

Stări: **T1** = se poate testa acum pe lumânări de 1 minut / o oră · **T2** = se poate testa după câteva zile de cotații la secundă (colector) · **N** = neevaluabilă încă (cere flux de tranzacții cu partea agresivă sau carte pe niveluri) · **M** = regulă de metodă (cum măsurăm), nu semnal — se aplică direct.

**Cât am citit efectiv până acum:** paginile-cheie din T01, T02, T05, T06 integral; B06, B01, T03, T04 parcurse după cuvinte-cheie; studiile S01, S05, S06, S07, S09, S12 — concluziile din paginile-cheie; B02–B05, S02–S04, S08, S10, S11 — numai fișa din index și fișele E01–E12. Lectura completă a acestora continuă în sesiunile 3–4; regulile lor de mai jos sunt marcate „de confirmat la lectură”.

## A. Reguli de intrare pe preț și indicatori (tutoriale)

| Nr. | Regula | Sursa | Date | Stare |
|---|---|---|---|---|
| R01 | Trend + retragere + oscilator: media de 50 peste media de 100 (trend în sus), prețul revine la medii, oscilatorul stocastic (5,3,3) urcă peste 20 → LONG; oglindit pentru SHORT (sub 80). Stop fix, țintă de 2 ori stopul. Bare de 1 minut. | T02 p.5–7 | lumânări 1 min | T1 |
| R02 | Revenire din extreme: preț sub banda Bollinger de jos (20, 2) + RSI(14) sub 30 + stocastic sub 20 → LONG la închiderea barei; ieșire la prima închidere peste banda de mijloc; stop sub minimul barei; țintă de 2 ori stopul. Oglindit pentru SHORT. Bare de 5 minute. | T02 p.11–13 | lumânări 1–5 min | T1 |
| R03 | Forța trendului: +DI peste −DI cu ADX(20) cel puțin 20 și RSI(7) peste 70 → LONG; oglindit pentru SHORT; stop și țintă fixe (raport 1 la 1,5). Bare de 5–15 minute. | T02 p.34–36 | lumânări 5–15 min | T1 |
| R04 | Intrare la retragere în trend: linia de trend prin minime crescătoare; LONG valabil cât prețul stă deasupra liniei, ieșire când o rupe; ruperea liniei = ieșire sau SHORT, linia devine rezistență. | T05 p.1–3 | lumânări | T1 |
| R05 | Nivelul de echilibru de ieri (prețul cu cel mai mare volum / mijlocul zilei precedente): deschidere sub el → nivelul e rezistență (SHORT la respingere); după ce e străpuns convingător → devine suport (LONG la revenire pe el). | T01 p.8 | lumânări 1 min + ziua precedentă | T1 |
| R06 | Lucrează în jurul cifrelor rotunde, în sensul trendului zilei. | T01 p.2 | lumânări | T1 |
| R07 | Străpungere după „tensiune”: mai multe bare mici cu maxime egale sub o barieră, cu media de 20 care împinge din spate → intrare la ruperea barierei; stop strâns sub ultima retragere; țintă mică, fixă. Fără tensiune înainte, ruperea e de evitat. | B06 p.12–13, 17, 39–41 | lumânări 1 min (autorul folosește bare de 70 de tranzacții) | T1 (aproximare pe 1 min) |
| R08 | Nu cumpăra sub media de 20 și nu vinde peste ea; media nu e semnal singură, ci filtru de parte. | B06 p.17 | lumânări | T1 |
| R09 | Străpungere confirmată față de revenire în interval: o figură e valabilă numai cu punctul de invalidare stabilit dinainte; fără el nu se intră. | T04 p.9–16, 44–45 | lumânări | T1 |
| R10 | Zona de scalping: de cele mai multe ori prețul rămâne într-un interval; ținta se pune în raport cu mișcarea obișnuită a zilei (o jumătate de abatere standard se depășește des, două rar). Țintele mai mari decât mișcarea obișnuită în timpul disponibil sunt nerealiste. | T06 p.2–5 | lumânări + volatilitate zilnică | T1 |
| R11 | Bare pe număr de tranzacții (nu pe timp) arată accelerările și încetinirile; mai puține tranzacții pe bară în piețe calme, mai multe în piețe active. | T01 p.3 | flux de tranzacții | N |

## B. Reguli din fluxul de ordine (cine lovește piața)

| Nr. | Regula | Sursa | Date | Stare |
|---|---|---|---|---|
| R12 | Cumpărători agresivi (execuții la ask) care împing prețul peste un nivel = presiune reală; vânzări la bid care apar imediat = presiunea se întoarce. | T01 p.2 | tranzacții cu parte agresivă | N |
| R13 | Dezechilibru pe nivel de preț: mult mai mult volum agresiv pe o parte decât pe cealaltă; 3 sau mai multe niveluri la rând („stivă”) marchează o zonă. Prețul revine des în zonă înainte să continue → intrare cu ordin limită în mijlocul zonei, stop imediat în afara ei. Autorul spune că cele mai multe stive nu funcționează. | B01 p.42–62 | tranzacții pe nivel de preț | N |
| R14 | Absorbție: volum agresiv mare fără ca prețul să avanseze = cineva primește tot; se așteaptă întoarcerea, nu continuarea. | B01 p.42–62 | tranzacții + preț | N (aproximare T2: volum mare, mișcare mică) |
| R15 | A sta pe margine e o decizie: fără dezechilibru clar nu se intră. | B01 p.116–128 | — | M |
| R16 | Histograma volumului pe preț: zonele cu mult volum sunt echilibru; zonele unde s-a tranzacționat numai pe o parte arată cine nu a vrut prețul acela. | T01 p.3 | tranzacții pe preț | N |
| R17 | Un ordin mare la piață „mătură” mai multe niveluri; costul lui crește cu mărimea. La noi: mărimea poziției nu are voie să depășească ce e la primul nivel fără cost în plus. | T03 p.12–17 | carte pe niveluri | N (T2 cu primul nivel) |
| R18 | Ordinea de execuție la același preț e „primul venit, primul servit”: un ordin limită pus târziu stă la coadă și se execută mai ales când prețul trece de el. | T03 p.4–5, 22–25 | carte + coadă | N |

## C. Ce spun studiile (reguli de semnal)

| Nr. | Regula | Sursa | Date | Stare |
|---|---|---|---|---|
| R19 | Dezechilibrul de la primul nivel, (cantitate bid − cantitate ask) / (suma lor), prezice sensul următoarei schimbări de preț; efectul e puternic la piețe cu pas de preț mare și slab la cele cu pas mic. Un singur pas e de regulă mai mic decât costul. | S07 p.7–8, 14–22 | bid/ask cu cantități | T2 |
| R20 | Dezechilibrul fluxului de ordine (schimbările de cantitate de la cele mai bune cotații + tranzacții) explică mișcarea prețului mult mai bine decât tranzacțiile singure (în studiu: cam 65% față de 32%, în același interval). Atenție: explică în același interval, nu prezice automat următorul. | S06 p.4–9, 14–17 | bid/ask cu cantități la secundă | T2 |
| R21 | Un ordin limită de la primul nivel se execută sigur exact când prețul urmează să meargă împotriva lui (selecție adversă). O strategie pasivă simplă pierde după taxe; speranța că rabatul o salvează e falsă. | S01 p.1–3, 20–24, 30–31 | execuții proprii + mid ulterior | T2 (am măsurat deja aproximativ pe 1 min: 30,6% câștigate) |
| R22 | Pe perpetue crypto la secundă, aceleași variabile contează la toate monedele: presiunea de luare de lichiditate și dezechilibrul; efectul e monoton și se aplatizează la extreme; spread larg = semnal mai slab. Semnalul se valorifică mai bine cu ordine la piață decât pasiv. | S05 p.5–12, 15–24 | L1/L2 la secundă | T2 |
| R23 | Un model care tranzacționează fiecare semn pierde după un cost de 10 pb; un filtru care cere ca mișcarea prezisă să depășească un prag legat de cost schimbă rezultatul. Economia de comisioane trebuie despărțită de calitatea selecției. | S09 p.5–14, 26–30 | lumânări 1 h | T1 |
| R24 | Un semnal de pe altă bursă ajunge de obicei prea târziu ca să mai fie tranzacționat după comisioane; un decalaj de ceas poate crea fals impresia că o bursă conduce. | S08 p.8–14, 21–27, 45–49 | cotații din două burse, ceasuri aliniate | N (de confirmat la lectură) |
| R25 | Un scor bun de clasificare poate veni din volatilitate și din trecutul inclus în etichetă, nu din direcție. Ținta trebuie făcută numai din prețuri accesibile după decizie. | S02 p.2–5, 8 | — | M (de confirmat la lectură) |
| R26 | Rețelele adânci pe cartea de ordine cer normalizare făcută numai pe trecut și comparație cu o regresie simplă pe același eșantion. | S10 p.2–6, 8–9 | L2 | N (de confirmat la lectură) |

## D. Reguli de execuție, mărime și cost

| Nr. | Regula | Sursa | Date | Stare |
|---|---|---|---|---|
| R27 | Costul unei tranzacții = diferența dintre prețul de la decizie și prețul mediu obținut, plus comisionul; se măsoară separat. | B02 p.36–45, 62–68 | preț la decizie + execuții | T1 (de confirmat la lectură) |
| R28 | Lichiditatea schimbă prețul obținut: aceeași decizie dă rezultate diferite în piață subțire față de piață adâncă; ordin limită = cost mai mic, risc de neexecutare. | B03 p.31–59, 95–108 | carte + execuții | T2 |
| R29 | Costul execuției (alunecare, volum, diferența față de prețul dorit) se poate estima din mărime, volatilitate, spread și oră. | B04 p.114–128 | execuții + piață | T2 (de confirmat la lectură) |
| R30 | O schimbare de poziție merită făcută numai dacă câștigul așteptat depășește costul schimbării plus riscul adăugat; altfel se rămâne pe loc. | B05 p.12–15, 23–39 | prognoză + cost | T1 (de confirmat la lectură) |
| R31 | Scalperul are ținte mici, deci trebuie să aibă dreptate des și să închidă pierderea mică imediat; stopul și ținta se pun automat la deschidere. | T01 p.2, 4 | — | M |
| R32 | Stopul se poate muta la prețul de intrare după un avans, sau poate urmări prețul; alegerea se fixează dinainte. | T01 p.5 | lumânări | T1 |
| R33 | Cotațiile „fotografiate” la jumătate de secundă sau mai rar sunt inutile pentru scalping; e nevoie de flux complet. | T01 p.3 | — | M (motivul colectorului) |
| R34 | Ce se întâmplă dacă se execută numai intrarea sau numai o parte din ieșire: reziduul se închide la preț conservator și se numără. | S04 p.16–23 | simulare | T1 (în redare) |
| R35 | Un simulator de carte trebuie verificat pe stări asemănătoare din date ulterioare reale, nu din perioada de test. | S03 p.9–14, 21–26 | L2 | N |

## E. Reguli de dovadă (cum știm că e adevărat)

| Nr. | Regula | Sursa | Stare |
|---|---|---|---|
| R36 | Când alegi cea mai bună variantă din multe, rezultatul ei din istoric e umflat; trebuie redus în funcție de câte variante ai încercat. Se numără toate încercările. | S12 p.1–5 | M |
| R37 | Momentul deciziei, disponibilitatea ratei de finanțare și refolosirea acelorași perioade de test se verifică explicit; o perioadă deja folosită nu mai e dovadă independentă. | S11 p.6–16, 23–27, 39–41 | M (de confirmat la lectură) |
| R38 | Evenimentele din carte (ordin adăugat, anulat, executat) nu se pot deduce din două fotografii; după o ruptură de secvență starea se aruncă. | S04 p.4–8 | M |
| R39 | Exemplele din cărți sunt alese de autori; frecvența eșecurilor lipsește. Fiecare regulă se măsoară pe toate cazurile, nu pe cele frumoase. | notele din index la B01, T02, T04 | M |

## Ce urmează cu catalogul

1. **Sesiunea 3–4:** regulile T1 (R01–R10, R23, R27, R30, R32) devin reguli în cod (`pariuai/scalp_reguli.py`), fiecare cu LONG și SHORT, măsurate pe aceleași date, cu aceiași martori (fără tranzacție, direcție la întâmplare, aceeași regulă pe dos), după costuri, cu perioadă nevăzută.
2. **Colectorul:** după câteva zile de cotații la secundă se pot măsura R19–R22, R28, R29.
3. **Neevaluabile încă (R11–R18, R24, R26, R35):** cer fluxul de tranzacții cu partea agresivă și cartea pe niveluri; fluxul public Kraken le oferă, dar aplicația nu le notează încă — se adaugă la colector dacă regulile T2 arată ceva.
4. **Pagina „Scalping” (sesiunea 6):** catalogul apare cu starea și rezultatul fiecărei reguli.
