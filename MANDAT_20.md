# Mandatul 20 — implementare (13.12.2026)

Totul rămâne în simulare. Poarta LIVE e închisă. Nu am schimbat limitele, levierul, cheile, modul sau protecțiile. N-am șters și n-am resetat date. Cercetarea nu trimite ordine și scrie numai fișiere în `date/m20/`, nu în baza SQLite.

## §2 Patch-ul auditului (commit 9b2af53)
- `m20.patch` e aplicat: decizia e la închiderea barei, maturitatea se numără de la închidere, validarea include stresul +50%, modelul vechi e retras.
- Validitatea se decide pe valori nerotunjite.
- Modelul economic prezice numai pe bare de 1 h.
- probe20 a fost reprodus identic înainte și după patch.

## §3 Cronologia deciziilor (`cronologie_m20.py`, tabelul `m20_cronologie`)
- Fiecare execuție a portofoliului înregistrează:
  - bara și închiderea ei;
  - durata calculului, măsurată pe ceasul monoton;
  - ora deciziei și originea: bară, știre, completare după ieșire sau reluare;
  - cotația bilaterală folosită;
  - prețul execuției și trade_id-ul.
- Raportul compară randamentul aceleiași predicții măsurat de la trei puncte de plecare:
  - închiderea barei;
  - cotația deciziei;
  - execuția.
- Fiecare e măsurat până la scadența originală și pe un orizont întreg. Rezultatele sunt grupate pe întârzieri: 0–1, 1–5, 5–15, 15–30, 30–60 și >60 min.
- Din raport ies două cifre:
  - „consumat înainte de intrare” = închidere → cotație;
  - „costul execuției” = cotație → execuție.
- Prețurile lipsă rămân lipsă: nu se împrumută valoarea orei anterioare.
- Situația de pornire, măsurată pe stație în M19: mediana întârzierii intrării era 24–43 min și numai 7 din 191 de intrări au fost sub 60 s.

## §5 Cercetarea zilnică (`cercetare_m20.py`, firul `cercetare-m20` din motor, o dată la 24 h)
- **Datele:** prețurile publice Kraken Futures din colector (mark 1 h, finanțare, trade 1 h). Grila e completă; un traseu cu o bară lipsă e respins.
- **Componenta comună:** BTC. Beta = cov/var pe cele 168 h dinaintea deciziei.
  - **A** prezice piața.
  - **B** prezice reziduul, tranzacționat acoperit. Costul include ambele picioare și finanțarea hedge-ului.
  - **C** combină cele două: β·E[m] + E[e].
  - **T** e reperul auditului: logit pe semnul randamentului total.
- **Fiecare variantă are două forme:**
  - „mereu”: ia întotdeauna o poziție după semn;
  - „economic”: estimează probabilitatea semnului și magnitudinile condiționate (câștigul și pierderea, pe latură și pe terțila volatilității), calculează netul anticipat conservator și se abține când acesta nu depășește costul.
- **Orizonturile:** 6 h și 24 h, separat, cu etichete nesuprapuse. Nu se cumulează niciodată.
- **Martorii, pe aceleași decizii:** numerar, LONG permanent, SHORT permanent, direcția comună trecută și semn aleator cu același amestec LONG/SHORT (200 de trageri).
- **Sursele, adăugate pe rând:** preț/volatilitate → finanțare → mark/trade și lichiditate. Pentru fiecare se raportează efectul incremental și versiunea fără ea.
- **Vocile Wall TAI** (`lab_scenarii_decizie` + ținta netă din `lab_scenarii`, fără a scădea costul a doua oară):
  - fiecare voce adăugată pe rând, plus versiunea fără fiecare voce;
  - două voci cu |ρ| > 0,95 primesc un singur vot;
  - lipsa unei valori nu înseamnă zero: există indicator de lipsă;
  - verdict cu Holm 5%: păstrată / în probă / eliminată.
- **Înghețarea:** la prima rulare, coeficienții și SHA-ul se scriu în `date/m20/m20_model_inghetat.json`. De atunci încolo se măsoară numai validarea viitoare. Predicțiile virtuale se adaugă în `m20_umbra.csv`, fără rescriere.
- **Registrul încercărilor:** `m20_registru.jsonl`, câte o linie la fiecare rulare.
- **Selecția și eliminarea:**
  - eliminată = intervalul 95% al netului la cost +50% e sub zero;
  - candidată = abia după 90 de zile și 620 de poziții de validare viitoare, cu Holm trecut;
  - în orice caz, fără promovare automată.

### Prima reluare (EXPLORATORIE, datele pachetului ian–dec 2026, fără finanțare; test walk-forward din 1 iunie)
| net pb/decizie | 6 h | 24 h |
|---|---|---|
| A piața (mereu / economic) | −14,5 / −5,6 | +7,8 / +9,9 |
| B activul acoperit (mereu / economic) | −35,9 / 0,0 | −29,0 / −0,5 |
| C combinat (mereu / economic) | −15,2 / −5,2 | −11,4 / +8,9 |
| reper audit T | −11,6 | +7,6 |
| martori: LONG / SHORT / direcția comună / aleator | −22,5 / −9,5 / −14,2 / −16,2 | −42,1 / +10,1 / −9,2 / −16,0 |

Concluzii:
- La 6 h, după costuri, nicio variantă nu are avantaj. Variantele sunt eliminate automat, cu excepția lui B economic, care aproape nu tranzacționează.
- La 24 h, A/C economic arată +9–10 pb pe decizie, dar intervalul la cost +50% include zero (−25…+37). Aceste variante rămân „în probă”; validarea viitoare decide.
- Reziduul tranzacționat acoperit (B) pierde la ambele orizonturi, pentru că dublul cost nu e acoperit. Acesta este exact riscul de profit fictiv numit în §5.

## §6 Panoul (primul ecran, sub KPI)
- Laboratorul (contul principal) și rezultatul economic (politica „economic”, la lichidare) apar separat.
- Linkurile „Cât a explicat piața?”, „Cât a adăugat AI-ul?”, „Cât am pierdut așteptând?”, „Cât a costat execuția?” și „Ce voce a îmbunătățit ultima versiune?” deschid episoadele.
- Sunt afișate SHA-ul efectiv, modelul economic, modelul M20 înghețat și ultima oră completă.
- Rute noi: `/api/m20` și `/api/m20/episoade?q=piata|ai|asteptare|executie|voce`.

## Teste
- `tests/test_cercetare_m20.py`, 32 de verificări:
  - fără informații din viitor;
  - goluri respinse;
  - reziduu plantat găsit;
  - B fără BTC;
  - martori;
  - abținere;
  - model înghețat stabil;
  - registrul umbrei doar adăugat;
  - voce duplicat;
  - Holm;
  - ținta netă;
  - rutele și panoul.
- `tests/test_cronologie_m20.py`.
- Regresiile M15/M18/M19/M20, cont_29, web_cache și bucla au trecut.

## Revenire
- Supraveghetorul revine singur la versiunea bună dacă testele sau proba de 10 min eșuează.
- Revenire manuală: `git revert 9d3c16c`.
- Cercetarea poate fi oprită fără efect asupra ordinelor: se șterge blocul `[M20]` din `Engine._cercetare_m19`.
- Fișierele din `date/m20/` nu sunt citite de motor pentru decizii.
