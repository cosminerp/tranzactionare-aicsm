# Figurile de pe grafic aduc bani?

**Nu, nu dovedit. Din 48 de variante testate, niciuna nu trece.** Figurile se pot desena, ca informație, cu procentul real lângă ele. Nu trebuie să deschidă poziții.

**Ce am testat.** 16 figuri: W, M, cozi, respingere și rupere de suport/rezistență, linii oblice, triunghi, cap și umeri. Sensul e cel din manual. Regulile au fost scrise înainte de rezultate (`protocol.json`) și n-au fost schimbate.

| Test | Cazuri | Direcție nimerită | Martori | Figuri cu net pozitiv | Cel mai bun t (trebuie 3) |
|---|---|---|---|---|---|
| Zilnic, 5 zile (principal) | 90.693 | 41,0–56,0% | în medie cu 0,2 puncte mai bine | 8 din 16 | 1,27 |
| Zilnic, 10 zile | 83.233 | vezi `rezultat.json` | în medie cu 0,6 puncte mai bine | 8 din 16 | 1,34 |
| Orar, 24 de ore | 210.762 | 44,9–53,4% | în medie cu 1 punct mai bine | 0 din 16 | negativ |

Martorii sunt aceleași piețe, același sens și aceeași durată, dar cu data mutată la întâmplare.

**De ce par să meargă.** Când te uiți înapoi, W-ul pare cumpărat la al doilea minim: 92% reușite, +13% în 5 zile. Dar atunci nu știai că va fi un W. Cumpărat când se confirmă: 44,7% reușite, −0,35% net pe caz. La intrări la întâmplare: 45,4%.

**Cele mai apropiate de o urmă** (niciuna dovedită):
- Rupere de rezistență, zilnic: +1,08% net la 5 zile, t 1,27, pozitiv în toate cele 3 perioade, bate 96% dintre martori.
- Cap și umeri, SHORT, zilnic: +1,18% net la 5 zile, t 1,26, pozitiv în toate cele 3 perioade, bate 98% dintre martori.
- Coadă lungă jos, orar: 51,6% față de 48,4% la martori, +0,28% brut, dar −0,08% după costuri.

În total 6 variante din 48 bat 95% dintre martori. Din pură întâmplare ne-am aștepta la 2–3, deci nu e o dovadă. Respingerea la suport, cea mai îndrăgită, a ieșit printre cele mai slabe: −1,86% net la 5 zile.

**Limite.**
- Pe zilnic, oscilațiile sunt mari: un avantaj mic, sub circa 2% pe caz, nu poate fi nici dovedit, nici exclus.
- Orarul are doar 41 de piețe rămase după filtrare, alese azi (favorizează LONG), și doar 2 perioade.
- SHORT e calculat fără finanțare și ca și cum s-ar putea vinde oricând; în realitate, pe monedele mici, nu se poate.
- Fără stop și fără țintă. Alte definiții ale figurilor pot da alte cifre; am testat una singură pe figură.
- Prețuri Binance, nu Kraken.

**Ce recomand.** De desenat pe grafic cu textul „a mers în X% din cazuri; la întâmplare Y%”. Nu le folosiți la decizii. Ruperea de rezistență și cap și umeri se pot urmări doar pe date noi, cu protocol nou.

**Folosire.** `figuri.detecteaza(bare, acum_ms)` cere bare închise, ideal cu 250 de bare înaintea zonei desenate. `ts_confirmare` e deschiderea barei; figura se știe la închiderea ei. `figuri.procente()["1d" sau "1h"][tip]` dă procentele. La triunghi, punctele sunt: 2 maxime, 2 minime, confirmarea (două linii, nu una). Circa 7 ms la 500 de bare.

**Refacere.** `python3 studiu.py zilnic`, `python3 studiu.py orar`, `python3 asambleaza.py`, `python3 test_figuri.py`. Primele trei cer directorul `../lucru`.
