# Ghid pentru auditor

Pentru un auditor, om sau AI, care vede proiectul prima dată. Citește ghidul întreg înainte de cod: spune ce susținem, unde e dovada, unde bănuim noi greșeli și ce nu se poate verifica de aici.

## 1. În cinci rânduri

Pascal rulează pe un singur calculator cu Windows. Citește prețuri și știri publice, calculează cu mai multe rețele mici și cu reguli statistice încotro merg circa 195 de contracte perpetue Kraken Futures și tranzacționează pe hârtie, în conturi care pornesc de la 10.000 USD virtuali. Nu trimite niciun ordin. Ținta proprietarului e 0,5–1% pe zi după costuri; nu e dovedită. Codul e scris de Claude.

## 2. Ce versiune citești

Primul audit a citit revizia `cbd641a`, rămasă în `main`. Răspunsul la cele 20 de constatări, cu ce s-a reparat și ce nu, e în `cercetare/audit_26_12/RASPUNS.md`; codul reparat e pe `lab30h`. Pe calculator rulează instalarea 24; 25 (Pascal, reparațiile auditului, lecțiile de fiecare minut) intră pe 27 decembrie.

Documentele din rădăcină (`MANDAT_*`, `AUDIT_*`, `JURNAL_*`, `COMPANY_*`, `M31.md`) sunt istorie. Nu descriu aplicația de azi. Jurnalul la zi e `laborator30h/STARE.md`.

## 3. Drumul unei decizii

| Pasul | Codul |
|---|---|
| Informația intră, cu ora la care s-a întâmplat și ora la care am aflat-o | `pariuai/oracol/` (`CONTRACT.md`), cititorii în `pariuai/oracol/cititori/` |
| Prețurile vii: Kraken și Binance, numai citire publică | `pariuai/curajos/flux.py`, `pariuai/curajos/flux_v2.py` |
| Creierul în straturi gândește în fiecare minut | `pariuai/straturi/viu.py` (ce se știe la clipa t), `pariuai/straturi/trecere.py`, `pariuai/straturi/VIU.md` |
| Creierul geometric caută forme în fiecare oră | `pariuai/geometrie/forme.py`, `pariuai/geometrie/invata.py`, `pariuai/geometrie/lucru.py` |
| Claude primește raportul și hotărăște | `pariuai/dirijor/stare.py`, `pariuai/dirijor/rol.py`, `pariuai/dirijor/trader.py`, `pariuai/dirijor/hotarari.py` |
| Lecțiile de fiecare minut: prezic, așteaptă, își dau notă, învață; drumul lor spre tranzacții de probă | `pariuai/lectii/`, `pariuai/curajos/cititori/lectii.py`, `cercetare/lectii/README.md`, `cercetare/lectii/protocol.json` |
| Elevul răspunde înaintea lui Claude, apoi învață din notele lui | `pariuai/dirijor/elev.py`, `pariuai/dirijor/bucla.py` |
| Jucătorii cer tranzacții | `pariuai/curajos/directie.py`, `pariuai/curajos/oracol.py`, `pariuai/curajos/claude.py` |
| Cât se pune și cu ce levier | `pariuai/curajos/convingere.py`, `pariuai/curajos/casier.py`, `pariuai/curajos/claude_limite.py` |
| Ordinele intră în bursa simulată | `pariuai/curajos/executant.py`, `pariuai/curajos/ordine.py`, `pariuai/plasa/bursa.py` |
| Banii: comision, finanțare, marjă, lichidare | `pariuai/curajos/cont.py`, `pariuai/plasa/conturi.py` |
| Ce rămâne scris și ce se vede | `pariuai/curajos/registru.py`, `pariuai/curajos/ecran.py`, `pariuai/static/ai/ai.js` |
| O versiune nouă se testează și se instalează | `run.py` |

## 4. Ce susținem: încearcă să dărâmi fiecare afirmație

