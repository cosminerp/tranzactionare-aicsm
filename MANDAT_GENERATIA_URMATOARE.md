# MANDAT DE DEZVOLTARE – PARIU AI, GENERAȚIA URMĂTOARE

Primit de la Cosmin pe 9 decembrie 2026, 19:13. Are prioritate față de punctele mai vechi din PLAN_CERCETARE.md.

Obiectivul nostru este dezvoltarea unui AI autonom care să învețe continuu, să ia decizii din ce în ce mai inteligente și să maximizeze avantajul statistic real după toate costurile. Obiectivul ambițios de cercetare este atingerea unui randament net mediu de 2% pe zi, fără creșterea artificială a riscului, fără supraantrenare și fără falsificarea frecvenței tranzacțiilor.

Nu îți impun o anumită arhitectură. Analizează independent auditul, verifică problemele semnalate direct în cod și caută soluția tehnică optimă. Dacă identifici o cale mai bună, urmeaz-o și demonstrează superioritatea ei.

Prioritățile fundamentale sunt:

1. Elimină orice avantaj artificial generat de bid/ask bounce, prețuri vechi, costuri incomplete sau informații indisponibile la momentul deciziei.
2. Dezvoltă colectarea datelor de microstructură a pieței și memoria permanentă a experiențelor.
3. Construiește un motor care poate evalua mii sau zeci de mii de scenarii virtuale LONG și SHORT zilnic, inclusiv deciziile pe care AI-ul nu le-a executat.
4. Separă direcția generală a pieței de selecția instrumentelor individuale.
5. Dezvoltă inteligența contextuală. AI-ul trebuie să învețe singur în ce situații are dreptate fiecare expert și când acesta trebuie ignorat.
6. Reanalizează rețeaua neuronală care crește singură. Compară corect creșterea arhitecturii cu simpla continuare a antrenamentului. Testează și eliminarea neuronilor, dezvoltarea caracteristicilor și alte arhitecturi, dacă există dovezi că sunt superioare.
7. Optimizează predicția profitului net și a distribuției rezultatelor, nu doar procentul de direcții corecte.
8. Integrează experimental rețelele orară și la minut în deciziile unor conturi virtuale independente.
9. Păstrează un registru permanent al tuturor încercărilor, inclusiv al celor eșuate. Nu reutiliza testul final pentru optimizare.
10. Repară vulnerabilitățile de validare, contabilitate, risc și execuție semnalate în audit.

Continuă cercetarea și dezvoltarea în paralel, în limita resurselor disponibile, fără a bloca aplicația principală. Modelele candidate trebuie să concureze permanent cu generația existentă și cu comparatori simpli, inclusiv aleatori.

Pentru fiecare generație, păstrează dovezile numerice înainte și după modificare: profit net, IC, precizie LONG/SHORT, frecvență, costuri, drawdown, robustețe statistică, timp de antrenare și performanță pe date independente.

Nu considera un număr mai mare de neuroni, strategii, tranzacții, linii de cod sau teste drept progres în sine.

Progres înseamnă că AI-ul vede mai bine, înțelege mai bine, anticipează mai bine și obține rezultate măsurabil mai bune în condiții comparabile.

Vreau un AI care se dezvoltă singur prin cercetare, experiență, competiție și examinare continuă. Nu un sistem care schimbă arbitrar pragurile până când rezultatul istoric arată bine.

---

Note de lucru (sesiunea principală, 9.12 19:20):
- „Auditul” la care se referă mandatul (făcut pe codul din github.com/cosminerp/tranzactionare-aicsm) nu a fost încă primit ca text. Până vine, fiecare culoar își verifică singur vulnerabilitățile în cod (punctul 10) și le scrie în jurnalul lui.
- 2% pe zi e o țintă de cercetare, nu un criteriu și nu o scuză pentru risc mai mare. Criteriul rămâne poarta statistică (U7).
