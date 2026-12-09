# Cum tranzacționează marii traderi și ce a preluat Pariu AI de la ei

Principiul: nimic de aici nu este o regulă fixă în decizie. Fiecare metodă a marilor traderi devine o **trăsătură** (o informație) pe care AI-ul o primește. Expertul „Maeștrii traderi” învață singur, pe date nevăzute, **când** contează fiecare metodă și cât. Dacă o metodă nu mai funcționează (unele chiar nu funcționează în afara studiilor), ponderea ei scade automat.

## 1. Trend pe mai multe orizonturi — AQR (Moskowitz, Ooi, Pedersen)

- Ce au arătat: pe 58 de piețe futures, randamentul din ultimele 1–12 luni prezice randamentul următor; efectul se inversează parțial pe termen lung. Portofoliul a mers cel mai bine în piețele extreme.
- La noi: `tsm_24`, `tsm_72`, `tsm_168`, `tsm_720` = mișcarea pe 1, 3, 7 și 30 de zile, împărțită la volatilitate (o mișcare de 5% înseamnă altceva la BTC decât la Apple). Pe zile, în studiul de 15 ani: `dtsm60`, `dtsm250` (3 și 12 luni).
- Sursă: Journal of Financial Economics 2012; datele originale AQR.

## 2. Turtles (Richard Dennis, 1983)

- Ce făceau: intrare la ieșirea din canalul de 20 sau 55 de zile, poziție mărită după volatilitate (N = ATR pe 20 de zile), stop la 2N, adăugări la poziția câștigătoare, ambele direcții la fel de valide.
- La noi:
  - `brk20`, `brk55` (pe ore) și `dbrk20`, `dbrk55` (pe zile): +1 = a ieșit peste maxim, −1 = sub minim, 0 = înăuntru; `range_pos55` = unde e prețul în canal.
  - Mărimea după volatilitate și stopul după ATR existau deja în motorul de risc.
  - **Piramidare** (nou): o singură adăugare, doar la o poziție pe câștig cu stopul deja pe zero pierdere, doar dacă AI-ul încă susține direcția, cu riscul adăugării ≤ 1% din cont. Se poate opri din butonul „Adaug la câștigătoare”.

## 3. Paul Tudor Jones — media de 200 de zile și „nu medii pierderile”

- Ce spune: media mobilă de 200 de zile e reperul lui pentru tot; principiul de apărare e să ieși din ce scade sub ea. Și: nu adăuga niciodată la o poziție pe pierdere.
- La noi: `ema200_d` (pe ore) și `ma200` (pe zile) sunt în expertul Maeștrii; piramidarea e blocată prin cod la orice poziție pe pierdere sau neprotejată (test automat).

## 4. Momentum relativ — Jegadeesh-Titman; Liu, Tsyvinski, Wu (crypto)

- Ce au arătat: piețele care au crescut cel mai mult față de celelalte tind să continue; în crypto, factorii piață, mărime și momentum explică randamentele, cu momentum pe 1–2 săptămâni.
- Atenție: alte studii pe crypto nu găsesc momentum relativ profitabil, deci nu există consens. Tocmai de aceea e trăsătură învățată, nu regulă.
- La noi: `xs_mom_24`, `xs_mom_168` (locul fiecărei piețe între toate, pe 1 și 7 zile); pe zile `xs_d20`, `xs_d120`.

## 5. Volatilitate (Moreira și Muir)

- Ce au arătat: portofoliile care iau mai puțin risc când volatilitatea e mare au avut randamente ajustate la risc mai bune. Studii ulterioare arată că, aplicat în timp real, avantajul e mult mai mic.
- La noi: riscul pe poziție scade deja automat cu volatilitatea (stopul e mai larg, poziția mai mică); `vol_ratio` intră în Maeștrii ca AI-ul să învețe singur când volatilitatea ridicată înseamnă pericol și când oportunitate.

## 6. Stanley Druckenmiller — lichiditatea și Fed

- Ce spune: nu profiturile companiilor mișcă piața în ansamblu, ci banca centrală și lichiditatea.
- La noi, pe ore: `mac_vix` (frica), `mac_credit_ch` (cât de scump e creditul riscant, schimbarea pe 20 de zile), `mac_dolar_ch` (dolarul), `mac_y10_ch` (dobânda pe 10 ani). Folosim valoarea de **acum 2 zile**, sigur publicată (fără privit în viitor; test automat). Pe zile: dobânda Fed, curba randamentelor, inflația așteptată.

## 7. Carry / finanțarea pozițiilor (BIS, Schmeling-Schrimpf-Todorov)

- Ce au arătat: diferența dintre futures și spot în crypto poate ajunge la 60% pe an, iar un carry mare prezice prăbușiri de preț.
- La noi: `fund` și `fund_z` (rata de finanțare și cât de neobișnuită e față de ultima săptămână) sunt în expertul Maeștrii.

## 8. Renaissance (Jim Simons) — multe avantaje mici

- Ce se știe: au avut dreptate în doar ~50,75% din tranzacții, dar pe milioane de tranzacții. Lecția: nu o predicție genială, ci multe semnale mici, costuri mici, disciplină și diversificare.
- La noi: 8 voci care se ponderează singure, sute de piețe analizate în paralel, filtrul „câștigul așteptat trebuie să acopere de 2 ori costurile”, test pe date nevăzute cu costuri duble și corecția pentru noroc (Deflated Sharpe).

## Ce NU am preluat, și de ce

- **Adăugarea la pierderi** (medierea în jos): exact ce interzic Paul Tudor Jones și Turtles. Blocată prin cod.
- **Levierul foarte mare** (Renaissance ~12x): la noi levierul îl alegi tu din butoane, iar riscul real e plafonat la 1% pe tranzacție, 3% pe zi și 10% total.
- **Deciziile „din instinct”** ale traderilor discreționari (Soros, Livermore citind banda): nu se pot măsura. Partea măsurabilă (reacția la știri, reflexivitatea pieței) e acoperită de expertul de știri și de memoria evenimentelor.

## Unde se vede în aplicație

- Panoul „Creierul”: vocea **Maeștrii traderi**, cu ponderea ei pe regimul curent, rezultatele pe date nevăzute și cu costuri duble.
- Pâlnia deciziei: „N adăugări la câștigătoare”.
- Setări: „Adaug la câștigătoare” (pornit implicit).