| Nr. | Afirmația | Codul | Testul sau dovada |
|---|---|---|---|
| A1 | Niciun drum pornit implicit nu trimite ordine adevărate. | `pariuai/config.py`, `pariuai/broker.py`, `pariuai/curajos/ordine.py` | caută orice cerere semnată sau cu cheie |
| A2 | Contul curajos plătește tot: 2 puncte de bază la ordinul care așteaptă, 5 la cel imediat, finanțarea pe oră, adâncimea registrului și 250 ms întârziere. | `pariuai/curajos/ordine.py`, `pariuai/curajos/cont.py` | `tests/test_curajos.py`, `tests/test_audit_bani.py` |
| A3 | Formele geometrice nu folosesc nimic din viitor. | `pariuai/geometrie/forme.py`, `pariuai/geometrie/invata.py` | `tests/test_geometrie.py`: aceleași forme când istoricul se taie la întâmplare; `tests/test_audit_examene.py`: aceleași cazuri când seria se lungește |
| A4 | Examenul geometriei e curat: 12 trimestre la rând, rețeaua învață numai din ce a fost înainte, cu un gol de 10 zile, cât ține cea mai lungă intrare. | `pariuai/geometrie/lucru.py` (`mers`, `invata`, `incheie`) | `cercetare/geometrie/` |
| A5 | Elevul își spune părerea înainte să vadă nota lui Claude. | `pariuai/dirijor/bucla.py`, `pariuai/dirijor/elev.py` | `tests/test_dirijor_elev.py` |
| A6 | Creierele în straturi primesc pe viu aceleași intrări ca la învățat, cu abaterile scrise în `pariuai/straturi/VIU.md`. | `pariuai/straturi/viu.py`, `pariuai/straturi/paritate.py` | `tests/test_straturi_paritate.py` |
| A7 | La treptele 1–3 de îndrăzneală, contul nu ține în total peste 5 ori valoarea lui, iar o zi ca 10 octombrie 2025 nu îl lichidează. | `pariuai/curajos/convingere.py`, `pariuai/curajos/casier.py` | `tests/test_curajos_convingere.py`, `tests/test_curajos_casier.py` |
| A8 | Claude nu poate face nimic în afara listei închise de hotărâri, orice ar scrie într-o știre. | `pariuai/dirijor/punte.py` (pornit fără unelte și fără conectori), `pariuai/dirijor/hotarari.py`, `pariuai/curajos/claude_limite.py` | `tests/test_dirijor.py` |
| A9 | O pagină străină deschisă în același browser nu poate comanda aplicația. | `pariuai/paza_web.py`, `pariuai/web.py` | `tests/test_paza_web.py` |
| A10 | O versiune proastă nu rămâne instalată, nici dacă supraveghetorul repornește în proba de 10 minute. | `run.py` | `tests/test_supraveghetor_teste.py`, `tests/test_supraveghetor_date.py`, `tests/test_audit_examene.py` |
| A11 | Contul prudent: +15,9% pe an după costuri în 2025–2026, pe o perioadă deschisă o singură dată. | `pariuai/cont_ai/` | `cercetare/orchestrator/cont_ai/README.md`, `cercetare/orchestrator/judecator/cont_ai/README.md` |

## 5. Unde bănuim noi greșeli: începe de aici

1. **Câștig din noroc.** În proiect s-au încercat sute de reguli. Corecția pentru numărul de încercări se face în fiecare studiu, nu pe tot proiectul. Pragul de t 2, cu 12 rețete încercate înainte, ajunge? Vezi `pariuai/geometrie/lucru.py` și `pariuai/atelier/`.
2. **Cazuri care nu sunt independente.** Contractele cripto se mișcă împreună, iar o formă se ține până la 10 zile, deci rezultatele vecine se suprapun. Am măsurat-o la geometrie: pe bucăți de 10 zile, t scade numai de la 0,81 la 0,70. În schimb, aceeași rețetă aduce +0,18% de formă (t 1,6) pe 12 bucăți de 91 de zile și +0,08% (t 0,8) pe trimestre calendaristice: rezultatul depinde de locul în care se taie timpul (`cercetare/geometrie/README.md`). Aceeași probă lipsește la celelalte studii.
3. **Simulatorul prea darnic.** Primul audit a găsit cinci locuri (execuții de dinainte de activare, saltul peste stop, închiderea forțată, finanțarea la repornire, cererea fără semnal); sunt reparate și probate. Au mai rămas altele? Plasa a arătat bine în simulator și a pierdut pe viu, fiindcă simulatorul știa prețul prea devreme. Mai e undeva o greșeală de același fel? Uită-te la coada ordinelor, la stopuri, la golurile de preț de la deschiderea bursei americane și la contractele pe acțiuni în weekend: `pariuai/curajos/ordine.py`, `pariuai/curajos/executant.py`.
4. **Mărimea.** Kelly pornește de la un câștig așteptat pe care îl estimăm noi. Direcția ține zeci de poziții care se mișcă împreună. E riscul total prea mare pentru un semnal nedovedit? Vezi `pariuai/curajos/convingere.py` și `pariuai/curajos/directie.py`.
5. **Examenele elevului.** Treapta 2 cere aceeași parte cu Claude în 60% din cazuri și o legătură de 0,35. S-ar putea trece numai copiind mișcarea din ultimele 24 de ore? Treapta 3 cere 40 de tranzacții pe hârtie și un martor tras la sorți. Poate un elev fără nicio pricepere să treacă din noroc, și cât de des?
6. **Direcția, +136% pe an.** Cifra cuprinde și anii pe care s-au ales regulile. Cât rămâne numai pe 2025–2026 și ce presupune despre umplerea ordinelor? Vezi `cercetare/orchestrator/directia_mare/` și `cercetare/orchestrator/convingere/README.md`.
7. **Mai multe procese, aceleași fișiere.** Contul, straturile, dirijorul și geometria scriu JSON și SQLite și citesc unul de la altul. Ce se întâmplă la o repornire, la un fișier scris pe jumătate, la un ceas mutat?
8. **Ecranul.** Spune pagina „merge” când ceva s-a oprit sau când datele sunt vechi? Vezi `pariuai/curajos/ecran.py` și `pariuai/static/ai/ai.js`.

