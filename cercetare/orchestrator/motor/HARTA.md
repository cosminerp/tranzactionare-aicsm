# Harta motorului (24.12.2026)
**Pe scurt.** Un singur proces Python, ~35 de fire. Trei lucruri îl opreau:
1. **Lacătul ținut degeaba.** Cine scria în bază aștepta până la 30 s rândul la SQLite *cu lacătul aplicației în mână*, deci stăteau toți, inclusiv verificarea stopurilor. De aceea apăreau vinovate scrieri de un rând. Cei 5 „vinovați” erau mai ales victime.
2. **Conexiunea blocată definitiv.** După un singur „database is locked”, conexiunea principală rămânea cu o tranzacție deschisă și toate scrierile următoare picau imediat, inclusiv stopurile simulate. Am reprodus situația pe codul vechi.
3. **Un singur fir lucrează odată în Python (GIL).** Un fir ocupat le încetinește pe toate celelalte. În plus, citirile mari veneau ca text și se desfăceau în motor: până la 3,9 s de procesor pentru 857.000 de lumânări.

Primele două sunt reparate; a treia e mult micșorată, dar dispare numai când calculele grele ies din proces (punctul 5). Cifrele sunt măsurate pe o copie a `extras.db`, pe Linux cu 2 nuclee; cele marcate „stație” vin din tema primită. Pe calculatorul de producție nu am putut măsura nimic.

## 1. Ce fire rulează
| Rol | Fire (ritm) | Unde calculează |
|---|---|---|
| Siguranță și decizie | `control-pozitii` (2 s: prețuri, stopuri), `analiza-piete` (2 s: bara, decizia, tranzacționarea, laboratorul), `rezerva-control` (12 s) | motor |
| Colectare | `lumanari` (la bară), `stiri` (120 s, câte un fir pe sursă), `reactii`, `spread-orar`, `piete-studiu` (1 h), `colector-kraken` (6 h), `istoric15-zilnic`, `rutina-zilnica` (24 h), două fire WebSocket | motor |
| Registre fără ordine | `scalp-colector`, `astra` (1 s), `plan-pv`, `laborator-virtual`, `registru-oportunitati`, `scalp-registru` (20 s), `laborator-oglinda` (60 s), `directia-lenta`, `model-zilnic`, `finantare-v2` (300 s), `selectie-m43` și `-net` (900 s) | motor; calculul modelului zilnic în proces separat |
| Studii înghețate | `m26-observator` (1 s) și lucrătorii lui, `emitent-m21`, `m24-6h`, `cercetare-m20` (24 h), `m27-spot` | motor |
| Învățare | `antrenare-minut`, `academie-periodica` (300 s) | în mare parte proces separat |
| | `antrenare-creier` (la câteva ore), `m17-model` | motor |
| Pagină și pază | `web-cache`, `statistici-monitor`, serverul web, `paznic-bucla` (20 s), `masurare-control` (1 s), **nou** `harta-fire` (1 s) | motor; rapoartele mari în proces separat |

**De azi se vede cine consumă.** Rândul `proces` din tabela `performanta` primește secundele de procesor pe fiecare fir (`fire_cpu`) și întârzierea cu care un fir primește rândul (`gil_ms`). Până acum acest lucru se deducea; după o zi de rulare avem lista adevărată pe stație.

## 2. Cine ține lacătul și cât
Probă: alt proces scrie în bază 1,5 s din fiecare 1,56 s. Conținutul scris e identic, bit cu bit.
| Pas | Rânduri | Cea mai lungă ținere, vechi | nou |
|---|---|---|---|
| `cost.salveaza_spread_istoric` | 350.446 | 1,43 s | 0,03 s |
| `news.update_reactions` | 16.939 | 0,46 s | 0,03 s |
| `portofoliu_m15._dovada_directie` | citește 26.795 | 0,08 s | sub 0,01 s |
| `universe.update_all` | 384.040 | 1,33 s | 0,03 s |
| `istoric15` (zilnic) | 23.400 | 3,04 s | 0,03 s |

