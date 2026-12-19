# TAI-SCALP-01 · sesiunea 3 (20.12.2026, 01:00) — redarea cronologică, tipurile de ordine, cele 12 teste

## Ce s-a scris
- `pariuai/scalp_redare.py` — convenția de cost din secțiunea 4 (zecimale exacte), execuția agresivă pe niveluri, ordinul limită (pasiv, agresiv, post-only respins, parțial, anulare întârziată, coadă în față), stop și țintă pe bare cu ambele limite la cazurile ambigue, redare pe bare cu jurnal determinist și amprentă, cele patru trasee pe aceeași intenție (fără tranzacție, taker/taker, maker/taker, maker/maker cu reziduu închis agresiv).
- `tests/test_scalp_redare.py` — cele 12 teste din secțiunea 12. Toate trec local.

## Probele numerice din mandat, reproduse de teste
| Probă | Rezultat |
|---|---|
| 5+5 pb comisioane, 3+3 pb alunecare, spread 5 și 5 pb, la 1.000 USD | 21 pb = 2,10 USD |
| mișcare favorabilă 20 pb / 30 pb, nefavorabilă 30 pb | −0,10 / +0,90 / −5,10 USD (la fel cu direcția inversată) |
| prag de echilibru în cazul binar ±30 pb | 85%; la 55% câștigătoare media e −1,80 USD |
| LONG 100 → 100,30, q = 10, comision 0,0005 | brut 3,00, net 1,9985 USD |
| SHORT 100 → 99,70 | brut 3,00, net 2,0015 USD (diferența de 0,003 = comisionul pe noționalul de ieșire) |
| +1 USD net la 1.000 USD și 21 pb | 31 pb |

## Ce verifică fiecare test
1. simetria LONG/SHORT la oglindirea prețurilor · 2. costuri, procent/pb, lot, multiplicator, fracțiuni de oră (15/60/300 s nu se rotunjesc la zero) · 3. spread lipsă ≠ spread zero, alunecare deja inclusă, finanțare cu ambele semne și cu schimbare de rată · 4. limită pasivă / agresivă / post-only respins / parțial · 5. lipsă de adâncime, două niveluri, același volum nedat de două ori, atingere fără tranzacție, anulare întârziată · 6. ceas decalat, mesaj întârziat, duplicat, întrerupere (gol vizibil), repornire · 7. viitorul modificat nu schimbă deciziile și tranzacțiile deja făcute · 8. stop și țintă în aceeași bară (se socotește stopul, se păstrează și cealaltă limită, cazul se numără), închidere la sfârșitul perioadei · 9. lecția scrisă o singură dată, reluare identică, candidatul nu schimbă evaluatorul · 10. numerar, taxe, finanțare, reducere parțială, realizat + nerealizat fără dublă numărare · 11. preț constant: pierde cu costuri, exact zero fără · 12. jurnal identic la aceleași date; modulele de cercetare nu importă broker / bursă / rețea; conexiunile sunt blocate pe durata testului.

## Nepotrivirea de cost din aplicația existentă (confirmată de testul 3)
`cost.scor_economic` socotește un spread **lipsă sau zero** drept 5 pb; `PaperBroker._fill` socotește spreadul **lipsă** drept zero. Aceeași tranzacție e deci evaluată cu 21 pb la decizie și executată cu 16 pb când cotația nu are spread. Testul fixează comportarea de acum ca să se vadă orice schimbare; corectarea traseului de decizie (lipsă = necunoscut → fără scor) se face ca schimbare separată, măsurată, pentru că mută pragul tuturor deciziilor.

## Ce nu s-a putut face încă
- Cele patru trasee pe date reale: cer cotații la secundă — colectorul a fost scris pe stație și pornește la următoarea repornire a aplicației (fișierul `SCALP_COLECTOR` e pus).
- Reconcilierea cu jurnalul contabil al aplicației (partea „cu panoul” din testul 10): testul acoperă aritmetica; compararea cu `contabilitate*` pe datele stației rămâne pentru sesiunea 5.
