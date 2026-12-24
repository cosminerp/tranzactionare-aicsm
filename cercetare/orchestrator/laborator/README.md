# Laboratorul permanent (25.12.2026)
**Răspuns: e gata și a făcut prima rulare. 29 de combinații metodă × clasă: nimic de propus, 10 de urmărit, 19 „nu”.** Numai propune; nu tranzacționează și nu schimbă nimic în cont.

**Primul tabel**: net pe ultimele 12 luni, în %, după cost și finanțare, la 100 de dolari dați metodei; date până la 23.12.2026. **U** = de urmărit, restul „nu”; z = câte zile există.

| Metoda | Metale | Energie | Indici | Acț. SUA | Acț. Asia | Valute | Mari | Mici | Toate |
|---|---|---|---|---|---|---|---|---|---|
| Trend pe fiecare piață | +5,7 **U** | +11,6 | −6,0 | −15,1 (244 z) | −11,1 (83 z) | nu | +6,2 | +1,3 |  |
| Trendul din cont |  |  |  |  |  |  | +42,8 **U** |  | +17,1 **U** |
| Ordonare după 28 de zile |  |  |  | +16,4 (98 z) |  |  | −25,1 | −6,2 |  |
| Finanțarea F7 |  |  |  | −7,7 (111 z) |  |  | +1,1 **U** | +20,7 **U** | +17,2 **U** |
| Revenire după șoc | +6,9 | −4,3 | −3,1 | +6,8 (274 z) | +1,9 (71 z) | nu | −48,8 | +8,6 |  |
| Modelul zilnic 2 |  |  |  |  |  |  |  |  | +7,2 **U** |
| Perechea neutră |  |  |  | +3,9 (201 z) **U** |  |  |  |  |  |
| SOXL + SOXS |  |  |  | +35,7 **U** |  |  |  |  |  |
| Listări noi |  |  |  |  |  |  |  | +3,4 **U** |  |

Verdictul vine din zilele nevăzute la alegerea regulii, nu din cele 12 luni. De aceea trendul pe energie e „nu” la +11,6% (pierde pe 2025–2026 luate împreună), iar cel pe metale e „de urmărit” (t 1,5 pe 722 de zile).

**Execuția, corectată.** În barele Kraken, deschiderea e exact închiderea dinainte, adică prețul de dinainte de semnal. Toate metodele se sprijineau pe el, nu numai revenirea și listările. Acum orice schimbare de poziție se execută la închiderea primei bare orare cu volum; perechea neutră, la închiderea zilei (acțiunile spot au bare orare numai pe 30 de zile). **Niciun verdict nu s-a schimbat.** Cele mai mari mutări pe 12 luni: revenirea pe monede mici de la −1,6 la +8,6 (tot „nu”: −34% pe an pe tot istoricul), modelul 2 de la +9,7 la +7,2. Tabelul dinainte e în `prima_rulare/`.

**Regula, scrisă înainte de cifre** (`protocol.json`). „De propus” cere tot: 730 de zile nevăzute, t cel puțin 3 și peste pragul din registru, plus la cost ×1,5, plus în ambele jumătăți și pe ultimele 12 luni. Pragul crește cu încercările: 3,14 acum (60 de încercări, cu cele 27 măsurate din nou), circa 3,65 după un an, 3,8 după doi. Din 4.000 de laboratoare cu numai zgomot, 7% propun ceva fals în 10 ani. Prețul: o sursă bună, dar nu excepțională, stă ani la „de urmărit”.

**De știut**
- **F7 pe toate monedele e chiar la limită**: t 3,29, cu 722 de zile din 730. În ianuarie pragul e 3,25 (3,33 dacă laboratorul mai rulează o dată până atunci). Dacă trece, urmează tot protocol nou și judecător.
- Prima rulare a deschis și seiful trendului tradițional (2025–2026): metale pe plus, energie și indici pe minus.
- Valutele există pe Kraken, dar fără volum (cost median 4% pe latură): „nu”, fără cifre.
- La acțiuni sunt numai 71–274 de zile: lista Kraken e făcută din câștigători, deci nu măsor înainte de listare.
- SNDK s-a împărțit 8 la 1 pe 20.11, iar perpetuul rămăsese în unități vechi: fără corecție, ordonarea pe acțiuni arăta aproape dublu. Laboratorul găsește singur împărțirile; cine folosește `kraken_zilnic` pentru SNDK trebuie să facă la fel.

**Pe stație.** Tot dosarul `livrare/` → `D:/AITrading_lucru/modele/lent/laborator/`; lucrarea: `lucrare_exemplu.json`. Prima pornire continuă registrul și tabelul din `prima_rulare/`, citește `date_piata/` (ce lipsește acolo e în `laborator/samanta/`), apoi aduce numai zilele noi. Dacă python-ul n-are numpy, trece singur pe cel al aplicației. Socotit: ~10 minute de cereri, 1–3 de calcul, 1,6 GB memorie la modelul 2, plus pauza din ferestrele P+V. Ecranul: `CONTRACT.md`. Proba rețelei: argumentul `--numai-date` (aduce datele, nu măsoară). Orice altă rulare cu o zi nouă numără 27 de încercări și urcă pragul.

**Verificat**
- Cu întârzierea zero ies fluxurile studiilor: F7 (diferă numai costul ultimei zile), listările, SOXL+SOXS. Trendul pe metale, energie și indici are ponderile din studiu; trendurile din cont, corelație 0,98 și 1,00.
- 16 căsuțe refăcute cu un al doilea calcul, scris separat: identice (la trendul pe piețe tradiționale, 5 căsuțe, am refăcut numai banii, nu și ponderile).
- Modelul 2, continuat pe 18–23.12: cinci zile identice cu studiul, a șasea la 0,03 puncte (studiul scoate MOVR în ziua în care a dispărut de pe Binance; pe Kraken încă se tranzacționa).
- Rulare omorâtă și reluată, sau două luni la rând: același tabel ca dintr-o dată.
- 59 de teste fără rețea; printre ele: viitorul schimbat nu mișcă trecutul, prețurile vechi nu mai dau câștig, un rând șters din registru e prins.

**Neverificat:** cererile de rețea pe viu (numai cu răspunsuri false, în formatele scripturilor `date_*.py`) și rularea pe Windows.

**Limite.** Înainte de listarea pe Kraken, la metale, energie și indici, finanțarea e presupusă (LONG plătește cel puțin 10% pe an). „S-a stricat” compară cu un istoric ales deja drept bun, deci va fi mai sever decât pare. Laboratorul folosește prețuri de după 24.12, dar nu citește nimic din planul P+V.
