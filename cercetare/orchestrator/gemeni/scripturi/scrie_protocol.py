import json, hashlib, time
P = {
 "tema": "GEMENI: două contracte pe același lucru, depărtate unul de altul (Kraken Futures, perpetue PF_)",
 "scris_utc": time.strftime('%d.%m.%Y %H:%M', time.gmtime()),
 "intrebarea": "Cât câștigă, după costuri și finanțare, un cont de 10.000 USD cu levier până la 10× care vinde geamănul scump și cumpără geamănul ieftin; cât de sigur, cât de des, cât duce lichiditatea.",
 "ce_stiam_dinainte": [
  "Studiul TRADIȚIONAL: același aur pe două perpetue, după finanțare (C4): +13,4% pe an, t 1,97, tot din GLDX; fără GLDX −1,1%. Finanțarea medie LONG în 2026: XAU ~16% pe an, XAUT ~8%, PAXG ~9%.",
  "Două burse, Kraken–OKX, diferențe de preț la oră: −37 pb pe tranzacție, pe exact aceleași luni ca TEST. Deci pentru familia 9 TESTUL NU e orb.",
  "SOXL + SOXS vândute împreună: +35,7% pe 12 luni (laborator). E altă sursă (uzura fondurilor cu levier), nu depărtarea dintre gemeni.",
  "Aliniere, fără randamente: fișierul _minut e o fotografie reînnoită la 5 minute; ora scrisă e începutul minutului în care s-a făcut poza; cele două picioare sunt fotografiate la 10–40 s unul de altul. EWY a plătit un dividend de 11,5% pe 15.12.2026.",
  "Nu am văzut niciun câștig al vreunei reguli de mai jos, pe nicio pereche."
 ],
 "de_ce_ar_exista_castigul": "Doi clienți grăbiți lovesc două registre diferite ale aceluiași lucru; fiecare registru se îndreaptă singur, dar nu în aceeași clipă. Cine vinde scumpul și cumpără ieftinul e plătit de cel grăbit. De ce ar putea lipsi: aceiași formatori de piață țin toate cele patru contracte de aur legate de același indice, iar patru laturi costă 20 pb plus spreadurile.",
 "familii": {
  "1_aur": {"fel": "geamăn", "perechi": [["PF_XAUUSD", "PF_XAUTUSD"], ["PF_XAUUSD", "PF_PAXGUSD"], ["PF_XAUTUSD", "PF_PAXGUSD"]], "beta": 1, "nota": "toate trei: o uncie de aur"},
  "2_aur_fond": {"fel": "geamăn", "perechi": [["PF_GLDXUSD", "PF_XAUUSD"]], "beta": 1, "nota": "fondul ține aur; comisionul de 0,40% pe an scade rația cu 0,1 pb pe zi. Înainte de 5.08.2026 se folosește XAUT în locul lui XAU."},
  "3_nasdaq": {"fel": "geamăn", "perechi": [["PF_US100USD", "PF_QQQXUSD"]], "beta": 1},
  "4_sox": {"fel": "geamăn în oglindă", "perechi": [["PF_SOXLUSD", "PF_SOXSUSD"]], "beta": -1, "nota": "depărtarea = SOXL/SOXL la ultima închidere a bursei + SOXS/SOXS la ultima închidere − 2, adunată de la o zi la alta; se vând amândouă când suma e mare, se cumpără amândouă când e mică. La fiecare închidere a bursei SUA picioarele se aduc la valori egale (cost numărat)."},
  "5_coreea": {"fel": "văr", "perechi": [["PF_EWYUSD", "coș PF_SAMSUNGUSD + PF_SKHYUSD"]], "beta": "regresie pe randamente orare, ultimele 20 de zile (minimum 10), înnoită zilnic la 00:00 UTC", "nota": "EWY e listat din 15.10.2026: DEV = 15.10–14.11, TEST = 15.11–23.12"},
  "6_petrol": {"fel": "văr", "perechi": [["PF_WTIOILUSD", "PF_BRENTOILUSD"]], "beta": 1},
  "7_mstr": {"fel": "văr", "perechi": [["PF_MSTRXUSD", "PF_XBTUSD"]], "beta": "regresie, ca la 5"},
  "8_coin": {"fel": "văr", "perechi": [["PF_COINXUSD", "PF_XBTUSD"]], "beta": "regresie, ca la 5"},
  "9_doua_burse": {"fel": "geamăn pe altă bursă", "perechi": "contractele comune Kraken–OKX Europe cu volum median peste 100.000 USD pe zi pe amândouă și spread sub 20 pb", "beta": 1, "nota": "numai orar; piciorul OKX nu se poate ține în contul de azi, deci e numai măsurătoare"}
 },
 "familii_alese_dupa": "ce SUNT, din lista coordonatorului; nicio pereche nu se adaugă sau scoate după rezultat",
 "regula_unica": {
  "depărtarea": "x = ln(preț A) − beta·ln(preț B); m = mediana lui x pe ultimele W ore; sigma = 1,4826 × abaterea absolută mediană pe aceleași W ore; numai date dinainte de clipa deciziei",
  "pretul_semnalului": "marcajul la minut (luat în aceeași clipă la amândouă); unde nu există, cotația la 5 minute; unde nu există, bara orară cu volum pe amândouă",
  "finantarea_asteptata": "F = media ratelor orare din ultimele 24 h, pe fiecare picior, în sensul poziției, × W ore",
  "intrare": "când |x − m| >= k·sigma ȘI |x − m| + F − costul celor patru laturi >= 5 pb. Se vinde piciorul scump și se cumpără cel ieftin, aceeași valoare (× beta).",
  "iesire": "când (x − m) în sensul poziției + F <= 0, adică nu mai e nimic de așteptat. m merge cu timpul, deci poziția se închide singură cel târziu când depărtarea a devenit obișnuită.",
  "stop": "pierdere pe pereche de max(150 pb, 3 × câștigul așteptat la intrare) din valoarea unui picior; după stop, aceeași pereche se odihnește W ore",
  "paza_de_structura": "peste 500 pb depărtare nu se intră (dividend, împărțire, contract oprit)",
  "o_singura_pozitie": "cel mult una pe pereche; decizie la fiecare fotografie de 5 minute (orar unde datele sunt orare)"
 },
 "variante": {"W_ore": [12, 48, 168], "k": [2, 4], "total": 6},
 "executie_si_cost": {
  "imediat": "cumpăr la ask, vând la bid, la PRIMA cotație de după cea a semnalului (5 minute mai târziu), + 5 pb comision + 1 pb alunecare pe fiecare latură. Pe TEST, unde există tranzacții publice: prima tranzacție reală de după semnal + 1 s, făcută de un client grăbit de aceeași parte cu noi.",
  "in_asteptare": "2 pb comision. Pe TEST: ordin la cel mai bun preț pe amândouă picioarele; umplut numai când o tranzacție reală trece STRICT prin prețul nostru; după primul picior umplut, celălalt mai așteaptă 5 minute, apoi intră imediat; dacă în 15 minute nu s-a umplut niciunul, se renunță. Pe DEV, fără tranzacții: formula măsurată de EXECUȚIE (2,85 + 0,40·spread + 0,0065·volatilitatea orară, pb pe latură).",
  "finantare": "reală, din oră în oră, pe fiecare picior; timpul parțial se numără proporțional",
  "stres": "cost ×1,5",
  "modul_principal": "imediat; al doilea mod se raportează lângă, nu în locul lui"
 },
 "perioade": {"DEV": "de la listarea perechii până la 30.09.2026 23:59 UTC (familia 5: până la 14.11)", "TEST": "1.10–23.12.2026 (familia 5: 15.11–23.12), deschis O SINGURĂ dată"},
 "alegerea": "o singură variantă (W, k) pentru TOATE familiile: cel mai mare t pe zile al netului pe DEV, modul imediat, gemenii 1–4 la un loc, dacă sunt cel puțin 30 de tranzacții; altfel modul în așteptare. La diferență de t sub 0,3 se ia W mijlociu, apoi k mic.",
 "martor": [
  "M1: 1.000 de mutări la întâmplare ale momentelor de intrare (aceeași pereche, același sens, aceeași durată): cât câștigă brut fără semnal",
  "M2: gemeni falși: B luat cu 1, 2, 3, 5 și 8 zile mai devreme (perechea nu mai e pereche); aceeași regulă trebuie să piardă costul",
  "M3: prețuri vechi: aceeași regulă pe ultima tranzacție orară, executată la același preț; diferența față de cotația reală = câștig fals"
 ],
 "criteriul_de_trecere": {
  "pe_familie_pe_TEST": ["cel puțin 10 tranzacții", "net mediu > 0 cu t pe zile >= 2,5 (nouă familii încercate deodată)", "bate 99% din mutările M1", "cel puțin 60% din tranzacții pe plus", "pe plus la cost ×1,5", "pe plus și fără cea mai bună zi", "DEV pe plus cu aceeași variantă", "cel puțin 2.000 USD pe picior la o alunecare sub 3 pb"],
  "impreuna": "netul zilnic al familiilor trecute, la lichiditatea lor: t >= 2 și Sharpe >= 1 pe TEST, pe plus pe DEV",
  "altfel": "«nu» sau «de urmărit» (numai pe plus, fără t); nu se schimbă nimic după deschidere"
 },
 "masuri": ["tranzacții pe lună", "net mediu și abatere pe tranzacție (pb pe un picior)", "% pe plus", "durata", "cea mai rea depărtare în abateri, în pb și în USD la expunere totală 10× (50.000 USD pe picior)", "Sharpe pe an din banii zilnici", "USD pe picior duși de registru", "net la cost ×1,5", "cât din câștigul de pe prețuri vechi dispare"],
 "a_doua_lista_numai_daca_e_timp": {
  "O1": "BTC și ETH: LONG de la 21:00 la 23:00 UTC, în fiecare zi (regula D1 din studiul REZIDUURI, aleasă pe 2021–2024; 2025–2026 nedeschis de ei)",
  "O2": "noaptea bursei SUA pe QQQX și SPYX: LONG de la închidere la deschidere",
  "O3": "lunea: contra mișcării de weekend pe QQQX, SPYX, XAU, de duminică 22:00 UTC la luni 15:00 UTC (B4 din studiul TRADIȚIONAL a picat deja)",
  "reguli": "aceleași costuri; se numără: 3 încercări în plus"
 },
 "incercari_numarate": "6 variante × 9 familii (o singură alegere comună) + 3 din a doua listă",
 "de_spus_cinstit": ["risc de structură: comisionul fondului, dividende, împărțiri, rostogolirea petrolului, indicele oprit în weekend, contracte scoase", "un singur picior umplut", "finanțarea care se întoarce", "sub 3 luni de TEST"]
}
f = '<lucru>/s_gemeni/livrare/protocol.json'
s = json.dumps(P, ensure_ascii=False, indent=1); open(f, 'w').write(s)
open('<lucru>/s_gemeni/livrare/protocol.sha256', 'w').write(hashlib.sha256(s.encode()).hexdigest() + '  protocol.json  ' + time.strftime('%d.%m.%Y %H:%M:%S UTC', time.gmtime()) + '\n')
print(open('<lucru>/s_gemeni/livrare/protocol.sha256').read())
