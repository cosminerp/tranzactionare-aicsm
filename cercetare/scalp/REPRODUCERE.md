# Cum se reproduce (Windows, stația cu aplicația în D:\AITrading)

Totul e numai-citire; nu trimite ordine și nu schimbă setări. Python-ul de sistem ajunge (fără numpy).

```
mkdir D:\AITrading_lucru\modele\scalp_repro
copy D:\AITrading\pariuai\scalp_reguli.py D:\AITrading_lucru\modele\scalp_repro\
copy <repo>\cercetare\scalp\studiu_reguli.py D:\AITrading_lucru\modele\scalp_repro\
copy <repo>\cercetare\scalp\studiu_dovada.py D:\AITrading_lucru\modele\scalp_repro\
cd D:\AITrading_lucru\modele\scalp_repro
python studiu_reguli.py          :: ~1 minut  → studiu_reguli_rezultat.json
python studiu_dovada.py          :: ~2 minute → studiu_dovada_rezultat.json
```

- Altă bază: `set SCALP_BAZA=cale\memorie.db`. Fără Micro Nasdaq (fără internet): `python studiu_reguli.py --fara-nq`.
- Tabelele: `python <repo>\cercetare\scalp\fa_rezultate.py` (catalogul paginii).
- Testele: din `D:\AITrading`, `python tests\test_scalp_reguli.py`, `test_scalp_redare.py`, `test_scalp_decizie.py`, `test_scalp_registru.py`, `test_scalp_colector.py`.
- Rezultatele se pot abate ușor de la cele din raport: lumânările noi intră în bază, iar fereastra de 60 de zile a datelor Nasdaq se mută. Perioadele din `config.json` sunt fixe.
- Colectorul și registrul pornesc cu fișierele `D:\AITrading\SCALP_COLECTOR` și `D:\AITrading\SCALP_REGISTRU`; se opresc ștergând fișierul și repornind aplicația.