## 6. Ce știm deja

Nu le raporta ca descoperiri. Dacă ai o dovadă nouă despre ele, da.

- Ținta de 0,5–1% pe zi nu e dovedită de nimic din ce avem.
- Cifrele plasei pe iulie–septembrie 2026 sunt prea mari. Plasa e oprită.
- Cele mai multe creiere în straturi nu și-au trecut examenul și nu le ascultă nimeni.
- Geometria nu e dovedită și nu primește bani. Regula ei de până pe 26 decembrie, „trei examene la rând”, era slabă: în nopți vecine examenul vede aproape aceleași date. Acum cere trei examene la câte 30 de zile și cel puțin 200 de forme trimise la ora lor, pe plus, iar pragul examenului crește cu numărul rețetelor încercate.
- Contul prudent execută uneori la o cotație veche (constatarea 7 a primului audit). Regula lui e sigilată până la verdict, deci se repară în versiunea următoare.
- Lecțiile de fiecare minut bat datul cu banul, dar cu de vreo zece ori mai puțin decât costă o tranzacție: pe trecut, regula lor ar fi pierdut exact costurile. Nu au bani și nu îi primesc fără probă.
- Contul curajos are numai câteva zile. Rezultatul lui de până acum nu dovedește nimic, nici în bine, nici în rău.
- Toate testele durează 47–71 de minute pe calculator.
- `engine.py` și multe module din rădăcina `pariuai/` sunt vechi și numai analizează.

## 7. Ce nu se schimbă la audit

- Numai bani virtuali: fără chei, fără ordine adevărate, fără conturi demo la brokeri.
- Orice cont de test pornește de la 10.000 USD și nu se resetează. O viață nouă vine numai după ce contul s-a golit sau a fost lichidat.
- Pragurile examenelor nu se slăbesc. Protocoalele sigilate nu se schimbă după ce s-au văzut datele: `pariuai/plan_pv.py` (verdict pe 24 martie 2027), `pariuai/directia_lenta.py` cu `cercetare/lent/protocol.json`, `pariuai/plasa/`, `pariuai/straturi/hotarare/protocol_iulie.json`, `pariuai/straturi/hotarare/protocol_ceas.json`, `pariuai/straturi/hotarare/protocol_mici.json`. Poți spune că un protocol e greșit gândit; atunci propui unul nou, pentru date viitoare.
- Fără servicii plătite și fără instalări noi pe calculator.

## 8. Ce nu poți verifica de aici

Depozitul e public, de aceea nu cuprinde:

- dosarul `date/`: prețuri, registre, setări, jurnale, rețelele învățate pe calculator, chei;
- patru componente compilate ale arenei (`motor_avx2` și `motor_sse2`, pentru Windows și Linux);
- `lume_samanta.npz` (date de piață), `rezerve_burse.json` întreg și `tests/test_oracol_atentia.py` (adrese de portofele), două programe interne de probă.

Dacă o constatare depinde de ele, scrie „neverificabil din depozit”. Nu presupune.

## 9. Testele

Fiecare fișier din `tests/` e un program de sine stătător și se termină cu codul 0 când trece:

```
pip install -r requirements.txt
python tests/test_geometrie.py
```

Pe o clonă curată a depozitului, pe Linux cu Python 3.13, cele 49 de fișiere de teste ale zonelor principale (contul curajos, contul prudent, plasa, straturile, geometria, dirijorul, colectorul, supraveghetorul, interfața) au trecut toate pe 26 decembrie 2026. Celelalte se rulează pe Windows, la fiecare instalare. Dacă un test pică la tine, scrie întâi dacă îi lipsește ceva din secțiunea 8.

## 10. Cum scrii o constatare

Cel mult 20, de la cea mai gravă la cea mai mică. Fiecare cu:

- **Gravitatea:** critică (strică bani, cifre sau siguranța), importantă, mică.
- **Locul:** fișierul și linia.
- **Cazul:** ce intră, ce iese greșit și ce ar fi trebuit să iasă.
- **Dovada:** două-trei linii din cod sau rezultatul unui test rulat de tine.
- **Repararea:** cea mai mică schimbare care rezolvă și testul care ar fi prins greșeala.
- **Siguranța ta,** în procente, și ce te-ar face să renunți la constatare.

La început scrii ce fișiere ai deschis cu adevărat. Dacă o afirmație din secțiunea 4 rezistă, spui și asta. Fără sfaturi generale și fără constatări despre fișiere pe care nu le-ai citit.
