# Reguli comune pentru agenții de studiu (Electric Wall TAI)
Proiect: aplicație de simulare (bani virtuali) pe Kraken. Coordonatorul integrează, instalează și raportează. Tu studiezi UNA dintre teme și livrezi dovezi.

**Interzis:** orice acces la calculatorul lui Cosmin (uneltele remote-devices), git push, publicare, memorie, mesaje către el, sarcini programate, alți agenți. Nicio cheie, niciun ordin, niciun serviciu extern cu date de aici. Nu modifica `pariuai/plan_pv.py`, H-V1, M26, calibrările vechi, `pariuai/directia_lenta.py`, limitele lui Cosmin. Nu citi și nu calcula rezultatele planului P+V sau H-V1: niciun studiu nu folosește prețuri după 24.12.2026 00:00 UTC.
**Unde lucrezi:** numai în `/home/claude/orch/<tema>/`; copia de cod e în `copie/` (o poți modifica). Livrezi în `/home/claude/orch/<tema>/livrare/`.
**Date (numai citire), `/home/claude/orch/date/`:**
- `zilnic.csv.gz`: Binance spot, toate perechile USDT, inclusiv cele scoase din tranzacționare, din 2017 (simbol, ts ms, o,h,l,c, vol_usd).
- `orar.csv.gz`: aceleași coloane, primele 60 de piețe de azi, din 2021 (listă aleasă azi: favorizează LONG, declară asta).
- `saptamanal.json`: Kraken săptămânal. `istoric.json`: starea perechilor.
- `extras.db`: din aplicație: candles (orar, Kraken, ~6 luni), funding, predictions (vocile, `horizon`, `signal`, `realized`), beculete, news, stiri_vazute, spread_istoric, models.
**Mașina:** 2 nuclee, 7 GB, împărțite cu alți 4 agenți. Cel mult un proces greu odată, `nice -n 10`, sub ~2 GB. Buclele grele în C sau numpy vectorizat.
**Metoda, obligatorie:**
1. Scrie `livrare/protocol.json` ÎNAINTE să calculezi vreun rezultat: ipoteza, definiția exactă, orizontul, costul, martorul, pragul de trecere, numărul total de variante. Nu-l schimba după.
2. Numai informație de dinainte de decizie. Intrare la deschiderea barei următoare. Fără privit în viitor (atenție la figuri care se confirmă abia după câteva bare).
3. Cost pe latură: 8 pb + jumătate de spread (5 pb total primele 5 piețe după volum, 20 pb restul); finanțare presupusă 10% pe an pe LONG. La orar raportează și brut.
4. Martor: intrări aleatorii potrivite pe piață, perioadă, sens și durată (minimum 500 de repetări). Dependența dintre piețe: erori pe zile sau săptămâni, nu pe tranzacții.
5. Trei perioade: până în 2020, 2021–2023, din 2024. TRECE doar dacă netul e pozitiv, t ≥ 3 (sau corecție Holm pe toate variantele tale), bate 95% dintre martori și e pozitiv în cel puțin 2 din 3 perioade, inclusiv ultima. Altfel NU TRECE. Un „nu” bine dovedit e un rezultat bun.
6. Raportează toate variantele, și pe cele ratate. Nicio reglare după rezultat.
**Livrare:** `livrare/rezultat.json`, scripturile, `livrare/README.md` (max 1 pagină, română simplă, răspunsul întâi: ce am testat, cifre, limite, ce recomand). Fără cuvântul „ghicește”: spune „calculează”.
Răspunsul tău final către coordonator: max 25 de rânduri, cu cifrele cheie, ce trece / nu trece, îndoielile tale și fișierele de integrat.
Nota: orar.csv.gz si extras.db sosesc in cel mult ~40 min; pana atunci scrie protocolul si codul pe zilnic.csv.gz.
