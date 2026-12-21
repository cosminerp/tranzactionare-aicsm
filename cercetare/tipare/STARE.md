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
- S2 §3: variante A/B/C ale deciziei principale (registre separate, ipotetice), copie stop 1,25×, legătura m23_enet–intenție–trade_id.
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
