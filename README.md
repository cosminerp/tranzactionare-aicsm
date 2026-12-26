<picture><source media="(prefers-color-scheme: dark)" srcset="docs/sigla/pascal-noapte.svg"><img src="docs/sigla/pascal.svg" alt="Pascal" width="300"></picture>

# Pascal

Aplicație locală (Windows, Python 3.12) care tranzacționează **numai cu bani virtuali** contracte perpetue Kraken Futures, pe prețuri reale. Nu trimite ordine. În cod nu sunt chei, iar trecerea la bani reali e închisă.

**Ținta proprietarului:** 0,5–1% pe zi după costuri, oriunde merge piața. **Nu e dovedită.**

**Pentru audit:** începe cu [GHID_AUDIT.md](GHID_AUDIT.md). Până pe 26 decembrie 2026 aplicația s-a numit Electric Wall TAI; documentele mai vechi păstrează numele de atunci.

## Cum lucrează (26 decembrie 2026)

1. **Colectorul** (`pariuai/oracol/`) citește 24 de surse publice: burse, știri, calendar economic, bănci centrale, pozițiile fondurilor, mutări mari de monede. La fiecare informație ține două ore: când s-a întâmplat și când am aflat-o noi.
2. **Creierele** calculează din ce s-a strâns:
   - creierul în straturi (`pariuai/straturi/`): 13 rețele mici, în fiecare minut, pe 195 de piețe. Șase simțuri, legăturile dintre ele, îndoiala și hotărârea;
   - creierul geometric (`pariuai/geometrie/`): 48 de forme, pe o oră, 4 ore și o zi;
   - elevul lui Claude (`pariuai/dirijor/elev.py`): o rețea care învață din notele pe care Claude le dă piețelor.
3. **Claude** (`pariuai/dirijor/`), legat prin abonamentul proprietarului, primește de cel mult 12 ori pe zi un raport cu cifrele aplicației. Alege tranzacții și reglaje dintr-o listă închisă, cu limite verificate în cod.
4. **Contul curajos** (`pariuai/curajos/`): 10.000 USD virtuali, levier de cel mult 10×. Nu se resetează; numai dacă se golește, pornește din nou. Are voie să piardă, ca să învățăm din el.
5. **Contul prudent** (`pariuai/cont_ai/`): 10.000 USD virtuali, surse de câștig slab legate între ele. E martorul celui curajos.
6. **Supraveghetorul** (`run.py`): rulează toate testele la fiecare versiune nouă, o urmărește 10 minute și revine singur la cea dinainte dacă ceva nu merge.

## Ce e dovedit și ce nu

| Ce | Cifra | Unde suntem |
|---|---|---|
| Contul prudent | +15,9% pe an după costuri în 2025–2026, perioadă deschisă o singură dată; Sharpe 1,49; scădere maximă 5,9% | în exercițiu pe viu; judecătorul independent așteaptă circa 7% pe an |
| Direcția contului curajos, cu levier | +136% pe an, Sharpe 1,74, scădere maximă 52%, iulie 2022 – decembrie 2026 | cifră prea frumoasă: cuprinde și anii pe care s-au ales regulile; pe viu numai din 25 decembrie |
| Plasa adâncă | pe viu a pierdut | oprită: simulatorul știa prețul valului cu 250 ms prea devreme |
| Simțul „Celelalte burse” | legătură de 0,026 cu mișcarea pe 4 ore (t 6,4), pe zile nevăzute | trecut; singur nu aduce bani |
| Graficul, Ordinele, Știrile, Lumea, legăturile, Îndoiala | nu au trecut examenul | gândesc pe viu și se văd; nu le ascultă nimeni |
| Geometria | +0,18% de formă după costuri (t 1,6), după 12 rețete încercate; cu trimestrele tăiate altfel, numai +0,08% (t 0,8) | nedovedit; nu primește bani |
| Elevul lui Claude | prima lecție pe 26 decembrie, 52 de note | treapta 1 din 5 |
| Tranzacțiile alese de Claude | sub 30, fiecare cu un martor tras la sorți | prea puține pentru o concluzie |

Prima zi întreagă a contului curajos, 26 decembrie: −3,5%. Din asta, circa 1,4 puncte sunt costul schimbării sumei de pornire în timpul zilei.

## Cum primește ceva bani în cont

1. Regula se alege numai pe trecut, iar perioada de verificare se deschide o singură dată.
2. Se numără toate variantele încercate, și cele ratate.
3. Trebuie să rămână pe plus după costuri și să nu copieze o sursă existentă.
4. Ce nu trece merge în rezervă, cu cifra care l-a oprit și cu semnul care l-ar trezi.

## Ce nu a mers

Rezultatele negative rămân publicate în `cercetare/orchestrator/`:

- modelul orar are semnal, dar costurile sunt de aproape cinci ori cât câștigul brut;
- figurile geometrice clasice, singure: 0 din 48 de combinații trec după costuri;
- zece poziții mari în loc de toate semnalele: scădere maximă de 96%;
- stopurile strânse au pierdut mai mult decât au salvat;
- listările noi, revenirile relative și trendul pe piețe tradiționale nu trec după costuri;
- diferențele de preț dintre burse nu acoperă comisioanele.

## Unde e codul

| Dosar | Ce conține |
|---|---|
| `pariuai/curajos/` | contul curajos: jucătorii, mărimea și levierul, bursa simulată, banii, registrul |
| `pariuai/dirijor/` | legătura cu Claude, limitele hotărârilor lui, elevul, rezerva |
| `pariuai/straturi/`, `pariuai/geometrie/` | creierele care gândesc pe viu |
| `pariuai/creiere/`, `pariuai/arena/`, `pariuai/atelier/` | fabrica de rețele, piața derulată repede, încercarea regulilor propuse de Claude |
| `pariuai/oracol/` | colectorul și cititorii surselor publice |
| `pariuai/cont_ai/`, `pariuai/plasa/`, `pariuai/model_zilnic/` | contul prudent, plasa, modelul zilnic |
| `pariuai/engine.py`, `pariuai/brain.py`, restul rădăcinii `pariuai/` | motorul orar de dinainte; astăzi numai analizează și ține datele |
| `pariuai/static/ai/` | interfața: Acasă, Dirijor, Portofoliu, Piețe, Creier, Companie |
| `cercetare/` | studiile, cu protocol, cod și cifre |
| `laborator30h/STARE.md` | jurnalul tehnic, cu fiecare instalare și fiecare rezultat |
| `tests/` | 384 de fișiere de teste |

## Ce nu e aici

Dosarul `date/` (prețuri, registre, setări, rețele antrenate pe calculator) și mediul Python rămân pe calculatorul local. Lista completă e în [GHID_AUDIT.md](GHID_AUDIT.md), secțiunea 8.

Istoria proiectului: [starea până la 17 decembrie](docs/istoric/README_pana_la_17_decembrie_2026.md).
