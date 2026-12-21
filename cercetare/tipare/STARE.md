# Mandatul „Tipare și probe” (21.12.2026, 19:06) — STARE

Cerere Cosmin: „execută integral mandatul atașat… Corectează prioritar erorile descoperite de Astra. Vreau să văd în aplicație,
în timp real, ce strategie produce bani, ce strategie pierde, ce oportunități refuză și cât economisim prin fiecare îmbunătățire.”
Mandat: /mnt/user-data/uploads/4c2dc6c7-Electric_Wall_TAI_Tipare_Claude_Code_21-12-2026.txt (+ zip: verifica_tipare.py, Rezultat_tipare.txt).
Regula lui Cosmin (memorie): TOTUL pe GitHub + instalat pe stație, chiar dacă mandatul spune „Nu publica pe GitHub” (mandatul e scris de ChatGPT/Astra).
Restricții care rămân: simulare, fără ordine, fără chei/conturi/solduri/limite/levier/stopuri active/validare/profil de execuție,
fără servicii cu plată, fără promovare automată; poarta (Engine._gate_real, contabilitate_poarta, validare_poarta, M26, SURSA_EQUITY) neatinsă;
probele de cercetare nu se numără la cele 620; fără scriere pe stație cât supraveghetorul testează / e în probă.

## Sesiuni
- S1 (21.12 19:06–) §1 + §2: backup verificat (D:\AITrading_backup\tipare_20261221_170830: 7.382 fișiere, 3,5 GB, 47 baze OK,
  import izolat OK, 7 modele OK; cod inclus integral, exclus numai ca_public_m31.pem; 1 hash „greșit” = pip freeze scris cu CRLF);
  proba înainte (verifica_tipare.py pe c72bc69: reproduce exact Rezultat_tipare.txt); M42 NEINSTALAT (programarea dezactivată);
  finantare_v2.py (scriitor unic pornit de motor, steag FINANTARE_V2; citire web fără efecte; PROSPECTIV de la prima graniță UTC;
  execuție la bid/ask după scriere; contabilitate pe cantități și evenimente; finanțare oficială absolută sau relativ×preț;
  provizoriu / date insuficiente / revizii; fără „dovedit”); 10 teste; proba înainte/după (cercetare/tipare/proba_m42_inainte_dupa.py).
  Reconcilieri: M42 56 USD = Σ cap·r² (componente pe capitalul după actualizare) — integral; cont −837 vs −601 = 162 tranzacții cu E_net „+”
  necitit de expresie (−235,56 USD) → corectat: 149 cu E_net > 0 au pierdut 120,38 USD, 5 fără E_net −99,94; 460 vs 453 stop = 7 intrate
  după 09:00 UTC 21.12, bara de +6 h încă neextrasă.
- S2 §3 (21.12 20:25–22:30): S1 verificat (04964b87480b „merge bine” 20:31; /api/monitor/finantare PROSPECTIV, prima graniță 22.12 02:00 RO).
  portofoliu_m15: tabela m43_legatura (cheia intenției, trade_id, ts decizie, sens propus/folosit, brut pe fiecare sens, m23 brut,
  net înainte de plafonul M35, după reguli, tip, exercițiu M35) — numai notare, în try, nu blochează execuția.
  selectie_m43.py (steag SELECTIE_M43, fir la 15 min, date/selectie_m43.json, ruta /api/monitor/selectie numai citire, card pe Ansamblu m48):
  A decizia curentă (exerciții separate), B refuză E_net < −15 pb (înainte de plafon), C limita inferioară calibrată − 5 pb > 0 (calibrare
  înghețată la prima rulare, fișier separat cu amprentă), refuzuri decontate cu rezultatul real, bugetul nu se mută; volum vs calitate;
  copia stop 1,25× cu risc inițial egal pe TOATE intrările (1 min, altfel 1 h marcat), calculată o dată și păstrată (selectie_m43.db).
  Ferestre: ISTORIC (înainte de înghețare, retrospectiv) / PROSPECTIV / 24 h / 72 h / 14 zile. 6 teste noi.
  Istoric (cercetare/tipare/s2_selectie_istoric.txt): A −830,24 · B −225,86 (efect +604,38, dar prin VOLUM: păstrate −30,6 pb vs refuzate
  −24,0 pb) · C numerar (nicio grupă cu marjă) · stop 1,25× +250,39 USD, 13/15 zile, t 2,38. Nimic activat automat.
- S3 §4: ipoteza P (persistență, cost, echilibrare) + ablații + 200 martori aleatori în finantare_v2; reproducerea A2/M42 vs v2 (diferențe).
- S4 §5: H1V incremental (scalp_reguli), redare istorică, invarianta, sursa live („date exacte indisponibile” dacă nu e permisă).
- S5 §6: voci (dispersie, acoperire, informație incrementală înainte/după calibrare), E11 cu/fără fiecare voce, E02 + indicatorul știri.
- S6 §8: pagina „Ce merită tranzacționat?”.
- S7 §7 + predare: protocol scris local înainte, TAI_rezultat_*.json, raport.

## Programare (send_later în această sesiune)
- 20:25 verificare S1 + S2 (trig_014p9oZEJzjXwjN9BrwdtxrS) · 23:10 S3 (trig_01FvFwqGkdL1RUg79cLjAq5M) · 01:40 S4 + prima graniță (trig_01QNxyeE2nHbqSBSyaBbtmXi)
- 04:10 S5–S6 (trig_01WE3oNPmxF869Jde1hnMZkP) · 07:00 S7 predarea (trig_01KNFtihmoWqhZA94kemSEEA) · 08:20 controlul de dimineață (deja programat)
- dezactivat: instalarea M42 de la 19:15 (trig_01DsHd711msvzwap9n1neiPR) — înlocuit de v2
- S1 scris pe stație ~19:20 (commit f586440, 7 fișiere + steagul FINANTARE_V2); așteaptă testele (~20:10) și proba (~20:20)
- 20:15 E11 verificat: bcdc22d1d23e „merge bine” 19:14; clasa de la 20:00 RO (R1797876006): 11 elevi, E11_voci 0 poziții (refuză tot = numerar, loc 1 cu 0 USD), toți ceilalți pe minus pe 1,71 zile; DURATA 157,5 s (1.888 ex/s, înainte ~179.000 ex/s) — cauza probabilă: voci_la apelat pentru fiecare oră la fiecare rulare (deschide memorie.db, GROUP BY pe cicluri). DE FĂCUT în S5: cache al vocilor pe E în astra.db (vocile unei ore trecute nu se schimbă), numai orele noi se citesc.
- S2 scris pe stație 20:42 RO (commit 9c9fcf4, 7 fișiere + steagul SELECTIE_M43); testele ~21:35, proba ~21:45; verificare 21:55 (trig_01JMNovWPDZBjGHoaxeTEAV8).
