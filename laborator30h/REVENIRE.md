# Reluare, verificare, revenire
**Verificarea identității:** `python -c "import json,hashlib;[print(f['cale'], hashlib.sha256(open(f['cale'],'rb').read()).hexdigest()==f['sha256']) for f in json.load(open('laborator30h/manifest.json'))['fisiere']]"`
**Aplicarea patch-ului pe baza 45dad28:** `git apply --check laborator30h/lab30h.patch && git apply laborator30h/lab30h.patch`
**Revenirea copiei:** `git apply -R laborator30h/lab30h.patch` (sau `git checkout 45dad28 -- pariuai tests` și ștergerea fișierelor marcate „nou” în manifest).
**Revenirea aplicației instalate:** supraveghetorul păstrează versiunea bună anterioară și revine singur dacă testele sau proba pică; manual, se scriu înapoi fișierele de la 45dad28. Nicio tabelă nouă, nicio setare schimbată.
**Teste:** `tests/test_tai_30h.py`, `tests/test_fise_decizii.py`, `tests/test_prognoze_pozitii.py`, `laborator30h/test_filtru30.py`, `laborator30h/test_h04_prima_cotatie.py`, `laborator30h/proba_pagina.py` (Chrome).
**Reluarea analizei (pe stație, folderul laboratorului):** `baza30.py` → `evaluare30.py` → `organigrama30.py` → `etapa45.py` → `viteza30.py` → `umbra30.py`. Primele patru citesc instantaneul cu amprenta acd90df16977…; dacă amprenta diferă, rezultatele nu se compară.
