import json, hashlib, datetime, figuri as F
sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
p = {
 "scris_la": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
 "ce_s_a_vazut_inainte": "Numai câte detectări dă fiecare figură pe zilnic (fără niciun randament). Parametrii n-au fost schimbați după numărare.",
 "ipoteza": "După confirmarea figurii, prețul merge în sensul din manual destul cât să rămână câștig după costuri și mai mult decât la intrări la întâmplare potrivite.",
 "figuri_si_sens": {k: v[0] for k, v in F.TIPURI.items()},
 "definitie": "Codul din figuri.py (amprenta mai jos), un singur set de parametri pe figură, același pe zilnic și pe orar; mărimi în ATR(14) simplu.",
 "parametri": F.P, "pivot": {"K": F.K, "regula": "minim/maxim pe 3 bare de fiecare parte, folosit abia după bara j+3"},
 "amprente": {f: sha(f) for f in ("figuri.py", "date_fig.py")},
 "piete": "Binance spot USDT, inclusiv delistate; fără stabile, fiat, aur, tokenuri cu levier, acțiuni tokenizate (xxxB din iunie 2026). Segment nou la gol de date sau salt de deschidere peste +50%/-50% (schimbare de unitate). Eligibil: 120 zile (orar 720 ore) de istoric și volum median pe 30 de zile de cel puțin 1 mil. USD pe zi, la data deciziei.",
 "intrare_iesire": "Intrare la deschiderea barei de după confirmare; ieșire la închiderea barei a H-a de la intrare. Fără stop. Piață oprită înainte: ieșire la ultima închidere. Cazurile fără ieșire până la capătul datelor se elimină. Aceeași figură pe aceeași piață: fără suprapuneri.",
 "variante": {"zilnic_5z (principal)": 16, "zilnic_10z": 16, "orar_24h (secundar)": 16, "total": 48},
 "cost": "Pe latură 8 pb + jumătate de spread (5 pb total primele 5 piețe după volumul median la data deciziei, 20 pb restul); LONG plătește în plus 10% pe an; SHORT finanțare 0. Brutul se raportează mereu.",
 "t": "Media netă pe caz împărțită la eroarea grupată pe săptămâna intrării, plus Newey-West între săptămâni (lag 1 la 5 zile și orar, 2 la 10 zile); se ia eroarea mai mare dintre cu și fără lag.",
 "martor": "1000 de repetări: toate cazurile dintr-o săptămână se mută împreună cu același număr de zile, la întâmplare, între 10 și 60 (orar 2-30) înainte sau înapoi, pe aceeași piață, cu același sens, durată și cost. Păstrează dependența dintre piețe. Mutările căzute pe bare neeligibile se scot din repetarea aceea. p = (1 + martori cel puțin la fel de buni)/(1001).",
 "perioade": ["până în 2020", "2021-2023", "din 2024"],
 "trece": "net > 0 ȘI (t >= 3 SAU p Holm unilateral pe 48 < 0,05) ȘI mai bun decât 95% dintre martori ȘI net pozitiv în cel puțin 2 din 3 perioade, inclusiv ultima (orar are doar 2 perioade: amândouă).",
 "descriptiv_fara_verdict": ["W/M intrate la al doilea minim/maxim, cum le vede ochiul după fapt (privit în viitor, imposibil de făcut)", "procentul nimerit al martorilor lângă al figurii", "proba hamului: evenimente la întâmplare și evenimente cu avantaj plantat"],
 "samanta": 20261224}
json.dump(p, open("protocol.json", "x"), ensure_ascii=False, indent=1)
