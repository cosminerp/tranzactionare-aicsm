# Ciclul orar de cercetare (din 22.12.2026)

O ipoteză pe trecere, pe instantaneul imuabil, numai citire, cost 21 pb dus-întors. Numai agregate. Nimic de aici nu se activează pe cont.
Prag pentru „merită confirmare”: t pe zile ≥ 3,1 (corecție pentru 48 de încercări din scanarea pieței + cele de aici) și rezultat pozitiv în afara dezvoltării.

| # | Ipoteza | Date | Rezultat | Verdict |
|---|---------|------|----------|---------|
| 1 | Estimarea proprie a motorului (m19) prezice mișcarea pe 6 h | 4.103 decizii, 9 zile | corelație de ranguri −0,04; pe zile −0,006 (t −0,12); estimare pozitivă (204): brut −81,7 pb, net −102,7 pb; estimare negativă (3.899): brut +2,1 pb | insuficient (sub 10 zile); descriptiv: estimarea nu ordonează rezultatele |
| 2 | După o oră cu BTC ≥ 1%, piețele cu beta mare continuă (sau se întorc), 1 h și 3 h | 225 evenimente, 152 piețe, 6,5 luni | toate 4 variantele negative pe dezvoltare (−15…−27 pb pe eveniment); niciuna pozitivă pe toate perioadele | respins |
| 3 | După o oră extremă pe o piață (interval ≥ 3× și volum ≥ 3×): întoarcere sau continuare, 1 h și 6 h | 18.113 evenimente, 153 piețe, 6,5 luni | toate 4 variantele negative pe dezvoltare (−4…−38 pb pe bară); întoarcerea pe 6 h: −3,9 / +23,7 / −52,4 pb pe cele trei perioade | respins |

## Contraauditul din 22.12 seara — corecții

- **H3 (ora extremă), v2**: volumul lipsă nu mai e tratat ca zero (fereastra cere 20 de volume observate; un 0 observat rămâne valid). În aceste date nu există niciun volum NULL: 0 detecții afectate, rezultatele celor 4 variante sunt identice cu v1, verdictul rămâne „respins”. Cele 582 de detecții neincluse din v1 (18.113 − 17.531) sunt toate dinaintea începutului evaluării (primele 200 de ore, perioada de încălzire); 0 fără preț de ieșire. v2 urmărește și cele 15 detecții din ultimele 8 ore (după capătul evaluării), numărate separat. Fișiere: `h3_extrem_v2.py`, `h3_v1_contabil.py` și rezultatele lor.
- **QQQX SHORT (H1V Nasdaq)**: descrierea corectată în `cercetare/rev2/h1v_nasdaq_rezultat.json` și în cele trei copii `TAI_rezultat_20261222.json`: netul +20,71 pb este PESTE mediana netă a martorilor aleatori (+4,11 pb la același cost; diferență +16,60), dar în intervalul lor central [−30,21; +37,01] → avantaj nedovedit. Cifrele nu s-au schimbat.
- **R07: 111 față de 112 semnale pe dezvoltare — reconciliat după ID.** Pe același instantaneu și același univers (40 de piețe), aceleași 113 semnale generate; regula studiului (ora intrării + 34 h ≤ graniță) păstrează 111, regula H-V1 (ora semnalului < graniță − 32 h) păstrează 112. Cele 111 sunt comune. Singurul semnal în plus la H-V1: `CRV/USD:USD`, semnal cu 34 h (intrare cu 33 h) înainte de 1 octombrie, ținut 3 bare, net −501,27 pb. Cu el media trece de la −2,76 la −7,21 pb — exact cifrele publicate. Nicio diferență de univers sau de date. Protocolul H-V1 înregistrat rămâne neschimbat. Fișiere: `reconciliere_r07.py`, `reconciliere_r07_rezultat.json`.
