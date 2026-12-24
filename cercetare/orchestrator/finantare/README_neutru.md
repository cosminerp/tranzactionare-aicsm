# LONG spot xStock + SHORT perpetuu, cu prețul spot real (24.12.2026)
**Răspuns.** Perechea neutră câștigă și la prețurile și spreadurile reale: cu 35% din capital în perechi, **+4,0% pe an pe întreg contul** (ritmul din august 2026; ≈ 400 USD pe an la 10.000), adică +11,9% pe an pe capitalul folosit. Scădere maximă 0,4% din cont, iar prețul acțiunilor nu contează. E un câștig mic și liniștit, văzut numai 6 luni. **Merită pornită virtual; nu e dovedită pentru 2027.**

**1. Pe întreg contul, net după costuri** (regula neschimbată + frânele scrise dinainte, ordine imediate)

| Capital în perechi | Din august, pe an | Finanțare la jumătate | Spread ×3 | Ordine care așteaptă |
|---|---|---|---|---|
| 30% | +3,4% | +1,4% | +3,1% | +3,9% |
| **35%** | **+4,0%** | **+1,6%** | **+3,6%** | **+4,6%** |
| 40% | +4,6% | +1,8% | +4,1% | +5,2% |

- Pe luni, la 35%: iul. +0,08, aug. +0,36, sept. +0,26, oct. +0,30, nov. +0,35, dec. +0,32% din cont. Toate cele 6 sunt pe plus; iunie a fost −0,07%.
- Pe tot intervalul (din 17.01) sunt numai +1,7% pe an: până în iunie, perechile nu aveau volum destul.
- La jumătate din finanțare rămân 4,7% pe capitalul folosit, aproape cât banii fără risc (4%): atunci nu mai merită.
- Regula fără frâne: +3,75% pe an pe cont în ultimele 90 de zile; cu frâne: +3,96%. Ținute mereu, fără regulă: +3,1%.
- 17 acțiuni folosite, 15 pe plus. Câștigul vine din finanțare; baza a dat aproape zero.

**2. Cât se depărtează spotul de perpetuu** (orar, 24.11–23.12)
- La cele 7 mari (AAPL, GOOGL, MSTR, NVDA, QQQ, SPY, TSLA): de obicei 9 pb, sub 53 pb în 99% din ore, cel mult 166 pb. Noaptea și în weekend e la fel ca ziua. În orele cu mișcări de peste 2%: 14 pb.
- La celelalte 10: de obicei 10–17 pb, 99% sub 160 pb, cel mult 4%. Abaterile mai mari apar numai când unul din picioare nu s-a tranzacționat (AMD, SKHY, SNDK) și dispar la prima tranzacție.
- Cea mai mare pierdere temporară a contului: 0,44% la marcaj orar, 0,27% într-o zi.
- În weekend, META, SNDK și INTC aproape nu se tranzacționează pe spot; perechea nu se poate ajusta până luni.

**3. Marja pentru SHORT** (menținere 5%, clienți UE)
- Pentru 100 USD vânduți: **36,5 USD** liberi ca să reziste la +30% într-o zi, **57,5 USD** la +50%. S-a întâmplat: CRCL +38%, SNDK +34%, MSTR +33%, NVDA +28%.
- Cu 25% marjă separată pe pereche, SHORT-ul se lichidează la +19%. Marja trebuie deci **comună**: la 35% din capital, o acțiune medie cu +50% cere numai 1,3% din cont.
- Pericolul adevărat e când urcă toate: pe 09.04.2025, 13 acțiuni au urcat în medie cu 19,4%. Asta ar cere 7,1% din cont, exact cât rezerva de 25%. **Recomand 35% din valoarea SHORT-ului** (rezistă la +28,6%); câștigul scade de la 4,0% la 3,7%.
- SHORT-urile singure au pierdut temporar până la 7,6% din cont, timp în care spotul câștiga la fel: marja trebuie completată din spot.
- Cu tokenurile puse garanție la Futures (Kraken o permite în SEE pentru 10 dintre ele), lichidarea ar cere cam +300%. De verificat pe cont.

**4. Ce dovedește și ce nu.** Dovedește că din iulie până în decembrie 2026 afacerea a plătit la prețuri reale. Nu dovedește că va mai plăti: nu există DEV, toate perechile au același motor, iar finanțarea perechilor deschise scade deja: 29% pe an în iulie, 14% în decembrie. Pe BTC, aceeași afacere a coborât de la 34% la 2–3% pe an.
**Prag de oprire, scris înainte de cifre:** media pe 14 zile a perechilor deschise sub 4% pe an → se închide tot. O pereche se închide când media ei pe 14 zile e negativă, când media pe 30 de zile scade sub 4% sau când perpetuul stă 24 de ore la peste 3% de spot.
**Mecanismul s-a stricat dacă:** netul pe 8 săptămâni e sub zero (minimul din august: +0,34%); tokenul stă la peste 2% de acțiunea reală; Kraken schimbă formula finanțării, comisionul spot sau marja.

**Riscuri neacoperite:** emitentul tokenului și bursa. **Limite:** spreadul spot e din 24.12, după închiderea bursei; volumul din trecut e verificat, spreadul din trecut nu.
**Fișiere:** `neutru_actiuni.py` + `test_neutru_actiuni.py` (reproduce studiul în toate cele 371 de zile), `protocol_neutru.json`, `rezultat_neutru.json`, `flux_neutru_actiuni.csv` (parte din cont, la 35%).
