# Judecătorul: contul comun «Contul AI» (25.12.2026)

**Verdict: PORNIM, cu bani virtuali, cu configurația de acum** (amprenta `f29da5ba…`). Nu am găsit nicio greșeală care să strice banii. Cifra seifului (+15,9%) e adevărată, dar nu ea e de așteptat: cinstit înseamnă **circa +7% pe an, cu 24% șanse de minus după un an**.

**Abatere declarată de la protocolul meu.** Ceream ca aplicația să iasă la ±10% de socoteala mea și la cost, și la finanțare. Nu iese: costul e cu 19% mai mare (4,5% față de 3,8% pe an), iar finanțarea e −0,6% față de −0,2%. Propun totuși pornirea: registrul lor, refăcut de mine, dă aceiași bani la cent, iar abaterea e în paguba contului, deci nu-l înfrumusețează.

## Înainte și după pornire
1. **De reparat întâi, dacă se poate** (`reparatii_propuse.patch`, probat pe o copie; cere amprentă nouă): o singură cotație greșită ridică fals vârful contului și poate strânge frâna degeaba; o cădere exact între alegere și ordine pierde ordinele zilei.
2. **Fișierul `istoric.npz`** trebuie copiat (amprenta lui e bună). Fără el merg numai trendurile.
3. **Calculatorul pornit măcar o oră între 02:16 și 07:43, ora României** (vara, cu o oră mai târziu). Altfel ziua e ratată și pozițiile rămân cum sunt. Numai prima alegere se face la orice oră.
4. **Oprirea contului întreg:** la −20% se închide singur. Adaug: se închide și se rejudecă dacă la 26 de săptămâni e sub −5% sau la 52 de săptămâni e sub zero. Într-un an, regula oprește un cont fără avantaj în 52% din cazuri și unul ca al nostru în 24%.

## Greșeli căutate
| Ce | Rezultat |
|---|---|
| Finanțare numărată de două ori sau cu semn greșit | nu; −29,77 USD în registru, −28,67 refăcut din rata brută Kraken |
| Umpleri la preț imposibil | nu; 5 din 4.768 sunt cu 0,2–3,4 pb mai bune decât piața (cotație de acum 7 s) |
| Poziții pierdute sau dublate la repornire | niciuna, după 5.381 de ordine anulate și refăcute |
| Mărime greșită la contracte cu multiplicator | nu; toate cele 195 de contracte au 1. Codul nu verifică dacă apare altul |
| Frâna și oprirea | la −22% închide tot, rămâne oprit, repornește numai de mână |
| Regula de oprire a MODEL2 | taie exact la −12% din vârf, −3% la 26 de săptămâni, 0 la 52 |

## Cifrele, pe an (Sharpe)
| | DEV 07.2022–2024 | Seif 2025–2026 | Tot |
|---|---|---|---|
| Publicat, refăcut de mine (în seif: corelație 0,99999 pe zile) | +6,8% (0,70) | +15,9% (1,49) | +10,9% (1,06) |
| Prag 50.000 USD / 60 pb pus înainte de portofoliu | +4,0% (0,44) | +18,2% (1,73) | +10,3% (1,05) |
| **Ca în aplicație: prag după portofoliu, preț de după semnal** | **+7,7% (0,79)** | **+17,2% (1,61)** | **+11,9% (1,17; t 2,7)** |

- **Prețul de după semnal** nu strică nimic: contul scade de la +12,1% la +11,9%. Trend BTC/ETH +17,4 → +18,9%, trend săptămânal +16,4 → +17,1%, MODEL2 +11,9 → +11,2%.
- **Pe ani:** −9,3 (2022), +12,8, +15,5, +19,7, +14,4. **Pe regimuri:** urcare +19%, coborâre +21%, lateral +5% (t 0,9). Pe DEV, în coborâre: −8%.
- **Codul aplicației, 172 de zile reluate (02.07–20.12.2026):** corelație 0,978 pe zi și 0,990 pe săptămână cu socoteala mea; +7,6% față de +7,1%; 28 de ordine pe zi. Reluarea lua scorurile MODEL2 din studiu, așa că le-am verificat separat, cu zilele noi puse în baza aplicației: aceleași ponderi ca în studiu în toate cele 3 zile încercate.

## Ce să vadă Cosmin
| După | 4 săptămâni | 13 | 26 | 52 |
|---|---|---|---|---|
| Șansa să fie pe minus | 44% | 36% | 30% | 24% |
| 8 cazuri din 10 cad între | −2,4 și +4,0% | −3,9 și +8,0% | −4,9 și +12,5% | −5,4 și +19,9% |

Sharpe de așteptat 0,66, cu 80% șanse între 0,3 și 1,0. Frâna de −8% se atinge într-un an în 37% din cazuri.

## Îndoieli
- **Neîncercate pe viu:** citirea Binance și antrenarea lunară pe calculatorul lui. Dacă antrenarea din 1 ianuarie nu iese, merge modelul din decembrie.
- **Așteptarea de 15 minute** a pierdut 56 USD în reluare. Reluarea e pesimistă aici (n-am prețuri dinăuntrul orei), dar câmpul `economisit` trebuie privit la 4 săptămâni: dacă e tot pe minus, ordinele se dau imediat.
- **Pagina arată la MODEL2** +1,9% pe DEV și +20,0% în seif, cu pragul pus înainte. Ca în aplicație: +6,9% și +16,6% (`flux_model2_ca_in_aplicatie.csv`).
- Un filtru după prețul de marcaj nu e bun: în proba mea a orbit oprirea la prăbușire.
- **Neacoperit de verdict:** `stare.py` (numai afișarea paginii) s-a schimbat la 01:22, după verificarea mea.

**Fișiere:** `protocol.json`, `rezultat.json`, `cont_meu.py`, `filtru_dupa.py`, `pret_cinstit.py`, `sanse.py`, `lume_reluare.py`, `reluare.py`, `cale_vie.py`, `avarii.py`, `audit_registru.py`, `compara.py`, `compara2.py`.
