# Agentul pe companii (1 ianuarie 2027): nu intră

**Întrebarea.** Un model antrenat pe prețurile zilnice ale companiilor mari americane știe să aleagă între ele destul cât să plătească tranzacționarea?

**Datele.** Yahoo Finance, zilnic, 2005–2026: 714 companii găsite din 902 care au fost în S&P 500. În fiecare zi intră numai membrii indicelui din ziua aceea. Lipsesc 188 de companii dispărute, mai ales cumpărate de altele, deci cifrele sunt ceva mai bune decât realitatea. Datele nu se publică.

**Regulile, scrise înainte de cifre.** Semnalul se știe la închiderea zilei, intrarea e la deschiderea următoare. Alegerea numai pe 2013–2022, mergând înainte an cu an. 2023–2026 se deschide o singură dată.

## Ce a ieșit
| Model | Unde | 2013–2022, Sharpe net |
|---|---|---|
| Rețele pe tabel, fără direcția pieței | 300 de companii, costuri de contracte perpetue | −0,1…−0,7 (fără costuri 0,2–0,4) |
| Rețele pe tabel, libere | la fel | 0,1…−0,3 (fără costuri sub zero) |
| Regresie ridge, 5 și 21 de zile | la fel | −0,1…−0,9 |
| Arbori (LightGBM), 5 și 21 de zile | la fel | −0,2…0,2 (fără costuri 0,8–1,6) |
| Toate, pe cele 17 companii tranzacționate ca perpetue | costuri și finanțare reale | nimic sigur (cel mult 0,58, t 1,8) |
| Arbori, 50 cumpărate și 50 vândute din 300 | costuri de bursă obișnuită, 3 pb pe latură | 0,72 (t 2,3); cele cumpărate +7,9% pe an peste medie (t 2,7) |

Înainte de examen s-a scos o greșeală: companiile tranzacționate azi ca perpetue erau în listă și în anii când nu erau în indice, deci alese cu ochii de azi. Cu ele, cifra era 0,87.

## Examenul, 2023–2026, deschis o singură dată
- 50 cumpărate și 50 vândute: Sharpe net **0,34** (t 0,7; cerut 0,6), scădere maximă 88%; pe ani 0,14, 1,06, −0,30, 0,62.
- Cele 50 cumpărate: 16,3% pe an; media celor 300: 15,6%; SPY: 18,6%. Peste medie **+0,7% pe an** (cerut 3%).
- Cu intrarea abia la închiderea zilei următoare: −0,05 și −2,9% pe an.

**Verdict: picat. Nu intră nici în cont, nici pe hârtie.** Rețelele pe șiruri au rămas neterminate; cei mai buni, arborii, au picat, deci nu se reiau.

Fișiere: `comp_tablou.py` (trăsăturile), `comp_antreneaza.py` (rețelele, torch), `simplu2.py` (regresia și arborii), `anual.py` (modelul înghețat), `citeste_bursa.py` (regula și măsura).
