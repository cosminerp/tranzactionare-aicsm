# Curățenie: ce se poate arhiva (nimic nu a fost șters)
Dovezile sunt din cod (graful importurilor pornit din `run.py`, inclusiv modulele pornite după nume, plus toate interogările SQL). Mărimile de pe disc nu le pot vedea de aici: comanda de măsurat e la final.

## 1. Module pe care aplicația nu le mai atinge (8 din 267, 1.179 de rânduri)
| Modul | Rânduri | Cine îl mai folosește |
|---|---|---|
| `scalp_redare.py`, `scalp_decizie.py` | 310 + 49 | numai testele lor |
| `cercetare_m32.py` | 287 | `experimente/` (M32, încheiat) și un test |
| `finantare_m42.py` | 227 | înlocuit de `finantare_v2.py`; numai teste și două probe din `cercetare/tipare` |
| `filtru_e2.py` | 122 | `experimente/` (E2, încheiat) și un test |
| `stiri_masura.py` | 119 | trei teste și un studiu |
| `reguli_flux.py`, `capacitate_l1.py` | 37 + 28 | câte un test și un studiu |

Cu ele pleacă 7 fișiere de test și dosarul `experimente/` (24 de fișiere). **Nu sunt moarte**, deși nu le importă nimeni: `neuronal_m31.py` (pornit ca program de `studiu_m31`) și `instalare_kronos.py` (pornit de `Instaleaza_Kronos.bat`).

## 2. Studii care rulează dublat (cer acordul coordonatorului; se opresc ștergând fișierul-steag)
- `SELECTIE_M43`: propriul document al variantei `_NET` arată că evaluează pe o țintă greșită (numai ultima închidere, fără comisionul de intrare și finanțare). Rulează amândouă, la 15 minute.
- Conturile de comparație M11 (din 11.12) și cele 8 portofolii M17 se refac la fiecare bară. Întrebarea e dacă mai așteaptă un verdict; dacă nu, ies din buclă.

## 3. Tabele scrise și necitite nicăieri în aplicație
`exz_arhiva`, `inf_puls`, `m17_capital`, `m17_verdict`, `lo_diagnostice`, `rev21`, `kr_statut_istoric`, `acad_scor_0` (scorurile inițiale, păstrate ca probă: se exportă înainte). De exportat și oprit scrierea. **Nu se ating** `lv_diagnostice`, `lv_evenimente` (H-V1) și `m16_intentii` (cheia ei oprește dublarea unei comenzi).

## 4. Tabele care cresc fără limită (nicio ștergere în cod)
`acad_prognoze`, `acad_scor`, `acad_modele`, `gen_emisii`, `gen_rezultate`, `uf_prognoze`, `lab_scenarii`, `lab_scenarii_decizie`, `lab_univers`, `comp_manifest`, `pol_decizii`, `exec_cotatii`, `m19_decizii`, `jurnal_ai`, `log`, `performanta`. Propunere: ce e mai vechi de 60 de zile se mută într-o bază de arhivă pe lună, după ce se verifică la fiecare ce fereastră citesc rapoartele.

## 5. Fișiere
- **Dosare temporare de teste:** 236 de fișiere de test fac dosare temporare și 140 nu le șterg, deci rămân cel puțin 140 de dosare la fiecare instalare în `D:\AITrading_lucru\temp` (`tmp*`, `pariuai_*`, `stiri*`, `cist_*`, `autop_*`). Cele mai vechi de 2 zile se pot șterge. Rularea nouă a testelor le șterge singură.
- **`date/baseline/memorie_*.db`:** o copie întreagă a bazei din 10.12. Se poate muta pe alt disc; manifestul de lângă ea trebuie să rămână, altfel copia se reface.
- **`date/fire_blocate.txt`, `date/blocaje_baza.txt`:** cresc la fiecare blocaj, fără rotație. Se arhivează după citire.

## 6. De măsurat pe calculator (numai citire)
`SELECT name, ROUND(SUM(pgsize)/1e6) AS mb FROM dbstat GROUP BY name ORDER BY mb DESC LIMIT 25;` pe o copie a bazei. Dacă `dbstat` lipsește din Python, se numără rândurile tabelelor de la punctul 4.
