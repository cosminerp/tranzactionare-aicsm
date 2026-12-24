# Auditul site-ului: ce se instalează

| Grupa | Unde | Ce atinge |
|---|---|---|
| **A. Numai afișare** | `integrare_ui`, commit `b1c5f4f`: interfața 8cd0dae și reparațiile mele. `modificari.patch` are numai partea mea, de la 091eea7 | paginile vechi, `prognoze_pozitii.py`, `viu_m40.py`, un test nou |
| **B. Motor** | commit `fe8b0e9`, inclus în `integrare_motor` (9d99418). Același lucru în `motor.patch`, de la 091eea7 | `engine.py`, `marime_ai.py`, `selectie_m43.py`, o linie din `web.py`, steagul `SELECTIE_M43`, un test nou |

**B, pe rând**
- `2a41d04` Mărimea aleasă de AI. În 21 decembrie contul a coborât cu peste 5% sub vârf, iar mărimea era deja cea de bază. Codul nu mai cobora vârful, deci se oprea la fiecare apel înainte de calcul. Acum vârful pornește de la capitalul curent, cum cerea regula. Mărimea rămâne ×1 și poate crește numai după 100 de tranzacții noi, sigur pe plus.
- `14887e0` Proba M43 se oprește din steag: primul rând e `0`. Registrul rămâne pe disc, iar M43-net merge neschimbat.
- `fe8b0e9` Registrele M38 (trend) și M39 (VWAP) se aduc la zi din motor, la 5 minute, într-un fir care nu ia lacătul bazei. Ritmul de calcul rămâne al lor: 10, respectiv 2 minute.

**Kronos.** Unde nu are o prognoză proaspătă, ponderea lui (13,5%) devine zero pe piața aceea și restul voturilor se împart proporțional: Trend, de exemplu, urcă de la 14,4% la 16,6%. La ultima decizie se întâmpla pe 152 din 184 de piețe. „Neinstalat” de pe panou se referă la varianta veche, din aplicație; serviciul de pe placa video merge.

**Verificat, pe Linux**
- A: au trecut 63 de teste care ating paginile. Cele dinainte de ora 00:15 au rulat pe 2d72d45, care diferă prin numele contului din CFO și prin stilul fișei analistului. `test_radar_17`, picat acolo, trece pe b1c5f4f. `test_m21_flux` nu s-a terminat: a depășit de două ori timpul, fără nicio verificare picată.
- B: au trecut 20 de teste pe fe8b0e9, între care cel nou (16 verificări) și cele ale modulelor atinse. `test_ai_12` a fost oprit de mine la jumătate, ca să eliberez procesorul.
- Pe răspunsuri înregistrate: aceleași texte în toate cele 25 de file ale Panoului, înainte și după. Nicio pagină nu mai derulează stânga–dreapta la 1.500 și 1.024 px.

**Neverificat.** Nu am văzut pe ecran caseta M43 după oprire, numai răspunsul ei. Pe aplicația pornită nu am rulat nimic.

**Rămas pentru data viitoare.** Commitul `83a59b8` din `integrare_ui` schimbă un singur text, pe cardul din „Pe scurt”. Nu e pe stație și nu e urgent. Câteva texte venite din motor mai scriu ora UTC. Tabelul de la „Capital” iese din caseta lui cu 8 px, iar Panoul clasic, deschis separat, are încă texte tăiate și două tabele late la 1.024 px.

**Întoarcere.** A: se pun la loc fișierele din `static/` și cele două module. B: fiecare commit se scoate separat; M43 repornește dacă se șterge rândul `0` din steag.
