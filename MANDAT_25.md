# Mandatul 25 — unde dispare câștigul unei idei bune și continuarea după 6 ore

Exclusiv simulare. Fără ordine reale, fără schimbarea expunerii, levierului, protecțiilor sau istoricului contului. Laboratorul M15
(10–100 de exerciții) rămâne neschimbat; brațele economice noi sunt paralele și pot sta în numerar.
Bază: 5dc6864 (patch-ul pachetului) integrată peste c7d7291 (HEAD-ul de pe stație, „merge bine” 14.12 15:58 UTC), pe ramura `m25`.
Pachet: sume SHA256 verificate; `M25.patch` aplicat cu `--3way` (un conflict în eticheta cardului AI, rezolvat: „direcție calculată
corect la 6h”, termenul cerut de proprietar).

## 1. Reproduceri (pachetul, independent)

| Probă | Înainte | După | Identic cu pachetul |
|---|---|---|---|
| `proba25.py` (360 de termene sintetice) | 25 zile, 200 poziții (pagina de 100 era singura sursă) | 90 zile, 720 poziții | da |
| `durata25.py` (287 cazuri M22) | 6 h +185,18 · 24 h +3.818,56 · fără top 5 zile −931,69 / −354,21 USD | — | da (JSON identic) |
| `motor25.py` | 6 h +260,16 · 24 h +4.828,31 · adaptiv +4.406,36 · aleator +4.409,43 · adaptiv − 24 h = −421,95 · adaptiv − aleator = −3,07 | — | da; rezultat negativ păstrat, pragul ±10 pb nereglat |

## 2. Blocajele reparate

| # | Constatare | Corecție | Test |
|---|---|---|---|
| 1 | Contor imposibil (plafon 200) | seria de evaluare separată de pagina de 100 (patch); ferestre pe zile UTC încheiate; **progres cumulativ de la începutul cohortei** separat; **termenele ratate listate cu motiv** (și după repornire); zero economic numai pentru abținere explicită; ritmul: 620/720 = 86,1%, fără tranzacții forțate | `test_m25`, `test_m25_probe` |
| 2 | Validare incompletă | **furnizorul real `probe_perechi_90z`**: `cost_150` din scenarii (bid/ask, taxe, alunecare ×1,5, finanțarea neschimbată), `risc_comparabil` (volatilitate ex ante pe 24 h a activului ales vs mediana universului eligibil, ≥ 90% din termene în [0,67; 1,5]), `registru_reconciliat` (360 de termene, niciunul ratat, amprente, sume zilnice = total, martor complet). Nicio valoare constantă; Holm pe comparații aliniate și fără primele 5 zile (patch) intră în verdict | `test_m25_probe` (fiecare dovadă cade la datele nefavorabile) |
| 3 | Direcția tuturor piețelor ≠ rezultatul pozițiilor | predicțiile pe 6 h pe 168 de ore (patch), cu ore acoperite, cazuri plate și lipsuri; **tabel separat numai pentru intrările M15**: sensul efectiv, netul la +6 h, +24 h (estimare pe închiderea orară, sursa marcată, fără finanțare) și la ieșirea efectivă (registru). Câmpul panoului redenumit `directie_calculata` (nu mai e suprascris de raportul U2) | `test_m25` |
| 4 | Învățare întârziată | **coadă persistentă** `brain_invatate`: fiecare predicție originală o singură dată, în ordine cronologică, inclusiv evaluată după una mai nouă; bara se învață întreagă (o actualizare per bară); repornire fără reînvățare; duplicatele separate pe orizont; migrarea marchează ID-urile ≤ pragul vechi | `test_m25_invatare` (ordine inversă = reluarea cronologică) |
| 5 | Contabilitatea pe loturi | episoadele cu adăugări/reduceri analizate separat din execuții reale (patch); **acoperirea efectivă** în panou, **un exemplu anonimizat pe fiecare cauză**, finanțarea obligatorie neînregistrată marcată (nu zero), abaterea registru–numerar (−1,054675 USD) arătată la nivel de cont, hedge separat; spreadul nu se scade de două ori | `test_m25` |
| 6 | Compensare fără dovezi | economia se recunoaște numai cu **același identificator de cotație** (tabel nou `executii_cotatie`: ora de pe bursă + bid/ask la fiecare execuție), **lotul din specificația contractului** (`date/m24/specificatii.json`), **E_net recalculat** (fără +1 artificial), **risc cunoscut**, stop și **durată cumulate pe lanț**; perechile cu execuții lipsă se reîncearcă fără dubluri; **comisionul numai al celor două execuții** | `test_m24_rest.TestCompensare` |
| 7 | Ora informației | instantaneul +6 h aliniat la **prima cotație executabilă de după intrare + 6 h** (nu ora rulării); **finanțarea reală** a orelor (intrare, +6 h] (nu ¼ din 24 h; lipsă → neevaluat); fără completarea cotațiilor lipsă; **beta = 0 respectat**, beta lipsă rămâne lipsă | suita M21/M22 |

