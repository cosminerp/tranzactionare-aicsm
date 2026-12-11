# Matricea de recepție 01–12 (mandatul 12 §5) — sesiunea principală, 11.12.2026

Procesele Windows: **S** = supraveghetorul (`run.py`: testează, instalează, probă 10 min, revine) · **A** = aplicația (motorul +
serverul web 127.0.0.1:8765; firele `_academie` și `pas_periodic` la ~5 min) · **L** = lucrările executantului (procese separate,
prioritate scăzută: `env_kronos`, `env_text`, `llama-completion`) · **V** = verificatorul de autonomie (lucrare L, numai citire, la 4 h).
Sursa de adevăr comună: `date\memorie.db` (SQLite, chei primare = identitatea; ceasul = ms UTC al emiterii) + `D:\AITrading_lucru`.

| Mandat · cerință | Cod (versiune) | Proces | Depinde de | Sursa de adevăr | Test automat | Rezultat verificat | Ce lipsește |
|---|---|---|---|---|---|---|---|
| Compania (10.12 09:06): birouri, CIO unic, CRO, evidență append-only | `company/desks, portfolio, risk_control, orchestration` | A | lumânări, academia | `comp_*` | `test_comp_01…07` | rulează în umbră | execuția pe bani reali (decizia proprietarului) |
| Academia: 200 de analiști, examen, ipoteze noi | `company/academy` (academie-2) | A | `lab_scenarii_decizie`, candles, spread, funding, news | `acad_*` | `test_comp_02/03`, `test_ai_30…33` | 130 / 200 emit; 70 explicați (M12 §1) | 6 birouri fără contract listat; S02 fără instrumente prin construcție |
| 03: proces persistent, ultima / următoarea evaluare | `company/coordinator`, `academy_read` | A | academia | `acad_decizii`, `acad_puls` | `test_comp_03`, `test_radar_13` | afișat în pagină | — |
| 04: o firmă, portofoliu măsurat față de regula simplă | `company/positions`, `finance` | A | coordonator | `comp_portofoliu`, conturile firmei | `test_comp_04/05` | conturi virtuale active | avantaj prospectiv nedovedit (zile) |
| 05: „Cine urmează?” | `company/urmeaza` | A | candles, uf_baze | `uf_*` | `test_comp_06/07`, `test_radar_*` | evenimente prospective | pilot C01–C04 (condiție statistică) |
| 06: conductă continuă, capacitatea stației | `company/lucrari` (lucrari-3), `statie` | A + L | disc ≥ 20 GB | `D:\AITrading_lucru\lucrari` | `test_comp_08` | 3 lucrări paralele, o resursă / lucrare | coada unică de ipoteze cu concurență adaptivă |
| 07: MiniLM / Kronos / Qwen | `modele\minilm.py, kronos_proba.py, qwen3.py`, `kronos_serviciu.py` | L | `env_text`, `env_kronos`, placa | `manifest_modele.json`, `rezultate_*.json`, `servicii\kronos.db` | `test_kronos_svc` | Kronos pe placă ×9,5; MiniLM 114 titluri/s | Qwen 11/14 la decizie (< 80%) → indisponibil, reper pe reguli |
| 08: organizația crește singură | `company/generatia` (gen-1), `organizare` (organizare-1) | A | academia, influența | `gen_*`, `org_*` | `test_gen_01`, `test_org_01` | gen-1 emite prospectiv; birouri virtuale automate | niciun birou virtual calificat încă (zile prospective) |
| 09: registrul greșelilor, specialiști, inspector | `company/registru_erori`, `generatia` | A | uf, gen | `uf_puls`, `gen_*` | `test_ai_37`, `test_gen_01` | 799 / 696 reproduse | comparațiile C (zile) |
| 10: învață și decide singur (politici, CIO, CRO, lecții, verificator) | `company/invatare` (inv-1) | A + V | gen-1 | `pol_*`, `verificare\*.json` | `test_inv_01` | pol-0 + candidat zilnic; verificatorul la 4 h | corecțiile legate de prognoza inițială (§2.2) |
| 11: toate piețele, corelații, capacitate, explicația pozițiilor | `ciclu`, `risk`, `kronos_serviciu`, `comparatie_m11` | A + L | candles, placa | `cicluri`, `ciclu_cauze`, `m11_*` | `test_ciclu_01`, `test_corelatie_61`, `test_capacitate_01`, `test_comparatie_m11` | 6 poziții explicate (învățare, 0 / 178 peste prag) | rezultatul conturilor A / B / C (zile) |
| 12 §1: cine lipsește din 200 | `company/recensamant` (recensamant-1) | A | academia, alimentarea | `rec_instantanee`, `rec_sarcini` | `test_rec_01` | 200 = 130 + 70, egalitate OK | — |
| 12 §2: sursele, alternativele, plafoanele | `company/surse`, `TRUNCHIERI.md` | A | registre | `surse_stiri`, `news`, `candles` … | `test_rcp_01` | liniștită ≠ căzută | calendare economice (nicio sursă gratuită autorizată) |
| 12 §3: influența | `company/influenta` (influenta-1) | A | academia, coordonator | `inf_*`, `acad_stare.influenta` | `test_inf_01` | nivel calculat; experimente CU / FĂRĂ | ponderi: necesită ≥ 14 zile prospective |
| 12 §4: generația următoare | `academy` + `organizare` | A | influența | `acad_trials`, `org_*` | `test_org_01` | nașteri automate cu părinte | departament calificat (zile) |
| 12 §5: traseul integral | `company/trasabilitate` | A | toate | toate | `test_rcp_01` | știre + impuls reconstituite | lecție / candidat pe același eveniment (maturitate) |
| 12 §6: recepția, verdictele, proba | `company/receptie` | A + V | toate | `rec_*`, `pol_puls`, `verificare\ultima.json` | `test_rcp_01` | trei verdicte separate, segmentele probei | proba de 24 h pe aceeași versiune (în curs) |
