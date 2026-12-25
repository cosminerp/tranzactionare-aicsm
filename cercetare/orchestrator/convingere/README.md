# Convingerea: cât poate da direcția
**Direcția singură nu ajunge la 0,5% pe zi.** La treapta 3 (Kelly întreg) dă, la mijloc, +0,07% pe zi, adică +28% pe an, cu 14% șanse ca într-un an contul să treacă pe sub jumătate. Treptele 4 și 5 nu cresc contul mai repede: la mijloc dau mai puțin, iar șansa să piardă jumătate se dublează și se triplează.

| Treapta (× Kelly) | La mijloc, după un an | 8 cazuri din 10, pornind de la 10.000 USD | Oscilație pe zi | Levier mediu | Scade la jumătate într-un an | Golit | O zi ca 10.10.2025: obișnuit / la ghinion |
|---|---|---|---|---|---|---|---|
| 1 (¼) | +11% | 8.800–14.100 | 0,9% | 1,2 | 0% | 0% | −4,5% / −9% |
| 2 (½) | +20% | 7.600–19.200 | 1,8% | 2,3 | 1% | 0% | −9% / −19% |
| **3 (1)** | **+28%** | **5.900–27.900** | **3,1%** | **3,6** | **14%** | **0%** | **−14% / −30%** |
| 4 (1½) | +26% | 4.000–39.700 | 4,6% | 5,2 | 33% | 0,4% | −20% / −45% |
| 5 (2) | +14% | 2.500–51.400 | 6,0% | 6,6 | 49% | 3,7% | −26% / −59% |

20.000 de ani simulați din blocuri de 20 de zile reale, cu pozițiile date de codul livrat, costuri incluse și puterea cinstită 0,66 ± 0,28 (judecătorul), nu cea din trecut. Dacă avantajul nu există, treapta 3 coboară la jumătate în 31% din ani.

## Ce a arătat studiul (protocol sigilat înainte de cifre)
| Sursa | Semnalele tari câștigă mai mult? | t până în 2024 | Ani pe plus | Mărimea |
|---|---|---|---|---|
| Modelul 2 | **da** | 3,7 | 7 din 7 | după tărie, întreg |
| Modelul A | la limită (pragul era 2) | 1,99 | 9 din 9 | după tărie, pe jumătate |
| Trend săptămânal / BTC și ETH | nu | 1,0 / 1,2 | 5 din 9 / 6 din 9 | risc egal |
| Finanțarea | nu: pe Kraken, până în 2024, invers | 1,9 pe Binance, −1,0 pe Kraken | 6 din 7 / 2 din 5 | nu intră |

- **Siguranța adevărată e mică:** 48–54% pe pozițiile de azi; nici la cele mai puternice 2% din semnale nu trece de 58%. Trendurile ies pe plus în jumătate din cazuri și câștigă fiindcă plusurile sunt mai mari.
- **Mărimea zilnică:** după tăria portofoliului nu ajută. După riscul pozițiilor de azi, da: puterea crește de la 1,42 la 1,91 pe Binance 2019–2024 (t 3,6); pe Kraken e egală până în 2024. Varianta care le amesteca ieșea cu 0,03 mai bine pe Binance, dar mai slab pe Kraken, deci am luat-o pe cea simplă.
- **Votul orar:** +4,6 pb pe latură, t 0,6 pe 18 zile. Nu intră; jucătorul notează zilnic ce ar fi adus.

## Ce lipsește pentru 0,5% pe zi
- **Putere de circa 2,5 pe an, nu 1,9.** Socoteala cu 1,9 cere levier peste 9, iar peste 5 o zi ca 10.10.2025 poate lichida contul.
- **Surse de alt fel, nu mai mult trend.** Puterile se adună la pătrat: direcția aduce 0,44 din cele 6 necesare. Modelul A o crește cu circa 8%, finanțarea cu nimic. Restul trebuie să vină din multe tranzacții mici pe zi: plasa, vânătorul, creierele.
- **Atenție la plasa mare:** la treapta 3 pierde 7.350 USD la clipa cea mai rea a unei zile ca 10.10.2025. Cu direcția alături, contul ar fi lichidat. `imparte` îi strânge pe amândoi până contul trece viu prin ea (treptele 1–3).

## Codul (ramura `convingere`)
- `convingere.py`: siguranța, Kelly, levierul, calibrarea, puterea, împărțirea contului, textul treptelor. `directie.py`: jucătorul. Trei teste, unul prin gazda întreagă, pe registrul adevărat FET/MON; 35 de stricăciuni puse intenționat, toate prinse.
- Citește registrul Contului AI numai în citire; pe copia celui adevărat: 61 de ordine, expunere 2,8 × contul, 3,4% pe zi.
- Istoria prin codul livrat, treapta 3: putere 1,16 până în 2024 și 2,48 în 2025–2026, ani deja văzuți, cu o scădere maximă de 48%.
- **Legat deja în gazdă** de CURAJOS (eea5985): împărțirea la fiecare minut, calibrarea, cererea plasei. Ramura mea are amândouă; trec și cele 21 de teste ale lui.

## Îndoieli
- Puterea 0,66 e o părere cinstită, nu o măsurătoare. Rezultatele vii o mută foarte încet: după un an cântăresc circa 7%.
- Tăria la modelul A nu schimbă nimic măsurabil (putere 1,16 cu ea, 1,13 fără).
- Pierderea într-o zi ca 10.10.2025 vine dintr-o formulă simplă (corelație 0,92 cu mișcările adevărate); pozițiile de atunci ar fi pierdut mai puțin, −6,5% la clipa cea mai rea.
- Neîncercat pe Windows și pe viu.

**Fișiere:** `protocol.json`, `rezultat.json`, `scripturi/`.
