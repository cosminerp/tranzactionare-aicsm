# Straturile pe viu: ce primește un creier și ce dă înapoi

Un proces separat (`python -m pariuai.straturi`), în fiecare minut: strânge ce se știe la clipa `t`, trece toate creierele prin toate piețele, scrie ce au spus. Numai citire de date publice, fără chei, niciun ordin.
**Un simț nou = un fișier `simturi/<id>.py` + modelul `date/straturi/modele/<id>.npz`.** Nimic altceva nu se schimbă. Fără model, simțul apare pe ecran „învață; încă nu spune nimic”. Dacă dă eroare sau n-are date: ok = 0, motivul se vede, ceilalți merg.

## Fișierul unui simț
```python
ID = "grafic"                                       # din comun.SIMTURI
CE = "forma prețului propriu, de la 5 minute la 30 de zile"      # o propoziție, pentru ecran
INTRARI = {"propriu": [...nume...], "factor": [...]}             # „factor” numai dacă are partea clasei; la încărcare se compară cu numele din model
BARE = 8640                                         # câte bare de 5 minute îi trebuie (cel mult 8.640 = 30 de zile); 0 = niciuna

def intrari(c):                                     # c = Clipa: ce se știa la c.t
    return {"X": X, "ok": ok, "Xf": Xf}             # X [M, d] float32, NaN = lipsă; ok [M] sau [M, 5]; Xf [4 clase, d_f] sau lipsește
                                                    # dacă vrei, și "varsta" [M]: de câte secunde sunt datele tale (implicit: 0 unde ok; la cele din bare, de la ultima lumânare)
```
Restul îl fac eu: `retea.incarca`, `retea.calculeaza(C, X, ok, Xf, clasa, beta, s, sf)`, scrisul, scorul, ecranul. Sub 200 ms pentru toate piețele, fără fișiere, fără rețea: tot ce trebuie e în `c`.
Modelele pot pleca odată cu codul: cele din `straturi/modele/` și `straturi/hotarare/modele/` ajung singure în `date/straturi/modele/` la pornire; unul crescut între timp pe calculator nu e înlocuit.
La încărcare se compară și amprenta intrărilor (nume, ordine, `VALORI`): un creier învățat din alte intrări nu se folosește; pe ecran scrie că se învață din nou. Dacă fișa modelului are `piete` (listă de simboluri), creierul vorbește numai despre ele.
**Rezerva** (`REZERVA`, `rezerva(q, X)`, `PROPOZITII`; aceleași nume și propoziții în `simturi/rezerva.json`): câteva intrări gata scrise pe care un copil le poate primi prin gena `cu` (lista codurilor lor). Stau după cele obișnuite, în grupul `primite`;
pe viu vin alături, în `"rezerva"` [M, …], iar trecerea le lipește după `X`. Cine vrea lista întreagă întreabă `simturi.toate(modul)`; `INTRARI` rămâne cea obișnuită, deci un model fără gena aceasta dă aceleași cifre, bit cu bit.
Importul fișierului să fie ușor (numai numpy). O stare proprie între minute (un cache) are voie, dar rezultatul să depindă numai de `c`.

