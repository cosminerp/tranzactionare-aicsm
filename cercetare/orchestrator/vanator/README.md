# Vânătorul: rămâne ceva de prins în câteva secunde, la viteza noastră?

**Răspuns pe DEV: nu.** Nicio familie de semnale nu trece, nici cu ieșire imediată (5 + 5 pb), nici cu ieșire în așteptare (5 + 2 pb). Jucătorul nu se scrie. *TEST-ul e sigilat și încă nedeschis; rândul acesta se înlocuiește cu rezultatul lui.*

## De ce: cursa se termină înainte să vedem startul
| | ms după tranzacția de pe Binance |
|---|---|
| Kraken și-a mutat prețurile (registru întreg, 5 zile-piață) | 60–80 |
| Noi vedem tranzacția | ~265 |
| Ordinul nostru ajunge la bursă | ~500 |

- Când vedem o săritură, Kraken a făcut deja 87% din mutare.
- Din 5.939 de sărituri de cel puțin 10 pb (azi, 06:16–12:00, 65 de piețe), **zero** mai lăsau câștig după costuri la sosirea ordinului nostru.
- Pe registrul întreg, 22 de ocazii bune la clipa zero: la 50 ms se mai umplu 16 (și pierd în medie 12 pb), la 150 ms una, la 500 ms niciuna.

## Pe familii (DEV)
| Familia | Ocazii la viteza noastră | Net după costuri |
|---|---|---|
| A. Binance a sărit | aproape zero; cu prag mai mic, 806 în 5,7 ore | −28 pb pe ocazie |
| B. Marcajul a sărit (acțiuni, mărfuri) | 1,6 pe zi | −8 pb (t −1,1) |
| C. Toată piața a sărit | 18 în 5,7 ore, două momente | −21 pb |
| D. După un val, intrare imediată | 43 pe zi | −12 pb (t −3,7) |
| D. După un val, intrare în așteptare | 355 pe zi | −30 pb (t −10,6) |
| E. După o lichidare, așteptăm următoarea (idee adăugată, în locul lui C) | 182 pe zi | −20 pb (t −5,7) |

La D și E viteza nu schimbă nimic: valul continuă mai des decât se întoarce.

## Siguranța calculată
Un model cu 27 de intrări, învățat pe octombrie, judecat când calculează cel puțin 5 pb net. La 10 s ies +14 pb pe 1–11 noiembrie, apoi −30 pb pe 12–22 noiembrie. La 1 și 5 minute ies pe minus în ambele perioade. Pe fluxul de azi, din 443.000 de clipe, niciuna nu are net calculat de cel puțin 2 pb. Nu există siguranță pe care să punem levier.

## La ce reacție ar trece
Sub ~75 ms în total. Acolo toți cei rapizi la un loc ar câștiga ~108 USD pe zi pe 16 piețe la comisionul nostru (t 1,5–1,8, deci nici asta nu e sigur). Între 75 și 250 ms nu e nimic.

Un server mic la Londra, lângă Kraken ([documentația lor](https://docs.kraken.com/exchange/guides/general/colocation)), nu ajunge. Numai drumul Tokyo–Londra ia ~105 ms prin rețeaua Amazon și ~70 ms pe o linie specială închiriată (jumătate din [timpii dus-întors măsurați de AWS](https://aws.amazon.com/blogs/industries/ultra-low-latency-cross-region-crypto-trading-with-avelacom-and-aws/)). Ne-ar trebui linia specială plus server în același centru de date; prețul se cere la furnizor, iar estimarea mea, neverificată, e de mii de USD pe lună. **Nu merită.**

## Îndoieli
- Fluxul de azi e o dimineață de Crăciun; de aceea stau alături 53 de zile de execuții și 5 zile-piață de registru.
- În execuții nu se vede registrul. La intrarea imediată folosesc prețul la care a lovit altcineva, adică o limită optimistă. La intrarea în așteptare regula e prudentă: umplut numai când prețul trece prin noi.
- După 250 ms mai apar lovituri bune pe hârtie (92 USD pe zi pe 16 piețe, t 1,0–1,3). Socotite egal ies +9 pb la 1 minut, cu mediana negativă; fără cele mai bune 5% ies −7 pb. Pe registru, numai 3 din 14 aveau într-adevăr preț bun.
- BTC și ETH nu sunt în date; factorul pieței a fost mediana monedelor lichide.

## Fișiere
`protocol.json` + `.sha256`, `rezultat.json` (DEV), `modele/` (înghețate), `scripturi/` (`test_unic.py` = TEST-ul, o singură dată).
