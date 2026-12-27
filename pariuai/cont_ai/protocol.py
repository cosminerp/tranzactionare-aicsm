"""Regula înghețată a Contului AI, versiunea 3. Stă în .py, ca supraveghetorul să o salveze și să o dea înapoi odată cu codul; protocol.json e versiunea 1, neatinsă, pentru drumul înapoi."""
import json

PROTOCOL = json.loads(r"""
{
 "versiune": "cont-ai-3",
 "stare": "scris la 24.12.2026, înainte de prima zi. Versiunea 2 (25.12.2026) numai adaugă: oprirea contului la 26 și la 52 de săptămâni, verificările scrise în registru, actualizarea fără blocaj. Mărimile, pragurile și sursele versiunii 1 sunt neschimbate; protocol.json, cu ele, rămâne pentru drumul înapoi. Amprenta (inghetat.py) acoperă regula, sursele, contabilitatea și execuția",
 "versiunea_3": "27.12.2026, hotărârea proprietarului: nicio poziție de câțiva dolari și un cont mai îndrăzneț. Se schimbă numai contul: (a) nu se mai deschide nicio poziție sub 200 USD; suma fiecărei părți, LONG și SHORT, rămâne cea calculată, dar stă în mai puține poziții, cele mai mari; (b) mărimea întregului cont e de 1,7 ori cea din versiunea 2; (c) o piață primește cel mult 1% din volumul ei zilnic; (d) o poziție se ajustează numai cu cel puțin 100 USD și un sfert din ea; (e) multiplicatorii se iau o dată de pe istoric, ca la pornire, deci dispare jumătatea lipsă de la prima zi. (f) analistul (pariuai/analist) poate împărți altfel aceiași bani între piețele unei părți, cel mult dublu la una, dar numai după ce trece examenul scris în motor.EXAMEN; până atunci se socotește numai pe hârtie. Pozițiile mici de dinainte rămân până nu le mai vrea sursa lor. Sursele, exercițiile lor, frâna, oprirea și judecata lor sunt neschimbate, deci dovada fiecărei surse merge mai departe. Pragul de 200 USD l-a dat proprietarul; mărimea s-a ales după o regulă scrisă înainte de cifre: cea mai mare la care șansa de a atinge oprirea de la -20% într-un an rămâne sub 10% dacă viitorul aduce jumătate din câștigul din trecut. Proba, 13.07.2022-23.12.2026: Sharpe 1,45 față de 1,18, cost 4,9% pe an la o expunere de 0,85; cercetare/pozitii_mici",
 "ce_e": "un singur cont virtual de 10.000 USD pe perpetuele Kraken, care adună surse de profit slab legate între ele; numai date publice, niciun ordin, nicio cheie",
 "configuratia": "hotărâtă de coordonator la 24.12.2026, înainte de deschiderea seifului contului comun: două familii la risc egal. TREND = trend_btc_eth și trend_saptamanal pe Kraken, egale între ele. MODEL = model2. Judecătorul a dat model2 verdictul „real, dar fragil” (25.12.2026), deci partea lui se înjumătățește, iar restul riscului nu se redistribuie: contul stă mai puțin investit. Modelul A, finanțarea și formatorul rămân în exercițiu. Prima hotărâre punea și modelul A în cont, pornind de la o cifră a altei reguli (Sharpe 1,06; regula înghețată are 0,46 pe DEV); a fost schimbată înainte de seif. Partea familiilor nu se mai reglează după rezultate",
 "decizie": "o dată pe zi, după 00:16 UTC, în proces separat, numai din bare zilnice închise, ca ordinele să plece în prima oră a zilei; fereastră de 6 ore; o zi nescrisă rămâne ratată. Cereri multe și calcul numai în minutele 16-57 ale orei, ca să nu atingă ferestrele planului P+V (minutele 0-15)",
 "modelul2": "regula agentului MODEL2, neschimbată (surse/model2_semnal.py, surse/model2_date.py); antrenat o dată pe lună, pe calculator, noaptea, în proces separat cu prioritatea cea mai mică; un model care ordonează piețele altfel decât cel de dinainte (corelație sub 0,5) nu se folosește. Până la prima antrenare lucrează modelul lunii 12.2026 din studiu",
 "surse": "fiecare sursă are o carte-umbră proprie (exercițiu) de 10.000 USD, la expunerea ei naturală, cu costul estimat și finanțarea reală; ea dă volatilitatea, siguranța și verdictul. Numai sursele in_cont pun bani din cont",
 "marimea": "risc egal pe familii (o familie poate avea o parte mai mică), apoi risc egal în familie; volatilitate pe 60 de zile, podea 0,7 din cea lungă; țintă 15% pe an; o familie poartă cel mult 60% din țintă; se mută joia, numai la diferențe de peste 20%, jumătate din drum. Finanțarea se socotește la o volatilitate de cel puțin 13% pe an (verdictul judecătorului, 24.12.2026). La pornire multiplicatorii sunt cei pe care regula i-ar fi avut pe istoricul înghețat",
 "compensare": "pe piață se ține suma unităților surselor; numai diferența se tranzacționează (vezi versiunea 3 pentru sumele minime); costul, comisionul și finanțarea se împart surselor după partea lor, la cent",
 "executie": "ordin care așteaptă la cel mai bun preț cel mult 15 minute, apoi intră imediat (ExecutorPasiv); comision 2 pb, respectiv 5 pb",
 "finantare": "rata reală Kraken, pe oră, pentru timpul ținut; orele cu aplicația oprită se iau din istoricul public",
 "limite": "se aplică mereu valoarea mai strictă dintre setările aplicației și protocol. Frâna: mărimea x0,75 la -8% față de vârf, x0,5 la -13%, oprire la -20%; repornește numai Cosmin. Pe piață: cel mult 1% din cont pierdut la o mișcare de 2 abateri zilnice",
 "siguranta_pietei": "nu se intră pe piețe anunțate pentru scoatere (și se închid), cu spread peste 60 pb la decizie, cu volum median pe 30 de zile sub 50.000 USD pe zi, suspendate sau fără cotație proaspătă",
 "siguranta_afisata": "probabilitatea că media netă e pozitivă: pornește de la jumătate din Sharpe-ul din trecut, cu eroarea lui, și se schimbă numai cu rezultatele din exercițiu",
 "verdicte": "la 4, 13, 26 și 52 de săptămâni de la pornire; verdictul e o propunere, nu schimbă singur nimic",
 "oprirea_unei_surse": "o sursă iese definitiv din cont dacă exercițiul ei scade din vârf cu 10% (finanțarea) sau cu 12% (model2), dacă e sub -3% la 26 de săptămâni sau sub zero la 52 (verdictele judecătorului); exercițiul merge mai departe",
 "model2_la_marime_intreaga": "după 26 de săptămâni, dacă la 13 săptămâni execuția e bună (cost pe latură cel mult 1,5 x studiul, corelație zilnică de cel puțin 0,9 cu fluxul calculat) și netul e pe plus; hotărârea o ia coordonatorul",
 "seiful": "contul comun a fost măsurat o singură dată pe 2025-2026, după hotărârea configurației și după verdict: +15,9% net pe an, Sharpe 1,49, t 2,59, scădere 5,9%; pe toată fereastra Kraken (07.2022-12.2026) +10,9%, Sharpe 1,06, t 2,49",
 "finantarea_binance": "numai din contracte care se tranzacționează și au prețul la cel mult 5% de cel Kraken; contractele scoase publică mai departe o finanțare fixă",
 "oprirea_contului": "la 26 de săptămâni de la pornire, dacă e sub -5% față de banii de pornire, și la 52 de săptămâni, dacă e sub zero, contul închide tot, se oprește și se rejudecă (verdictul judecătorului, 25.12.2026). Se socotește o singură dată la fiecare dintre cele două date, confirmat de a doua citire a cotațiilor; repornește numai Cosmin",
 "verificari": "la 4, 13, 26 și 52 de săptămâni se scrie în registru ce era atunci: valoarea, câștigul total, costul execuției și cât a adus așteptarea ordinelor. Dacă la 4 săptămâni așteptarea pierde bani, pagina propune ca ordinele să intre imediat; hotărârea o ia coordonatorul",
 "actualizarea": "supraveghetorul salvează și dă înapoi numai fișierele .py și static/. De aceea un .json livrat în pariuai/ nu se mai schimbă niciodată, iar ce se schimbă stă în .py. O versiune cu altă amprentă scrie în registru numai după proba de 10 minute a supraveghetorului și face întâi o copie a registrului",
 "exercitii_alaturate": "perechea neutră nu atinge contul: are cartea ei de 10.000 USD, procesul ei și rândurile ei în registru (alaturi), scrise numai după ce alegerea contului e gata. Trecerea ei în cont e blocată în cod până la verdictul judecătorului. Protocolul ei, scris înainte de cifre: protocol_pereche_neutra.json, sha256 08e0a71d56bc42d0234cf6ce68447558c8d162a830a27b46c34f9147746aedb6. Adaosul din 25.12.2026, după verdict, sha256 df3e0881f2db4059342fae7c9ac24b47e691d7f49176cadbc4e6618404046227: două opriri hotărâte după cifre și notate așa (finanțarea medie pe 30 de zile sub 10% pe an; nicio pereche peste un dividend de peste 1% din preț)",
 "doua_burse": "aceeași monedă sau acțiune, LONG la o bursă și SHORT la cealaltă (Kraken și OKX Europe), numai în exercițiu, cu 25% din cartea ei în două conturi de marjă. Protocolul, scris înainte de cifre: protocol_doua_burse.json, sha256 7f901d1de544142c5522a3e3d8a69bcb4dae9599da44cc90e26156764077c940. Adăugat pe 25.12.2026, înainte de prima zi: o pereche nu se deschide și nu se ajustează cât timp prețurile celor două burse diferă cu peste 3% (contracte cu alte unități sau o împărțire de acțiuni)",
 "iesirea_exercitiilor": "un exercițiu alăturat al cărui net pe 8 săptămâni e sub zero închide tot și nu mai deschide nimic până la o versiune nouă; se socotește numai dacă a avut poziții cel puțin 45 din cele 56 de zile",
 "plasa": "„Plasa adâncă” lucrează în procesul ei, cu protocolul și banii ei; contul numai citește date/plasa/stare.json și notează o valoare pe zi. Pondere zero",
 "impartiri_si_dividende": "o împărțire de acțiuni nu aduce câștig și nu ia nimic: cantitatea se înmulțește, prețul se împarte. O acțiune al cărei preț sare de peste 1,5 ori stă la ultimul preț sigur până confirmă lista publică a evenimentelor; dacă lista citită la 24 de ore după salt nu are nicio împărțire, mișcarea e adevărată. La monede nu se îngheață nimic. La dividend SHORT-ul plătește brutul, spotul primește netul (după 30% impozit) în jetoane",
 "parametri": {
  "capital": 10000.0,
  "baza": 10000.0,
  "tinta_vol": 0.15,
  "levier": 3.0,
  "risc_piata": 0.01,
  "frana": [
   [
    0.08,
    0.75
   ],
   [
    0.13,
    0.5
   ]
  ],
  "oprire": 0.2,
  "cap_familie": 0.6,
  "vol_marime": {
   "finantare": 0.13
  },
  "oprire_sursa": {
   "finantare": {
    "scadere": 0.1,
    "praguri": [
     [
      26,
      -0.03
     ],
     [
      52,
      0.0
     ]
    ]
   },
   "model2": {
    "scadere": 0.12,
    "praguri": [
     [
      26,
      -0.03
     ],
     [
      52,
      0.0
     ]
    ]
   }
  },
  "binance_pret": 0.05,
  "vol_zile": 60,
  "podea": 0.7,
  "istoric_min": 90,
  "active_min": 30,
  "vol_min": 0.03,
  "cap_sursa": 1.0,
  "banda": 0.2,
  "pas": 0.5,
  "ordin_min_usd": 10.0,
  "pozitie_min_usd": 200.0,
  "marire": 1.7,
  "parte_volum": 0.01,
  "spread_max_pb": 60.0,
  "volum_min_usd": 50000.0,
  "cotatie_veche_s": 120,
  "pornire_min": 16,
  "fereastra_s": 21600,
  "minut_start": 16,
  "minut_stop": 57,
  "minut_ordine": 43,
  "reia_model2_s": 5400,
  "istoric_model2_sha256": "015051146579595f4196a2457f3393c22c297036058b365183ed507cdcbb0c42",
  "antrenare_ore": [
   1,
   6
  ],
  "asteptare_s": 900,
  "verdicte_sapt": [
   4,
   13,
   26,
   52
  ],
  "scoatere": {
   "PF_RUNEUSD": "2026-12-30",
   "PF_LUNA2USD": "2026-12-30",
   "PF_CTSIUSD": "2026-12-30",
   "PF_CATIUSD": "2026-12-30",
   "PF_GPSUSD": "2026-12-30",
   "PF_YFIUSD": "2026-12-30",
   "PF_MOGUSD": "2026-12-30"
  },
  "scoatere_zile": 14,
  "oprire_cont": [
   [
    26,
    -0.05
   ],
   [
    52,
    0.0
   ]
  ],
  "pereche_neutra": {
   "parte_capital": 0.35,
   "plafon": 0.1,
   "marja": 0.35,
   "sapt_verdict": 13,
   "prag_an": 0.07,
   "finantare_min": 0.1,
   "dividend_max": 0.01,
   "zile_inainte": 5,
   "zile_dupa": 1,
   "loc_aniversare": 12
  },
  "doua_burse": {
   "parte": 0.25,
   "mutare": 0.2,
   "lichidare": 0.05,
   "volum24_min": 50000.0,
   "spread_max_pb": 30.0,
   "sapt_verdict": 13,
   "prag_an": 0.07
  },
  "iesire_alaturate": {
   "zile": 56,
   "cu_pozitii": 45
  }
 }
}
""")
