# GEMENI: vinde geamănul scump, cumpără-l pe cel ieftin (25.12.2026)

**Răspuns: nu. Geamănul nu e tranzacția „aproape sigură”.** Niciuna din cele nouă familii nu trece pragul scris înainte de cifre. Pe TEST (1.10–23.12.2026, deschis o dată), familiile de pe Kraken au făcut 323 de tranzacții: −5,5 pb în medie, 48% pe plus. Contractele pe același lucru stau prea aproape: la aur, depărtarea obișnuită e de 4–5 pb, iar cele patru laturi costă 28–29 pb.

**De urmărit, nu de pornit cu levier mare: GLDX–XAU**, +46,9 pb pe tranzacție. Plusul vine din finanțare, nu din închiderea depărtării.

| Familia (TEST, ordine imediate) | Pe lună | Depărtare: obișnuit / 99% din timp sub | Cost | Net ± abatere | Pe plus | Ore | Cea mai rea, temporar (abateri; USD la 10×) | t | Sharpe | Net la cost ×1,5 | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Aur: XAU, XAUT, PAXG | 4,7 | 4–5 / 19–32 | 29 | −9,9 ± 34 | 31% | 29 | −30 (9; −150) | −0,8 | −2,0 | −21 | nu |
| Aur, fond: GLDX–XAU | 9,4 | 5 / 32 | 49 | **+46,9 ± 122** | 50% | 33 | −56 (13; −280) | 1,9 | 5,3 | +22 | de urmărit |
| Nasdaq: US100–QQQX | 6,9 | 4 / 38 | 33 | +31,7 ± 103 | 37% | 27 | −89 (37; −445) | 1,3 | 3,2 | +5 | de urmărit, slab |
| Oglinda SOXL–SOXS | 8,3 | 11 / 144 | 59 | −72 ± 70 | 13% | 25 | −237 (23; −1.185) | −4,9 | −7,7 | −114 | nu |
| Coreea: EWY – cele două acțiuni | 37 | 48 / 220 | 48 | −40 ± 59 | 15% | 3 | −229 (15; −1.145) | −4,7 | – | −64 | nu |
| Petrol: WTI–Brent | 15 | 26 / 216 | 39 | −34 ± 77 | 37% | 15 | −296 (10; −1.480) | −2,8 | −7,7 | −53 | nu |
| MSTRX–BTC | 29 | 92 / 515 | 37 | +19 ± 173 | 75% | 7 | −760 (14; −3.800) | 0,9 | 2,0 | +6 | nu (DEV −61) |
| COINX–BTC | 27 | 88 / 609 | 31 | 0 ± 169 | 64% | 5 | −610 (30; −3.050) | 0,0 | 0,0 | −13 | nu |
| Kraken–OKX, 46 de contracte, orar | 432 | – | 42 | −39 ± 40 | 9% | 4 | −249 (–; −1.245) | −33 | – | −60 | nu |

Cifrele sunt în pb din valoarea unui picior. Pragul: t cel puțin 2,5 și cel puțin 60% pe plus. „La 10×” = 50.000 USD pe picior, dar registrul duce, la 3 pb alunecare, numai ~10.000 USD la GLDX, US100 și MSTRX, ~7.000 la PAXG, ~4.000 la Brent, ~3.000 la COINX, sub 2.500 la SOXL, SOXS și Coreea.

## GLDX: de ce e pe plus și de ce nu ajunge
- **Cine plătește:** cei care țin LONG pe GLDX îl împing puțin peste indicele lui. În fiecare oră, Kraken mută a opta parte din primă de la LONG la SHORT. Din 97 pb câștig brut, 73 sunt finanțare.
- **Pe plus în trei perioade separate:** +35 pb (32 de tranzacții față de XAUT, până la 4.08), +74 (10, august–septembrie), +47 (26, TEST). Numai ultima e dovadă curată.
- **Nu e sigur:** jumătate din tranzacții pierd (în medie −27 pb, față de +120 la celelalte), iar decembrie a adus numai 106 din cei 1.218 pb.
- **În bani, pe TEST:** ~213 USD pe lună la 5.000 USD pe picior (interval de 90%: 45–406), ~411 la 10.000. Limita e lichiditatea, nu levierul.

## Ce am mai încercat
- **Ordine care așteaptă: mai rău**, −23,9 pb. Un picior se umple când prețul trece prin el, iar celălalt fuge. Costul real a fost de 26–82 pb, față de 15–54 după formula EXECUȚIE. Formula nu e bună la perechi.
- **SHORT geamănul cu finanțarea mare, ținut săptămâni** (regula C4, neschimbată): +20,6% pe an la expunere 1, dar t 1,5 și decembrie −2,1%. Fără GLDX, −10,3%. Nu trece.
- **Prețuri vechi:** pe Kraken–OKX, aceeași regulă executată la prețul semnalului arată +41 pb și 97% pe plus. La ora următoare: −39 pb și 9%. Tot câștigul era fals.
- **A doua listă:** BTC și ETH la 21–23 UTC, −12 și −24 pb înainte de cost; noaptea la QQQX și SPYX, sub cost; lunea după weekend, t sub 0,9. Nimic.
- **MSTRX cu prag de 4 abateri** arăta bine după TEST (+77 pb, 86% pe plus). Verificat pe februarie–august: −29 pb. A fost noroc.

## Riscuri de structură
- **Finanțarea se întoarce brusc:** pe 14–16 februarie, SHORT pe GLDX ar fi plătit 9,8% în trei zile (plafonul e 0,5% pe oră).
- **Registre goale:** în DEV, spreadul a trecut de 300 pb în 0,3% din timp la GLDX și în 4% la US100. Înainte de august, GLDX nu avea cotații bune în 41% din orele de weekend.
- **Dividende:** EWY a căzut cu circa 10% în două minute pe 15.12, din dividend; o tranzacție deschisă atunci e scoasă din medie.
- Comisionul fondului (0,1 pb pe zi) nu contează. Niciun contract folosit nu s-a împărțit și nu a fost scos în perioada aceasta.

## Verificat și îndoieli
- Al doilea calcul, scris separat din fișierele brute, pentru GLDX și Nasdaq: 46 din 46 de tranzacții la aceleași momente, diferență de 0,1 pb.
- Cotațiile sunt fotografii la 5 minute. Execuția e la prima tranzacție sau cotație de după semnal; fără întârziere ar fi fost cu numai 4–9 pb mai bine la GLDX și Nasdaq.
- **Adăugate după DEV, înainte de TEST:** paza de 100 pb la spread și ipoteza C4. Familia Kraken–OKX nu era oarbă.
- **După deschidere** am reparat o greșeală de cod, numai la SOXL–SOXS: de la −87 la −72 pb. Verdictul și alegerea de pe DEV sunt aceleași.

## Dacă vrei să-l urmărim
Umbră pentru GLDX–XAU, cel mult 5.000 USD pe picior, regula neschimbată, până la 31.03.2027 și minimum 25 de tranzacții noi. Trece dacă cele noi au cel puțin +20 pb în medie, iar împreună cu TESTUL t e cel puțin 2,5. Se oprește la −300 pb adunat. Nu am scris jucător, fiindcă nimic nu a trecut; `semnal.py` are regula ca funcție pură.

**Fișiere:** `protocol.json` + `.sha256`, `rezultat.json` (toate variantele), `semnal.py` + `test_semnal.py`, `scripturi/`.
