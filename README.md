<picture><source media="(prefers-color-scheme: dark)" srcset="docs/sigla/pascal-noapte.svg"><img src="docs/sigla/pascal.svg" alt="Pascal" width="300"></picture>

# Pascal

Până pe 26 decembrie 2026, aplicația s-a numit Electric Wall TAI. Documentele mai vechi păstrează numele de atunci.

**Simulare cu bani virtuali, 25 decembrie 2026.** Aplicație locală (Windows, Python 3.12) care tranzacționează virtual contracte perpetue Kraken, la prețuri reale. Nu trimite ordine. În cod nu sunt chei, iar poarta spre bani reali e închisă.

**Ținta:** profit după costuri, indiferent dacă piața urcă, coboară sau stă.

## Ce face acum

**Contul AI** (`pariuai/cont_ai/`) e un singur cont virtual de 10.000 USD, condus de un manager care împarte riscul între surse de câștig slab legate între ele. Calculează o dată pe zi, după ora 00:16 UTC, și mută numai diferențele. Ordinul așteaptă prețul bun cel mult 15 minute, apoi intră.

| Sursa | De unde vine câștigul | Stare |
|---|---|---|
| Trend Bitcoin și Ethereum | mișcările de 2–16 săptămâni | în cont |
| Trend săptămânal | la fel, pe cele mai tranzacționate 40 de piețe | în cont |
| Modelul zilnic 2 | ordonează 100 de monede după câștigul net așteptat pe 7 zile | în cont, la jumătate: „real, dar fragil” |
| Modelul zilnic A, finanțarea | o altă ordonare; încasează ce plătesc cei grăbiți | în exercițiu |
| Plasa adâncă (`pariuai/plasa/`) | ordine virtuale puse departe de preț, umplute de vânzările și cumpărările forțate | în exercițiu, pe viu |
| Perechea neutră, două burse | finanțarea, cu LONG și SHORT la fel de mari | în exercițiu |

**Cifrele, cinstit.** În 2025–2026, perioadă ținută închisă și deschisă o singură dată, contul ar fi făcut +15,9% pe an după costuri (Sharpe 1,49, scădere maximă 5,9%). Pe datele de alegere, 2022–2024, numai +6,8%. Judecătorul independent așteaptă **circa 7% pe an** și socotește că 44 din 100 de conturi ca acesta sunt încă pe minus după patru săptămâni. Profitul nu e dovedit; îl măsoară exercițiul pe viu.

**Oprirea.** Mărimea scade la −8% și la −13% față de vârf. La −20% contul închide tot. Se mai oprește la 26 de săptămâni dacă e sub −5% și la 52 dacă e sub zero.

## Cum intră o sursă în cont

1. Regula se alege numai pe date până la 31 decembrie 2024.
2. Anii 2025 și 2026 se deschid o singură dată, cu varianta deja aleasă.
3. Se numără toate variantele încercate, și cele ratate.
4. Trebuie să rămână pe plus la costuri cu 50% mai mari și să nu copieze o sursă existentă.
5. Un al doilea calcul, scris separat din regula scrisă, reface fiecare rezultat bun.

**Laboratorul permanent** reia în fiecare lună 9 metode pe 9 clase de piețe, inclusiv metale, energie, indici și acțiuni. Prima rulare: 29 de combinații, nimic de propus, 10 de urmărit.

## Ce nu a mers

Rezultatele negative rămân publicate în `cercetare/orchestrator/`:
- modelul orar are semnal, dar costurile sunt de aproape cinci ori cât câștigul brut;
- figurile geometrice clasice: 0 din 48 trec după costuri;
- stopurile strânse au pierdut mai mult decât au salvat;
- listările noi, revenirile relative și trendul pe piețe tradiționale nu trec după costuri;
- diferențele de preț dintre burse nu acoperă comisioanele.

## Unde e codul

| Dosar | Ce conține |
|---|---|
| `pariuai/cont_ai/` | managerul, sursele, contabilitatea și registrul cu amprentă al contului |
| `pariuai/plasa/` | plasa adâncă, proces separat, numai fluxuri publice |
| `pariuai/model_zilnic/`, `pariuai/directia_lenta.py`, `pariuai/plan_pv.py` | studii înghețate, cu verdict la date fixe |
| `pariuai/engine.py`, `pariuai/brain.py` | motorul orar și vocile AI de dinainte; astăzi numai analizează |
| `pariuai/static/ai/` | interfața: Acasă, Portofoliu, Piețe, Creier, Companie |
| `cercetare/orchestrator/` | studiile, cu protocol, cod și cifre |
| `tests/` | peste 330 de fișiere de teste, rulate toate înaintea fiecărei instalări |
| `run.py` | supraveghetorul: testează fiecare versiune, o urmărește 10 minute și revine singur la cea dinainte dacă ceva nu merge |

## Ce nu e aici

Folderul `date/` (prețuri, registre, setări, modele antrenate) și mediul Python rămân pe calculatorul local.

Istoria proiectului: [starea până la 17 decembrie](docs/istoric/README_pana_la_17_decembrie_2026.md), `AUDIT.md` și jurnalele `JURNAL_*.md`.
