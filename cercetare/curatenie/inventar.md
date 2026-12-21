# Curățenia Electric Wall TAI — inventar (21.12.2026)

Cererea lui Cosmin (20.12, 20:50): fără informație neconectată, inutilă sau care nu arată nimic; „mare atenție să nu tai ceva funcțional și util”.

Metoda: fiecare intrare de meniu, filă și secțiune a fost deschisă în browser pe stație (http://127.0.0.1:8765, versiunea 1a9787ce0b0a), la 1920×1080, și citită din DOM (text, lungime, ora datelor), nu doar ruta. Nimic șters: modificările sunt numai de afișare, în `monitor.js`, `monitor.html`, `monitor.css`; codul și datele rămân, se pot repune dintr-un commit.

## Rezultat pe scurt

- **Pagini goale sau stricate: 0.** Toate cele 23 de intrări din meniu și toate cele 25 de secțiuni din Panou complet au date vii (actualizate în ultima oră sau la termenul lor de 6 h).
- **Defilare laterală la 1920×1080: 0** (lățime pagină 1905 px; cadrul panoului 1583–1598 din 1598 px).
- **Dubluri găsite și scoase de pe ecran: 3.** Plus o redenumire ca să se vadă legătura.
- **De întrebat: 3.**

## Ce am scos de pe ecran (dubluri)

| Ce | De ce | Unde rămâne |
|---|---|---|
| Tabelul „Piețe Kraken · 6 ore” + analiza pieței, pe Ansamblu | Aceeași componentă era mutată între Ansamblu și Piețe: pe Ansamblu ocupa ~1.500 px | Pagina **Piețe** (neschimbată). Pe Ansamblu: o legătură spre Piețe |
| Tabelul „Prognoze pe piețe” (M26, 1 h) + „De ce?”, pe Ansamblu | Același tabel ca „Prognoze la o oră · M26” din Piețe (~1.300 px) | Pagina **Piețe** |
| Bara cu filele Vizual (7 butoane), pe ecran lat | Repeta exact meniul din stânga | Meniul din stânga; pe ecran îngust (≤1030 px) bara rămâne |
| Banda de activitate a rețelei pe Scalping și Astra | Nu ține de ele (au antetul lor); împingea conținutul la 574 px din 1080 | Rămâne pe Rețeaua vie, Model grafic, Organigramă, Companie ca rețea, Rețeaua neuronală |

Ansamblu scade de la ~9.000 px la ~6.200 px; rămân: cardurile de capital, benzile (expunere, test după costuri, cercetare E2), circuitul companiei, rezultatul pe episoade, Statistici (inclusiv registrul de trend și registrul VWAP), activitatea AI, resursele, sarcinile.

## Ce am unit (legătura vizibilă)

| Ce | Schimbare |
|---|---|
| „Departamente” și „Evoluție” | Citesc același registru (aceleași 4 cifre sus: ipoteze 1.180, birouri virtuale 35, departamente 0, calificate 0): una e starea, cealaltă istoricul. În meniu „Evoluție” devine **„Istoric departamente”**, imediat sub „Departamente” |

## Ce păstrez (funcțional, viu, unic)

| Intrare | Date | Stare la verificare |
|---|---|---|
| Ansamblu | `monitor/puls`, `monitor/statistici`, `monitor/trend`, `monitor/vwap`, `monitor/lectii`, studiu | viu, 1 s |
| Piețe | `monitor/piete`, `monitor/studiu` | viu, 2.052 piețe |
| Portofoliu: poziții / închideri / semnale | `monitor/portofoliu` | 58 poziții, 2.015 închise |
| Companie: Birouri | academie | 20 birouri, 140 emit |
| Companie: Analiști | registrul M24 | 200 roluri, 140 lucrează |
| Companie: Genealogie | agenți | 5 agenți, 4 activi (Qwen indisponibil) |
| Companie: Departamente + Istoric | `radar/organizare` | 35 birouri virtuale |
| Modele: Ce învață / Voci / Generații M26 / Mișcări ratate | `radar/invata`, `stare`, `m26` | vii |
| Scalping | `monitor/scalp`, `monitor/scalp_rezultate` | registru de predicții |
| Astra | `monitor/astra/*` | oprit (fără cheie), registru propriu |
| Jurnal: Motor / Academie | jurnal | vii |
| Vizual: Rețeaua vie, Model grafic, Organigramă, Companie ca rețea, Rețeaua neuronală | `monitor/organigrama`, `monitor/retea`, academie | vii |
| Panou complet (25 secțiuni: economie 8, decizii 5, învățare 7, compania 5) | pagina clasică încorporată | toate cu date; obligatoriu complet (cerința din 15.12, testul `test_monitor_panou.py`) |

Registrele (trend, VWAP, scalp, L1, Astra), setările, limitele, poarta, testele și folderele altor agenți nu au fost atinse.

## De întrebat (nu tai fără răspuns)

1. **Trei desene ale aceleiași firme**: Model grafic (circuitul în 8 pași), Organigramă (15 căsuțe cu cifre), Companie ca rețea (258 noduri). Păstrăm toate trei sau doar unul-două?
2. **Cei 200 de analiști apar în 4 locuri**: Companie → Birouri, Companie → Analiști, Panou → Compania completă → Academia (pagina mare, 20×10), Panou → Cine lipsește din 200. Rămân toate?
3. **Panou complet** repetă toată pagina clasică (regula ta din 15.12: „tot ce are pagina clasică”). Îl păstrăm întreg sau scoatem părțile care există deja în meniul nou (de ex. „Pe scurt” = cardurile din Ansamblu)?

## Observat, nu ține de curățenie

- Kronos lucrează (184/184 piețe la fiecare oră), dar pe ultima bară matură a nimerit sensul în 77 din 176 (43,8%), față de ansamblul AI 107/176 și „toate LONG” 63/176, și are 13,7% pondere în vocea comună. Ultimul ciclu de decizie (09:01) a văzut 0 evaluări Kronos proaspete. De verificat separat, cu măsurătoare, nu prin curățenie.
- La 1024 px lățime, Ansamblu avea defilare laterală (1.239 px); cerința e 1920×1080, unde nu există.
