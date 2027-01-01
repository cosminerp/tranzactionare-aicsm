# Un model pe toate piețele (1 ianuarie 2027): examenul e picat, rețeaua își dă examenul din nou, pe viu

**Întrebarea.** Un model antrenat pe tot ce se poate ține la o bursă obișnuită (indici din circa 45 de țări, sectoare, aur, argint, petrol, gaz, cereale, obligațiuni, valute), cu companii și monede la învățare, câștigă destul cât să merite bani?

**Datele.** Yahoo Finance, zilnic, 129 de fonduri americane, 1993–2026. Fonduri, nu contracte futures la rând: în prețul unui fond intră și rostogolirea contractelor, și dobânda. La învățarea arborilor s-au adăugat 714 companii și primele 150 de monede. Datele nu se publică.

**Regulile, scrise înainte de cifre:** `PROTOCOL.md`. Semnalul se știe la închidere, intrarea e la deschiderea următoare; costuri 2–8 pb pe latură; totul se socotește peste dobânda la trei luni. Alegerea pe 2008–2022, mergând înainte câte doi ani; 2023–2026 se deschide o singură dată, cu regulile contului cu tot.

## Ce a ieșit (raportul anual dintre câștigul peste dobândă și mișcare)
| Varianta | 2008–2022 | 2023–2026 |
|---|---|---|
| Toate fondurile ținute LONG, la risc egal pe clasă | 0,18 | −0,06 |
| Trendul simplu, pe 1, 3, 6 și 12 luni | 0,43 | −0,29 * |
| Arbori (LightGBM) care prezic următoarele 10 zile, învățați pe fonduri | −0,25 ** | – |
| Aceiași arbori, învățați pe tot la un loc | −0,19 ** | – |
| Rețeaua care învață direct banii rămași după costuri, 8 semințe | 0,44 | 0,36 * |
| **Rețeaua + trendul, la risc egal (varianta aleasă)** | **0,65** | **0,23** |

\* numai ca informație, după verdict. ** fără pragurile contului.

**Verdict: picat** (cerut 0,5). În bani: 6,2% pe an în 2023–2026, din care circa 4,3% dobânda; scădere maximă 15,4%.

**Ce urmează.** Rețeaua singură a ținut și pe anii nevăzuți, dar am aflat asta uitându-ne la ei, deci nu se pune la socoteală. Își dă examenul din nou pe singurele zile cu adevărat nevăzute, cele care vin: contul „Bursa”, pe hârtie, cu reguli fixe (`PROTOCOL.md`, „Exercițiul pe viu”), control la 1.07.2027 și verdict la 4.01.2028.

**Mai multă antrenare?** Rețele antrenate cu un an mai mult nu merg mai bine (0,68 față de 0,71 pe șapte ani, `proaspat.py`). Mai multe rețele la un loc da, dar puțin: una singură 0,37, opt 0,47, 32 circa 0,49.

**Companiile pe o bursă de contracte perpetue.** Trendul săptămânal pe 714 companii, 2006–2022, cu finanțarea măsurată acolo (LONG plătește circa 15% pe an, SHORT primește 13%): −0,65 după costuri, 0,15 fără ele (`trend_comp.py`).

Fișiere: `tot.py` (trăsături, arbori), `retea.py` (rețeaua), `masoara.py`, `masoara_n.py` (alegerea), `regula.py` (contul, cu codul din `pariuai/bursa`), `verdict.py`, `viu.py` (rețelele contului viu), `par_bursa.py` (codul din aplicație dă exact cifrele studiului).
