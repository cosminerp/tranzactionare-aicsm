# Electric Wall TAI • Ce merită extins în simulare

Cosmin Buzăianu · 21.12.2026 · control la 21:17, ora României

**Direcția propusă** este o probă separată a străpungerii după comprimare pe o oră, cu selecția evaluată prin netul contabil. Mărirea expunerii rămâne nejustificată. Nu am schimbat aplicația, depozitul de la distanță, conturile sau validările.

## Ce arată comparația

Am recalculat mediile ponderate după numărul de cazuri din comparatie.csv. Am verificat cele patru rânduri principale cu studiul JSON. Acesta e un control al extragerii din aceeași cercetare. Pentru o replicare independentă sunt necesare datele de piață și execuțiile originale.

Din 1.170 de combinații crypto cu patru perioade complete, inclusiv martori și variante înrudite, 112 au avut medie brută pozitivă în fiecare perioadă. Niciuna nu a avut media netă pozitivă în toate patru. Doar trei au avut media brută peste 10 pb în fiecare perioadă, toate din familia R07 la o oră, aproape identice. Criteriul a fost ales după consultarea datelor. Nu sunt trei confirmări independente.

R07 din pariuai/scalp_reguli.py urmărește opt bare comprimate lângă o extremă, media de 20 de ore și închiderea dincolo de interval. Numele de cod nu desemnează analistul R07. Ieșirea din studiu folosește ținta și stopul la aceeași distanță, cel mult 30 de ore. Intrarea imediată presupune prețul de deschidere al barei următoare. În practică semnalul poate fi scris după acel preț.

| Eșantion istoric pe 40 de piețe | Cazuri | Medie după costul fix de 21 pb | t pe zile |
|---|---:|---:|---:|
| 6 iunie – septembrie | 111 | −2,76 pb | −0,10 |
| Octombrie | 28 | +67,63 pb | 2,05 |
| Noiembrie | 13 | +89,49 pb | 1,26 |
| Decembrie, extras până pe 19 | 21 | +89,81 pb | 1,07 |
| Împreună | 173 | +26,81 pb | — |

Studiul omite semnalele prea aproape de capetele perioadelor. 1 pb = 0,01%. 26,81 pb ar însemna aritmetic 2,68 USD la 1.000 USD noțional constant. Nu este o prognoză de câștig, randamentul portofoliului sau o recomandare de mărime. Procentul de direcții corecte din fișier este brut. Procentul închiderilor net pozitive nu se poate reconstrui din aceste medii.

| Control retrospectiv pe aceleași semnale orare | Medie după cost |
|---|---:|
| LONG, 70 cazuri | +38,93 pb |
| SHORT, 103 cazuri | +18,56 pb |
| Semnal cu sens invers | −69,69 pb |
| Sens aleator, speranța matematică 50/50 | −21,44 pb |
| Numerar, fără dobândă | 0 pb |
| Intrare întârziată cu 1 h | −6,35 pb |
| Ieșire impusă după 1 h | −10,52 pb |
| Ieșire impusă după 2 h | −9,36 pb |
| Ieșire impusă după 5 h | +13,40 pb |
| Intrare imediată cu cost fix total 31,5 pb | +16,31 pb |
| Intrare imediată cu cost fix total 42 pb | +5,81 pb |
| Intrare imediată cu cost fix total 50 pb | −2,19 pb |

Rezultatul după eliminarea oricărei perioade, pe rând, rămâne între +18,10 și +79,73 pb. Nu se poate verifica din agregate dependența de câteva monede sau zile, iar întârzierea exactă la care se pierde avantajul e necunoscută. Latența de o oră este un test de sensibilitate. Nu produce o estimare la 1 secundă sau la 1 minut. Regula rămâne respinsă în verdictul studiului inițial. La alte scări, pe ferestre mai scurte din decembrie, aceeași R07 pierde în medie 20,57 pb la 1 minut (1.315 cazuri) și 35,24 pb la 5 minute (76 cazuri). Ferestrele diferite limitează comparația.

## Unde s-au dus dolarii

Nu însuma eșantioanele următoare. Sunt suprapuse, folosesc definiții și ore de închidere diferite.

