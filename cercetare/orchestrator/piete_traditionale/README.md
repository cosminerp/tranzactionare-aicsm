# TRADIȚIONAL: metale, energie, indici, acțiuni tokenizate (24.12.2026)
**Răspuns: nu. Nicio sursă nu trece pragurile, deci nu am scris nimic în `comun/fluxuri`.** 12 variante, alese numai pe date până la 31.12.2024 (perpetuele noi: până la 31.08.2026). Cifre nete, pe an, după cost și finanțare.

| Varianta | Alegere | t | Seif | Verdict |
|---|---|---|---|---|
| A1 / A2 trend, 35 de piețe, 1988–2024 | +4,8% / +6,4% | 2,57 / 3,34 | – | fenomenul există, dar e ~0 din 2010 |
| A3 / A4 trend, 9 piețe de pe Kraken, 2001–2024 | −4,6% / −3,8% | −2,21 / −1,70 | nedeschis | nu |
| B1 LONG noaptea | −29,7% | −0,95 | – | nu |
| B2 / B3 contra abaterii / cu abaterea | −7,6% / +1,9% | −0,70 / 0,19 | – | nu |
| B4 contra abaterii, numai weekend | +10,7% | 1,29 | +9,0%, Sharpe 0,44 | nu |
| C1 / C2 perechi: revenire / trend pe raport | −8,0% / −4,9% | −8,0 / −4,9 | – | nu |
| C3 SHORT SOXL + SHORT SOXS | +6,3% | 2,17 | +10,0%, Sharpe 0,26, scădere 30,6% | nu (cerut 0,5) |
| C4 același aur pe două perpetue | +13,4% | 1,97 | nedeschis | nu: tot câștigul e din GLDX, aproape netranzacționat; fără el −1,1% |

**Trendul** nu merge pe Kraken din cauza finanțării: brut +4,5% (t 2,04), costuri −1,7%, finanțare −6,6%, fiindcă LONG plătește 8–30% pe an la cele mai multe piețe. Chiar cu finanțare zero, t e 1,26. La fel cu altă întârziere sau altă zi. Energia e măsurată prin fonduri: în 2006–2024 CL=F lipit arată +0,2% pe an, USO, cu rostogolire, −10,0%.
**Noaptea** SPY câștigă 3,6 pb și QQQ 4,8 pb (2015–2024); costul dus-întors e 16 pb.
**Weekendul:** la alegere abaterea de duminică se întorcea toată (panta −0,97, 14 weekenduri); în seif nu (panta +0,34, t 0,56, 16 weekenduri). Și seara panta e ~0. Un studiu public pe 421 de acțiuni ([arXiv 2611.41257](https://arxiv.org/pdf/2611.41257)) găsește și el că mișcarea de weekend arată direcția deschiderii.
**Luni crypto (urcare / coborâre / lateral), până în 2024:** A4 −4,4 / −7,3 / −9,6%; C3 +3,5 / +16,1 / +7,8% (t cel mult 1,2). Corelația cu trendul săptămânal: A4 +0,10, C3 −0,07.

**Ipoteză născută DUPĂ seif, deci nu e dovadă (a 13-a încercare).** C3 depinde mult de ziua readucerii (2025–2026: între +8% și +40% pe an). În 5 tranșe, câte una pe zi: 2010–2024 +6,7%, t 2,80 (1,70 dacă SHORT pe SOXS plătește 5,6% pe an); 2025–2026 +21,6%, Sharpe 0,85, scădere 21,9%; pe perpetuele reale, 05.09–23.12.2026, +23,0%, corelație săptămânală 0,94 cu simularea. Merită cel mult urmărire cu bani virtuali, separat de contul comun; câteva luni verifică execuția și finanțarea, nu dovedesc câștigul.
**Folositor imediat:** LONG pe aur prin PF_XAUT (8% pe an) sau PF_PAXG (9%), nu prin PF_XAU (16%). În august, aceeași lună: 10%, 7% și 20%.

**Îndoieli și abateri.** (1) B4 am adăugat-o după ce am văzut panta din alegere, în locul lui C5, scoasă înainte de calcul. (2) Seiful B l-am deschis cu t sub 2, numai ca informație, deși scrisesem că nu. (3) Finanțarea medie pe tot 2026 o văzusem înainte de protocol; tot ea e aplicată și trecutului. (4) Studiul public, care acoperă și toamna 2026, l-am citit între fixarea lui B4 și seif; nu am schimbat nimic. (5) C3: t scade la 1,25 dacă SHORT pe SOXS plătește 5,6% pe an; fără martie 2020, +5,2% (t 1,98). (6) Perpetuele pe acțiuni aveau ~90% ore goale în februarie–aprilie 2026.

**Fișiere:** `protocol.json`, `univers.json`, `rezultat.json`, `semnal.py` + `test_semnal.py`, `flux_C3.csv`, `flux_C3_5transe_DUPA_SEIF.csv`. Rulare: `pregatire.py`, `familia_b.py`, `ruleaza_a.py`, `ruleaza_c.py`, `seif.py`, `verificari.py 1`, `verificari.py 2`, `verificari_dupa_seif.py`, `dupa_seif_c3_transe.py`, `scrie_rezultat.py`.
