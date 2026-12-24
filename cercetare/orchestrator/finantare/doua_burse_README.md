# Două burse: Kraken și OKX Europe (25.12.2026)
**Răspuns.** Împreună, perechea neutră pe acțiuni și arbitrajul de finanțare ar fi adus unui cont de 10.000 USD cam **46 USD pe lună** în 93 de zile (interval 22–75), cu 54% din capital folosit și o scădere maximă de 32 USD. Cam 70% vine din perechea neutră pe care o avem deja. Arbitrajul între burse e un **candidat pentru umbră**, nu o sursă dovedită. Lărgirea pe OKX și diferențele de preț: **NU**.

**1. Arbitraj de finanțare** (25% din cont, cel mult 25 de perechi, 4 execuții imediate plătite)

| | DEV 22.09–15.11, % din cont | Închisă 16.11–23.12, % din cont | Pe an, pe capitalul folosit (închisă) |
|---|---|---|---|
| Regula scrisă dinainte (14 zile) | −0,002 | +0,268 | +11,1% |
| Aceeași, ținută mai mult (**adăugată după DEV**) | +0,137 | +0,288 | +11,8% |

- **Verdict după protocol: regula scrisă dinainte NU trece**, fiindcă n-a câștigat pe DEV. Ținea o pereche 7 zile, deși costul e împărțit la 30. Varianta adăugată a trecut singura ei probă curată, perioada închisă. Pe toate cele 93 de zile, cu intrările plătite, dă +8,2% pe an pe capital.
- **De unde vine:** la monede, LONG plătește −2,1% pe an pe Kraken și +9,7% pe OKX (LONG Kraken, SHORT OKX). La acțiuni, 17,0% pe Kraken și 2,6% pe OKX (invers).
- **E fragil:** la cost ×1,5 rămân 4,5% pe an pe capital, cât banii fără risc; cu finanțarea la jumătate, −0,5%.
- **Distanța dintre burse:** de obicei 10 pb, sub 80 pb în 99% din ore. Pierderea temporară maximă: 0,12% din cont; pe o pereche, 2%.
- **Marja:** cu 40% pe fiecare picior n-a fost nevoie de nicio mutare de bani în 93 de zile (minimul a fost 23%); cu 25%, una singură. O monedă care sare cu 50% costă 0,6% din cont pe o bursă. Pericolul e mișcarea comună: la −30% pe toate monedele rămâne 23% marjă, la −50% partea Kraken ajunge la lichidare (5% rămas, cât menținerea). Pe 10.10.2025, monedele au căzut în medie cu 37% în câteva ore. Marja se verifică la oră, iar banii se mută sub 20%.

**2. Perechea neutră lărgită: NU aduce nimic.** În perioada închisă, +0,440% din cont cu OKX, față de +0,453% numai pe Kraken. Cele 34 de acțiuni care au perpetuu numai la OKX plătesc acolo 0,4% pe an (mediana); doar AAOI trece de 8%. Mai mult capital încape în aceleași perechi, nu în altele: fiecare 10% din cont în plus aduce cam 1,1% pe an pe cont.
**De măsurat spreadul spot** luni, 28.12, după 14:30 UTC: **MU, NBIS, SOXL** (apoi PLTR). Dacă e sub 20 pb, câștigul neutrei urcă de la 3,9% la 4,5% pe an pe cont.

**3. Diferențe de preț la oră: NU.** Se închid în mai puțin de două ore, dar fiindcă prețul Kraken îl ajunge pe cel OKX. După semnal, brutul e aproape zero, iar cele patru execuții costă 38 pb: **−37 pb pe tranzacție**, în ambele perioade, la fel cu tranzacțiile reale Kraken.
**Capcană pentru toți:** în datele Kraken, deschiderea barei e închiderea celei precedente. Cu acel preț vechi, aceeași regulă arăta fals +47 pb și 89% câștigătoare. Perechea neutră nu e atinsă: pe 360 de momente verificate, prima vânzare reală de după 00:00 a fost cu 3 pb ± 2,6 mai bună decât prețul folosit.

**4. Contul de 10.000 USD, pe lună** (35% neutră + 25% arbitraj)

| USD | Oct. | Nov. | Dec. (23 de zile) | Medie | Finanțare la jumătate |
|---|---|---|---|---|---|
| Neutră | 31 | 35 | 32 | 32 | 15 |
| Arbitraj | 3 | 28 | 11 | 14 | −1 |

**Cât de sigur e?** Puțin. Trei luni, un singur regim, contracte OKX noi. Intervalul de mai sus presupune că regimul rămâne. Partea Kraken din perioada închisă o văzusem deja, deci numai diferențele dintre burse au fost cu adevărat nevăzute. Banii fără risc, pe același capital, ar da 18 USD pe lună.

**Limite:** spreadurile sunt dintr-un instantaneu din 24.12 seara; comisionul OKX de 0,05% e preluat, neverificat de mine; închiderea forțată a părții câștigătoare de către bursă (ADL) nu e simulată.
**Recomand:** arbitrajul numai în umbră, cu `doua_burse_modul.py` și marjă de 40%; perechea neutră rămâne pe Kraken.
**Oprire, scrisă înainte de cifre:** media pe 14 zile a perechilor deschise sub 3,2% pe an, sau net negativ pe 8 săptămâni.
**Fișiere:** `doua_burse_protocol.json`, `doua_burse_rezultat.json`, `doua_burse_modul.py`, `doua_burse_test.py` și scripturile `doua_burse_*`.