## Clipa (`c`)
| ce | formă | ce e |
|---|---|---|
| `c.t` | int | secunde UTC, sfârșitul ultimului minut închis (deci multiplu de 60, nu neapărat de 300) |
| `c.piete`, `c.M`, `c.clasa` | listă, int, [M] | piețele care se tranzacționează **acum** (fără cele scoase), în ordinea din `piete.json`; indicele clasei din `comun.CLASE` |
| `c.index` | [M] | locul fiecăreia în `piete.json` întreg (indicele folosit la învățat) |
| `c.bare(n)` | `Bare` | ultimele n bare de 5 minute; **ultima se termină exact la `c.t`** |
| `c.minute(n)` | `Minute` | ultimele n minute (cel mult 2.880), float64: `o h l c q n b` ale contractului, `sc sq sb` ale spotului; [n, M] |
| `c.finantare` | listă [M] de (t, ore, rata) | decontările Binance din ultimele 30 de zile, știute la `c.t` |
| `c.ordine` | (X [M, 2, 89], ok [M]) sau None | cele 89 de intrări Kraken, din contul curajos, pentru minutul `c.t` |
| `c.oracol` | vezi mai jos | tot ce a aflat colectorul, din memorie |
| `c.s`, `c.beta`, `c.sf` | [M, 5] | abaterea așteptată, legătura cu factorul, abaterea factorului: din aceeași funcție din `simturi/bare.py` cu care s-au făcut țintele |
| `c.spread` | [M] | diferența cumpărare–vânzare pe Kraken acum, în pb (cea vie din contul curajos; unde lipsește, cea obișnuită) |
| `c.varsta` | [6, M] | numai la stratul 2: de câte secunde sunt datele fiecărui simț, în ordinea `comun.SIMTURI`; NaN unde nu are date |
| `c.trecut` | vezi mai jos | numai la stratul 2: ce au spus simțurile în ultimele 30 de zile și ce a urmat |

**Barele sunt chiar cele din T1** (`date_t1.py`: `aduna5`), în aceleași unități întregi, cu aceleași semne pentru „lipsă”, ca aceeași funcție de desfacere să le citească pe amândouă:
`b = c.bare(288)`; `b.t` [n] = sfârșitul fiecărei bare (secunde); `b["c"]` [n, M] ș.a.m.d. pentru `c ok o h l v b n s r1 v1 b1 vx m1 sc sv sb oi oi_ok ga pr_ok ph pl pc`. O piață fără contract pe Binance are `ok` = 0 și `c` = −2·10⁹ peste tot.
- La minutele care nu sunt multiplu de 5, ultimele două zile sunt refăcute din minute, ca ultima bară să se termină la `c.t`; mai în urmă rămân barele obișnuite, deci între ele e un gol de 1–4 minute. La multiplu de 5: exact ca la învățat.
- `oi`, `ga` cu ora T se știu abia la T + 5 minute (ca în T1: rândul barei care începe la T). `ph pl pc`: lumânarea întreagă a primei; pentru bara care tocmai s-a încheiat vine abia după vreun minut (până atunci `pr_ok` = 0): luați ultima cu `pr_ok` = 1.

**`ta` și `tp` (conturile și pozițiile mari) NU există pe viu:** Binance cere cheie pentru ele, iar noi nu folosim nicio cheie. Nu învățați din ele. `oi` și `ga` nu cer cheie.

## Oracolul din memorie (`c.oracol`)
Seriile din `oracol/CONTRACT.md`, ținute la zi o dată pe minut; nimic aflat după `c.t` nu se vede.
```python
c.oracol.la("dvol", "BTC", cel_mult_s=7200, inapoi_s=0)          # valoarea știută la c.t − inapoi_s, sau None dacă lipsește ori e mai veche
c.oracol.vector("kraken_pozitii", cel_mult_s=3600, inapoi_s=0)   # [M] float64, NaN unde lipsește; moneda pieței = c.piete[i]["baza"]
c.oracol.serie("dvol", "BTC", ore=48)                            # (t_aflat [n], valoare [n])
c.oracol.evenimente(ore=24, feluri=None)                         # ca citire.evenimente, cele mai noi la urmă
c.oracol.zile                                                    # câte zile de istorie are: la început puține
```

