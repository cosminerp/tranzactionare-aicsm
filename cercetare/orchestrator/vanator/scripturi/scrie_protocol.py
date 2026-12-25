import json, hashlib, time
P = {
 "tema": "vanator (tranzacții foarte scurte)",
 "scris_la": time.strftime("%d.%m.%Y, %H:%M (ora mașinii)") + ", după ce am văzut numai formatul și numărul de rânduri din flux; nicio cifră de câștig calculată",
 "intrebare": "Când prețul de afară (Binance, indicele) sare, sau când un val împinge Kraken departe de el, putem lovi (sau aștepta) pe Kraken Futures cu câștig după comision și spread, la reacția noastră?",
 "de_ce_ar_exista_castigul": "Cine ține ordine pe o piață subțire și nu le mută la timp vinde ieftin / cumpără scump cât timp prețul de afară s-a dus deja. Cine plătește: formatorii înceți și ordinele Market mari (lichidări). Cine ne-o ia înainte: roboții cu server lângă bursă (vestea ajunge fizic de la Tokyo la Londra în ~110-120 ms).",
 "impartire": {
   "DEV": "fluxul de azi 06:16-12:00 (04:16-10:00 UTC); 1.10-22.11.2026 din executii; binance100 (16 piețe x 19 zile, 16.10-22.11); registrul întreg al celor 5 zile-piață (4 și 12.11)",
   "TEST": "o singură dată: toate orele de flux de după 12:00 (10:00 UTC) aduse de coordonator + 23.11-23.12.2026 din executii (și Binance la 100 ms pe acele zile, dacă sosește). Nu se deschide nimic din TEST înainte ca regula aleasă să fie scrisă aici."
 },
 "ceasuri": {
   "R": "reacția totală: de la clipa faptului la sursă (tranzacția Binance în Tokyo, sau motorul Kraken) până când ordinul nostru are efect în motorul Kraken",
   "in_flux": "orele sunt cele la care am văzut NOI mesajul. L_B = 240 ms (Binance), L_K = 28 ms (mediana întârzierii tranzacțiilor Kraken, măsurată). Declanșat de Binance la ora văzută t: ordinul lucrează pe registrul pe care îl vedem la t + R - L_B + L_K. Declanșat de Kraken (tranzacție, marcaj, registru): la t + R.",
   "in_istorie": "ore de bursă pe ambele părți: ordinul lucrează la t + R",
   "grila": [250, 500, 1000], "noi_azi": "declanșat de Binance: 240 + 250 = 490 ms (se judecă la 500). Declanșat de Kraken: 28 + 250 = 278 ms (se judecă la 278).",
   "curba": [0, 50, 100, 150, 250, 500, 1000, 2000, 5000, 30000, 60000], "server": "150 ms = ce ar avea un server în Londra (numai pentru întrebarea «la ce reacție ar trece»)"
 },
 "pret_corect": {
   "F": "Binance x exp(baza); baza = media exponențială a lui ln(mijlocul Kraken / Binance), o citire pe secundă, numai din trecut (se oprește cu 2 s înainte de acum)",
   "injumatatirea_bazei": "aleasă dintre 2, 5, 15, 30, 60 min după eroarea de calcul a mijlocului Kraken peste 10 s, NU după câștig",
   "F_marcaj": "la fel, cu marcajul Kraken în locul lui Binance (familia b și piețele fără Binance)"
 },
 "lovitura": {
   "ordin": "imediat, cu preț limită = cel mai bun preț văzut la hotărâre (nu alergăm după preț): dacă la sosire prețul e mai prost, ordinul nu se umple și ocazia e «ratată» (câștig 0, se numără)",
   "pret": "cel mai bun preț al registrului la clipa sosirii; plus 1 pb alunecare pe latură",
   "comision": "imediat 5 pb, în așteptare 2 pb, pe latură",
   "marime": "300 USD, dar cel mult mediana sumei unui ordin aflat la cel mai bun preț pe piața aceea (din maker_cant)",
   "una_odata": "o singură poziție pe piață; după închidere pauză 5 s; aceeași mișcare nu se numără de două ori"
 },
 "familii": {
   "A": "Binance a sărit, Kraken n-a urmat: |mișcarea Binance pe ultimele 1.000 ms| >= J0 și diferența rămasă până la prețul nostru, după toate costurile unei ieșiri imediate (10 pb + 2 pb alunecare + jumătate din spreadul obișnuit), >= m. A1: J0 5, m 0. A2: J0 10, m 5. A3: J0 10, m 15.",
   "B": "marcajul a sărit, registrul nu (acțiuni, mărfuri, piețe fără Binance): schimbarea marcajului față de cea dinainte (cel mult 2,5 s) >= J0 și diferența după costuri >= m, față de F_marcaj. B1: J0 5, m 0. B2: J0 10, m 5.",
   "C": "piața întreagă a sărit (în flux nu avem BTC/ETH: factorul = mediana mișcărilor Binance pe ultimele 2 s ale monedelor cele mai des tranzacționate; se trece pe BTC/ETH dacă sosesc), moneda mică n-a urmat: |beta x factor| >= J0 și (beta x factor - cât s-a mișcat Kraken) după costuri >= m. C1: J0 5, m 0. C2: J0 10, m 5.",
   "D": "val pe Kraken (tranzacții grăbite de aceeași parte, strânse la cel mult 1 s una de alta) care împinge prețul cu >= D0 pb dincolo de F, fără ca Binance / marcajul să se fi mișcat cu peste o treime: întoarcerea. D1: D0 20, m 0, imediat. D2: D0 40, m 5, imediat. D3: D0 20, intrare în așteptare la cel mai bun preț + 1 pas (cel mult F - 5 pb), valabilă 10 s."
 },
 "iesiri": {
   "timp": "imediat, după 10 s (A, B, C) sau 60 s (D)",
   "intoarcere": "imediat, când mijlocul Kraken a ajuns la F; cel mult 60 s (A, B, C) sau 300 s (D)",
   "asteptare": "ordin în așteptare la cel mai bun preț al părții opuse, mutat cel mult o dată pe secundă; umplut numai când o tranzacție trece strict prin el sau partea opusă ajunge la el; după 60 s (A, B, C) sau 300 s (D) ieșire imediată"
 },
 "variante": "A 3x3, B 2x3, C 2x3, D 2x3 + D3 cu ieșire în așteptare = 28, plus modelul M (o variantă). Total 29; fiecare la R = 250, 500, 1000 și la «noi azi».",
 "model_M": {
   "ce_calculeaza": "câștigul net așteptat și abaterea lui pentru fiecare ocazie larg definită (diferență rămasă >= 3 pb după jumătate de spread, din oricare familie)",
   "cum": "regresie logistică + liniară cu micșorare (numpy); intrări: diferența, mișcarea Binance pe 0,1/0,5/1/5 s, factorul, mișcarea marcajului, spreadul acum / obișnuit, cât a trecut de la ultima schimbare Kraken, valul din ultima secundă, abaterea pe minut",
   "verificare": "antrenat pe prima parte din DEV, calibrat pe a doua, judecat pe TEST; se lovește numai când netul calculat >= 2 pb"
 },
 "statistica": "eroarea se socotește pe grupuri de timp, nu pe ocazii: ferestre de 5 minute în flux, zile în istorie (o mișcare a pieței aprinde zeci de piețe deodată)",
 "alegere_pe_DEV": "la reacția «noi azi»: netul mediu pe ocazie (cu ratatele la 0) are t >= 3, cel puțin 2 din 3 ieșiri ale aceluiași semnal pe plus, și fluxul și istoria spun același lucru. Merg la TEST cel mult 2 reguli.",
 "trece_pe_TEST": ["net mediu > 0 cu t >= 2 pe grupuri de timp, la reacția «noi azi»", "rămâne pe plus fără cea mai bună piață și fără cele mai bune 5% grupuri de timp", "rămâne pe plus la +250 ms reacție", "cel puțin 5 USD pe zi la mărimea pe care o duce registrul", "siguranța calculată se potrivește: «când zice 65%, ies 65%», cu cel mult 7 puncte abatere"],
 "daca_nu_trece": "se spune la ce reacție ar trece, cât ar aduce și ce ne-ar trebui; nu se scrie niciun jucător",
 "capcane_urmarite": ["ceasuri diferite (văzut de noi / ora bursei)", "Q văzut după tranzacția care l-a produs", "piețe închise, suspendate sau fără date (N = 0), primele 60 s după o repornire", "aceeași mișcare numărată de mai multe ori", "piețele au fost alese azi, după volumul de azi", "dimineața de Crăciun e o zi liniștită: numărul de ocazii pe zi se ia din istorie", "Binance trimite tranzacțiile strânse la 100 ms (aggTrade)"],
 "adaugat_dupa": []
}
b = json.dumps(P, ensure_ascii=False, indent=1)
open("protocol.json", "w").write(b); h = hashlib.sha256(b.encode()).hexdigest()
open("protocol.sha256", "a").write(time.strftime("%Y-%m-%d %H:%M:%S ") + h + "  protocol.json\n"); print(h)
