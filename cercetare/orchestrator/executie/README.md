# Execuția pe Kraken Futures: așteptăm în registru sau intrăm imediat?

**Răspuns: așteptăm.** Ordinul stă la cel mai bun preț, se verifică la 10 secunde și intră imediat abia după 15 minute. Costă în medie cu 2,1–2,8 pb mai puțin pe latură și a ieșit mai ieftin pe fiecare dintre cele 29 de piețe măsurate separat. Câștigul vine din comision (2 pb în loc de 5), nu din spread.

Date: 183.712 decizii, 30 de piețe, **numai 4 zile** (20–23.12.2026), ordin de 300 USD, latență 1 s. Totul e ales pe 20–21.12; tabelul arată zilele de verificare, 22–23.12. Cifrele sunt pb pe latură, cu comision, față de mijlocul de la decizie.

| Spread total | Imediat | Pasiv, conservator | Pasiv, optimist | Economie | Așteptare medie | Formula |
|---|---|---|---|---|---|---|
| sub 2 pb | 5,7 | 3,2 | 3,0 | 2,5 ± 0,1 | 16 s | 3,7 |
| 2–5 pb | 7,0 | 4,6 | 4,4 | 2,4 ± 0,1 | 45 s | 4,8 |
| 5–10 pb | 8,6 | 6,5 | 6,2 | 2,1 ± 0,2 | 47 s | 6,4 |
| peste 10 pb (medie 15,6) | 13,0 | 10,3 | 9,6 | 2,8 ± 0,2 | 78 s | 10,5 |

- **De ce nu câștigăm și spreadul:** când suntem umpluți, prețul tocmai a trecut prin noi, iar mijlocul e deja cu 1,2 / 2,4 / 4,3 / 7,8 pb împotrivă. După aceea nu mai fuge aproape deloc (0–0,4 pb într-o oră).
- **Costul e mai împrăștiat:** la unul din zece ordine pasivul trece de 8 / 13 / 21 / 37 pb.
- **Limita de timp contează puțin:** 96–100% se umplu în 5 minute; 15, 30, 60 și 120 de minute dau același cost.

## Formula (în `executie.py`)
- imediat = 5,2 + 0,5·spread
- pasiv = 2,85 + 0,40·spread + 0,0065·volatilitatea pe oră + graba·așteptarea/60; economia e plafonată la 3 pb
- așteptarea, în minute = 0,2 + 3,5·x + 85·x², cu x = spread / volatilitatea pe oră
- graba = câți pb pe oră așteptăm să fugă prețul în sensul ordinului. Imediatul devine mai bun de la circa 390 / 150 / 95 / 50 pb pe oră (spread sub 2 / 2–5 / 5–10 / 10–18). Semnalele de ore sau zile sunt mult sub aceste praguri.

Când semnalul are dreptate în ora următoare (cea mai bună cincime a mișcărilor), pasivul costă 6,8 pb, imediatul 7,7. Excepție: la spread peste 10 pb, 13,7 față de 12,3. Dacă are dreptate chiar în următoarele 5 minute, pasivul pierde: 11,3 față de 7,9.

## Economia pe an (formula, pe `cost_kraken.json`; rotație = suma schimbărilor de pondere pe zi)
| Piețe | Imediat → pasiv | 5%/zi | 20%/zi | 100%/zi | 400%/zi |
|---|---|---|---|---|---|
| sub 2 pb (6) | 5,8 → 3,6 | 0,4% | 1,5% | 7,7% | 31% |
| 2–5 pb (22) | 7,2 → 4,9 | 0,4% | 1,7% | 8,3% | 33% |
| 5–10 pb (41) | 8,9 → 6,4 | 0,5% | 1,8% | 9,2% | 37% |
| 10–18 pb (36) | 12,2 → 9,5 | 0,5% | 2,0% | 10,0% | 40% |
| 18–40 / peste 40 pb (65 / 25) | 19 / 54 | fără economie dovedită (excepție RIVER) | | | |

Semnalul orar (54% brut, 261% cost) ar rămâne cu un cost de circa 150–200% și tot pierde. Rotația mică rămâne condiția.

## Observații cerute (fără altă alegere)
- **Spread sub 2 pb: așteptăm mereu?** Da, mai ieftin în 94 din 94 de ore. În cele mai agitate 1% dintre momente economia scade la 0,7 ± 0,5 pb.
- **Prețul fuge cât așteptăm: trecem pe taker?** Nu. Trecerea costă atunci cu 2,9–3,7 pb mai mult decât să rămânem.
- La agitație extremă (peste 500 pb pe oră) nu avem dovadă că așteptarea ajută: −1,3 ± 3,0 pb.

## Ce date ne trebuie pentru spread peste 20 pb (89 de piețe)
Acolo un ordin așteaptă probabil 10–45 de minute, iar noi avem câte o oră pe APE, CHZ și ATOM. Pentru o eroare de circa ±0,7 pb trebuie cam 20 de piețe × 4 zile:
1. **Cel mai bun preț pe ambele părți, la secundă**: colectorul nostru, cu o a doua listă fixă (de exemplu MON, PORTAL, WLFI, FARTCOIN, MUBARAK, JUP, ETHFI). Simulatorul rulează neschimbat.
2. **Tranzacțiile publice una câte una**: ora în milisecunde, preț, cantitate, sens, tip, plus prețul și ora de creare ale ordinului care aștepta. Dau costul real al celor umplute, dar nu arată ordinele neumplute, deci singure nu ajung.
3. **Prețul mark la secundă**, ca mijloc, și **cantitatea pe primele 5 niveluri**.

## Îndoieli
- Patru zile și numai piețele cele mai tranzacționate în ora respectivă. Nu vedem coada și adâncimea.
- Efectul grabei a ieșit la verificare cu 38–47% mai mic decât în formulă pe 2–10 pb, deci în afara criteriului de ±30%, dar în sensul prudent.
- Costul pasiv crește cu cel mult 0,2 pb la latență de 3 s cu umplere mai strictă și cu cel mult 0,3 pb dacă decizia cade fix la începutul minutului.

## Fișiere
`executie.py` (executorul simulat și formula; nu trimite ordine), `test_executie.py` (27 de teste, cu `proba_reala.csv/.json`), `cost_kraken_executie.json` (195 de piețe), `rezultat.json` (toate cele 12 politici), `protocol.json`, `scripturi/`. Modulul și simulatorul C dau același rezultat pe 26.880 de ordine. Fără `semnal.py` și flux: e un cost, nu o sursă de profit.