Regula nouă: o scriere așteaptă baza cel mult 30 ms cu lacătul în mână; între încercări lacătul e liber. Loturile mari se opresc după 500 de rânduri sau 50 ms. Cu alte 6 fire ocupate în proces, ținerea crește la 0,1–0,3 s. Răbdarea totală (30 s) și eroarea finală au rămas aceleași. **Prețul:** reacțiile la știri durează mai mult cap-coadă (3,1 → 6,2 s), dar nu mai opresc pe nimeni.
**Rămas intenționat:** intențiile și ordinele simulate din `portofoliu_m15`/`engine` scriu direct pe conexiune și așteaptă în continuare cu lacătul ținut. Sunt scrieri de decizie și nu le-am atins.
**WAL și indexuri:** WAL era pornit și `busy_timeout` era 30 s; problema era că așteptarea se făcea cu lacătul ținut. Am adăugat indexul `predictions(ts)` (lipsea; 0,6 s la prima pornire) și am rărit mutarea jurnalului WAL în bază pe conexiunea principală.

## 3. Drumul barei (aceeași bară, 184 de piețe; secunde, vechi → nou; rânduri citite: 3,1 → 2,3 milioane)
| Pas | Motor liber | Cu 3 fire ocupate alături | Îi trebuie deciziei? |
|---|---|---|---|
| învățarea din rezultate | 7,9 → 3,2 | 85 → 12 | da |
| măsurătorile barei | (în rândul de sus) → 6,6 | (în rândul de sus) → 35 | nu: mutate după tranzacționare |
| `brain.decide` | 4,8 → 4,3 | 64 → 19 | da |
| calculul trăsăturilor | 2,9 → 2,8 | 46 → 20 | da |
| laboratorul | 5,7 → 4,3 | 85 → 38 | nu: rula deja după decizie |
| **de la începutul barei la decizie** | **17,8 → 11,3** | **212 → 58** | |
| **toată bara** | 24,1 → 23,6 | 299 → 140 | |

**Asta explică, foarte probabil, cele ~4 minute de pe stație:** aceeași muncă de 18 secunde ajunge la 212 când alte trei fire țin procesorul în același proces. Deciziile sunt identice în toate rulările (184 de piețe × 41 de coloane), la fel cele 712.102 predicții din bază. Câte o rulare de fiecare fel, pe o mașină împărțită cu alții: cifrele arată mărimea, nu precizia. La o a doua pereche cu motorul liber, timpul a fost aproape egal (26,1 și 25,1 s), dar procesorul consumat în motor până la decizie s-a înjumătățit din nou (14,2 → 6,9 s).

## 4. Inutil sau dublat
- Aceleași 7–14 zile din `predictions` se citesc de 5–6 ori la fiecare bară (neschimbat; o singură citire împărțită ar fi pasul următor).
- `selectie_m43` rulează alături de varianta care o înlocuiește; conturile M11 și cele 8 portofolii M17 se refac la fiecare bară. Detalii și module moarte: `CURATENIE.md`.
- Suita de teste rula fișier după fișier: 55–60 min la fiecare instalare. Vezi `README.md`.

## 5. Ce poate ieși în proces separat, în ordinea valorii
1. **Laboratorul** (`lab.step`; stație: 41 min din 5 h). Rulează după decizie, nu trimite ordine, deci e cel mai curat candidat. Scrie singur în bază: copilul calculează, motorul scrie în loturi mici.
2. **Știrile** (stație: 74 min din 5 h). Mare parte e așteptare de rețea, care nu ține GIL-ul; desfacerea XML-ului da. Cronometrul arată de acum separat citirea, scrierea și sănătatea surselor: întâi se citește o zi, apoi se mută.
3. **Trăsăturile pe toate piețele:** azi cel mai scump pas rămas înaintea deciziei (20 s cu 3 fire ocupate). Numai cu test de egalitate pe biți.
4. **`antrenare-creier`:** rar, dar lung. Modelul se salvează deja pe disc, deci copilul poate antrena și motorul încarcă.
5. **Observatorul M26** consumă la fiecare secundă, dar are amprentă înghețată: numai cu acordul lui Cosmin.