## Stratul 2 și 3
`legatura.py`, `indoiala.py` și fișierele din `hotarare/` primesc, pe lângă `c`, ce au spus creierele dinaintea lor în același minut:
```python
def pas(modele, S, c):          # modele {id: creierul încărcat}; S = {"m": [6, M, 5], "ls": [6, M, 5], "ok": [6, M, 5]} în ordinea comun.SIMTURI; unde ok = 0, m și ls sunt 0, ca în fișierele de la învățat
    return {"legatura_scurta": {"m": .., "ls": .., "ok": .., "greutati": [6, M, 5], "X": [M, d]}, …}      # X = intrările legăturii, în ordinea din modelul ei: pagina reface din ele greutățile
```
Un simț a cărui fișă are `umbra` (de ce nu și-a trecut examenul) are aici `ok` = 0: vorbește pe ecran și e judecat pe viu, dar straturile 2 și 3 nu îl aud.
**Observatorii** (`observatori.py`): toate cele 13 rețele gândesc, iar cine nu și-a trecut examenul numai se vede. O legătură sau îndoiala cu `umbra` în fișă nu intră în `L`: ce spune stă în `E["O"]`, numai pentru ecran și pentru scorul viu.
Hotărârile, `acum.npz` și `parere.npz` sunt aceleași cu observatori sau fără (test: `test_straturi_observatori.py`). Modelul unei legături observatoare gândește numai lângă creierele din care a învățat (`meta.asculta` = {creierul: sha256 al
fișierului lui}); lângă altele, în locul lui e o regulă fixă: legăturile adună simplu simțurile ascultate, fiecare fără media lui; îndoiala = |Σ m| / Σ |m| pe aceleași simțuri. Regula are scorul ei (`regula:adunare:1`, `regula:contraz:1`).
Îndoiala (`indoiala.py`) o cheamă chiar `legatura.pas`, când are model: `"indoiala": {"m", "ls", "ok", "incredere" [M, 5], "X"}` = capătul stratului 2 (media legăturilor, deja micșorată). Fără ea, capătul sunt cele două legături, cu încrederea 1.
Dacă ea cade, legăturile se cheamă o dată și fără modelul ei.
`c.dreptate` (simțurile, cu clasa fiecărei piețe) și `c.dreptate_legaturi` = tabelele din `legatura.tabel_dreptate`, făcute din ieșirile vii și ținute la zi din sfert în sfert de oră (None la prima pornire, apoi zi cu zi: nu se umplu înapoi din luna de probă),
cu **intrare la un minut după t** (r − e), ca scorul.
`c.trecut` ține o clipă din 15 în 15 minute, 30 de zile, ca grila de învățat: `t` [n]; `m` [n, 6, M, 5] (NaN unde simțul n-a avut date); `s`, `beta`, `sf` [n, M, 5]; `r` [n, M, 5] = ln(prețul la t+h / la t),
NaN cât timp orizontul nu s-a încheiat până la `c.t`; `e` [n, M] = ln(prețul la un minut după t / la t); `f` [n, M, 5] = mișcarea factorului clasei. `c.trecut_legaturi`: la fel, cu m [n, 2, M, 5]. La prima pornire sunt goale și se umplu singure.
`hotarare/<ce>.py` (`plasa`, `iesirea`, `sageata`; `ID`, `NUME`, `CE` pentru ecran): `pas(modele, S, L, c)`, cu L = ce a întors stratul 2, aceeași formă pentru toate trei:
```python
    return {"mod": "umbra",                         # „bani” numai când contul chiar joacă după ea; altfel „umbra”
            "text": "ar pune 41 de ordine, cu 18.200 USD",                   # o propoziție, opțional
            "asculta": {"legatura_scurta": 0.7, "legatura_lunga": 0.3},      # 0–1: cât cântărește fiecare legătură în hotărârile minutului; lipsește dacă nu le ascultă
            "randuri": [{"piata": 12, "parte": 1, "fapta": "asteapta", "pb": 98.0, "usd": 500.0, "levier": 3.0, "asteptat_pb": 12.4, "cost_pb": 8.0, "tine_min": 60, "fara_pb": 80.0, "fara_usd": 400.0}, …],
            "motive": {3: "mișcarea așteptată nu trece de cost", …}}         # de ce stă deoparte, pe piață; opțional, texte puține și scurte
```
| câmp | ce e |
|---|---|
| `piata`, `parte` | indicele în `c.piete`; 1 = LONG, −1 = SHORT. O piață poate avea mai multe rânduri |
| `fapta` | `asteapta` = ordin în repaus (plasa); `intra` = intră acum (săgeata); `tine` / `inchide` = ce face cu poziția deschisă (ieșirea) |
| `pb` | la câți pb de prețul corect stă ordinul; la o poziție deschisă, cât e pe plus sau pe minus |
| `usd`, `levier`, `tine_min` | cât, cu ce levier, câte minute (mai) ține |
| `asteptat_pb`, `cost_pb` | cât ne așteptăm să meargă în favoarea noastră; cât costă dus-întors |
| `fara_pb`, `fara_usd` | ce ar fi făcut fără straturi (lipsesc dacă e la fel) |

