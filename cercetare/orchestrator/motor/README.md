# Pachetul ARHITECT: ce se schimbă, ce câștigăm, ce riscăm
Baza: 87b3407. `modificari.patch` = tot; `commituri/` = aceleași schimbări, câte una, în ordinea de instalare. Cifrele sunt de pe Linux, 2 nuclee, pe o copie a bazei de probă.

**Rezultatul principal.** Aceeași bară, cu alte 3 fire ocupate în proces, ca să semene cu stația: până la decizie **212 s → 58 s**, toată bara 299 → 140 s. Cu motorul liber câștigul de timp e mic și nesigur, dar procesorul consumat în motor până la decizie se înjumătățește. Fără commitul 9, deciziile pe cele 184 de piețe, pozițiile și rândurile scrise sunt identice; diferă numai orele de ceas.

| # | Schimbare | Câștig măsurat | Risc |
|---|---|---|---|
| 1 | Nimeni nu mai ține lacătul cât așteaptă baza; conexiunea blocată se repară singură | cea mai lungă ținere 3,04 → 0,03 s | mediu: orice scriere trece pe aici |
| 2 | Supraveghetor: testele rulează mai multe deodată | vezi „Testele” | mic: eșecul se judecă tot pe calea veche |
| 3 | Citirile mari vin ca octeți, nu ca text | 857.000 de lumânări: 3,94 → 0,03 s în motor | mic |
| 4 | Harta firelor; schimbarea firului la 1 ms | citiri mici cu 4 fire ocupate: 4,36 → 1,75 s | mic |
| 5 | Eticheta „nevalidat” / „validat”; votul neschimbat | – | foarte mic |
| 6 | Măsurătorile barei după tranzacționare; precizia pe context în alt proces | în cei 212 → 58 s, cu 3 și 4 | mediu: altă ordine a pașilor |
| 7 | Agentul de execuție nu mai așteaptă cu lacătul ținut | – | mic |
| 8 | Cronometru pe bucățile barei și ale știrilor | – | foarte mic |
| 9 | **Clasa piețelor** (19 piețe) | – | **schimbă decizii**: `DECIZII_CLASE.md` |

## Ordinea de instalare
1. **Commiturile 1–8 împreună.** Testele mai rulează o dată pe rând (~55–60 min): supraveghetorul din memorie e cel vechi.
2. **Repornire completă** cu `repornire.py` (întâi `--proba`), altfel supraveghetorul nou nu intră în lucru.
3. **După o zi, commitul 9**, ca efectul lui să se vadă separat. Tot atunci se citește în `performanta` rândul `proces` (`fire_cpu`, `gil_ms`): arată ce merită scos primul în proces separat.

**Oprire fără reinstalare:** fișierul `TESTE_PE_RAND` în dosarul aplicației; variabila `EWT_COMUTARE_MS=5`.

## Testele
Aceeași regulă: toate trec sau versiunea se dă înapoi. Cel care pică în paralel se rulează încă o dată singur, ca înainte, și numai acel rezultat hotărăște. Ambele căi rulează aceleași 332 de fișiere. Pe stație, coordonatorul a măsurat 25 min cu 4 deodată, la prioritate minimă, față de 55–60 pe rând.
**Noi (324 → 332):** `test_scrieri_scurte.py`, `test_supraveghetor_teste.py`, `test_cadru_octeti.py`, `test_harta_fire.py`, `test_eticheta_model.py`, `test_masuri_dupa_decizie.py`, `test_context_separat.py`, `test_clase_piete.py` (cu commitul 9). `scrieri_vechi_referinta.py` nu e test, e codul vechi pentru comparație.

## Ce nu e dovedit
- **Câștigul de viteză pe Windows nu e măsurat încă.** Se vede după instalare, în `performanta`.
- **Suita întreagă a rulat pe stație la coordonator** (323 de fișiere, commiturile 1–8). Au picat numai două teste noi ale mele, din cauza variabilelor moștenite: `EWT_SIMULARE=1` fără fișier de setări ține robotul oprit, iar `PARIUAI_DATA` era împărțit între testele false. Reparate, de confirmat pe Windows. Commitul 9 nu a fost în acea rulare.
- **`repornire.py`:** proba a găsit corect procesele pe stație. Oprirea și pornirea propriu-zise s-au verificat numai pe Linux.
- La o măsurătoare timpurie, pe mașina supraîncărcată, reacțiile la știri au ținut lacătul 5,8 s. Nu s-a repetat; cauza probabilă e GIL-ul pierdut la fiecare rând. De aceea un lot se oprește acum și după 50 ms.
- Decizia vine mai devreme, deci ora și prețul intrărilor vor fi altele, deși regulile sunt aceleași.

## Pachetul de prânz: ramura `flux_peste_final` (peste d3785eb)
`flux_peste_final/` = aceleași schimbări, câte una. Trei lucruri separate:
1. **Fluxul Kraken nou** (0001, 0002, 0005): `FLUX_KRAKEN.md`. Steagul `FLUX_KRAKEN` = `vechi` îl ține deoparte.
2. **Supraveghetorul ține și parametrii** (0003): fișierele `.json` și `.sha256` din `pariuai/` și datele testelor (`tests/date_*`) intră în amprentă, în copii și în întoarcere. O versiune salvată înainte, fără ele, nu le șterge. Intră în lucru numai după o repornire completă, deci înaintea pachetului care schimbă parametrii contului.
3. **Orarul lucrărilor** (0004), `pariuai/company/orar.py`: laboratorul pe 2 ale lunii, din 2 ianuarie, și inventarul duminica, din 27 decembrie, ambele după 05:30. Ce s-a pus rămâne în `date/orar_lucrari.json`.

**`repornire.py` trebuie înlocuit pe stație (varianta 2)** înainte de repornirea acestui pachet: supraveghetorul vechi calculează amprenta fără JSON, iar varianta 1 ar aștepta degeaba 6 ore să se potrivească, apoi ar renunța.
