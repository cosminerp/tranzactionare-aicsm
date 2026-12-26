# Răspuns la auditul reviziei cbd641a (27 decembrie 2026)

Auditul (`Audit_Pascal_cbd641a.md`) și probele lui (`probe/`) sunt neschimbate. Probele au fost rulate pe codul nostru înainte de orice reparație: 19 din 20 de constatări s-au reprodus; a doua era deja reparată. După reparație, fiecare caz a devenit o probă de regresie care pică pe codul vechi: `tests/test_audit_bani.py` și `tests/test_audit_examene.py`. Probele auditului afirmă purtarea veche, deci acum unele se opresc.

| Nr. | Ce era | Ce s-a făcut |
|---|---|---|
| 1 | Din A în B, amândouă ocupau aceiași bani: 5,99 × contul | Ce s-a cerut și nu s-a umplut ocupă loc din plafon; o mărire ia numai cât e liber acum și crește pe măsură ce se vinde ce iese. În orice ordine a execuțiilor, cel mult 5 × |
| 2 | Ieșirea începută se pierdea la repornire | Reparat înainte de audit; acum e probat la oprire înainte de prima execuție, după una parțială și după ultima |
| 3 | O cumpărare fără semnal pornea la redeschiderea pieței | Cererea se retrage când semnalul dispare, și cu piața oprită. Cu semnal valabil, după un salt de preț se cumpără cel mult banii ceruți. Textul spune ce e în registru |
| 4 | O tranzacție de dinainte de activare umplea ordinul | Se compară ora de la bursă, și pentru registru; nu se scurtează nici rândul din față. La egalitate nu se umple |
| 5 | Rezerva la prăbușire socotea 5% marjă și la monedele mici | Se folosește tabelul de marjă al contului, pe prețurile de după șoc, cu comisionul de închidere, plus condiția ca viața contului să nu se încheie |
| 6 | Pierderea unei lichidări lipsea din seria care reglează riscul | Reperul zilei trece peste viața nouă; netul se ia peste toate viețile |
| 7 | Contul prudent execută la o cotație veche într-un gol de date | **Nereparat, scris aici.** Contul prudent are regula și execuția sigilate până la verdict. Se corectează în versiunea următoare a protocolului, iar cifra lui se citește cu această rezervă |
| 8 | La repornire se pierdea finanțarea | Rata necunoscută nu mai e zero: intervalul rămâne de plătit până vine prima rată |
| 9 | Închiderea forțată lua de două ori aceleași cereri | Aceeași evidență a cantității luate pentru toate execuțiile |
| 10 | O oră în plus la capătul seriei schimba formele din primele zile | Vechimea de 60 de zile se judecă la ora fiecărei forme, la fel la învățat și pe viu |
| 11 | Ieșire la stop deși prețul a sărit peste el; fără finanțare | Se iese la cel mai prost preț al orei în care a sărit; finanțarea intră în rezultat, pe sens și pe durată |
| 12 | Examenul de 12 trimestre trecea cu unul singur | Cere toate cele 12; unul incomplet nu trece și nu se numără |
| 13 | Formele recuperate după o pauză se numărau ca alegeri pe viu | Se numără numai cele trimise la ora lor, după aceleași filtre ca la emitere |
| 14, 15 | O cotație viitoare în costul de ieri; rezultate din ianuarie în selecția încheiată în decembrie | **Studii sigilate, nu se rescriu.** Cifrele lor (+15,9% pe an, treptele de îndrăzneală) se citesc ca optimiste. Un studiu nou va folosi numai trecutul |
| 16 | Două îndreptări opuse ale barelor treceau neobservate | Fiecare bară și fiecare piață intră în semnătură cu numărul ei |
| 17 | Repornit în proba de 10 minute, supraveghetorul lua drept bună tocmai versiunea la probă | Versiunea dovedită rămâne reper până se încheie proba, iar copia ei nu se șterge. Modelele livrate cu codul intră în amprentă și în copie |
| 18 | Elevul trecea înainte să se încheie comparația | Numai perechi încheiate de amândoi; finanțarea fiecăruia pe sensul lui; în plus, trebuie să bată martorul cu un t de cel puțin 1,3 |
| 19 | t-ul pe zile lua repetarea drept dovadă | Bucăți de zece zile, toate piețele la un loc, și un prag care crește cu numărul rețetelor încercate (acum peste 2,8) |
| 20 | O scriere refuzată tăcea; ecranul rămânea verde fără oră sau cu ora din viitor | De la a doua refuzare la rând se scrie eroarea; ecranul cere o oră care există, nu e din viitor și înaintează |

## Ce înseamnă pentru cifre

- Simulatorul e mai aspru de acum. Rezultatele de dinainte nu se compară direct cu cele de după.
- Nota geometriei (8,5; t 1,41 pe zile) se dă din nou, cu pragul nou; ne așteptăm să scadă. Geometria nu avea bani.
- Nu pretindem că aplicația câștigă mai mult după aceste reparații. Ele scot câștiguri care nu existau și riscuri care nu se vedeau.

## Cele trei ipoteze de la sfârșit

Rămân în rezervă. Fiecare cere 180 de zile și două conturi separate; prima (mai puține mutări mici ale Direcției) e cea mai ieftină de încercat.

## Mandatul primit odată cu auditul

Mandatul cere ca lecțiile să ajungă singure la tranzacții. Drumul există acum: `cercetare/lectii/README.md` și `cercetare/lectii/protocol.json`.