Ce nu se știe lipsește din rând. Câmpurile în plus trec și ele pe pagină.

## Pentru pagină
Trei adrese, toate fără memorie de pagină. Întregii sunt int16 în base64 (little-endian), pe rânduri, cu `forma` și `scara`: valoarea = întregul × scara coloanei; −32768 = nu se știe.
- **`/api/straturi`** (la 20 s): `stare` (`pornire`, `merge`, `fara_creiere`, `oprit`, `nepornit`), `text`; `straturi` [{nr, nume, ce}]; `creiere` [{id, nume, strat, ce, stare, text, orizonturi (minute), piete (despre câte vorbește acum), din, ms, sha,
  parametri, neuroni, grupuri, invatat {de_la, pana_la, zile (din câte zile a învățat), randuri, incercari, examen: numai ce spune fișa creierului}, nascut_la (secunde sau „AAAA-LL-ZZ”), umbra (de ce nu e ascultat; lipsește la ceilalți), regula (ce regulă fixă gândește în locul modelului; atunci sha = null și nu are greutăți de desenat), eticheta (cum stă, într-o propoziție cinstită),
  vede și scurt (la ce se uită acum și ce a văzut, cu cifrele minutului: `texte.py`; aceleași și în `/minut`), copil {nume, text} (din `noapte/stare.json`, dacă noaptea lucrează în `date/straturi`), scor}]; `legaturi` [{din, in, greutate}] = cât e ascultat acum fiecare simț de fiecare legătură, în medie pe piețe (grosimea liniei dintre creiere); `hrana`, `proces`.
  `stare` a unui creier: `gandeste`, `fara_date`, `neinvatat`, `lipseste`, `eroare`; `text` spune de ce. `scor`, pe fiecare orizont judecat (cu intrare la un minut după clipa în care a vorbit: ultima tranzacție sare între
  cumpărare și vânzare, iar săritura aceea nu o poate câștiga nimeni): zile, cazuri, `dreptate_pct` (de câte ori s-a potrivit direcția; aruncatul banului = 50),
  `eroare_pct`, `sigur_pct` (la cincimea în care a fost cel mai sigur), `legatura`, `t`, `dovada` („prea devreme” sub 7 zile, „nu se vede”, „semn bun”, „bună”, „greșește”). Scorul e gol până se încheie primul orizont.
  `legaturi` are și rândurile spre hotărâri (`din` = legătura, `in` = `plasa`, `iesirea`, `sageata`), numai când hotărârea are `mod` = „bani” și ascultă legătura aceea; până atunci lipsesc.
