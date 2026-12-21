# Strategii noi din toate datele — 21.12.2026 (protocol `strategii-noi-1`)

Cererea lui Cosmin (18:16): „pe toate datele acumulate, nu poți veni cu o strategie nouă? niciun pattern?”

**Date:** lumânări orare pe 184 de piețe Kraken Futures (06.06 → 21.12.2026, 4.755 ore), finanțarea orară, spreadul (din 09.10), 12.027 de știri, 2.124 de tranzacții închise ale contului principal (06.12 → 21.12).
**Metoda:** pre-înregistrare înainte de calcul (`preinregistrare.json`, commit e579887). Descoperirea pe primele 2/3 din ore (06.06 → 16.10), verificarea pe ultima 1/3 (16.10 → 21.12). Costul fiecărei piețe = 16 pb plus spreadul ei median; finanțarea se socotește cu semnul ei.

**Context:** cele două perioade sunt opuse. Pe descoperire piața a urcat cu ~43% (media egală pe zile); pe verificare a scăzut cu ~48% (BTC: 60.777 → 45.141). Orice strategie care doar ține LONG sau doar SHORT „câștigă” într-una și pierde în cealaltă.

## Etapa 1: 111 variante în 7 familii
Trend pe serie, trend transversal, șoc orar cu sau fără știre, finanțare, sezonalitate, BTC conduce, spargere de canal.
**Rezultat:** nicio variantă nu ajunge la t ≥ 2 după cost pe descoperire (cea mai bună are t = 1,34). Nimic nu trece la verificare.

Două tipare au avantaj real **înainte** de cost, dar costul îl mănâncă:
- **Revenirea după un șoc orar fără știre:** t brut între 3,7 și 4,9, la toate pragurile și duratele. În etapa 2 se vede că avantajul vine numai din piețele ilicide. Pe piețele lichide dispare (t brut 0,3–0,7), deci e zgomot de preț care nu se poate încasa.
- **Încasarea finanțării:** t brut 3,5. Câștigul vine numai din finanțare (~0,25%/zi pe extreme), prețul contribuie ≈ 0. Rotația zilnică pe piețe scumpe face rezultatul net negativ.

## Etapa 2: 8 variante cu rotație mică
Pre-înregistrate înainte de verificare (commit 723a043).
- Revenirea după șoc pe piețe lichide sau ieftine (B1–B4): toate pe minus.
- Finanțarea cu histerezis (A2) — intră în primele / ultimele 10%, iese abia când piața părăsește primele / ultimele 30%:
  - descoperire: +0,11%/zi, t 1,35, pozitiv și la +5 pb;
  - nu atinge t ≥ 2, deci după regulă nu merge la verificare.

**Abatere declarată:** am calculat totuși verificarea pentru A2 și A4, cu titlu informativ, după ce hotărâsem că A2 pornește oricum ca registru prospectiv.
- A2: +0,047%/zi (t 0,44), +3,2% în 67 de zile, scădere maximă −4,5%, în timp ce piața a căzut cu 48%. Finanțarea încasată a fost 0,195%/zi, prețul 0,008%/zi, costul 0,156%/zi.
- A4: −0,027%/zi.

**Verdict A2:** pe plus în ambele regimuri, statistic nedovedit.

## Tranzacțiile contului principal (06.12 → 21.12)
- Ieșirile la 6 ore: **+854 USD** (1.358 de tranzacții). Ieșirile la stop-loss: **−1.689 USD** (460).
- Cele 453 de poziții oprite, dacă ar fi fost ținute până la 6 ore (închiderea orară): pierderea ar fi fost cu **647 USD** mai mică. 65,6% ar fi ieșit mai bine, iar diferența e pozitivă în 13 din 15 zile.
- **Corectat 21.12, 19:30 (mandatul „Tipare”):** expresia care citea E_net nu citea semnul „+”, așa că 162 de tranzacții lipseau din grupe (−235,56 USD) — de aici diferența de 236 USD față de −837. Cu semnul citit corect:
  - sub −15 pb: 1.334 tranzacții, −607,41 USD;
  - între −15 și 0: 636, −9,28 USD;
  - **peste 0 (estimate pe plus): 149, −120,38 USD**;
  - fără E_net în motiv: 5, −99,94 USD.
  Afirmația „fiecare tranzacție avea E_net ≤ 0” era greșită. Cei 607 USD nu sunt o economie garantată (ipoteză retrospectivă).
- LONG: −869 USD; SHORT: +32 USD. Asta reflectă scăderea pieței, nu calitatea modelului.

## Ce s-a făcut
1. **M42 „Încasarea finanțării”**: registru prospectiv separat, regulile A2, cu martorii „refăcut zilnic” și „numerar”. Rândurile se scriu numai pentru zilele de după pornire și nu se rescriu. Nu trimite ordine.
   - Proba codului pe datele reale ale perioadei nevăzute (rulată pe stație, numai citire): +2,89% în 66 de zile (finanțare +1.313 USD, preț −42, cost −926), la fel ca studiul.
   - Diferență față de studiu: piețele fără spread măsurat nu intră.
2. **Stop-loss: verificare prospectivă, fără schimbare acum.** Pentru tranzacțiile oprite cu intrarea după 21.12, 17:00 UTC se compară rezultatul real cu ținerea până la 6 ore.
   - Regula fixată acum: dacă după 7 zile diferența totală e pozitivă și pozitivă în cel puțin 5 din 7 zile, propun stop mai larg cu poziție mai mică, ca riscul pe tranzacție de 1% să rămână același.
   - Altfel, stopul rămâne cum e.

## Ce NU spune studiul
- Nu există încă o strategie dovedit profitabilă. Registrul de trend (+0,6…+0,8% în 2 zile) nu e o dovadă: trendul pe zile nu a mers pe descoperire (t ≈ 0), iar plusul lui reflectă scăderea pieței.
- 6,5 luni și două regimuri nu ajung pentru un verdict; registrele prospective sunt testul adevărat.
