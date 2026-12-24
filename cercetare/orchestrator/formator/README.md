# Formatorul: câștigăm din spread pe Kraken Futures?

**Răspuns: da, dar numai cu ordine adânci, și puțin.** Varianta aleasă (R5) face 12,7 USD pe zi pe DEV (t 5,8) și 20,5 USD pe zi în seif (t 3,7, 81% din zile pe plus), la 100 USD pe ordin și cont de 10.000 USD. Pragul de folos e atins numai la limită. Recomand: **exercițiu live cu bani virtuali, nu încă în cont.**

## Regula
Nu stăm niciodată la cel mai bun preț. Cumpărăm la cel puțin 7 pb sub el și la S/2 + k·sigma sub prețul corect; vindem simetric. Ieșim cu ordin care așteaptă la cel mai bun preț al părții opuse. În fiecare zi, pe fiecare piață, k (1, 2 sau 3,5) se alege din ultimele 14 zile; fără scor pe plus, piața stă. Prețul corect = Binance corectat cu diferența obișnuită față de Kraken, iar fără Binance, marcajul Kraken.

| 100 USD pe ordin, USD pe zi | DEV, 39 de zile | Seif, 31 de zile |
|---|---|---|
| Net (după comision și finanțare) | 12,7 (t 5,8) | 20,5 (t 3,7) |
| BTC urcă / coboară / stă | 7,4 / 18,4 / 11,1 | 13,9 / 31,6 / 13,1 |
| Fără cele mai bune 3 zile / fără cea mai bună piață | 9,2 / 10,1 | 12,7 / 12,4 |
| Fără MOVR și RIVER | 10,5 (t 5,0) | 8,5 (t 1,9) |
| Cea mai rea zi / cele mai rele 60 de minute | −10 / −25 | −55 / −53 |
| La 200 USD pe ordin | 20,2 (t 5,2) | 35,8 (t 4,2) |

39 din 60 de piețe active au fost pe plus în DEV; 26 aduc peste 0,10 USD pe zi. Cota noastră din volum: cel mult 1,5% pe o piață.

## Ce nu merge
**Ordinul mutat o dată pe minut pierde la toate cele 6 lățimi, 13–16 pb pe USD rulat.** Când piața pleacă, prețul nostru rămâne cel mai bun și ne umplu roboții. De aceea numai 5 din 12 variante sunt pe plus; criteriul „majoritatea variantelor” **nu** e îndeplinit.

## Cine plătește și cât timp avem
- Plătesc ordinele „Market” (~27 pb pe USD) și lichidările (~60 pb). Roboții cu IoC ne iau ~18 pb.
- Valurile fără mișcare Binance înainte aduc tot câștigul. Cele care vin la sub 250 ms după o mișcare pierd. De celelalte am avea timp să fugim, dar sunt aproape neutre, deci retragerea salvează puțin.
- Pe registrul adevărat (5 zile-piață), motorul prinde aceleași umpleri, la același preț, dar ratează câteva bune. Estimarea de mai sus se înmulțește cu circa **0,87 la 250 ms** (între 0,79 și 1) și **0,72 la 1 s** (între 0,52 și 1).

## Pragul de 10 USD pe zi, la reacție de 250 ms
| | DEV | Seif |
|---|---|---|
| 100 USD pe ordin, toate umplerile / jumătate | 11,0 / 5,5 | 17,9 / 8,9 |
| 200 USD pe ordin, jumătate din umpleri | 8,8 | 15,6 |

## Riscul adevărat: valul general
- Într-un val se cumpără pe zeci de piețe deodată: 3.800 USD în 5 minute (6.800 la 200 USD pe ordin). Plafonul net de 1.500 USD și acoperirea în BTC **nu ajută**, fiindcă umplerile vin în același minut. Ajută numai plafonul pe suma ordinelor de pe o parte.
- DEV și seiful nu au nicio zi ca 10.10.2025, când mediana piețelor cu spread mare a coborât cu 50% și a închis la −28%. Cu 43 de piețe × 100 USD, primul strat ar fi pierdut circa 1.200 USD la închidere și 2.100 la minim.
- Cu cel mult 30 de piețe (3.000 USD pe parte): 10,5 USD pe zi pe DEV (t 6,9), iar o astfel de zi ar costa circa 800–1.500 USD.

## Capital și mesaje
Circa 9.000 USD de ordine deschise, adică ~900 USD marjă la 10%. Regula de bază cere ~44.000 de mesaje pe zi și piață; rărită (5/15 pb, pauză 15 s), ~6.400, cu câștig apropiat. Limita Kraken e de ~5 mutări pe secundă.

## Îndoieli
- Estimarea presupune că știm cel mai bun preț la începutul valului; verificat numai pe 5 zile-piață de registru și 16 piețe cu Binance la 100 ms. 42 de piețe au numai marcajul Kraken.
- 58% din câștigul seifului vine din MOVR și RIVER.
- Piețele au fost alese după volumul și spreadul de azi.

## Fișiere
`formator.py` (motor pur: stare + eveniment → ordine; nu trimite nimic), `bursa_simulata.py` (latență, post-only, umpleri), `test_formator.py` (cu `proba_registru.npz`), `rezultat.json` (toate cele 12 variante), `protocol.json` + `.sha256`, `flux_plin.csv`, `scripturi/`. Fluxul comun, `comun/fluxuri/formator.csv`, e pus **la jumătate**, prudent.