- **Jurnal, extras 5–19 decembrie UTC**. Mișcare realizată la prețurile de execuție −421,16 USD, taxe de tranzacționare −181,01, finanțare +82,20. Subtotal −519,97. Acoperirea BTC a adus −160,67 la prețurile executate, −68,37 comisioane și +0,22 finanțare, în total −228,82. Flux total −748,79 USD fără capital inițial. Acesta este fluxul evenimentelor, diferit de variația capitalului marcat sau de soldul într-un alt moment. Costul estimat al execuției, 294,43 USD inclusiv acoperirea, este deja în preț. Comisioanele totale sunt 249,38 USD. Acoperirea se judecă și prin riscul redus. Nu am testat contrafactualul fără ea. În extras apar 94 verificări cu ok=0 din 277, abatere maximă 1,0547 USD. Ultimele trei afișate sunt valide. Trebuie verificate cauzele.
- **Închideri în extrasul jurnalului**. Pentru 1.627 de închideri, coloana pnl dă −502,39 USD. Suma raportată pe tipurile din jurnalul asociat închiderilor dă −510,35. Interogările nu au exact aceleași filtre, deci −7,96 USD este o discrepanță de verificat pe ID-uri, fără atribuire cauzală.
- **5 decembrie – 19 decembrie ora 18:00 UTC**. La 1.529 închideri din diagnosticul separat, 664 cu pnl > 0, adică 43,43%, total −440,16 USD. Cele 66 încadrate la minimum 500 USD au însumat −278,64. Efectul poate reflecta poziția inițială, instrumentele, perioada sau reducerile. Sunt rezultate ale ultimei închideri. 
- **6–21 decembrie, 2.124 închideri**. Corecția semnului + schimbă grupa (−15, 0] de la +5,96 la −9,28 USD. Cele 149 de predicții strict pozitive în text au însumat −120,38. Cele cinci fără scor au însumat −99,94. O estimare pozitivă afișată nu e o regulă suficientă.
- **6–21 decembrie, M43, 2.160 închideri**. A −830,24 USD, exerciții 1.948 cu −485,48, restul 212 cu −344,76. Codul numește „avantaj” tot ce nu identifică drept exercițiu. B păstrează 798 poziții și 23,3% din noțional, evită pierderi de 1.844,27 și ratează câștiguri de 1.239,89, rămânând la −225,86. O reducere proporțională la 23,3% din toate intrările A dă −193,45, adică o diferență în defavoarea B de aproximativ 32,41 USD (±0,42 din rotunjirea procentului). E un reper liniar pe coloana veche, fără reexecuție și fără egalizarea riscului. C nu acceptă nicio grupă. Nici pragul B, nici stopul de 1,25× nu au dovadă de profit. În simularea separată a stopului, +250,39 USD este diferența dintre două pierderi, −1.338,10 și −1.087,71. Efectul mărimii trebuie separat pentru fiecare poziție.

## Ce este verificat

Pe GitHub, audit/invatare la 7db5877 (20:42:22 RO) este cu patru commituri după c72bc69. integrare/monitor-ai este la 6256917. Reperul 5634d9f3 a fost identificat. În STARE.md autorul raportează S1 și S2 scrise pe stație. Nu am acces direct la procesul Windows, baza locală sau un raport TAI_rezultat actual. Prima graniță anunțată pentru finanțare v2 este 22.12, ora 02:00 RO. Ferestrele curente 24 h, 72 h și 14 zile, riscul, capacitatea și calitatea intrărilor după instalare rămân necunoscute. 

M43 folosește trades.pnl la calibrare. M34 și controlul mărimii M15 folosesc deja net_episod. În testul artificial pe 250 de episoade, C ar accepta 5/5 grupe după ultima închidere și 0/5 după jurnal. Testul reproduce vulnerabilitatea măsurării și nu dovedește câte tranzacții istorice și-au schimbat semnul. R07 are un detector local de cercetare. Nu este instalat. Cele două instrumente din arhivă nu trimit ordine.

Verdictul curent este continuarea simulării. Engine._gate_real include 90 de zile, 620 de episoade primare, sursă de capital separată de exerciții, scădere maximă sub 7%, condiții statistice și limite. Paritatea dintre strategie și execuție, M26 și validarea prospectivă nu sunt demonstrate pentru R07. 25 și 26 decembrie sunt date de evaluare. Nu rezultă o dată minimă justificată de lansare.

## Reproducere

Python 3.10+ fără pachete externe pentru fișierele noi. Din dosarul extras, înlocuiește CALE_REPO cu o copie izolată a reviziei 7db5877b768df67b1e6517b2ed8fc3e15505e77e. Comanda opțională de audit cere un instantaneu coerent, închis, produs cu backup SQLite, și ora reală a acelui instantaneu cu fus orar. Exemplul de oră este ilustrativ.

```
python -B analiza_tai.py CALE_REPO
python -B teste_tai.py CALE_REPO
python -B audit_m43.py COPIE.db --pana 2026-12-21T18:42:00Z --repo CALE_REPO
```

Ultima comandă a fost testată pe o bază sintetică rămasă identică la nivel de octet. Opțiunea --repo cere versiunile verificate ale M34 și M43. Fără ea rulează numai controlul independent pe jurnal. Detectorul r07_umbra.py este o funcție de cercetare verificată sintetic pe ambele sensuri, fără conectare la feed. În rezultat_tai.json se află amprentele surselor. Cele patru suite existente au trecut local, la fel și cele nouă teste noi. Fișierele originale, baza și cheile nu sunt incluse.

[Revizia](https://github.com/cosminerp/tranzactionare-aicsm/tree/7db5877b768df67b1e6517b2ed8fc3e15505e77e) · [Comparația](https://github.com/cosminerp/tranzactionare-aicsm/blob/7db5877/cercetare/scalp/comparatie.csv) · [Jurnal agregat](https://github.com/cosminerp/tranzactionare-aicsm/blob/7db5877/cercetare/scalp/studiu_dovada_rezultat.json) · [M43](https://github.com/cosminerp/tranzactionare-aicsm/blob/7db5877/cercetare/tipare/s2_selectie_istoric.txt) · [Mărimi](https://github.com/cosminerp/tranzactionare-aicsm/blob/7db5877/cercetare/scalp/diagnostic_usd_rezultat.json) · [Corecția](https://github.com/cosminerp/tranzactionare-aicsm/blob/7db5877/cercetare/tipare/reconciliere_cont.txt)
