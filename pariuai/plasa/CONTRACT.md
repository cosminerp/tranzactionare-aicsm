# Contract: ce scrie „Plasa adâncă” și ce poate citi restul aplicației

Proces separat, bani virtuali. Scrie numai în `date/plasa/`, iar acolo nu mai scrie nimeni altcineva. Sumele sunt USD, orele secunde epoch (unde scrie „ms”, milisecunde), ziua începe la 00:00 UTC.

## `date/plasa/stare.json` — pentru ecran, rescris atomic la ~5 secunde (~10 KB)
Fișierul lipsește = exercițiul nu a pornit niciodată (ruta `/api/plasa` răspunde `{"stare": "nepornit"}`). `scris_la` mai vechi de 60 s = procesul nu mai scrie.

| câmp | înțeles |
|---|---|
| `versiune` (1), `scris_la`, `simulare` (mereu true) | când s-a scris |
| `stare` | `merge` · `incalzire` · `asteapta_date` · `oprit` (oprire automată la −5%, definitivă) |
| `text` | o propoziție gata de afișat: ce face acum sau de ce stă |
| `pornit_la`, `zile_de_la_pornire` | începutul exercițiului; rămâne același după reporniri |
| `verdict_intermediar_la`, `verdict_final_la` | cel mai devreme (10, respectiv 30 de zile); se amână dacă au fost zile cu prea puține date. `verdict_intermediar_dupa_zile`, `verdict_final_dupa_zile`: câte zile bune se cer |
| `verdict` | null până la prima socoteală; apoi `{hotarare, text, facut_la, zile, zile_bune, net_usd_zi, t, criterii: {nume: true/false}}` |
| `numaratoare` | a câta numărătoare a zilelor e asta: `{nr, de_la, inainte: [{nr, de_la, pana_la, net, umpleri, motiv}]}`. Cele dinainte rămân în bază, dar nu intră în niciun calcul |
| `capital_usd` | 10000, bani separați de orice alt cont |
| `cont` | **contul exercițiului**, cel care se arată și se judecă; respectă limita de mesaje a bursei |
| `cont_des` | umbră cu aceleași câmpuri: ordine mutate des, fără limita de mesaje; un cont adevărat nu l-ar putea urma |
| `umbre` | `k1`, `k2`, `k3.5`, aceleași câmpuri: fiecare lățime pe toate piețele, fără limite pe total. **Umbrele nu se adună la cont** |
| `cea_mai_proasta_ora` | null sau `{usd, pana_la}`: cel mai slab interval de 60 de minute de la pornire |
| `piete_bune`, `piete_slabe` | cel mult 5, `[{piata, net}]`, de la pornire |
| `piete` | pe simbol: `activ`, `k`, `net`, `umpleri`, `poz_usd`, `spread_pb`, `sigma_pb`, `reper` („Binance” / „marcaj”), `date` („bune” sau motivul), `afara` (null sau motivul pentru care piața e lăsată acum pe dinafară) |
| `date`, `mesaje_bursa`, `inregistrare`, `proces` | tehnic, mai jos |

Câmpurile unui cont: `net_azi`, `net_total` (după comisioane și finanțare, cu pozițiile la prețul de marcaj), `umpleri_azi`, `umpleri_total`, `ordine_deschise`, `ordine_cumparare_usd`, `ordine_vanzare_usd` (numai intrări), `pozitii`, `pozitii_usd` (brut), `pozitii_net_usd`, `piete_active`, `comisioane_total`, `finantare_total` (minus = am plătit), `rulaj_total`, `mesaje_azi`, `respinse_total`, `oprit` (null sau `{t (ms), motiv}`).