- **`/api/straturi/minut`** (o dată pe minut): `t`, `piete`, `nume`, `clasa`, `orizonturi`, `s` [M, 5] în pb; `creiere` {id: {`m`, `ls`}}, fiecare [M·5, 1] pe rânduri (piața, orizontul): m = mișcarea așteptată în abateri, deci în pb = m·s;
  abaterea spusă = s·e^ls. `umbra` [simțurile pe care nu le ascultă nimeni]; `observa` [legăturile și îndoiala care numai se văd]; `texte` {creierul: {`scurt`, `vede`}}; `asculta` {legătura: `greutati` [M·5, 6] în ordinea `simturi`; `medii` [6 simțuri][5 orizonturi][4 clase]}; `impreuna` {m, ls, incredere}: ce spune creierul întreg; cu `proba` = 1 cât legăturile sunt numai observatoare (contul nu le aude).
  `hotarari` {`plasa` | `iesirea` | `sageata`: null sau {`mod` („umbra”, „bani”), `text`, `coloane` [nume], `randuri` [[valori, în ordinea coloanelor]], `motive` {textul: [indici de piață]}}}: câmpurile din tabelul de la stratul 3. Lipsesc cât timp creierul nu există.
- **`/api/straturi/minut?id=grafic`**: intrările unui simț în minutul acesta: `X` [M, d], `Xf` [4 clase, d_f] sau null, `clasa` [M], `beta`, `s`, `sf` [M, 5]. 404 când simțul nu are intrări acum.
  La fel pentru **`legatura_scurta`, `legatura_lunga`, `indoiala`** (`Xf` = null).
- **`/api/straturi/retea?id=grafic`**: greutățile (`retea.pentru_ecran`), cu ETag; **coloana din `X` a fiecărei intrări e `i`**, nu locul ei în listă: un creier poate vedea numai o parte din intrări; `coloane` = câte are `X` cu totul (de acolo încep, pe pagină, intrările părții „factor”); formula întreagă e în capul lui `retea.py`. Din ele și din `X`, `Xf` pagina reface exact ce a spus creierul.

**Din ieșirile unei legături, greutățile simțurilor** (`fel` = `legatura`, o singură parte, `greutati`; din `legatura.aplica`). y = media semințelor la ultimul strat; ieșirile sunt numite în `iesiri`: `grafic@5`, `grafic@15`, … (simțul @ orizontul), la urmă `ls5`, ….
1. `c = e^y[simț@orizont]`, cu exponentul oprit între −8 și 3, pentru simțurile care au spus ceva despre piața și orizontul acela (`creiere.<simț>.m` nu e −32768); **0** pentru cele care tac și pentru cele din lista `umbra` a lui `/minut` (nu și-au trecut examenul: se măsoară, nu se ascultă);
2. greutatea de pe ecran = `c / Σc` (aceeași cu `asculta` din `/minut`);
3. din părerea fiecărui simț se scoate media ei din ultimele 30 de zile, pe clasa pieței (un simț care zice de zile întregi SHORT la toate monedele a ținut minte o alunecare, nu știe ceva):
   `m_simț' = m_simț − medii[simț][orizont][clasa]`, cu `medii` din `asculta.<legătura>` și clasa ca indice în [moneda, actiune, marfa, indice];
   ce spune legătura: `m = a · Σ(c · m_simț') + b`; `ls = c₀ + d · y[ls…]`, oprit între `ls_lim`; a, b, c₀, d = `a`, `b`, `c`, `d` ale părții. Suma lui c nu e 1: două simțuri care știu lucruri diferite se adună, nu se mediază.
4. **părerea desfăcută** (numai la legăturile ale căror `iesiri` au și `grafic/clasa@5`, `grafic/clasa@15`, …; la celelalte rămâne pasul 3): `μ` = media lui `m_simț'` pe piețele aceleiași clase care vorbesc în minutul acesta (sub 5 piețe: μ = 0 și `c_clasa` = 0);
   `c_clasa = e^y[simț/clasa@orizont]`, oprit la fel; `m = a · Σ(c · (m_simț' − μ) + c_clasa · μ) + b`, iar greutatea de pe ecran = `(c + c_clasa) / Σ(c + c_clasa)`. Adică se învață separat cât merită crezut simțul când alege între piețe și când vorbește despre clasa întreagă.

