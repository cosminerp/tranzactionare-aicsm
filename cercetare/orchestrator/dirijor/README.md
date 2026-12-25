# Dirijorul: cum se leagă și ce se vede

Ramura `dirijor` din `s_dirijor/copie`. Fișiere noi: `pariuai/dirijor/`, `Conecteaza_Claude.bat`, `tests/test_dirijor.py`, `tests/test_dirijor_rute.py`. Niciun fișier vechi nu e atins.

## Legarea
1. `web.py`: `from .dirijor.rute import rute` și `rute(app, engine)`. `engine.py`, în lista modulelor: `("dirijor", "DIRIJOR", "dirijor")`. (Ambele sunt deja în `integrare5`.)
2. În rădăcină: `Conecteaza_Claude.bat`, **neschimbat la octet** (CRLF), pus înaintea fișierelor .py. Supraveghetorul nu urmărește .bat-urile, iar un test pică dacă lipsește.
3. Steagul `DIRIJOR` = `1`. „0” oprește din mers, „1” pornește la loc. Dacă fișierul lipsește la pornirea aplicației, firul nu pornește deloc (pagina: „nu a pornit încă”).

Apoi Cosmin apasă „Conectează” în pagină (sau deschide .bat-ul cu dublu click), apasă D și se conectează în browser. Restul merge singur: cu pagina deschisă, în cel mult un minut Claude se prezintă în discuție.

## Ce scrie, numai în `date/dirijor/`
| fișier | la ce folosește |
|---|---|
| `comenzi.json` | comenzile pentru contul curajos și fabrica de creiere (forma din contract) |
| `stare.json` | exact ce întoarce `GET /api/dirijor`; de aici citești mesajele cu starea „trimis” |
| `cutie/` | ce lași tu; trece în `cutie/facute/` sau `cutie/gresite/` |
| `jurnal.log` | tehnic: conectări, apeluri, tokeni, cost estimat, comenzi respinse |
| `dirijor.db`, `rol.md`, `lucru/` | memoria, rolul dat lui Claude (sursa e `rol.py`), dosarul gol din care pornește programul |

## Cutia ta
Scrii `cutie/ceva.json.tmp`, apoi îl redenumești `ceva.json`. Se aplică o singură dată, în cel mult 5 secunde, cu aceleași limite ca pentru Claude (cel mult 10 schimbări) și apare ca „coordonatorul”. Toate câmpurile sunt opționale; `la` = numerele mesajelor lui Cosmin la care răspunzi.
```json
{"raspuns": "Textul pentru Cosmin.", "la": [12],
 "hotarari": [{"ce": "curajos.indrazneala", "valoare": 2, "de_ce": "…", "gresit_daca": "…"}],
 "idei": [{"titlu": "…", "text": "…"}], "idei_stare": [{"id": 3, "stare": "cont", "motiv": "214 tranzacții, t 3,1"}],
 "lectii": ["Tranzacțiile de câteva secunde nu ne ies: când vedem săritura, Kraken și-a mutat deja prețul."]}
```
Prin `lectii` îi spui lui Claude ce s-a studiat deja, ca să nu propună din nou.

## Ce se vede în fiecare stare
| `claude.stare` | când | ce urmează |
|---|---|---|
| `neinstalat` | programul oficial nu e pe calculator | „Conectează” |
| `neconectat` | neconectat; conectat cu o cheie API (nu o folosim niciodată); cont fără Claude Code; conectare care nu mai e primită | „Conectează”; textul spune care din ele |
| `gata` | conectat cu abonamentul | răspunde imediat, gândește singur cam o dată pe oră |
| `gandeste` | un apel în curs, cel mult 4 minute | |
| `limita` | limita abonamentului, sau plafonul creditului suplimentar | revine singur la ora arătată; la limitele lungi încearcă și la 6 ore |
| `eroare` | fără internet, servere aglomerate, 4 minute depășite, răspuns de necitit, program prea vechi | reîncearcă după 1, 5, 15, 60 de minute (program prea vechi: la 6 ore), sau când scrie Cosmin |
| `oprit` | oprit de Cosmin sau steagul e „0” | „Pornește” |

Fără Claude merge tot restul: setările, ideile, cutia, `comenzi.json`. Mesajele rămân „trimis”, iar aplicația spune, cel mult o dată pe zi, că le citești tu.

## Ce am schimbat față de contract
- **`@` nu ajunge niciodată la program.** Claude Code citește singur orice fișier scris ca `@cale` în întrebare, chiar și cu `--tools ""`; am văzut-o pe programul adevărat. Un mesaj cu `@C:\…` ar fi trimis fișierul.
- **Discuția nu se oprește la 24 de apeluri.** Gândirea programată lasă a șasea parte (4 din 24); răspunsurile către Cosmin merg până la 200 pe zi. `apeluri_azi` numără numai gândirile, `raspunsuri_azi` (câmp nou) discuția.
- **Steaguri în plus:** `--disallowedTools mcp__*` și variabilele oficiale care opresc telemetria, notițele locale și artefactele. Fără steagurile care țin uneltele oprite programul nu pornește deloc, nici măcar „o dată fără ele”.
- **Fără Opus în abonament, sau cu limita Opus atinsă**, același apel merge pe Sonnet.
- **Paza e și la GET** (gazda trebuie să fie 127.0.0.1 sau localhost, cu portul aplicației), iar `rute()` pune pe toate paginile interdicția de a sta în rama altui site.
- **`fixate`** ține numai ce ar putea schimba și Claude; pentru restul, `elibereaza` dă 400.
- **Câmpuri în plus:** `hotarari[].gresit_daca`, `hotarari[].efect` (contul față de Bătrânul după 24 de ore), `setari.campion`, `setari.ritm_ore`. `campion` primește și `batranul`.
- **`masurat_24h_pct` și `masurat_7z_pct`** rămân null până trec 24 de ore, respectiv 7 zile întregi. Cel de 7 zile e media pe zi.
- **Verdictul pe idei:** Claude nu poate pune „cont” și nu își poate respinge ideile; tu poți, numai cu motiv.
- O parolă sau o cheie scrisă în discuție e refuzată și nu se păstrează.

## De știut
- Dacă în claude.ai (Settings > Usage) sunt pornite „usage credits”, ce trece de abonament se plătește separat, iar aplicația nu poate vedea asta. Cosmin trebuie să verifice o dată.
- În afară de întrebare, programul oficial trimite singur calea dosarului de lucru, versiunea de Windows și un număr al instalării.
- Butonul „Claude gândește singur” din pagină oprește de tot Claude, deci și discuția. Eticheta potrivită e „Claude e pornit”.
- Folosirea abonamentului merge pentru Cosmin, pe calculatorul lui. Dacă aplicația ajunge la alții, regulile Anthropic sunt altele.