Convenții încă incerte, etichetate: rândul `funding` cu ora T vs decontarea la T+1 h (M24 §7); știrile nu au ora recepției în registrul M21.

## 3. Motorul de continuare (`pariuai/continuare_m25.py`)

Paralel cu M22, pe intrările înghețate ale registrului M21 (predicții economice 24 h, un buget: 1.000 USD/intrare).
- **Intrare** (`evaluare_intrare`): probabilitatea de profit net, câștig/pierdere condiționate, pierderea extremă (5%), din etichete nete mature.
- **Continuare** (`decizie_continuare`, funcție distinctă): la prima cotație după +6 h, numai cu date deja primite (latent, ultimele 2 h, retragere, minim, relativ la BTC, piața, volatilitate, spread, lichiditate, cost rămas); partea pozitivă și cea negativă modelate separat; banda ±10 pb fixată dinainte; acțiuni închide / jumătate / tot.
- **Stop comun prioritar** (1,5 × volatilitatea orară × √24), identic în toate brațele; fără adăugări, fără relaxare.
- **Brațe**: 6 h fix, 24 h fix, jumătate, durată aleatoare pe zi și sens (martor exact), adaptiv; USD-ore, capital eliberat, cost +50%, fără top 5 zile, pierdere extremă.
- **Antrenare** la fiecare termen de 6 h numai pe rezultate mature; decizia scrisă înainte de rezultat (manifest: trăsături, model, versiune, ora); generațiile fără autoritate; comparația pe generație: dolari adăugați față de 24 h fix și față de aleator.
- Test: `test_m25_continuare` (decizii la +6 h, fără retroactiv, încălzire 60, finanțare lipsă ≠ 0, jumătate = media, stop, repornire).

## 4. Pe stație

Vezi `MANDAT_25_manifest.json` (SHA testat, SHA instalat, observat). Reîntoarcere: supraveghetorul revine automat la versiunea bună anterioară; manual `git revert` pe commiturile M25; tabelele noi (`brain_invatate`, `executii_cotatie`) și fișierele din `date/m25/` sunt doar adăugate.

Rezultat: commitul `36971fe` a trecut suita completă locală (252/252) și pe stație; supraveghetorul l-a instalat la 19:20 UTC (14.12, cod `d1454ad47408`) și l-a declarat „merge bine” la 19:30 UTC. `date/m25/stare_m25.json` se scrie la 5 minute (19:37 UTC: 0 rezultate, cohortă M21 nouă după schimbarea emitentului). Verdictul economic: nedovedit. Constatările din Mandatul 26 §1 asupra acestui motor (decizie scrisă târziu evaluată la +6 h, stop numai după ora 6, etichete fără finanțare permanentizate) sunt reparate în `m25-continuare-2` (vezi MANDAT_26.md); v1 rămâne în bază ca istoric.