**Îndoiala** (`fel` = `indoiala`, partea `incredere`; din `indoiala.calculeaza`): ieșirile `incredere5` … `incredere1440`, apoi `ls5` …. `c = 1/(1 + e^(−y))`, cu y oprit între −8 și 8; încrederea de pe ecran = `a · c`, oprită între 0 și 1;
`m = a · c · m_legătură + b` (legătura orizontului: scurta la 5, 15, 60 de minute, lunga la 240, 1440); `ls = c₀ + d · y[ls…]`, între `ls_lim`. E chiar `impreuna` din `/minut`.

**Cifra cu unitatea ei** (`valoare`, lângă fiecare intrare din `/retea`; lipsește unde nu se știe: atunci numai „peste obișnuit”). x = numărul brut din `X` sau `Xf`:
| `valoare` | ce se scrie |
|---|---|
| `["exp", a, u]`, `["ln1p", a, u]`, `["lin", a, u]`, `["semn", a, u]`, `["raport", a, u]`, `["scor", a, u]`, `["da_nu"]`, `["ora"]`, `["zi"]` | ca la neuroni: a·e^x; a·(e^x − 1); a·x; ±a·(e^\|x\| − 1); a·x/(1 − \|x\|); a·atanh(x); „da” dacă x > 0,5; ora; ziua |
| `["miscare", a, u]`, `["spread", a, u, b]` | ca la neuroni, cu S și σ din intrările numite `ln_S` și `ln_sigma` ale aceluiași creier |
| `["s60", a, u]` (și `s5`, `s15`, `s240`, `s1440`; `sf5` … pentru clasă) | a · x · s: x e în abateri, iar s e al pieței, pe orizontul acela, din același fișier |
| `["doua", v, dif, tot, om1, om2]` | două cifre: om1 = v((x_tot + x_dif)/2), om2 = v((x_tot − x_dif)/2), unde x_dif, x_tot sunt intrările cu numele `dif`, `tot`, iar v e una din formele de mai sus: „cumpărări 12.000 USD, vânzări 3.000 USD” |

Fiecare modul (simțurile și `legatura.py`) le dă în `VALORI = {"propriu": {numele intrării: [...]}, "factor": {...}}` (la legături, partea `greutati`); exemplu gata: `simturi/ordine.py`.

Probă în forma adevărată, zece minute la rând: dosarul de probă al coordonatorului. **Datele și creierele din ea sunt inventate** (nimeni nu a învățat încă): e numai pentru desenat.

**Noaptea** (`noapte` în `/api/straturi`; lipsește până la prima noapte): `noaptea` („AAAA-LL-ZZ”), `t`, `merge` (lucrează chiar acum), `text` (ce face), `copii` (judecați în noaptea aceea), `schimbari` (câți și-au întrecut părintele), `azi_noapte` [propoziții gata de arătat],
`la_lucru` [{creier, nr, text, de_la}], `linii` {creierul: {nume, incercari (de când există linia), schimbari, campion (nr), nascut_la, pe_viu {stare: `ascultat`, `umbra` sau `nepus`, motiv, nr}, arbore [{nr, parinte (nr), om (ce s-a schimbat la el), stare, motiv, nascut_la}]}}.
`stare` din arbore: `campion`, `fost` (a fost campion), `pierdut`, `cazut` (nu a putut fi crescut), `intors` (a fost pe viu și a plecat), `asteapta` (se naște în noaptea aceasta sau în următoarea).