`date`: `kraken`, `binance` („legat” / „deconectat”), `intarziere_ms`, `intarziere_p95_ms`, `intarziere_binance_ms`, `latenta_ordin_ms`, `piete_urmarite`, `pe_reper_binance`, `valuri` (`azi`, `la_cel_mai_bun_pret_pct`, `abatere_medie_pb`: valul începe la cel mai bun preț din registrul nostru?), `piete_fara_date` (`{simbol: motiv}`), `fara_date_azi_pct`, `tipuri_tranzactii` (câte de fiecare tip, de la pornirea procesului), `tipuri_necunoscute` (tipuri pe care procesul nu le știe: nu umplu nimic; dacă apare vreunul, trebuie văzut), `resincronizari`, `reconectari`, `erori` (ultimele 3).
`mesaje_bursa`: `limita_unitati_10s` (500), `ora_aceasta` (mesajele contului în ora în curs), `max_unitati_10s`, `asteptari` și `intarziere_max_ms` (mesaje care au așteptat la limită, de la pornirea procesului); pentru umbra `cont_des`, dacă ar trimite fiecare ordin separat: `des_ora_aceasta`, `des_max_unitati_10s`, `des_ferestre`, `des_ferestre_peste_limita`, `des_in_loturi_peste_limita`.
`inregistrare`: `octeti`, `plafon_octeti`. `proces`: `pid`, `procesor_pct` (dintr-un fir).

Orice câmp numeric poate fi null la pornire. Se pot adăuga câmpuri; cele de aici nu își schimbă numele sau înțelesul fără `versiune` nouă.

## `date/plasa/verdict.json` — o dată pe zi, după 00:05 UTC
`{facut_la, hotarare, text, zile, zile_bune, acoperire_medie, valuri, conturi: {cont, des}, protocol, protocoale, numaratoare}`; `hotarare` = „prea devreme”, „intermediar: …”, „trece” sau „nu trece”. Fiecare cont: `net_total_usd`, `net_usd_zi`, `t`, `zile_pe_plus_pct`, `cea_mai_rea_zi_usd`, `asemanare`, `mesaje`, `criterii: {nume: {trece, valoare, prag}}`. Hotărăște numai `cont`.

## `date/plasa/plasa.db` — SQLite; ceilalți numai citesc (`?mode=ro`)
`umpleri` (cont, nr, piata, t ms, sens ±1, fel 0 trecut prin noi / 1 la rând / 2 piața a trecut peste noi / 4 imediat, inchide, pret, cant, usd, comision, poz_dupa, marcaj, bid, ask, reper B/M, k) ·
`zile` (zi, cont, piata, k, activ, net, comision, finantare, rulaj, umpleri, poz_usd) · `acoperire` (zi, piata, ms_total, ms_fara_date, S, sigma, adv, reper, resincronizari, valuri…) ·
`alegeri` (zi, piata, k, scor, loc, activ) · `ore` (ora, cont, net, umpleri, mesaje, max_10s, ferestre, peste, lot_max_10s, lot_peste, respinse) · `minute` (t, cont, net, poz_usd, net_usd) ·
`marimi` (t, piata, S, sigma, baza, afara) · `evenimente` (t ms, fel, text) · `stoc`, `stare`, `pasi` (interne, pentru repornire). Conturi: `cont`, `des`, `k1`, `k2`, `k3.5`; cu „@1” la coadă (`cont@1`…) sunt cele dintr-o numărătoare veche. `numaratori` (nr, de_la, pana_la, in_calcul 0/1, net, umpleri, motiv).
`simulator.db` (numărătoarea a doua: `simulator_2.db`): `sim_zile`, `sim_umpleri` (simulatorul studiului pe tranzacțiile acelorași zile).

## `date/plasa/flux/AAAA-LL-ZZ/HH.txt.gz` — datele brute, cel mult 14 zile și 2 GB
Formatul e descris în `inregistrare.py`; se citesc cu `inregistrare.citeste(fișier)`.

## Pornire și oprire
Steagul `PLASA_LIVE` în rădăcina aplicației, citit la pornirea ei. Cât merge aplicația, primul rând „0” sau ștergerea fișierului oprește procesul în câteva secunde, iar punerea lui la loc îl pornește. Jurnalul: `date/plasa/proces.log`.
