# „Plasa adâncă” în timp real, cu bani virtuali

**Ce face.** Un proces separat ține, pe hârtie, ordine de cumpărare și de vânzare departe de preț pe cel mult 30 de perpetue Kraken și prinde vânzările și cumpărările grăbite. Regula e varianta R5 din studiul „formator”, cu motorul neschimbat (amprentă verificată la test). Nu există chei, ordine sau adrese private în cod: numai fluxuri publice.

**Pornire.** Fișierul `PLASA_LIVE` în rădăcina aplicației (orice text, dar primul rând diferit de `0`), apoi repornirea aplicației. **Oprire:** primul rând `0` sau ștergerea fișierului; procesul se oprește ordonat în câteva secunde. Dacă aplicația moare, procesul se închide singur. La repornire continuă din registru, fără dubluri și fără umpleri pentru pauză. **De la zero, păstrând ce a fost:** se crește `numaratoare.nr` în `protocol.json` și se reface amprenta; la pornirea următoare conturile încep de la zero, iar cele vechi rămân în bază cu „@1”. **De la zero, fără urme:** se șterge `date/plasa/` cu steagul oprit.

**Unde se vede.** `date/plasa/stare.json` (ruta `/api/plasa`); câmpurile sunt în `CONTRACT.md`. Verdictul zilnic: `date/plasa/verdict.json`.

## Conturile
| cont | ce e |
|---|---|
| `cont` | **cel care se judecă**: ordine mutate rar, limita de mesaje a bursei respectată prin construcție, −5% = oprire definitivă |
| `des` | umbră: R5 de bază, cu mesaje fără limită |
| `k1`, `k2`, `k3.5` | umbre pe toate piețele; din ele se alege zilnic lățimea |

## Prudența simulării
Un ordin are efect după 250 ms, plus întârzierea fluxului, plus așteptarea la limita de mesaje. Se umple numai când o tranzacție publică trece prin prețul nostru; la preț egal, abia după ce s-a consumat tot ce era în față. Dacă piața trece peste ordin fără tranzacții, îl socotim umplut tot. Datele proaste retrag ordinele, iar timpul se numără separat.

## Verdictul (`protocol.json`, cu amprentă; procesul nu pornește dacă fișierul e schimbat)
La 10 zile bune se spune numai cum merge; la 30 trece sau nu trece: net pe plus cu t ≥ 2, fiecare jumătate a umplerilor pe plus, pe plus fără cele mai bune 2 piețe, umplerile seamănă cu simulatorul studiului, oprirea de −5% neatinsă.

## Ce nu e dovedit
- **Că aduce bani.** Asta măsoară proba. Cifrele studiului (12,7 și 20,5 USD pe zi) nu sunt ale acestui cont: cu 30 de piețe, reacție de 250 ms și ordine mutate rar, din ele ar rămâne cam 7–11 USD pe zi (10,4 și 16,7 × 0,87 × 0,75).
- Am trecut prin codul acesta cele 5 zile-piață cu registru adevărat din studiu: cu ordine mutate rar, plasa a prins jumătate din suma pe care o prinde simulatorul studiului, iar cele trei lățimi adunate au pierdut 2,2 USD. Prea puține zile pentru o concluzie, dar nici o confirmare.
- Că ordinele noastre nu ar schimba purtarea celorlalți; că la o ruptură de legătură le-am putea retrage la timp.
- Cum arată o cădere generală: studiul o estimează la −800…−1.500 USD cu 30 de piețe. Oprirea la −5% s-ar declanșa, dar pierderea ar putea trece de ea.

## De știut
- Kraken închide fluxul public folosit aici (`ws/v1`) la **1 martie 2027**. Proba de 30 de zile încape; după ea trebuie trecut pe fluxul nou. Același lucru e valabil pentru `wsfeed.py` din motor.
- Binance rămâne uneori în urmă pe stație (până la 47 s la proba tehnică). Atunci reperul trece imediat pe marcajul Kraken, iar legătura se taie și se reface singură.
- Datele brute: cel mult 14 zile și 2 GB (~40 MB pe zi într-o noapte liniștită).

Fișiere: `formator.py` motorul · `bursa.py` bursa simulată · `conturi.py` bani, limite, mesaje · `piata_vie.py` mărimile · `carte.py` registrul · `fluxuri.py` rețeaua · `proces.py` bucla · `registru.py`, `inregistrare.py` discul · `simulator_studiu.py`, `comparatie.py`, `verdict.py` judecata · `seminte.json` ultimele 14 zile din studiu. Teste: `python tests/test_plasa.py`.