## Noaptea (`crestere/`)
Între 1:10 și 6:30, ora României, un proces separat, pornit de paznicul din motor odată cu straturile (steagul `STRATURI_NOAPTEA`, cu „0” = oprit), cu cel mult 6 lucrători sub prioritatea normală. Tace în ferestrele P+V și cât timp prețurile Binance ajung cu peste 0,7 s întârziere la
contul curajos (cel mult zece minute la rând); se oprește cât se testează o instalare, sub 8 GB liberi pe disc sau când memoria e puțină; se reia de unde a rămas. Nu descarcă nimic: anii de învățat vin din arhiva de bare de pe calculator (`<aplicația>_lucru/date_piata/momente`), zilele noi din ce păstrează procesul viu (`arhiva.py`).
În fiecare noapte: doi copii la fiecare simț, unul la legături. Copilul învață din aceleași zile ca părintele și ia locul numai dacă îl bate pe 1.07–14.10.2026 cu un prag care crește cu toate încercările liniei, fără să fie mai slab pe zilele vii. 15.10–22.11 și 23.11–23.12 nu se citesc.
- Ce câștigă se pune în `modele/<id>.npz`; procesul îl vede în minutul următor. Un simț care nu și-a trecut examenul se pune „în umbră”. Cu legături ascultate pe viu, un simț nou așteaptă legăturile învățate cu el și se pun împreună.
- Modelele de observator sunt părinți ca oricare alții: au copii, pot fi întrecute. „Ascultat” se ajunge numai prin examen; la o legătură, și dacă bate simpla adunare: altfel cea nouă se pune tot ca observatoare. Îndoiala crește abia când amândouă
  legăturile sunt ascultate; până atunci rămâne modelul de azi sau regula. „Ordinele” și „Știri și evenimente” nu cresc încă noaptea (`familia.STAU`): modelele lor vin cu codul.
- Părintele se întoarce singur (`paza.py`) dacă modelul nou, o oră la rând, spune același lucru la toate piețele, nu se mai schimbă, dă erori sau are păreri de zece ori mai mari; iar noaptea, dacă după 7 zile vii e clar mai slab decât părintele pe aceleași zile (t sub −2).
- Fișiere, în `noapte/`: `stare.json` (pentru pagină), `familia.json` (arborele și numărul încercărilor), `plan.json`, `jurnal.txt`, `pusi.json`, `intoarceri.json`, `rezerva/` (modelele înlocuite), `zile/` (zilele vii), `date/` (rândurile și țintele, vreo 8 GB, refăcute singure dacă se șterg sau dacă un simț își
  schimbă intrările). Un fișier gol `OPRESTE` acolo o oprește curat.

## Ce se scrie (`date/straturi/`)
- `acum.npz`, în fiecare minut: ce spune acum creierul întreg; se citește cu `straturi.citire.acum()`.
- `parere.npz`, în fiecare minut în care ieșirea a gândit: mișcarea așteptată a fiecărei piețe, în pb (`versiune`, `t`, `scris_la`, `model`, `piete`, `mu`, `ok`); o citește contul curajos (`curajos/reteta.py`), cu vârsta ei.
- `amintiri.json`: ce ține minte ecranul între minute (ultima intrare a Săgeții, ultima poziție păzită de Ieșirea). `minut.json` și `intrari/<id>.json`: pentru ecran. `stare.json`: harta creierelor, starea fiecăruia și cât a avut dreptate.
- `kraken/AAAA-LL-ZZ.npz`: cele 89 de intrări ale contului curajos, din 5 în 5 minute (după 30 de zile, din 15 în 15): de aici învață „Ordinele” din zilele vii.
- `iesiri/AAAA-LL-ZZ.npz`: ce a spus fiecare creier (și observatorii, și ceasul de 4 ore), din 5 în 5 minute, cu amprenta modelului sau a regulii. Din ele se socotește scorul viu: fiecare ieșire se compară cu ce a urmat, abia după ce orizontul ei s-a încheiat.
- `paritate/AAAALLZZ_HHMM.json`, numai la cerere (`python -m pariuai.straturi.paritate --dosar date/straturi [--t1 <folderul momente>]`, vreo zece minute): intrările și părerile simțurilor dintr-un minut al stației față de același minut refăcut cu codul de învățare din barele publice; câte sunt la fel, care diferă și de unde vine diferența (din date sau din cod). Niciun preț în el.
