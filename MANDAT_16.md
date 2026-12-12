# Mandatul 16 — alocare diferențiată și reevaluarea continuă a pozițiilor (12.12.2026)

Integrat cu Mandatul 15: un singur coordonator (`portofoliu_m15`), un singur registru de execuții (`PaperBroker` + `jurnal_contabil`),
o singură gestiune a riscului. Numai simulare (`profil_m15`); în modul real mecanismul nu face nimic, iar `LiveBroker.reduce`
ridică eroare (reducerea parțială există doar în adaptorul de simulare).

## §1 Comportamentele reproduse, reparate

* A. Eticheta `[învățare]` nu mai scoate poziția din ieșirea la semnalul opus (în profilul nou). Scenariul inițial de 6 h al
  învățării continuă în paralel în oglinzile D_6h ale comparației (comparatie_m11).
* B. Mărirea verifică portofoliul DUPĂ execuție: `Engine._max_adaugare` = (levier × capital − expunerea brută la prețurile de
  acum) / (preț × (1 + levier × cost)), costul ordinului inclus în capitalul proiectat. Același plafon și pe calea veche de
  piramidare. Dacă piața însăși a împins expunerea peste plafon: majorările se blochează și cea mai mare poziție se reduce.
  În scenariul celor 11 poziții, adăugarea s-a micșorat la 1,54 u (nu 10), brutul 19.666 ≤ plafonul 19.763 USD.

## §2–§5 Reevaluarea (`reevaluare_m16.py`, `Engine._reevalueaza`)

* La fiecare bară, știre și ieșire: pentru FIECARE poziție deschisă, P(a, s) pe scenariile pieței pe orizont (randamentele
  istorice pe blocuri ne-suprapuse, rescalate la volatilitatea de acum, centrate pe deriva din E_net-ul curent al laturii),
  U = medie − λ·CVaR5% − κ·eroarea standard, ΔU față de PĂSTREAZĂ; costurile deja plătite nu se scad din nou.
* Coeficienți fixați în versiunea `reevaluare-m16-1`: λ = 0,10, κ = 1, prag de mărire 0,50 USD (limita inferioară a ΔU),
  reducere sub −5 pb continuare așteptată, închidere discreționară sub −20 pb chiar și la limita superioară. Ipoteze inițiale.
* MĂREȘTE numai: dovadă nouă (altă bară / știre decât la mărirea anterioară), poziție protejată net, fără pierdere curentă (nicio
  mărire de recuperare), protecția netă păstrată și pe prețul mediu NOU (pasul se micșorează), plafonul după execuție.
* REDU / ÎNCHIDE prin `planifica_pozitie(poziție, cantitate_țintă, versiune, motiv)`: ținta absolută, diferența executată,
  versiunea depășită respinsă, intenția duplicată refuzată, fără trecere prin zero.
* Stopul, stopul global și invalidarea puternică rămân pe calea rapidă, cu prioritate.

## §3 Alocarea inițială

`aloca_risc` (12 USD cu ponderi 3 / 2 / 1 → 250 / 125 / 50 USD) și `pondere_din_date` (avantaj net pe unitatea de risc de coadă,
redus de incertitudine; zero sub cost). Coordonatorul M15 dă deja surplusul de risc proporțional cu E_net.

## §7 Contabilitatea reducerii parțiale

`PaperBroker.reduce`: finanțarea cantității vechi până acum, brutul realizat pe partea închisă și comisionul de ieșire în registru
cu același trade_id, faza `reducere` în `executii`, identitatea poziției păstrată, riscul restului recalculat. Registrul =
numerarul după reducere (abatere 0,00). O reducere nu eliberează un loc din 100.

## §8 Învățarea din ajustări

Fiecare reevaluare (și PĂSTREAZĂ) e un episod (`m16_episoade`). După închidere, `masoara_efecte` compară fiecare ajustare cu aceeași
poziție lăsată în pace până la aceeași ieșire (−8 / +7 USD în probele din mandat), separat de verdictul tranzacției. Rulează din
pasul periodic, după reanaliza M15.

## Ce NU e făcut (onest)

* Propagarea știrilor la active legate (concurent, furnizor) și lead-lag-ul curățat de factori comuni (§6).
* Portofoliile paralele complete „alocare egală” și „dinamic fără știri” (există: politica veche — contul V — și comparația
  pereche „fără intervenție” pe fiecare tranzacție).
* Calibrarea λ, κ și a pragurilor pe date istorice pe regimuri; căutarea exhaustivă pe portofolii mici; schimburile A→B.
* Distribuția retragerilor normale învățată pe trasee istorice similare (acum: scenariile pieței pe orizont).
