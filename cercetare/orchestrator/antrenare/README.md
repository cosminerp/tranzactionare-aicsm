# Antrenarea: ce învață aplicația și ce ar trebui să învețe
**Răspuns scurt.** Vocile de azi nu câștigă după costuri și nu e dovedit că învață. Același tip de model, antrenat zilnic pe tot istoricul din 2017 cu ținta „față de piață, împărțit la volatilitate”, trece pragul fixat dinainte. Pe piețele listate azi pe Kraken avantajul nu mai e dovedit, deci recomand numai umbră.

**1. Harta.** Decid: cei 6 experți LightGBM (6 luni orar, țintă „crește/scade” pe 6 ore, zilnic), ponderile lor și modelul meta. În umbră: rețeaua orară și la minut, academia (200 de posturi). Studiul pe 15 ani nu votează orar.
- N-am găsit scurgeri din viitor în trăsăturile și purjarea citite. Probleme: ținta e direcția brută (piețele se mișcă împreună, deci exemple independente puține), lipsesc piețele scoase din listă, iar rețeaua își alege neuronii mereu pe aceleași 14 zile.
- **`Brain.train` promovează orice model cât timp niciunul nu e validat:** 18 din 18 versiuni sunt „campion”, cu încredere „nu e noroc” cel mult 7%.

**2. Vocile (18 zile, 6 ore, piețe cu volum peste 250.000 USD).** Direcție nimerită 47–53%. Netul „primele 20% LONG, ultimele 20% SHORT” e negativ la toate: −16 … −72 pb.
- `trend` ordonează cel mai bine piețele (corelație 0,08; t 3,6), dar mișcarea nu acoperă costul.
- `revenire` ieșea „de inversat” pe prima jumătate; pe a doua semnul s-a schimbat. Inversarea nu s-a confirmat, deci **nu recomand niciuna**.
- Învață? Numai `revenire` trece formal regula (−0,074 → +0,030; t 2,7), dar la 11 voci și treimi de 6 zile nu e dovadă, iar netul rămâne −41 pb. `trend` a scăzut de la 0,125 la 0,063.

**3. Antrenarea nouă** (LONG + SHORT egal, 7 zile, după costuri, din oct. 2018):

| Variantă | Net pe an | t | Din 2024 | Verdict |
|---|---|---|---|---|
| A: tot istoricul, ținta nouă | +34,5% | 3,86 | +47,3% | trece |
| B: 6 luni, ținta nouă | +16,0% | 1,94 | +21,7% | nu trece |
| C: 6 luni, ținta de azi | +5,7% | 0,67 | +23,0% | nu trece |

A bate B cu 18,6% pe an (t 3,2), C cu 28,8% (t 3,8) și toți cei 1.000 de martori. Pe orar, la 6 ore, toate trei pierd mult după costuri (−207% … −295% pe an, sumă simplă), deși brutul e pozitiv.

**Îndoieli, verificate după rezultat:** numai pe piețele listate azi pe Kraken: +14,0% (t 1,4). Regula simplă „volatilitate mică” dă singură +30,0% (t 2,6), deci mare parte nu e învățare. Din 2024, după scoaterea pieței și a BTC: +16,9% (t 1,6). O zi de întârziere: +28,6% (t 3,5). Scădere maximă 34,6%. Finanțarea reală și posibilitatea de SHORT n-au fost verificate.

**4. Bucla.** Atribuția P4 reface tot istoricul la fiecare bară, în firul motorului, unde așteaptă după celelalte fire: în probă 3,8 s singură, 39,8 s lângă 3 fire ocupate, 7,9 s în proces separat, cu rezultat identic. `modificari.patch` o mută. Laboratorul rulează însă **după** decizie: patch-ul eliberează bucla, dar nu promite scăderea celor 186 s.

**Recomand:** patch-ul P4; varianta A în umbră, pe piețe Kraken, cu protocol nou; oprirea promovării automate a modelelor nevalidate (de testat separat).
Fișiere: `protocol.json`, `rezultat.json`, `studiu_*.py`, `verificari_zilnic.py`, `comparatie_actual.py`, `masura_bucla.py`, `modificari.patch`.
