# Răspuns la pachetul „Rezultatul net pe poziție încheiată” (27 decembrie 2026)

Pachetul primit e în `pascal_usd/`, neschimbat.

## Ce arată registrul

Contul curajos, 25–26 decembrie 2026, numai valori adunate:

- 204 poziții încheiate; rezultatul obișnuit, în valoare absolută: 2,76 USD; 11 poziții la cel puțin 20 USD, în plus sau în minus.
- **148 din cele 204 au fost tăiate de două „vieți noi” cerute din comenzi**, când s-a schimbat suma de pornire. La Direcția, 142 din 149, după 21 de ore, respectiv 4 ore de viață. Diagnosticul din pachet nu le desparte, deci cifrele lui descriu resetările, nu strategia. În registru se recunosc după `umpleri.cum = 5` și după motivul vieții.
- Rămân 7 închideri firești ale Direcției, una a lui Claude și 48 ale plasei, între timp oprită. Prea puține pentru o concluzie.
- Din studiu (`cercetare/orchestrator/directia_mare/rezultat_capital.json`, 10.000 USD, iulie 2022 – decembrie 2026): 12.016 poziții ținute în mod obișnuit 7 zile; 44% închise la cel puțin 20 USD și 14% la cel puțin 100 USD, în plus sau în minus.

## Ce s-a făcut

1. **Măsura, în aplicație.** Pe Acasă, „Cât aduce o poziție încheiată”: pe fiecare jucător, câte s-au încheiat, rezultatul obișnuit, câte au trecut de 20 și de 100 USD, pe plus și pe minus. Pozițiile tăiate de o viață nouă nu intră și sunt numărate separat (`pariuai/curajos/intregi.py`).
2. **Cel puțin 20 USD la țintă, după costuri**, la orice poziție hotărâtă de Claude sau de elevul lui (`CASTIG_MIN` în `pariuai/curajos/claude_limite.py`). Pragul numai refuză intrări; nu mărește suma, nu lărgește ținta și nu atinge nicio ieșire.
3. **Stopul la repornire.** Stopul, ținta și termenul treceau deja prin repornire. Se putea pierde un singur caz: stopul atins chiar înainte de oprire, cu prețul întors între timp. Acum ieșirea începută se duce la capăt (`pariuai/curajos/executant.py`).
4. **Contul nu se mai resetează** (hotărârea proprietarului, 27 decembrie 2026). Butonul „viață nouă” a fost scos, iar cererea e refuzată și în lista de hotărâri, și în procesul contului. O viață nouă pornește numai singură, după ce contul s-a golit (sub 1.000 USD) sau a fost lichidat, tot cu 10.000 USD.

## Ce nu s-a făcut și de ce

Experimentul cu două conturi separate, 180 de zile: filtrul se aplică numai intrărilor cu țintă și stop. Direcția, care ține cele mai multe poziții, nu are nici țintă, nici stop, deci experimentul nu ar răspunde la întrebarea pentru care e făcut. Pragul de 20 USD lucrează direct în contul curajos, pe bani virtuali, iar fiecare refuz rămâne scris, cu motivul lui.

## Ce lipsește

Pachetul trimite la constatările auditului reviziei `cbd641a` (plafonul depășit în tranziție, țintele expirate, lichiditatea consumată, finanțarea, ordinea temporală). Textul auditului nu a fost primit; constatările se verifică în cod după ce vine.
