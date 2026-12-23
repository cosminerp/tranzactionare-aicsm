# H14–H18 — filtrul de refuz (experiment_01, amprenta bcd762925f84e524)
Exploratoriu. O singură rulare, după protocolul înghețat.
- **Cohorta principală (avantaj explicit):** 77 de episoade în 5 zile; antrenarea cere 200. Verdict: **insuficient**, fără scor.
- **Cohorta secundară (avantaj + explorare):** 6 zile de test, 1.319 cazuri. Politica veche −611,66 USD; filtrul a acceptat 84 (6,4 %) și a făcut +11,52 USD. Numerar 0. Selecții aleatorii la același număr: în medie +7,84 USD; filtrul întrece numai 57,1 % dintre ele. Fără cele mai bune 3 zile: −16,14 USD. La risc egal: −19,77 R pe 84 de cazuri, mai slab pe caz decât politica veche.
- **Oportunități (experiment_02):** 8 zile de test, 3.394 de cazuri la 1.000 USD. Filtrul −9.990 față de −10.644 politica veche și −4.796 selecția aleatorie; nu întrece nicio selecție aleatorie din 1.000.
- **Testul negativ:** cu etichetele amestecate între zile, filtrul „economisește” în medie 602 USD; cu etichetele reale 623. Economia vine din faptul că tranzacționează puțin, nu din alegere.
- **Diagnostic în aceeași bară:** sensul și mișcarea pieței explică netul; rezidualul spreadului, volumului și al estimării proprii e sub 0,03 R la explorare.
**Verdict: Respins** ca metodă de alegere. Refuzul rămâne util numai pentru că numerarul bate politica veche.
