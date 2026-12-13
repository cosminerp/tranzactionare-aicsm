# Mandatul 19 — selecția fără avantaj și sursele rezultatului

Totul rulează numai în simulare. Limitele, levierul, cheile și capitalul inițial au rămas neatinse.

## Versiuni

- Pe GitHub se află `20a4b73` (cea auditată).
- Commiturile M18 și M19 există local și pe stație, dar **nu au fost urcate pe GitHub**. Trimiterea a fost oprită de o
  verificare automată de siguranță, pentru că commitul M18 conține coeficienții modelului de amplitudine, derivați din date Kraken.
- Versiunea procesului apare acum în pagină, în secțiunea M18: hash-ul supraveghetorului și ultima bară procesată.

## Probele pachetului, reproduse

- `neutru.py` cu argumentul 0, înainte: **12 LONG / 0 SHORT**, nominal 154,54, net −0,30908. Identic cu pachetul.
- `neutru.py` cu argumentul 1, înainte: 10 LONG, net −0,20.
- După remediere, cu argumentul 0: **6 LONG / 6 SHORT**. Costul exercițiilor rămâne același, pentru că e costul laboratorului.
  Contul economic (M17 `economic`) face 0 ordine și are 0 cost.
- `experiment.py`: rezultatele sunt identice cu `rezultate.json`. Singura modificare a fost în copia de rulare: indexul de timp
  trece în nanosecunde, pentru că pandas 3 îl citește altfel decât pandas 2.
- `audit19.py` (testul sintetic): OK. Aceleași valori se obțin și din modulul proiectului `audit_m19.py`.

## Ce s-a schimbat

- `portofoliu_m15.alege_sens`:
  - dacă |E_long − E_short| < 0,5 pb după rotunjire, cazul e etichetat **neutru**, nu mai devine LONG implicit;
  - o estimare lipsă exclude candidatul și nu mai e tratată ca zero.
- **Exercițiile neutre** își primesc sensul astfel încât să echilibreze expunerea direcțională a grupului de risc.
  La echilibru, sensul vine din paritatea unui hash (bară, simbol). Regula e reproductibilă și nu depinde de ordinea alfabetică.
  Aceeași regulă se aplică în `politici_m17.candidati`.
- Tabela **`m19_decizii`** păstrează, pentru fiecare candidat al fiecărei bare (inclusiv cei refuzați):
  - ambele estimări, înainte și după rotunjire;
  - eticheta, sensul și grupul de risc;
  - dacă a fost ales și tipul (avantaj, impus sau explorare).
- `audit_m19.surse`, pe aceleași decizii executate:
  - A (sensul ales), M (moneda pe aceeași piață și oră) și contribuția sensului, A − M;
  - ferestrele în care niciun sens nu era profitabil și cele în care doar sensul opus era profitabil;
  - excluderile, numărate pe motive;
  - întârzierea intrării față de bară;
  - frecvența egalităților la decizie.

  Toate apar în `/api/m18` și în pagină.

## Ce s-a măsurat pe copia stației (13.12 10:46)

- 154 de intrări executate ale profilului M15. **Doar 6 au intrat în primele 60 s după bară**: mediana întârzierii e de 24 min,
  iar p90 de 50 min. Pe regula strictă a mandatului, verdictul rămâne deschis.
- Informativ, pentru intrări până la 60 min după bară: 73 de episoade, în 6 bare ale unei singure zile.
  - Sensul ales: −14,3 pb. Moneda: −24,2 pb. **Contribuția sensului: +9,9 pb.**
  - 20 de ferestre n-ar fi fost profitabile în niciun sens, iar în 26 era profitabil doar sensul opus.
  - Concluzia: sensul a adus ceva peste monedă, dar mult mai puțin decât costul. E o singură zi, deci nu e un verdict.
- Frecvența istorică a egalităților e **necunoscută**, pentru că scorurile ambelor sensuri nu erau păstrate. Se măsoară de acum,
  prospectiv, în `m19_decizii`.

## Variantele comparate pe aceeași grilă (portofoliile paralele, același buget de risc)

1. Versiunea veche înghețată (`m16_inghetat`).
2. Doar execuția diferenței (`m18`, față de `corectat`).
3. Selecția economică (`economic`, cu abținere).
4. Informația despre eveniment (`stiri`).

Martorii sunt numerarul, sensul aleator și volatilitatea simplă. Verdictul se dă pe capitalul la lichidare, cu Holm și cu stres
la costuri +50%. Rezultatul e „fără verdict” până la 7 zile complete comune.

## Ce nu s-a făcut încă

- Studiul întârzierii dintre o surpriză publică și reacția piețelor legate, cu martori fără eveniment și decalați: neînceput.
- Analiza știrilor din interiorul barei, la prima cotație executabilă: neîncepută.
- Segmentarea după regim: neimplementată.
